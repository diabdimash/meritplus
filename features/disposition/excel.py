"""
Excel Generator for disposition module
Creates Excel reports with inspection data and images
"""

import os
from pathlib import Path
from typing import Dict, List
import openpyxl
from openpyxl.drawing.image import Image
from openpyxl.styles import Font
from core import cells
from core.logger import logger
from config.settings import settings
from core.files import reserve_unique_path
from features.disposition.processing import DataProcessor
from datetime import datetime

class ExcelGenerator:
    """Generates Excel reports for disposition"""
    
    def __init__(self, template_path: Path, output_dir: Path = None,
                 images_dir: Path = None):
        self.template_path = template_path
        self.output_dir = output_dir or settings.OUTPUTS_DIR
        self.output_dir.mkdir(parents=True, exist_ok=True)
        # Images are downloaded into a directory owned by one job; reading from
        # the shared default would pick up another run's files.
        self.images_dir = images_dir or settings.IMAGES_DIR
        self.processor = DataProcessor()
    
    def generate_report(
        self,
        inspections: List[Dict],
        inspection_details: List[Dict],
        all_valid_inspections: List[Dict],
        buoyancy_data: Dict[str, Dict],
        condition_filter: int,
        output_filename: str = "disposition_report.xlsx"
    ) -> str:
        """
        Generate the disposition report
        
        Args:
            inspections: List of inspection metadata
            inspection_details: List of detailed inspection data
            all_valid_inspections: All valid inspections for overview
            buoyancy_data: Dictionary of buoyancy information by riser ID
            condition_filter: Condition filter threshold
            output_filename: Output file name
        
        Returns:
            Path to generated report
        """
        try:
            # Load workbook
            wb = openpyxl.load_workbook(self.template_path)
            
            if 'Temp' not in wb.sheetnames:
                raise ValueError("Template sheet 'Temp' not found")
            
            if 'Joint Overview & Summary' not in wb.sheetnames:
                raise ValueError("'Joint Overview & Summary' sheet not found")
            
            template_sheet = wb['Temp']
            overview_sheet = wb['Joint Overview & Summary']
            
            # Create sheets for each inspection
            new_sheets = []
            for inspection_meta, detail_data in zip(inspections, inspection_details):
                sheet = self._create_inspection_sheet(
                    wb, template_sheet, inspection_meta, detail_data, condition_filter
                )
                if sheet:
                    new_sheets.append(sheet)
            
            # Update overview sheet
            self._update_overview_sheet(
                overview_sheet, all_valid_inspections, new_sheets, buoyancy_data
            )
            
            # Save workbook
            # output_path = self.output_dir / output_filename
            # wb.save(output_path)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            base_name = output_filename.replace('.xlsx', '')
            output_path = reserve_unique_path(
                self.output_dir, f"{base_name}_{timestamp}.xlsx")
            wb.save(output_path)
            
            logger.info(f"Generated report: {output_path}")
            return str(output_path)
            
        except Exception as e:
            logger.error(f"Error generating report: {str(e)}")
            raise
    
    def _create_inspection_sheet(
        self,
        wb: openpyxl.Workbook,
        template: openpyxl.worksheet.worksheet.Worksheet,
        inspection_meta: Dict,
        detail_data: Dict,
        condition_filter: int
    ) -> openpyxl.worksheet.worksheet.Worksheet:
        """Create a sheet for a single inspection"""
        try:
            joint_number = str(inspection_meta.get('riser', {}).get('jointNumber', '')).strip()
            if not joint_number:
                return None
            
            # Generate unique sheet name
            sheet_name = self._generate_unique_sheet_name(
                joint_number, [s.title for s in wb.worksheets]
            )
            
            # Create new sheet from template
            new_sheet = wb.copy_worksheet(template)
            new_sheet.title = sheet_name
            
            # Populate sheet
            self._populate_sheet(new_sheet, inspection_meta, detail_data, condition_filter)
            
            return new_sheet
            
        except Exception as e:
            logger.error(f"Error creating sheet: {str(e)}")
            return None
    
    def _populate_sheet(
        self,
        sheet: openpyxl.worksheet.worksheet.Worksheet,
        inspection_meta: Dict,
        detail_data: Dict,
        condition_filter: int
    ):
        """Populate a sheet with inspection data"""
        # Basic information
        account_name = inspection_meta.get('riser', {}).get('account', {}).get('name', 'N/A')
        site_name = inspection_meta.get('riser', {}).get('site', {}).get('name', 'N/A')
        serial_number = inspection_meta.get('riser', {}).get('serialNumber', 'N/A')
        
        sheet['D3'] = account_name
        sheet['D4'] = site_name
        sheet['N3'] = serial_number
        
        # Process components
        components = detail_data['data']['inspection'].get('components', {})
        
        ROW_COMP = 23
        ROW_SUB = 24
        START_COL = 3
        
        condition_text = ""
        col = START_COL
        
        qualifying_subs = self.processor.get_qualifying_subcomponents(
            components, condition_filter
        )
        
        # Group by component
        by_component = {}
        for comp_key, sub_key, sub_val, detailed_conditions in qualifying_subs:
            if comp_key not in by_component:
                by_component[comp_key] = []
            by_component[comp_key].append((sub_key, sub_val, detailed_conditions))
        
        # Add to sheet
        for comp_key, subs in by_component.items():
            comp_name = components[comp_key].get('name', comp_key)
            first_col = col
            last_col = col + len(subs) - 1
            
            # Merge component name cells
            if last_col > first_col:
                sheet.merge_cells(
                    start_row=ROW_COMP, start_column=first_col,
                    end_row=ROW_COMP, end_column=last_col
                )
            cells.write(sheet.cell(row=ROW_COMP, column=first_col), comp_name)
            
            # Add sub-components
            for sub_key, sub_val, detailed_conditions in subs:
                main_cid = sub_val.get('condition', {}).get('id', 0)
                nm = sub_val.get('name', sub_key)
                # `or`, not a default: Merit sends "notes": null for a part
                # nobody wrote about, and None.strip() threw away the whole
                # joint's sheet -- a customer workbook missing a joint.
                notes = sub_val.get('notes') or ''
                
                # Build condition text
                condition_text += f"--- {comp_name} ---\n Condition {main_cid}:\n{nm}"
                if notes.strip():
                    condition_text += f" – {notes.strip()}"
                condition_text += "\n"
                
                # Add detailed conditions
                for detail in detailed_conditions:
                    condition_text += f"  └─ {detail['section']} ({detail['location']}): {detail['condition_name']}\n"
                
                condition_text += "\n"
                
                # Get attachments for this sub-component
                attachments_to_process = sub_val.get('attachments', [])
                
                # Special handling for buoyancy subcomponent
                if (sub_key.lower() == 'buoyancy' and 
                    int(main_cid) >= 4 and 
                    self.processor.check_buoyancy_not_installed(sub_val) and 
                    not self._has_images(sub_val)):
                    # Use wall attachments if buoyancy not installed
                    wall_attachments = self._get_wall_attachments(components)
                    if wall_attachments:
                        attachments_to_process = wall_attachments
                
                # Add column name
                cells.write(sheet.cell(row=ROW_SUB, column=col), sub_key)
                
                # Add images
                next_row = ROW_SUB + 1
                for att in attachments_to_process:
                    filename = att.get('originalFilename', '')
                    if filename:
                        next_row = self._add_resized_image_to_sheet(sheet, filename, next_row, col)
                
                col += 1
        
        # Add condition text
        sanitized_text = self.processor.sanitize_text_for_excel(condition_text.rstrip())
        cell = cells.write(sheet['C14'], sanitized_text)
        cell.font = Font(bold=True)
    
    def _update_overview_sheet(
        self,
        sheet: openpyxl.worksheet.worksheet.Worksheet,
        all_inspections: List[Dict],
        detail_sheets: List,
        buoyancy_data: Dict[str, Dict]
    ):
        """Update the overview sheet"""
        last_row = 7
        
        # Find last filled row
        while sheet[f"A{last_row}"].value is not None and str(sheet[f"A{last_row}"].value).strip() != "":
            last_row += 1
        
        # Add each inspection
        for inspection_meta in all_inspections:
            joint_number = str(inspection_meta.get('riser', {}).get('jointNumber', '')).strip()
            if not joint_number:
                continue
            
            # Check if there's a detail sheet
            condition_text = ''
            for detail_sheet in detail_sheets:
                if detail_sheet.title == joint_number or detail_sheet.title.startswith(f"{joint_number}_dup"):
                    condition_text = detail_sheet['C14'].value or ''
                    condition_text = self.processor.sanitize_text_for_excel(condition_text)
                    break
            
            # Get data
            site_name = inspection_meta.get('riser', {}).get('site', {}).get('name', 'N/A')
            serial_number = inspection_meta.get('riser', {}).get('serialNumber', 'N/A')
            inspection_type = inspection_meta.get('type', {}).get('name', 'N/A')
            status_id = inspection_meta.get('riser', {}).get('status', {}).get('id', 'N/A')
            riser_id = inspection_meta.get('riser', {}).get('id')
            
            # Get buoyancy info
            buoyancy_info = buoyancy_data.get(riser_id, {})
            buoyancy_display = self.processor.get_buoyancy_display_value(buoyancy_info)
            
            # Add row
            for column, value in enumerate(
                    (site_name, status_id, inspection_type, joint_number,
                     serial_number, buoyancy_display, condition_text),
                    start=1):
                cells.write(sheet.cell(row=last_row, column=column), value)
            
            last_row += 1
    
    def _add_resized_image_to_sheet(self, sheet, image_filename, row, col):
        """Insert a thumbnail in (row, col)"""
        from PIL import Image as PILImage

        path = self.images_dir / image_filename
        if not path.exists():
            return row
        
        ext = os.path.splitext(image_filename)[1].lower()
        if ext not in settings.IMAGE_EXTENSIONS:
            return row
        
        try:
            # The photo as Merit holds it, at full resolution, from the file.
            # It was saved as a PNG in a buffer the workbook held until it was
            # written: a five megabyte camera JPEG became thirty megabytes of
            # PNG in memory, two thousand of them per report, and on 12 Nov
            # 2026 that took the server down. openpyxl reads a file it is
            # given only while it saves, one at a time.
            with PILImage.open(path) as img:
                original_width, original_height = img.size
            ximg = Image(str(path))

            # Resize for display
            display_width = 100
            display_height = 100
            aspect_ratio = original_width / original_height
            
            if aspect_ratio > 1:
                ximg.width = display_width
                ximg.height = display_width / aspect_ratio
            else:
                ximg.height = display_height
                ximg.width = display_height * aspect_ratio
            
            # Add to sheet
            sheet.row_dimensions[row].height = ximg.height * 0.75
            anchor = sheet.cell(row=row, column=col).coordinate
            ximg.anchor = anchor
            sheet.add_image(ximg)
            
            return row + 1
        except Exception as e:
            logger.error(f"Failed to add image {image_filename}: {e}")
            return row
    
    def _has_images(self, sub_component: Dict) -> bool:
        """Check if sub-component has image attachments"""
        attachments = sub_component.get('attachments', [])
        for att in attachments:
            filename = att.get('originalFilename', '')
            if filename:
                ext = os.path.splitext(filename)[1].lower()
                if ext in settings.IMAGE_EXTENSIONS:
                    return True
        return False
    
    def _get_wall_attachments(self, components: Dict) -> List[Dict]:
        """Get wall subcomponent attachments"""
        for comp_key, comp_val in components.items():
            sub_components = comp_val.get('subComponents', {})
            if 'wall' in sub_components:
                return sub_components['wall'].get('attachments', [])
        return []
    
    @staticmethod
    def _generate_unique_sheet_name(base_name: str, existing_names: List[str]) -> str:
        """Generate a unique sheet name"""
        if base_name not in existing_names:
            return base_name
        
        counter = 2
        while True:
            duplicate_name = f"{base_name}_dup{counter}"
            if len(duplicate_name) <= 31 and duplicate_name not in existing_names:
                return duplicate_name
            counter += 1
            
            if counter > 999:
                import uuid
                return f"{base_name[:20]}_{str(uuid.uuid4())[:8]}"
