"""
HMH Disposition Module
Generates tabular disposition reports grouped by inspection type
"""

from typing import List, Dict
from pathlib import Path
from datetime import datetime
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from core.logger import logger
from core.api_client import MeritAPIClient
from core.job_manager import Job
from config.settings import settings
from core.files import reserve_unique_path
from features.disposition import reading
from features.disposition.statistics import ReportStatistics, components_of
from openpyxl.cell.text import InlineFont
from openpyxl.cell.rich_text import TextBlock, CellRichText

class HMHDispositionModule:
    """Generates HMH-format disposition reports"""

    name = 'HMH'
    label = 'HMH_Disposition'

    def run(self, job, request, output_stem: str) -> str:
        """Report protocol entry point. See features/disposition/report.py."""
        return self.run_hmh_report(
            job=job,
            site_ids=list(request.site_ids),
            template_path=str(settings.HMH_TEMPLATE_FILE),
            output_filename=f"{output_stem}.xlsx",
            start_date=request.start_date,
            end_date=request.end_date,
            min_notes_condition=request.min_notes_condition,
            include_adhoc=request.include_adhoc,
            include_annual=request.include_annual,
            include_major=request.include_major,
            confirmed_only=request.confirmed_only,
            latest_only=request.latest_only,
        )
    
    def __init__(self, auth_manager):
        self.auth = auth_manager
        self.api = MeritAPIClient(auth_manager)
        logger.info("HMH Disposition Module initialized")
    
    def run_hmh_report(
        self,
        job: Job,
        site_ids: List[str],
        template_path: str,
        output_filename: str,
        start_date: datetime = None,
        end_date: datetime = None,
        min_notes_condition: int = 1,  #
        include_adhoc: bool = True,          
        include_annual: bool = True,         
        include_major: bool = True,          
        confirmed_only: bool = False,         
        latest_only: bool = False    
    ) -> str:
        """
        Generate HMH disposition report
        
        Args:
            job: Job for progress tracking
            site_ids: List of site IDs
            template_path: Path to HMH template
            output_filename: Output filename
            start_date: Start date for filtering (optional)
            end_date: End date for filtering (optional)
        
        Returns:
            Path to generated report
        """
        try:
            logger.info(f"HMH Report - Start date: {start_date}, End date: {end_date}")
            logger.info(f"Start date type: {type(start_date)}, End date type: {type(end_date)}")
        
            # Step 1: Search ALL inspections (no filtering)
            job.progress.update(10, 100, "Searching inspections...")
            logger.info(f"Searching all inspections for {len(site_ids)} sites")
            
            if start_date and end_date:
                logger.info(f"Date range filter: {start_date.date()} to {end_date.date()}")
            
            search_result = self.api.search_inspections(site_ids, count=1000)
            if not search_result:
                raise Exception("Failed to search inspections")
            
            inspections = search_result.get('data', {}).get('inspections', [])
            logger.info(f"Found {len(inspections)} total inspections")
            found_in_merit = len(inspections)
            
            if not inspections:
                raise Exception("No inspections found for selected sites")
            
            inspections = self._filter_inspections(
                inspections,
                start_date=start_date,
                end_date=end_date,
                include_adhoc=include_adhoc,
                include_annual=include_annual,
                include_major=include_major,
                confirmed_only=confirmed_only
            )
            logger.info(f"After filtering: {len(inspections)} inspections")

            if latest_only:
                inspections = self._keep_latest_per_joint(inspections)
                logger.info(f"After latest-only filter: {len(inspections)} inspections")

            # Step 2: Fetch detailed data
            job.progress.update(30, 100, "Fetching inspection details...")
            inspection_details = []

            # Counted from the inspections that survived every filter: these
            # are exactly the rows the workbook will carry.
            stats = ReportStatistics()
            for kept in inspections:
                stats.add_inspection(kept)

            def fetched(done, total):
                job.progress.update(30 + int((done / total) * 40), 100,
                                    f"Fetched {done}/{total}")

            # Several at once, answers in the order asked, so the rows reach
            # the workbook in the order they always did.
            found = reading.details(self.api, [insp['id'] for insp in inspections],
                                    fetched)
            for insp, detail in zip(inspections, found):
                if detail:
                    inspection_details.append({
                        'meta': insp,
                        'detail': detail
                    })
                    stats.add_components(components_of(detail))

            logger.info(f"Fetched {len(inspection_details)} detailed inspections")

            # Step 3: Fetch buoyancy data. Each riser once, several at once.
            job.progress.update(70, 100, "Fetching buoyancy info...")
            buoyancy_data = {}
            named = (insp_data['meta'].get('riser', {}).get('id')
                     for insp_data in inspection_details)
            for riser_id, riser_info in reading.risers(self.api, named).items():
                if riser_info:
                    buoyancy_data[riser_id] = self._get_buoyancy_display(riser_info)
            
            # Step 4: Group by inspection type
            job.progress.update(75, 100, "Grouping by inspection type...")
            grouped = self._group_by_inspection_type(inspection_details)
            
            # Step 5: Generate Excel
            job.progress.update(80, 100, "Generating Excel...")
            output_path = self._generate_excel(
                grouped, 
                buoyancy_data, 
                template_path, 
                output_filename, 
                min_notes_condition
            )
            
            job.progress.update(100, 100, "Complete!")

            stats.publish(job)
            excluded = found_in_merit - len(inspections)
            if excluded > 0:
                job.record("Filtered out", excluded)

            return output_path
            
        except Exception as e:
            logger.error(f"Error in HMH report: {str(e)}")
            raise
    
    def _group_by_inspection_type(self, inspections: List[Dict]) -> Dict[str, List]:
        """Group inspections by type (Adhoc/Annual/Major)"""
        grouped = {
            'Adhoc': [],
            'Annual': [],
            'Major': []
        }
        
        for insp_data in inspections:
            insp_type = insp_data['meta'].get('type', {}).get('name', '')
            
            # Map inspection type to sheet name
            if 'adhoc' in insp_type.lower() or 'ad hoc' in insp_type.lower():
                grouped['Adhoc'].append(insp_data)
            elif 'annual' in insp_type.lower():
                grouped['Annual'].append(insp_data)
            elif 'major' in insp_type.lower():
                grouped['Major'].append(insp_data)
            else:
                # Default to Adhoc if unknown
                grouped['Adhoc'].append(insp_data)
        
        logger.info(f"Grouped: Adhoc={len(grouped['Adhoc'])}, Annual={len(grouped['Annual'])}, Major={len(grouped['Major'])}")
        return grouped
    
    def _filter_by_date_range(self, inspections: List[Dict], start_date: datetime, end_date: datetime) -> List[Dict]:
        """Filter inspections by date range"""
        filtered = []
        
        for inspection in inspections:
            # Try multiple date fields
            date_fields = ['dateCreated', 'date', 'createdAt', 'inspectionDate']
            inspection_date = None
            
            for field in date_fields:
                if field in inspection:
                    try:
                        # Handle timestamp (SECONDS, not milliseconds)
                        if isinstance(inspection[field], (int, float)):
                            inspection_date = datetime.fromtimestamp(inspection[field])  #Removed / 1000
                        # Handle string date
                        elif isinstance(inspection[field], str):
                            inspection_date = datetime.fromisoformat(inspection[field].replace('Z', '+00:00'))
                        break
                    except Exception as e:
                        logger.warning(f"Failed to parse date from field '{field}': {e}")
                        continue
            
            if inspection_date:
                # Check if date is within range (inclusive, end of day for end_date)
                end_of_day = end_date.replace(hour=23, minute=59, second=59)
                if start_date <= inspection_date <= end_of_day:
                    filtered.append(inspection)
            else:
                # If no date found, include it (to be safe)
                logger.warning(f"No date found for inspection {inspection.get('id', 'unknown')}, including it")
                filtered.append(inspection)
        
        logger.info(f"Filtered {len(filtered)} inspections in date range {start_date.date()} to {end_date.date()}")
        return filtered
    
    def _get_buoyancy_display(self, riser_info: Dict) -> str:
        """Get buoyancy display value - returns depth for color coding"""
        # API returns riser object directly, not nested in data.riser
        buoyancy = riser_info.get('buoyancy')
        
        logger.debug(f"Buoyancy value: {buoyancy}")
        
        if buoyancy != 1:
            return 'Slick'
        
        # Return numeric depth for color coding (2000, 4000, 6000, 8000, 10000)
        water_depth = riser_info.get('waterDepth')
        if water_depth:
            try:
                depth = int(water_depth)
                logger.debug(f"Water depth: {depth}")
                # Round to nearest standard depth
                if depth <= 3000:
                    return '2000'
                elif depth <= 5000:
                    return '4000'
                elif depth <= 7000:
                    return '6000'
                elif depth <= 9000:
                    return '8000'
                else:
                    return '10000'
            except:
                return str(water_depth)
        
        return 'Buoyant'
    
    def parse_hmh_inspection(self, data: Dict, min_condition: int = 1) -> Dict:
        """Parse HMH inspection data with condition filtering
        
        Args:
            data: Raw inspection JSON data
            min_condition: Minimum condition level to include (1-5). Default 1 (no filtering)
                        Components below this level are excluded entirely
        
        Returns:
            Parsed inspection data dictionary
        """
        inspection = data.get('data', {}).get('inspection', {})
        components = inspection.get('components', {})
        riser = inspection.get('riser', {})
        
        # Extract basic info
        serial_number = riser.get('serialnumber', 'Unknown')
        site_name = riser.get('site', {}).get('name', 'Unknown')
        
        # Determine overall condition (checks ALL components, ignoring filter)
        overall_condition = self._determine_overall_condition(components)
        
        # Extract detailed conditions with filtering
        detailed_conditions = self._extract_detailed_conditions(components, min_condition)
        
        return {
            'serial_number': serial_number,
            'site': site_name,
            'overall_condition': overall_condition,
            'detailed_conditions': detailed_conditions,
            'inspection_date': inspection.get('dateCreated'),
            'created_by': inspection.get('createdBy')
        }

    def _determine_overall_condition(self, components: Dict) -> str:
        """Determine overall condition status (Good/Moderate/Significant/Severe)"""
        max_condition = 0
        
        for comp_key, comp_val in components.items():
            for sub_key, sub_val in comp_val.get('subComponents', {}).items():
                # Check BOTH field names: Box uses 'generalCondition', Pin/MainTube use 'condition'
                condition_id = (
                    sub_val.get('generalCondition', {}).get('id') or 
                    sub_val.get('condition', {}).get('id') or 
                    0
                )
                
                try:
                    condition_id = int(condition_id)
                    if condition_id > max_condition:
                        max_condition = condition_id
                except:
                    pass
        
        # Map condition ID to status (proper case, not caps)
        if max_condition >= 5:
            return 'Severe'
        elif max_condition == 4:
            return 'Significant'
        elif max_condition == 3:
            return 'Moderate'
        else:
            return 'Good'

    def _filter_condition_notes(self, notes: str, min_condition: int) -> str:
        """Remove lines mentioning conditions below the threshold"""
        
        # REMOVE EMOJIS
        logger.info(f"FILTER NOTES: min_condition = {min_condition}")
        logger.info(f"Original notes length: {len(notes)} chars")
        
        if not notes or min_condition <= 1:
            return notes
        
        import re
        filtered_lines = []
        lines = notes.split('\n')
        
        for line in lines:
            match = re.search(r'condition\s*(\d+)', line, re.IGNORECASE)
            
            if match:
                condition_num = int(match.group(1))
                logger.info(f"  Found 'Condition {condition_num}' in line: {line[:50]}...")
                if condition_num < min_condition:
                    logger.info(f"    SKIPPING (below threshold)")
                    continue
                else:
                    logger.info(f"    KEEPING (meets threshold)")
            
            filtered_lines.append(line)
        
        filtered_text = '\n'.join(filtered_lines).strip()
        logger.info(f"Filtered notes length: {len(filtered_text)} chars")
        return filtered_text

    def _extract_detailed_conditions(self, components: Dict, min_condition: int = 1) -> str:
        """Extract components meeting condition threshold, with filtered notes"""
        logger.info(f"FILTER DEBUG: min_condition = {min_condition}")

        # Collect conditions by severity
        conditions_by_level = {5: [], 4: [], 3: [], 2: [], 1: []}
        
        # Component order: Box, Pin, Main Tube
        component_order = [
            ('box', 'Box'),
            ('pin', 'PIN'),
            ('mainTube', 'Main Tube')
        ]
        
        for comp_key, comp_location in component_order:
            comp_val = components.get(comp_key, {})
            if not comp_val:
                continue
            
            for sub_key, sub_val in comp_val.get('subComponents', {}).items():
                condition_id = (
                    sub_val.get('generalCondition', {}).get('id') or 
                    sub_val.get('condition', {}).get('id') or 
                    0
                )
                
                try:
                    condition_id = int(condition_id)
                except:
                    condition_id = 0
                
                if condition_id < min_condition or condition_id == 0:
                    continue
                
                sub_name = sub_val.get('name', sub_key)
                notes = (sub_val.get('notes') or '').strip()
                
                if notes:
                    notes = self._filter_condition_notes(notes, min_condition)
                    notes = self._clean_notes(notes)
                
                if notes:
                    entry = f"{sub_name} {comp_location}:\n{notes}"
                else:
                    entry = f"{sub_name} {comp_location}:\n[No notes]"
                
                conditions_by_level[condition_id].append(entry)
        
        # Build output with [CONDITION X] headers
        result_parts = []
        
        for level in [5, 4, 3, 2, 1]:
            if level >= min_condition and conditions_by_level[level]:
                # Add header
                section_lines = [f"[CONDITION {level}]"]
                
                # Add each subcomponent entry with blank line separator
                for i, entry in enumerate(conditions_by_level[level]):
                    section_lines.append(entry)
                    # Add blank line AFTER each subcomponent (except last one in group)
                    if i < len(conditions_by_level[level]) - 1:
                        section_lines.append("")
                
                result_parts.append('\n'.join(section_lines))
        
        # Join condition groups with blank line between them
        result = '\n\n'.join(result_parts)
        
        return result.strip() if result else ""

    def _clean_notes(self, text: str) -> str:
        """Clean up notes text - remove extra blank lines and whitespace"""
        import re
        
        if not text:
            return ""
        
        # 1. Normalize all line endings (Windows \r\n, Mac \r, Unix \n)
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        
        # 2. Replace multiple spaces with single space (within lines)
        text = re.sub(r'[ \t]+', ' ', text)
        
        # 3. Remove any blank lines (multiple \n in a row become single \n)
        text = re.sub(r'\n\s*\n', '\n', text)
        
        # 4. Strip each line
        lines = text.split('\n')
        lines = [line.strip() for line in lines]
        
        # 5. Remove empty lines
        lines = [line for line in lines if line]
        
        # 6. Join back
        result = '\n'.join(lines)
        
        return result.strip()

    def _generate_excel(
        self,
        grouped_data: Dict[str, List],
        buoyancy_data: Dict,
        template_path: str,
        output_filename: str,
        min_notes_condition: int = 1  
    ) -> str:
        """Generate Excel file with HMH format"""
        
        # Load template
        logger.info(f"Loading template from: {template_path}")
        wb = openpyxl.load_workbook(template_path)
        
        # Get the temp sheet as template
        if 'temp' not in wb.sheetnames:
            raise Exception("Template must contain a 'temp' sheet")
        
        temp_sheet = wb['temp']
        
        # Store images from temp sheet
        temp_images = []
        if hasattr(temp_sheet, '_images'):
            temp_images = list(temp_sheet._images)
        
        # Process each inspection type - ALWAYS create sheets
        for sheet_name in ['Adhoc', 'Annual', 'Major']:
            inspections = grouped_data.get(sheet_name, [])
            inspections = sorted(inspections, key=lambda x: self._get_sort_key(x))
            logger.info(f"Processing {sheet_name} sheet with {len(inspections)} inspections")
            
            # Copy temp sheet for this inspection type
            ws = wb.copy_worksheet(temp_sheet)
            ws.title = sheet_name
            
            # Copy images manually (openpyxl doesn't copy images automatically)
            for img in temp_images:
                from copy import deepcopy
                try:
                    new_img = deepcopy(img)
                    ws.add_image(new_img)
                except Exception as e:
                    logger.warning(f"Could not copy image: {e}")
            
            ws.column_dimensions['H'].width = 80
            ws.column_dimensions['M'].width = 120
            ws.cell(row=7, column=13).value = "DEBUG - All Conditions"  #
            ws.cell(row=7, column=13).font = Font(bold=True, color='000000')

            # Add current date to H2
            from datetime import datetime
            current_date = datetime.now().strftime('%m/%d/%Y')
            ws.cell(row=2, column=8).value = f"DATE: {current_date}"
            # ws.cell(row=2, column=8).font = Font(bold=True, color='000000')

            if not inspections:
                logger.info(f"No inspections for {sheet_name}, sheet created but empty")
                continue
            
            # Add data starting from row 8
            current_row = 8
            max_safe_row = 38
            total_rows_needed = len(inspections)

            if current_row + total_rows_needed > max_safe_row:
                rows_to_insert = (current_row + total_rows_needed) - max_safe_row
                ws.insert_rows(39, rows_to_insert)
                logger.info(f"Inserted {rows_to_insert} rows before row 39 to accommodate {total_rows_needed} inspections")

            for insp_data in inspections:
                meta = insp_data['meta']
                detail = insp_data['detail']['data']['inspection']
                
                # Extract data
                site_name = meta.get('riser', {}).get('site', {}).get('name', 'N/A')
                joint_number = meta.get('riser', {}).get('jointNumber', '')
                serial_number = meta.get('riser', {}).get('serialNumber', '')
                riser_id = meta.get('riser', {}).get('id')
                
                components = detail.get('components', {})
                overall_condition = self._determine_overall_condition(components)
                detailed_conditions = self._extract_detailed_conditions(components, min_notes_condition)  
                buoyancy = buoyancy_data.get(riser_id, 'Unknown')
                debug_report = self._generate_debug_report(components)

                # Write to row
                ws.cell(row=current_row, column=2).value = site_name  # B - Site
                ws.cell(row=current_row, column=3).value = overall_condition  # C - Condition
                ws.cell(row=current_row, column=4).value = joint_number  # D - Joint Number
                ws.cell(row=current_row, column=5).value = serial_number  # E - Serial Number
                ws.cell(row=current_row, column=6).value = ''  # F - Part Number (empty)
                ws.cell(row=current_row, column=7).value = buoyancy  # G - Buoyancy
                ws.cell(row=current_row, column=8).value = detailed_conditions  # H - Details
                ws.cell(row=current_row, column=13).value = debug_report

                self._apply_condition_formatting(ws.cell(row=current_row, column=8))

                debug_cell = ws.cell(row=current_row, column=13)
                debug_cell.alignment = Alignment(vertical='top', wrap_text=True)
                debug_cell.font = Font(name='Courier New', size=8, color='000000')

                # Markers based on condition (I, J, K, L)
                if overall_condition in ['Good', 'Moderate']:
                    ws.cell(row=current_row, column=9).value = 'x'  # I - Accept
                elif overall_condition == 'Significant':
                    ws.cell(row=current_row, column=9).value = 'x'  # I - Accept
                    ws.cell(row=current_row, column=11).value = 'x'  # K - Monitor
                elif overall_condition == 'Severe':
                    ws.cell(row=current_row, column=12).value = 'x'  # L - Remove
                
                # Apply formatting
                self._format_row(ws, current_row, overall_condition)
                
                current_row += 1
            
            logger.info(f"Added {current_row - 8} rows to {sheet_name} sheet")
        
        # Delete temp sheet at the end
        if 'temp' in wb.sheetnames:
            del wb['temp']
            logger.info("Deleted temp sheet")
        
        # Save output. reserve_unique_path claims the name atomically, so two
        # runs of the same site cannot overwrite one another.
        output_path = reserve_unique_path(settings.OUTPUTS_DIR, output_filename)
        wb.save(output_path)
        
        logger.info(f"Generated HMH report: {output_path}")
        return str(output_path)
    
    def _format_row(self, ws, row: int, condition: str):
        """Apply formatting to a row"""
        
        # Format condition cell (Column C) - proper case matching
        condition_cell = ws.cell(row=row, column=3)
        condition_cell.alignment = Alignment(horizontal='center', vertical='center')
        
        if condition == 'Good':
            condition_cell.fill = PatternFill(start_color='00FF00', end_color='00FF00', fill_type='solid')
            condition_cell.font = Font(color='000000')
        elif condition == 'Moderate':
            condition_cell.fill = PatternFill(start_color='FFCC00', end_color='FFCC00', fill_type='solid')
            condition_cell.font = Font(color='000000')
        elif condition == 'Significant':
            condition_cell.fill = PatternFill(start_color='FF0000', end_color='FF0000', fill_type='solid')
            condition_cell.font = Font(color='FFFFFF', bold=True)
        elif condition == 'Severe':
            condition_cell.fill = PatternFill(start_color='000000', end_color='000000', fill_type='solid')
            condition_cell.font = Font(color='FFFFFF', bold=True)
        
        # Format buoyancy cell (Column G) with color coding
        buoyancy_cell = ws.cell(row=row, column=7)
        buoyancy_cell.alignment = Alignment(horizontal='center', vertical='center')
        buoyancy_value = str(buoyancy_cell.value)
        
        if buoyancy_value == '2000':
            buoyancy_cell.fill = PatternFill(start_color='00FF00', end_color='00FF00', fill_type='solid')
            buoyancy_cell.font = Font(color='000000')
        elif buoyancy_value == '4000':
            buoyancy_cell.fill = PatternFill(start_color='FFFF00', end_color='FFFF00', fill_type='solid')
            buoyancy_cell.font = Font(color='000000')
        elif buoyancy_value == '6000':
            buoyancy_cell.fill = PatternFill(start_color='000000', end_color='000000', fill_type='solid')
            buoyancy_cell.font = Font(color='FFFFFF')
        elif buoyancy_value == '8000':
            buoyancy_cell.fill = PatternFill(start_color='660066', end_color='660066', fill_type='solid')
            buoyancy_cell.font = Font(color='FFFFFF')
        elif buoyancy_value == '10000':
            buoyancy_cell.fill = PatternFill(start_color='C0C0C0', end_color='C0C0C0', fill_type='solid')
            buoyancy_cell.font = Font(color='000000')
        else:
            # For 'Slick' and other values - black text, no fill
            buoyancy_cell.font = Font(color='000000')

        # Ensure all other text cells have black font
        for col in [2, 4, 5, 6, 8]:  # Site, Joint, Serial, Part, Details
            cell = ws.cell(row=row, column=col)
            if not cell.font or cell.font.color is None:
                cell.font = Font(color='000000')
        
        # Center marker columns
        for col in [9, 10, 11, 12]:
            cell = ws.cell(row=row, column=col)
            cell.alignment = Alignment(horizontal='center', vertical='center')
            cell.font = Font(color='000000')
        
        # Wrap text for detailed conditions (Column H)
        detailed_cell = ws.cell(row=row, column=8)
        detailed_cell.alignment = Alignment(vertical='top', wrap_text=True)
        
        # Set row height for wrapped text
        # ws.row_dimensions[row].height = 80
        if detailed_cell.value:
            # Rough estimate: 15 points per line, assume ~80 chars per line in column H
            text_lines = str(detailed_cell.value).count('\n') + 1
            # Add extra height for wrapped long lines
            char_count = len(str(detailed_cell.value))
            estimated_lines = max(text_lines, char_count // 80 + 1)
            ws.row_dimensions[row].height = max(60, estimated_lines * 15)
        else:
            ws.row_dimensions[row].height = 80

    def _apply_condition_formatting(self, cell):
        """Apply bold + underline to '[CONDITION X]' headers in cell text"""
        if not cell.value:
            return
        
        text = str(cell.value)
        rich_text = []
        last_pos = 0
        
        # Find and format each "[CONDITION X]" occurrence
        for condition_num in [5, 4, 3, 2, 1]:
            search_text = f"[CONDITION {condition_num}]"
            pos = 0
            
            while True:
                pos = text.find(search_text, pos)
                if pos == -1:
                    break
                
                # Add text before the condition
                if pos > last_pos:
                    rich_text.append(TextBlock(InlineFont(), text[last_pos:pos]))
                
                # Add bold + underlined "[CONDITION X]"
                rich_text.append(TextBlock(
                    InlineFont(b=True, u='single'),
                    search_text
                ))
                
                last_pos = pos + len(search_text)
                pos = last_pos
        
        # Add remaining text
        if last_pos < len(text):
            rich_text.append(TextBlock(InlineFont(), text[last_pos:]))
        
        # Apply rich text if we found any conditions
        if len(rich_text) > 1:
            cell.value = CellRichText(*rich_text)
 
    def _generate_debug_report(self, components: Dict) -> str:
        """Generate compact debug report - grouped horizontally"""
        
        debug_lines = []
        has_mismatch = False
        
        # Calculate overall condition
        overall_condition_id = 0
        for comp_key, comp_val in components.items():
            for sub_key, sub_val in comp_val.get('subComponents', {}).items():
                condition_id = self._get_condition_value(sub_val)
                if condition_id > overall_condition_id:
                    overall_condition_id = condition_id
        
        # Placeholder for summary
        debug_lines.append("")
        debug_lines.append(f"Overall: {overall_condition_id}")
        debug_lines.append("")
        
        # Component order
        component_order = [
            ('box', 'Box'),
            ('pin', 'PIN'),
            ('mainTube', 'Main Tube')
        ]
        
        for comp_key, comp_location in component_order:
            comp_val = components.get(comp_key, {})
            if not comp_val:
                continue
            
            debug_lines.append(f"{comp_location}:")
            
            for sub_key, sub_val in comp_val.get('subComponents', {}).items():
                sub_name = sub_val.get('name', sub_key)
                
                # Get reported general condition
                general_condition_id = self._get_condition_value(sub_val)
                
                if general_condition_id == 0:
                    continue
                
                # Extract all sub-fields GROUPED
                grouped_fields = self._extract_grouped_condition_fields(sub_val)
                
                # Find max condition
                max_subfield_condition = 0
                has_critical_ndt = False
                
                for group_name, group_data in grouped_fields.items():
                    if isinstance(group_data, dict):
                        for val in group_data.values():
                            try:
                                val_int = int(val)
                                if val_int > max_subfield_condition:
                                    max_subfield_condition = val_int
                                if val_int == 5 and 'ndt' in group_name.lower():
                                    has_critical_ndt = True
                            except:
                                pass
                    else:
                        try:
                            val_int = int(group_data)
                            if val_int > max_subfield_condition:
                                max_subfield_condition = val_int
                            if val_int == 5 and 'ndt' in group_name.lower():
                                has_critical_ndt = True
                        except:
                            pass
                
                # Check mismatch
                subcomponent_mismatch = (max_subfield_condition > general_condition_id)
                
                if subcomponent_mismatch:
                    has_mismatch = True
                
                # Output header
                if subcomponent_mismatch:
                    debug_lines.append(f"  {sub_name}: Gen={general_condition_id} MISMATCH (Max={max_subfield_condition})")
                elif has_critical_ndt:
                    debug_lines.append(f"  {sub_name}: Gen={general_condition_id}  (NDT Fail recorded)")
                else:
                    debug_lines.append(f"  {sub_name}: Gen={general_condition_id} ")
                
                # Output grouped fields horizontally
                if grouped_fields:
                    field_lines = []
                    for group_name, group_data in grouped_fields.items():
                        if isinstance(group_data, dict):
                            # Group with multiple values - format horizontally
                            parts = [f"{k}:{v}" for k, v in group_data.items()]
                            field_lines.append(f"{group_name}({', '.join(parts)})")
                        else:
                            # Single value
                            marker = "REJECT" if (group_data == '5' and 'ndt' in group_name.lower()) else ""
                            field_lines.append(f"{group_name}:{group_data}{marker}")
                    
                    # Join fields with semicolons - all on fewer lines
                    # Break into chunks of 3-4 fields per line
                    chunk_size = 3
                    for i in range(0, len(field_lines), chunk_size):
                        chunk = field_lines[i:i+chunk_size]
                        debug_lines.append(f"    {' | '.join(chunk)}")
        
        # Summary
        if has_mismatch:
            debug_lines[0] = "MISMATCH DETECTED"
        else:
            debug_lines[0] = "ALL OK"
        
        return "\n".join(debug_lines)

    def _extract_grouped_condition_fields(self, sub_val: Dict) -> Dict:
        """Extract condition fields GROUPED for horizontal display"""
        grouped = {}
        
        # 1. NDT Testing
        ndt_testing = sub_val.get('ndtTesting')
        if ndt_testing and ndt_testing != '0':
            grouped['NDT'] = ndt_testing
        
        # 2. Sub-assembly conditions (group by category)
        sub_assemblies = {}
        
        cam_ring_sub = self._get_nested_value(sub_val, 'camRingCondition.subAssemblyCondition')
        if cam_ring_sub:
            sub_assemblies['CamRing'] = cam_ring_sub
        
        cam_ring_vis = self._get_nested_value(sub_val, 'camRingCondition.visual')
        if cam_ring_vis:
            sub_assemblies['CamRingVis'] = cam_ring_vis
        
        cam_hw = self._get_nested_value(sub_val, 'camRingAssemblyHardware.subAssemblyCondition')
        if cam_hw:
            sub_assemblies['CamHW'] = cam_hw
        
        dog_ring = self._get_nested_value(sub_val, 'dogRingFastenersAndRemainingAssembly.subAssemblyCondition')
        if dog_ring:
            sub_assemblies['DogRing'] = dog_ring
        
        dog_seg = self._get_nested_value(sub_val, 'dogSegmentSubAssemblyHardware.subAssemblyCondition')
        if dog_seg:
            sub_assemblies['DogSeg'] = dog_seg
        
        lock_wear = self._get_nested_value(sub_val, 'lockingDogWearPlate.subAssemblyCondition')
        if lock_wear:
            sub_assemblies['LockWear'] = lock_wear
        
        sec_latch = self._get_nested_value(sub_val, 'secondaryLatchPlateAssembly.subAssemblyCondition')
        if sec_latch:
            sub_assemblies['SecLatch'] = sec_latch
        
        misc_hw = self._get_nested_value(sub_val, 'miscHardware.id')
        if misc_hw:
            sub_assemblies['MiscHW'] = misc_hw
        
        lock_dog_set = self._get_nested_value(sub_val, 'lockingDogSegment.lockingDogSetCondition')
        if lock_dog_set:
            sub_assemblies['LockDogSet'] = lock_dog_set
        
        if sub_assemblies:
            grouped['SubAssy'] = sub_assemblies
        
        # 3. Thread condition
        thread = sub_val.get('pinEndConnectionThreadCondition')
        if thread and thread != '0':
            grouped['Thread'] = thread
        
        # 4. Surface finish - GROUP by type
        surface_finish = sub_val.get('initialSurfaceFinish', {})
        
        pitting_data = surface_finish.get('pitting', {})
        pitting_vals = {}
        for zone in ['A', 'B', 'C']:
            zone_id = pitting_data.get(zone, {}).get('id')
            if zone_id and zone_id != '0':
                pitting_vals[zone] = zone_id
        if pitting_vals:
            grouped['Surf.Pit'] = pitting_vals
        
        scoring_data = surface_finish.get('scoring', {})
        scoring_vals = {}
        for zone in ['A', 'B', 'C']:
            zone_id = scoring_data.get(zone, {}).get('id')
            if zone_id and zone_id != '0':
                scoring_vals[zone] = zone_id
        if scoring_vals:
            grouped['Surf.Scr'] = scoring_vals
        
        # 5. Seal grooves - GROUP by type
        seal_grooves = sub_val.get('initialSurfaceFinishofSealGrooves', {})
        
        seal_pit = seal_grooves.get('pitting', {})
        seal_pit_vals = {}
        for zone in ['A', 'B']:
            zone_id = seal_pit.get(zone, {}).get('id')
            if zone_id and zone_id != '0':
                seal_pit_vals[zone] = zone_id
        if seal_pit_vals:
            grouped['Seal.Pit'] = seal_pit_vals
        
        seal_scr = seal_grooves.get('scoring', {})
        seal_scr_vals = {}
        for zone in ['A', 'B']:
            zone_id = seal_scr.get(zone, {}).get('id')
            if zone_id and zone_id != '0':
                seal_scr_vals[zone] = zone_id
        if seal_scr_vals:
            grouped['Seal.Scr'] = seal_scr_vals
        
        # 6. Dog windows - GROUP all dogs
        if 'dogWindow' in sub_val:
            dog_window = sub_val['dogWindow']
            dog_win_cond = dog_window.get('dogWindowCondition')
            if dog_win_cond and dog_win_cond != '0':
                grouped['DogWin.Overall'] = dog_win_cond
            
            dog_surfaces = {}
            for i in range(1, 7):
                dog_data = dog_window.get(f'dogWindowDog{i}', {})
                surf = dog_data.get('surfaceCondition')
                if surf and surf != '0':
                    dog_surfaces[f'D{i}'] = surf
            if dog_surfaces:
                grouped['DogWin.Surf'] = dog_surfaces
        
        # 7. Locking dogs - GROUP all
        if 'lockingDogSegment' in sub_val:
            locking_dog = sub_val['lockingDogSegment']
            set_cond = locking_dog.get('lockingDogSetCondition')
            if set_cond and set_cond != '0':
                grouped['LockDog.Set'] = set_cond
            
            back_surfs = {}
            tooth_surfs = {}
            for i in range(1, 7):
                dog_data = locking_dog.get(f'lockingDogSegmentDog{i}', {})
                back = dog_data.get('backSurface')
                tooth = dog_data.get('toothSurface')
                if back and back != '0':
                    back_surfs[f'D{i}'] = back
                if tooth and tooth != '0':
                    tooth_surfs[f'D{i}'] = tooth
            
            if back_surfs:
                grouped['LockDog.Back'] = back_surfs
            if tooth_surfs:
                grouped['LockDog.Tooth'] = tooth_surfs
        
        # 8. Other conditions
        other_map = {
            'AlignKey': 'alignmentKeyCondition',
            'LoadRing': 'loadRingODCondition',
            'PinSeal': 'pinSealSurfaceCondition',
            'Centralize': 'centralizationOfPin'
        }
        
        for short_name, field_name in other_map.items():
            value = sub_val.get(field_name)
            if value and value != '0':
                grouped[short_name] = value
        
        return grouped

    def _get_condition_value(self, sub_val: Dict) -> int:
        """Get the condition value from a subcomponent"""
        condition_id = (
            sub_val.get('generalCondition', {}).get('id') or 
            sub_val.get('condition', {}).get('id') or 
            0
        )
        try:
            return int(condition_id)
        except:
            return 0

    def _extract_all_condition_fields(self, sub_val: Dict) -> List[Dict]:
        """Extract all condition-related fields WITHOUT mismatch checking"""
        conditions = []
        
        # 1. NDT Testing (CRITICAL)
        ndt_testing = sub_val.get('ndtTesting')
        if ndt_testing and ndt_testing != '0':
            conditions.append({
                'field': 'ndtTesting',
                'value': str(ndt_testing),
                'critical': ndt_testing == '5'
            })
        
        # 2. Sub-assembly conditions
        sub_assembly_paths = [
            'camRingCondition.subAssemblyCondition',
            'camRingCondition.visual',
            'camRingAssemblyHardware.subAssemblyCondition',
            'dogRingFastenersAndRemainingAssembly.subAssemblyCondition',
            'dogSegmentSubAssemblyHardware.subAssemblyCondition',
            'lockingDogWearPlate.subAssemblyCondition',
            'secondaryLatchPlateAssembly.subAssemblyCondition',
            'miscHardware.id',
            'lockingDogSegment.lockingDogSetCondition'
        ]
        
        for path in sub_assembly_paths:
            value = self._get_nested_value(sub_val, path)
            if value and value != '0':
                conditions.append({
                    'field': path,
                    'value': str(value),
                    'critical': False
                })
        
        # 3. Thread conditions
        thread_condition = sub_val.get('pinEndConnectionThreadCondition')
        if thread_condition and thread_condition != '0':
            conditions.append({
                'field': 'pinEndConnectionThreadCondition',
                'value': str(thread_condition),
                'critical': False
            })
        
        # 4. Surface finish conditions
        surface_finish = sub_val.get('initialSurfaceFinish', {})
        for finish_type in ['pitting', 'scoring']:
            type_data = surface_finish.get(finish_type, {})
            for zone in ['A', 'B', 'C']:
                zone_data = type_data.get(zone, {})
                zone_id = zone_data.get('id')
                if zone_id and zone_id != '0':
                    conditions.append({
                        'field': f'surface.{finish_type}.{zone}',
                        'value': str(zone_id),
                        'critical': False
                    })
        
        # 5. Seal groove surface finish
        seal_grooves = sub_val.get('initialSurfaceFinishofSealGrooves', {})
        for finish_type in ['pitting', 'scoring']:
            type_data = seal_grooves.get(finish_type, {})
            for zone in ['A', 'B']:
                zone_data = type_data.get(zone, {})
                zone_id = zone_data.get('id')
                if zone_id and zone_id != '0':
                    conditions.append({
                        'field': f'sealGroove.{finish_type}.{zone}',
                        'value': str(zone_id),
                        'critical': False
                    })
        
        # 6. Dog windows (Main Tube Box)
        if 'dogWindow' in sub_val:
            dog_window = sub_val['dogWindow']
            dog_window_condition = dog_window.get('dogWindowCondition')
            if dog_window_condition and dog_window_condition != '0':
                conditions.append({
                    'field': 'dogWindow.overall',
                    'value': str(dog_window_condition),
                    'critical': False
                })
            
            for i in range(1, 7):
                dog_key = f'dogWindowDog{i}'
                dog_data = dog_window.get(dog_key, {})
                
                dog_surface = dog_data.get('surfaceCondition')
                if dog_surface and dog_surface != '0':
                    conditions.append({
                        'field': f'dogWindow.dog{i}.surface',
                        'value': str(dog_surface),
                        'critical': False
                    })
                
                dog_ndt = dog_data.get('ndtTesting')
                if dog_ndt == '5':
                    conditions.append({
                        'field': f'dogWindow.dog{i}.ndtTesting',
                        'value': '5',
                        'critical': True
                    })
        
        # 7. Locking dog segments
        if 'lockingDogSegment' in sub_val:
            locking_dog = sub_val['lockingDogSegment']
            set_condition = locking_dog.get('lockingDogSetCondition')
            if set_condition and set_condition != '0':
                conditions.append({
                    'field': 'lockingDogSet.overall',
                    'value': str(set_condition),
                    'critical': False
                })
            
            for i in range(1, 7):
                dog_key = f'lockingDogSegmentDog{i}'
                dog_data = locking_dog.get(dog_key, {})
                
                back_surface = dog_data.get('backSurface')
                if back_surface and back_surface != '0':
                    conditions.append({
                        'field': f'lockingDog{i}.backSurface',
                        'value': str(back_surface),
                        'critical': False
                    })
                
                tooth_surface = dog_data.get('toothSurface')
                if tooth_surface and tooth_surface != '0':
                    conditions.append({
                        'field': f'lockingDog{i}.toothSurface',
                        'value': str(tooth_surface),
                        'critical': False
                    })
        
        # 8. Other specific conditions
        other_conditions = [
            'alignmentKeyCondition',
            'loadRingODCondition',
            'pinSealSurfaceCondition',
            'centralizationOfPin'
        ]
        
        for cond_field in other_conditions:
            value = sub_val.get(cond_field)
            if value and value != '0':
                conditions.append({
                    'field': cond_field,
                    'value': str(value),
                    'critical': False
                })
        
        return conditions

    def _get_nested_value(self, data: Dict, path: str):
        """Get value from nested dict using dot notation"""
        keys = path.split('.')
        value = data
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
            else:
                return None
        return value
    
    def _filter_inspections(
        self, 
        inspections: List[Dict],
        start_date: datetime = None,
        end_date: datetime = None,
        include_adhoc: bool = True,
        include_annual: bool = True,
        include_major: bool = True,
        confirmed_only: bool = False
    ) -> List[Dict]:
        """Filter inspections by date, type, and status"""
        filtered = []
        
        for inspection in inspections:
            # 1. Date filter
            if start_date and end_date:
                inspection_date = self._get_inspection_date(inspection)
                if inspection_date:
                    end_of_day = end_date.replace(hour=23, minute=59, second=59)
                    if not (start_date <= inspection_date <= end_of_day):
                        continue
            
            # 2. Status filter
            if confirmed_only:
                status = inspection.get('status', {})
                status_name = status.get('name', '').upper()
                if status_name != 'CONFIRMED':
                    logger.info(f"Skipping inspection {inspection.get('id')} - status: {status_name}")
                    continue
            
            # 3. Inspection type filter
            insp_type = inspection.get('type', {}).get('name', '').lower()
            
            if 'adhoc' in insp_type or 'ad hoc' in insp_type:
                if not include_adhoc:
                    continue
            elif 'annual' in insp_type:
                if not include_annual:
                    continue
            elif 'major' in insp_type:
                if not include_major:
                    continue
            else:
                if not include_adhoc:
                    continue
            
            filtered.append(inspection)
        
        logger.info(f"Filtered to {len(filtered)} inspections (type/status filters applied)")
        return filtered

    def _get_inspection_date(self, inspection: Dict) -> datetime:
        """Extract date from inspection"""
        date_fields = ['dateCreated', 'date', 'createdAt', 'inspectionDate']
        
        for field in date_fields:
            if field in inspection:
                try:
                    if isinstance(inspection[field], (int, float)):
                        return datetime.fromtimestamp(inspection[field])
                    elif isinstance(inspection[field], str):
                        return datetime.fromisoformat(inspection[field].replace('Z', '+00:00'))
                except:
                    continue
        return None

    def _keep_latest_per_joint(self, inspections: List[Dict]) -> List[Dict]:
        """For each joint/riser, keep only the most recent inspection"""
        
        latest = {}  # riser_id -> inspection
        
        for inspection in inspections:
            riser_id = inspection.get('riser', {}).get('id')
            
            if not riser_id:
                continue
            
            insp_date = self._get_inspection_date(inspection)
            
            if riser_id not in latest:
                latest[riser_id] = {'inspection': inspection, 'date': insp_date}
            else:
                existing_date = latest[riser_id]['date']
                
                # Replace if this inspection is newer
                if insp_date and existing_date and insp_date > existing_date:
                    latest[riser_id] = {'inspection': inspection, 'date': insp_date}
                elif insp_date and not existing_date:
                    latest[riser_id] = {'inspection': inspection, 'date': insp_date}
        
        result = [entry['inspection'] for entry in latest.values()]
        logger.info(f"Latest-only: reduced {len(inspections)}  {len(result)} inspections")
        return result

    def _get_sort_key(self, insp_data: Dict):
        """Get sort key for inspection (by joint number)"""
        joint_number = insp_data.get('meta', {}).get('riser', {}).get('jointNumber', '')
        
        try:
            return (0, int(joint_number))
        except (ValueError, TypeError):
            return (1, str(joint_number))