"""
Disposition Module - Main Orchestrator
Coordinates the entire disposition workflow
"""

from typing import List, Dict, Optional
from pathlib import Path
from core.logger import logger
from core.api_client import MeritAPIClient
from core.auth import AuthManager
from core.job_manager import Job, JobProgress
from modules.disposition.filters import apply_filters
from modules.disposition.data_processor import DataProcessor
from modules.disposition.excel_generator import ExcelGenerator
from modules.disposition.image_handler import ImageHandler
from config.settings import settings
from datetime import datetime

class DispositionModule:
    """Main disposition module orchestrator"""
    
    def __init__(self, auth_manager: AuthManager):
        self.auth = auth_manager
        self.api = MeritAPIClient(auth_manager)
        self.processor = DataProcessor()
        # No shared ImageHandler: each run gets its own download directory, so
        # concurrent reports cannot delete one another's photos. See
        # _job_image_handler().

    
    def _job_image_handler(self, job) -> ImageHandler:
        """An ImageHandler writing into a directory owned by this job alone."""
        return ImageHandler(self.api, settings.TEMP_DIR / f"images_{job.id}")

    def _filter_by_type_and_status(
        self,
        inspections: List[Dict],
        include_adhoc: bool = True,
        include_annual: bool = True,
        include_major: bool = True,
        confirmed_only: bool = False
    ) -> List[Dict]:
        """Filter inspections by type and status"""
        filtered = []
        
        for inspection in inspections:
            # Status filter
            if confirmed_only:
                status = inspection.get('status', {})
                status_name = status.get('name', '').upper()
                if status_name != 'CONFIRMED':
                    logger.debug(f"Skipping inspection {inspection.get('id')} - status: {status_name}")
                    continue
            
            # Inspection type filter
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
                # Unknown type - treat as adhoc
                if not include_adhoc:
                    continue
            
            filtered.append(inspection)
        
        logger.info(f"Type/status filter: {len(filtered)} of {len(inspections)} passed")
        return filtered

    def run_disposition_report(
        self,
        job: Job,
        site_ids: List[str],
        year_filter: bool,
        start_date: datetime,
        condition_filter: bool,
        min_condition: int,
        sub_component_condition: int,
        template_path: str,
        include_images: bool = True,
        end_date: datetime = None,
        include_adhoc: bool = True,          # ← ADD
        include_annual: bool = True,         # ← ADD
        include_major: bool = True,          # ← ADD
        confirmed_only: bool = False         # ← ADD
    ) -> str:
        """
        Run the complete disposition report generation
        
        Args:
            job: Job instance for progress tracking
            site_ids: List of site IDs to process
            year_filter: Whether to filter by year
            target_year: Target year for filtering
            condition_filter: Whether to filter by riser condition
            min_condition: Minimum riser condition threshold
            sub_component_condition: Sub-component condition threshold
            template_path: Path to Excel template
        
        Returns:
            Path to generated report
        """
        # Owned by this job: downloads land here and only this job deletes it.
        image_handler = self._job_image_handler(job)

        try:
            job.progress.update(0, 100, "Starting disposition report...")
            
            # Step 1: Search for inspections
            job.progress.update(10, 100, "Searching inspections...")
            logger.info(f"Searching inspections for {len(site_ids)} sites")
            
            search_result = self.api.search_inspections(site_ids)
            if not search_result:
                raise Exception("Failed to search inspections")
            
            inspections = search_result.get('data', {}).get('inspections', [])
            logger.info(f"Found {len(inspections)} inspections")
            
            if not inspections:
                raise Exception("No inspections found for selected sites")
            
            inspections = self._filter_by_type_and_status(
                inspections,
                include_adhoc=include_adhoc,
                include_annual=include_annual,
                include_major=include_major,
                confirmed_only=confirmed_only
            )
            logger.info(f"After type/status filter: {len(inspections)} inspections")
            
            if not inspections:
                raise Exception("No inspections match type/status filters")
        
            # Step 2: Apply filters
            job.progress.update(20, 100, "Applying filters...")
            logger.info("Applying filters")
            
            filtered_inspections, all_valid_inspections = apply_filters(
                inspections=inspections,
                date_filter=year_filter,
                start_date=start_date if year_filter else None,
                end_date=end_date if year_filter else None,
                condition_filter=condition_filter,
                min_condition=min_condition if condition_filter else None
            )
            
            logger.info(f"Filtered to {len(filtered_inspections)} inspections for detail sheets")
            logger.info(f"Total valid inspections for overview: {len(all_valid_inspections)}")
            
            if not filtered_inspections and not all_valid_inspections:
                raise Exception("No inspections passed filters")
            
            # Step 3: Fetch detailed inspection data
            job.progress.update(30, 100, f"Fetching details for {len(filtered_inspections)} inspections...")
            logger.info(f"Fetching detailed data for {len(filtered_inspections)} inspections")
            
            inspection_details = []
            total_inspections = len(filtered_inspections)
            
            for idx, inspection in enumerate(filtered_inspections):
                inspection_id = inspection.get('id')
                
                # Update progress
                progress = 30 + int((idx / total_inspections) * 40)
                job.progress.update(
                    progress, 100,
                    f"Fetching inspection {idx + 1}/{total_inspections}..."
                )
                
                detail = self.api.get_inspection_detail(inspection_id)
                if detail:
                    inspection_details.append(detail)
                else:
                    logger.warning(f"Failed to fetch detail for inspection {inspection_id}")
            
            logger.info(f"Successfully fetched {len(inspection_details)} detailed inspections")
            
            if not inspection_details:
                raise Exception("Failed to fetch any inspection details")
            
            # Step 4: Fetch buoyancy data
            job.progress.update(70, 100, "Fetching buoyancy information...")
            logger.info("Fetching buoyancy information")
            
            buoyancy_data = {}
            for inspection in all_valid_inspections:
                riser_id = inspection.get('riser', {}).get('id')
                if riser_id:
                    riser_info = self.api.get_riser_info(riser_id)
                    if riser_info:
                        buoyancy_data[riser_id] = {
                            'has_buoyancy': riser_info.get('buoyancy') == 1,
                            'water_depth': riser_info.get('waterDepth'),
                            'joint_number': riser_info.get('jointNumber')
                        }
            
            # Step 5: Download images FIRST
            # job.progress.update(75, 100, "Downloading images...")
            # logger.info("Downloading images for all inspections")

            # for idx, detail_data in enumerate(inspection_details):
            #     components = detail_data['data']['inspection'].get('components', {})
            #     qualifying_subs = self.processor.get_qualifying_subcomponents(
            #         components, sub_component_condition
            #     )
                
            #     for comp_key, sub_key, sub_val, detailed_conditions in qualifying_subs:
            #         attachments = sub_val.get('attachments', [])
            #         downloaded = self.image_handler.download_attachments(attachments, sub_key)
            #         logger.info(f"Downloaded {len(downloaded)} images for {sub_key}")

            if include_images:
                job.progress.update(75, 100, "Downloading images...")
                logger.info("Downloading images for all inspections")

                for idx, detail_data in enumerate(inspection_details):
                    components = detail_data['data']['inspection'].get('components', {})
                    qualifying_subs = self.processor.get_qualifying_subcomponents(
                        components, sub_component_condition
                    )
                    
                    for comp_key, sub_key, sub_val, detailed_conditions in qualifying_subs:
                        attachments = sub_val.get('attachments', [])
                        downloaded = image_handler.download_attachments(attachments, sub_key)
                        logger.info(f"Downloaded {len(downloaded)} images for {sub_key}")
            else:
                logger.info("Skipping image download (include_images=False)")

            # Step 6: Generate Excel report
            job.progress.update(85, 100, "Generating Excel report...")
            logger.info("Generating Excel report")

            excel_gen = ExcelGenerator(Path(template_path),
                                       images_dir=image_handler.output_dir)

            # Get site names (limit to 2 for filename)
            site_names = []
            for site_id in site_ids[:2]:  # First 2 sites
                # Load sites to get names
                import json
                with open(settings.SITES_FILE, 'r') as f:
                    sites = json.load(f)
                site_name = next((s['name'] for s in sites if s['id'] == site_id), 'Unknown')
                # Clean name for filename
                clean_name = site_name.split('(')[0].strip().replace(' ', '_')
                site_names.append(clean_name)

            site_part = '_'.join(site_names)
            if len(site_ids) > 2:
                site_part += f"_and_{len(site_ids)-2}_more"

            date_part = f"{start_date.strftime('%Y-%m-%d')}_to_{end_date.strftime('%Y-%m-%d')}" if year_filter and end_date else f"{start_date.year}" if year_filter else "all_years"
            timestamp = datetime.now().strftime('%Y%m%d_%H%M')

           
            report_path = excel_gen.generate_report(
                inspections=filtered_inspections,
                inspection_details=inspection_details,
                all_valid_inspections=all_valid_inspections,
                buoyancy_data=buoyancy_data,
                condition_filter=sub_component_condition,
                output_filename=f"{site_part}_Disposition_{date_part}_{timestamp}.xlsx"
            )

            # Step 7: Cleanup AFTER Excel is generated
            job.progress.update(95, 100, "Finalizing...")

            job.progress.update(100, 100, "Report generated successfully!")
            logger.info(f"Disposition report completed: {report_path}")

            return report_path

        except Exception as e:
            logger.error(f"Error in disposition report: {str(e)}")
            raise
        finally:
            # In finally, not just on success: a failed run had already
            # downloaded photos, and its directory would otherwise be left
            # behind. Full-resolution images run to hundreds of MB per report.
            image_handler.cleanup()
