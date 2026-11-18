"""
Disposition Module - Main Orchestrator
Coordinates the entire disposition workflow
"""

import os
import shutil
import threading
from typing import List, Dict
from pathlib import Path
from core.logger import logger
from core.api_client import MeritAPIClient
from core.auth import AuthManager
from core.job_manager import Job
from features.disposition import reading
from features.disposition.filters import apply_filters
from features.disposition.processing import DataProcessor
from features.disposition.excel import ExcelGenerator
from features.disposition.images import ImageHandler
from features.disposition.statistics import ReportStatistics, components_of
from config.settings import settings
from datetime import datetime

#: One report with photos downloading and building its workbook at a time,
#: across every user. Each holds a rig's photos; two at once is what ran the
#: server out of memory on 12 Nov 2026. A second waits, and says so.
PHOTO_REPORTS = threading.BoundedSemaphore(1)

#: Room kept free beyond what a photo report needs, for everything else the
#: server writes while it runs.
SPARE_BYTES = 1024 ** 3


def room_for_photos(subs, folder: Path) -> int:
    """
    Stop a photo report before it starts if the disk cannot hold it.

    Merit gives each photo's size, so what a report will need is known before
    a byte is fetched: the photos, then a workbook about as large again,
    because photos do not compress. Run out of room half way and the report
    fails an hour in, having filled the disk for everything else as well.
    Returns the photos' total size.
    """
    photos = sum(
        int(one.get('sizeInBytes') or 0)
        for sub in subs for one in (sub.get('attachments') or [])
        if os.path.splitext(str(one.get('originalFilename') or ''))[1].lower()
        in settings.IMAGE_EXTENSIONS)
    needed = 2 * photos + SPARE_BYTES
    free = shutil.disk_usage(folder).free
    if needed > free:
        raise Exception(
            f"Not enough room on the server for this report's photos: they "
            f"come to {_gb(photos)}, and the photos and the workbook together "
            f"need {_gb(needed)}, with {_gb(free)} free. Choose fewer rigs or "
            f"a shorter period, raise the notes grade, or untick photos.")
    logger.info(f"Photos for this report: {_gb(photos)}, {_gb(free)} free")
    return photos


def _gb(size: int) -> str:
    return f"{size / 1024 ** 3:.1f} GB"


class DispositionModule:
    """
    The Transocean disposition report.

    Named for the customer whose layout it is. It was briefly called CVD, which
    is a rig code -- Deepwater Corcovado -- and not a format at all.
    """

    name = 'Transocean'
    label = 'Disposition'

    def run(self, job, request, output_stem: str) -> str:
        """Report protocol entry point. See features/disposition/report.py."""
        return self.run_disposition_report(
            job=job,
            site_ids=list(request.site_ids),
            year_filter=True,
            start_date=request.start_date,
            end_date=request.end_date,
            condition_filter=request.filters_joint_condition,
            min_condition=request.min_joint_condition,
            sub_component_condition=request.min_notes_condition,
            template_path=str(settings.TEMPLATE_FILE),
            output_stem=output_stem,
            include_images=request.include_images,
            include_adhoc=request.include_adhoc,
            include_annual=request.include_annual,
            include_major=request.include_major,
            confirmed_only=request.confirmed_only,
        )
    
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
        output_stem: str = "Disposition",
        include_images: bool = True,
        end_date: datetime = None,
        include_adhoc: bool = True,  #
        include_annual: bool = True,  #
        include_major: bool = True,  #
        confirmed_only: bool = False  #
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
        holding = False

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
            found_in_merit = len(inspections)
            
            if not inspections:
                raise Exception("No inspections found for the selected rigs")
            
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

            # Counted from what goes into the workbook, not from what Merit
            # returned: the overview sheet is the report's own population.
            stats = ReportStatistics()
            for overview_inspection in all_valid_inspections:
                stats.add_inspection(overview_inspection)
            
            if not filtered_inspections and not all_valid_inspections:
                raise Exception("No inspections passed filters")
            
            # Step 3: Fetch detailed inspection data
            job.progress.update(30, 100, f"Fetching details for {len(filtered_inspections)} inspections...")
            logger.info(f"Fetching detailed data for {len(filtered_inspections)} inspections")
            
            inspection_details = []

            def fetched(done, total):
                job.progress.update(
                    30 + int((done / total) * 40), 100,
                    f"Fetched {done}/{total} inspections...")

            # Several at once, answers in the order asked: the list the
            # workbook is built from is the same list it always was.
            ids = [inspection.get('id') for inspection in filtered_inspections]
            for inspection_id, detail in zip(
                    ids, reading.details(self.api, ids, fetched)):
                if detail:
                    inspection_details.append(detail)
                    stats.add_components(components_of(detail))
                else:
                    logger.warning(f"Failed to fetch detail for inspection {inspection_id}")
            
            logger.info(f"Successfully fetched {len(inspection_details)} detailed inspections")
            
            if not inspection_details:
                raise Exception("Failed to fetch any inspection details")
            
            # Step 4: Fetch buoyancy data
            job.progress.update(70, 100, "Fetching buoyancy information...")
            logger.info("Fetching buoyancy information")
            
            # Each riser once. This asked again for every inspection of the
            # same joint, and an overview of a rig is mostly joints inspected
            # more than once.
            buoyancy_data = {}
            named = (inspection.get('riser', {}).get('id')
                     for inspection in all_valid_inspections)
            for riser_id, riser_info in reading.risers(self.api, named).items():
                if riser_info:
                    buoyancy_data[riser_id] = {
                        'has_buoyancy': riser_info.get('buoyancy') == 1,
                        'water_depth': riser_info.get('waterDepth'),
                        'joint_number': riser_info.get('jointNumber')
                    }
            

            if include_images:
                if not PHOTO_REPORTS.acquire(blocking=False):
                    job.progress.update(
                        75, 100, "Waiting for another report with photos")
                    PHOTO_REPORTS.acquire()
                holding = True
                wanted = [
                    (sub_key, sub_val)
                    for detail_data in inspection_details
                    for _comp, sub_key, sub_val, _detailed
                    in self.processor.get_qualifying_subcomponents(
                        detail_data['data']['inspection'].get('components', {}),
                        sub_component_condition)]
                # Checked after taking the turn, so a report that waited is
                # measured against the disk the one before it left.
                room_for_photos([sub for _key, sub in wanted],
                                image_handler.output_dir)
                job.progress.update(75, 100, "Downloading images...")
                logger.info("Downloading images for all inspections")

                for sub_key, sub_val in wanted:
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

            # The caller supplies the stem: naming needs the site roster, and
            # the roster is only readable from a request context. This used to
            # re-open sites.json once per site from inside the worker thread.
            date_part = f"{start_date.strftime('%Y-%m-%d')}_to_{end_date.strftime('%Y-%m-%d')}" if year_filter and end_date else f"{start_date.year}" if year_filter else "all_years"
            timestamp = datetime.now().strftime('%Y%m%d_%H%M')

           
            report_path = excel_gen.generate_report(
                inspections=filtered_inspections,
                inspection_details=inspection_details,
                all_valid_inspections=all_valid_inspections,
                buoyancy_data=buoyancy_data,
                condition_filter=sub_component_condition,
                output_filename=f"{output_stem}_{date_part}_{timestamp}.xlsx"
            )

            # Step 7: Cleanup AFTER Excel is generated
            job.progress.update(95, 100, "Finalizing...")

            job.progress.update(100, 100, "Report generated successfully!")
            logger.info(f"Disposition report completed: {report_path}")

            stats.publish(job)
            excluded = found_in_merit - len(all_valid_inspections)
            if excluded > 0:
                job.record("Filtered out", excluded)

            return report_path

        except Exception as e:
            logger.error(f"Error in disposition report: {str(e)}")
            raise
        finally:
            # In finally, not just on success: a failed run had already
            # downloaded photos, and its directory would otherwise be left
            # behind. Full-resolution images run to hundreds of MB per report.
            image_handler.cleanup()
            if holding:
                PHOTO_REPORTS.release()
