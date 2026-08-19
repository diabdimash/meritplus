"""
Disposition Page - Professional redesigned interface
"""

import json
import asyncio
import os
import subprocess
import sys
from pathlib import Path
from nicegui import ui, app
from datetime import datetime, timedelta
from ui.components.forms import create_checkbox, create_button
from core import session, sites
from ui.auth_panel import AuthPanel
from core.session import auth_manager  # resolves to the calling browser's session
from core.job_manager import job_manager, JobStatus
from modules.disposition.module import DispositionModule
from config.settings import settings
from core.logger import logger
from modules.disposition.hmh_module import HMHDispositionModule
from modules.disposition.request import ReportRequest


def _build_modules():
    """
    Bind the report modules to the calling browser's Merit session.

    Each module holds a MeritAPIClient built from an AuthManager, so they are
    per-session too -- as globals they belonged to whoever logged in last.
    """
    user = session.current()
    user.disposition_module = DispositionModule(user.auth)
    user.hmh_module = HMHDispositionModule(user.auth)
    logger.info(f"Report modules bound to session {user.id[:8]}")
    return user.disposition_module, user.hmh_module


def create_disposition_page():
    """Create professional disposition page"""
    ui_state = {'site_select': None}

    def on_signed_in():
        # Runs in the request context after a successful login. The report
        # modules are bound to this browser's Merit session, and the site
        # dropdown is filled -- the roster is empty until someone is signed in,
        # so this is what makes it appear.
        _build_modules()
        sites.refresh_into(ui_state.get('site_select'), session.get_auth())

    def on_signed_out():
        if ui_state.get('site_select') is not None:
            ui_state['site_select'].options = {}
            ui_state['site_select'].update()

    auth_panel = AuthPanel(on_login=on_signed_in, on_logout=on_signed_out)
    ui_state['auth_panel'] = auth_panel

    # Compact professional header
    with ui.header().classes('items-center justify-between shadow-md').style('background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 0.75rem 2rem;'):
        with ui.row().classes('items-center gap-3'):
            ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat dense').classes('text-white')
            ui.icon('assessment').classes('text-2xl')
            ui.label('Disposition Report Generator').classes('text-h6 text-weight-medium')
        
        auth_panel.render()

    # Main container - Two columns
    with ui.row().classes('w-full max-w-7xl mx-auto p-6 gap-6'):
        
        # LEFT: Configuration Card
        config_card = ui.card().classes('flex-1').style('min-height: 1000px;')
        with config_card:
            # Card Header
            with ui.row().classes('w-full items-center justify-between p-4 bg-grey-1'):
                with ui.row().classes('items-center gap-2'):
                    ui.icon('settings').classes('text-h5 text-primary')
                    ui.label('Configuration').classes('text-h6 text-weight-bold')
            
            with ui.column().classes('w-full p-6 gap-6'):
                
                with ui.column().classes('w-full gap-2'):
                    with ui.row().classes('items-center gap-2'):
                        ui.icon('location_on').classes('text-primary')
                        ui.label('Site Selection').classes('text-subtitle1 text-weight-medium')
                        
                        # ⭐ ADD: Refresh button
                        refresh_sites_btn = ui.button(
                            icon='refresh',
                            on_click=lambda: sites.refresh_into(ui_state['site_select'], session.get_auth())
                        ).props('flat dense size=sm').tooltip('Refresh sites from server')
                    
                    site_select = ui.select(
                        label='Search and select sites',
                        options=sites.options(),
                        multiple=True,
                        with_input=True
                    ).props('outlined use-chips use-input').classes('w-full')
                    
                    # ⭐ ADD: Store reference
                    ui_state['site_select'] = site_select
                
                ui.separator()
                
                # Date Range
                with ui.column().classes('w-full gap-2'):
                    with ui.row().classes('items-center gap-2'):
                        ui.icon('date_range').classes('text-primary')
                        ui.label('Date Range').classes('text-subtitle1 text-weight-medium')
                    
                    with ui.row().classes('w-full gap-4'):
                        with ui.input('Start Date').props('outlined dense').classes('flex-1') as start_input:
                            with ui.menu().props('no-parent-event') as start_menu:
                                with ui.date().bind_value(start_input):
                                    pass
                            with start_input.add_slot('append'):
                                ui.icon('event').on('click', start_menu.open).classes('cursor-pointer')
                        
                        with ui.input('End Date').props('outlined dense').classes('flex-1') as end_input:
                            with ui.menu().props('no-parent-event') as end_menu:
                                with ui.date().bind_value(end_input):
                                    pass
                            with end_input.add_slot('append'):
                                ui.icon('event').on('click', end_menu.open).classes('cursor-pointer')
                        
                        # Set default values
                        start_input.value = datetime.now().replace(month=1, day=1).strftime('%Y-%m-%d')
                        end_input.value = datetime.now().strftime('%Y-%m-%d')
                
                ui.separator()
                
                with ui.column().classes('w-full gap-2'):
                    with ui.row().classes('items-center gap-2'):
                        ui.icon('description').classes('text-primary')
                        ui.label('Report Type').classes('text-subtitle1 text-weight-medium')
                    
                    report_type = ui.toggle(
                        ['HMH', 'Transocean'],
                        value='HMH'
                    ).props('spread').classes('w-full')
                
                ui.separator()
                
                # ========== INSPECTION FILTERS ==========
                with ui.column().classes('w-full gap-3'):
                    with ui.row().classes('items-center gap-2'):
                        ui.icon('filter_list').classes('text-primary')
                        ui.label('Inspection Filters').classes('text-subtitle1 text-weight-medium')
                    
                    # Nice card-style container
                    with ui.card().classes('w-full').props('flat bordered'):
                        with ui.row().classes('w-full p-3 gap-6'):
                            # Inspection Types - horizontal chips style
                            with ui.column().classes('flex-1'):
                                ui.label('Inspection Types').classes('text-caption text-weight-medium text-grey-8')
                                with ui.row().classes(' flex-wrap'):
                                    include_adhoc = ui.checkbox('Ad Hoc', value=True).props('dense color=primary')
                                    include_annual = ui.checkbox('Annual', value=True).props('dense color=primary')
                                    include_major = ui.checkbox('Major', value=True).props('dense color=primary')
                            
                            # Vertical divider
                            ui.separator().props('vertical')
                            
                            # Status Filter
                            with ui.column().classes(''):
                                ui.label('Status').classes('text-caption text-weight-medium text-grey-8')
                                confirmed_only = ui.checkbox('Confirmed Only', value=True).props('dense color=teal')
                                latest_only = ui.checkbox('Latest Only', value=False).props('dense color=teal') 
                         
                                
                ui.separator()
                
                # ========== CONDITION FILTERS (Dynamic based on report type) ==========
                # condition_section = ui.column().classes('w-full gap-2')
                
                # HMH Condition Filter
                hmh_filter_container = ui.column().classes('w-full gap-3')
                with hmh_filter_container:
                    with ui.row().classes('items-center gap-2'):
                        ui.icon('tune').classes('text-primary')
                        ui.label('Notes Filter').classes('text-subtitle1 text-weight-medium')
                    
                    ui.label('HMH reports show ALL joints. This filter only affects the notes/details column.').classes('text-caption text-grey-7 bg-blue-50 p-2 rounded')
                    
                    min_notes_condition = ui.select(
                        label='Minimum Notes Condition',
                        options={
                            1: '1 - Show All',
                            2: '2 - Good+',
                            3: '3 - Moderate+',
                            4: '4 - Significant+',
                            5: '5 - Severe Only'
                        },
                        value=1
                    ).props('outlined dense').classes('w-full')
                
                # Transocean Condition Filters
                trans_filter_container = ui.column().classes('w-full gap-3')
                trans_filter_container.visible = False
                with trans_filter_container:
                    with ui.row().classes('items-center gap-2'):
                        ui.icon('tune').classes('text-primary')
                        ui.label('Condition Filters').classes('text-subtitle1 text-weight-medium')
                    
                    ui.label('Transocean reports can filter which joints to include AND which notes to show.').classes('text-caption text-grey-7 bg-orange-50 p-2 rounded')
                    
                    with ui.row().classes('w-full gap-4'):
                        min_riser_condition = ui.select(
                            label='Min Joint Condition',
                            options={
                                1: '1 - Show All',
                                2: '2 - Good+',
                                3: '3 - Moderate+',
                                4: '4 - Significant+',
                                5: '5 - Severe Only'
                            },
                            value=1
                        ).props('outlined dense').classes('flex-1')
                        
                        min_subcomp_condition = ui.select(
                            label='Min Notes Condition',
                            options={
                                1: '1 - Show All',
                                2: '2 - Good+',
                                3: '3 - Moderate+',
                                4: '4 - Significant+',
                                5: '5 - Severe Only'
                            },
                            value=1
                        ).props('outlined dense').classes('flex-1')
                    
                    ui.separator().classes('my-2')
                    
                    # Images option (Transocean only)
                    with ui.row().classes('items-center gap-2'):
                        ui.icon('image').classes('text-primary')
                        ui.label('Images').classes('text-subtitle1 text-weight-medium')
                    
                    include_images = ui.checkbox('Include inspection images', value=False).props('dense')
                
                # Toggle visibility based on report type
                def update_filter_visibility():
                    is_hmh = report_type.value == 'HMH'
                    hmh_filter_container.visible = is_hmh
                    trans_filter_container.visible = not is_hmh
                
                report_type.on('update:model-value', lambda: update_filter_visibility())
                
                ui.separator()
                
                # Status message
                status_message = ui.label().classes('text-caption text-center')
                
                # Generate Button
                generate_button = ui.button(
                    'Generate Report',
                    icon='play_arrow',
                    color='positive'
                ).props('no-caps').classes('w-full').style('height: 40px; font-size: 0.95rem; font-weight: 500;')
        
        # RIGHT: Results Card
        results_card = ui.card().classes('flex-1').style('min-height: 1000px;')
        with results_card:
            # Card Header
            with ui.row().classes('w-full items-center justify-between p-4 bg-grey-1'):
                with ui.row().classes('items-center gap-2'):
                    ui.icon('folder_open').classes('text-h5 text-positive')
                    ui.label('Generated Reports').classes('text-h6 text-weight-bold')
                
                ui.button(
                    'Refresh',
                    icon='refresh',
                    on_click=lambda: update_results_list(results_container)
                ).props('flat dense')
            
            # Results container
            results_container = ui.column().classes('w-full p-4 gap-3')
            with results_container:
                ui.label('No reports yet').classes('text-center text-grey-6')
        
    def on_generate():
        # Get values based on report type
        if report_type.value == 'HMH':
            riser_cond = 1  # HMH shows all joints
            notes_cond = min_notes_condition.value
            images = False
        else:
            riser_cond = min_riser_condition.value
            notes_cond = min_subcomp_condition.value
            images = include_images.value
        
        start_generation(
            site_ids=site_select.value,
            start_date_input=start_input,
            end_date_input=end_input,
            report_type=report_type.value,
            include_images=images,
            min_riser_condition=riser_cond,
            min_notes_condition=notes_cond,
            include_adhoc=include_adhoc.value,
            include_annual=include_annual.value,
            include_major=include_major.value,
            confirmed_only=confirmed_only.value,
            latest_only=latest_only.value, 
            status_message=status_message,
            results_container=results_container,
            ui_state=ui_state
        )
    
    generate_button.on('click', on_generate)
    
    # Auto-refresh results
    ui.timer(3.0, lambda: update_results_list(results_container))


def start_generation(
    site_ids, start_date_input, end_date_input, report_type, include_images,
    min_riser_condition, min_notes_condition,
    include_adhoc, include_annual, include_major, confirmed_only, latest_only,
    status_message, results_container, ui_state  
):
    """Start report generation"""

    # Resolve this browser's session here, while the request context exists.
    # The modules are handed to async_generate_report explicitly rather than
    # looked up there, because the work ends up on a worker thread.
    user = session.current()
    if not user.disposition_module or not user.hmh_module or not user.auth.is_authenticated():
        status_message.text = '⚠️ Please login first'
        status_message.classes(replace='text-caption text-negative text-center')
        ui_state['auth_panel'].open_dialog()
        return
    
    if not site_ids:
        status_message.text = '⚠️ Please select at least one site'
        status_message.classes(replace='text-caption text-warning text-center')
        return
    
    
    
    # Build the request. Validation that belongs to the request itself lives
    # in ReportRequest; anything the user can fix is reported here first so they
    # get a message rather than an exception.
    if not include_adhoc and not include_annual and not include_major:
        status_message.text = '⚠️ Please select at least one inspection type'
        status_message.classes(replace='text-caption text-warning text-center')
        return

    try:
        request = ReportRequest(
            site_ids=list(site_ids),
            start_date=datetime.strptime(start_date_input.value, '%Y-%m-%d'),
            end_date=datetime.strptime(end_date_input.value, '%Y-%m-%d'),
            min_notes_condition=min_notes_condition,
            # HMH lists every joint; only the CVD report filters on joint condition.
            min_joint_condition=None if report_type == 'HMH' else min_riser_condition,
            include_adhoc=include_adhoc,
            include_annual=include_annual,
            include_major=include_major,
            confirmed_only=confirmed_only,
            latest_only=latest_only,
            include_images=include_images,
        )
    except ValueError as e:
        status_message.text = f'⚠️ {e}'
        status_message.classes(replace='text-caption text-warning text-center')
        return

    report = user.hmh_module if report_type == 'HMH' else user.disposition_module

    status_message.text = '✓ Job started! Check "Generated Reports" for progress.'
    status_message.classes(replace='text-caption text-info text-center')

    asyncio.create_task(async_generate_report(
        request=request,
        report=report,
        # Needs the roster, which is only readable from this request context.
        output_stem=request.output_stem(sites.roster(), report.label),
        results_container=results_container,
        owner=user.id,
    ))


async def async_generate_report(request, report, output_stem, results_container, owner):
    """
    Generate a report in the background.

    Everything needed is resolved by the caller, which still has a request
    context: `report` is the chosen implementation, `output_stem` needs the site
    roster to build, and `owner` scopes the job to the session that started it.
    This task is detached and the work runs on a thread pool, so none of them
    can be looked up here.
    """
    try:
        # Create job
        # `owner` is passed in: this task is detached from the request, so the
        # session cannot be resolved here.
        job = job_manager.create_job(f'{report.name} Disposition Report', owner=owner)
        logger.info(
            f"Generating {report.name} report for "
            f"{request.start_date:%Y-%m-%d}..{request.end_date:%Y-%m-%d} "
            f"over {len(request.site_ids)} site(s)"
        )

        # One call for both report types: the page no longer needs to know how
        # they differ, only which one was chosen.
        await job_manager.submit_job(job, report.run, request, output_stem)

    except Exception as e:
        logger.error(f"Generation error: {e}")

def cancel_generation(progress_overlay):
    """Cancel ongoing generation"""
    progress_overlay.style('display: none;')



def update_results_list(container):
    """Update the reports list with this browser's jobs only."""
    container.clear()

    # Scoped to the calling session: listing every job in the process showed
    # each user everyone else's reports, and offered them for download.
    try:
        all_jobs = job_manager.get_jobs_for(session.current_id())
    except session.NoRequestContext:
        all_jobs = []
    
    # Separate running and completed
    running_jobs = [j for j in all_jobs if j.status in [JobStatus.QUEUED, JobStatus.RUNNING]]
    completed_jobs = [j for j in all_jobs if j.status == JobStatus.COMPLETED]
    failed_jobs = [j for j in all_jobs if j.status == JobStatus.FAILED]
    
    # Sort
    running_jobs.sort(key=lambda j: j.created_at, reverse=True)
    completed_jobs.sort(key=lambda j: j.completed_at, reverse=True)
    failed_jobs.sort(key=lambda j: j.completed_at, reverse=True)
    
    if not all_jobs:
        with container:
            with ui.column().classes('w-full items-center justify-center p-8'):
                ui.icon('folder_off').classes('text-6xl text-grey-4')
                ui.label('No reports yet').classes('text-grey-6')
        return
    
    with container:
        # Show running jobs first
        if running_jobs:
            ui.label('In Progress').classes('text-subtitle2 text-weight-bold text-primary')
            for job in running_jobs:
                create_running_job_item(job)
            ui.separator().classes('my-2')
        
        # Show failed jobs
        if failed_jobs:
            ui.label('Failed').classes('text-subtitle2 text-weight-bold text-negative')
            for job in failed_jobs[:3]:
                create_failed_job_item(job)
            ui.separator().classes('my-2')
        
        # Show completed jobs
        if completed_jobs:
            ui.label('Completed').classes('text-subtitle2 text-weight-bold text-positive')
            for job in completed_jobs[:10]:
                create_result_item(job)

def create_running_job_item(job):
    """Create a running job item with progress"""
    with ui.card().classes('w-full bg-blue-50'):
        with ui.column().classes('w-full p-3 gap-2'):
            with ui.row().classes('w-full items-center justify-between'):
                ui.label(job.name).classes('text-subtitle2 text-weight-bold')
                ui.spinner(size='sm', color='primary')
            
            # Progress bar
            ui.linear_progress(
                value=job.progress.percentage / 100,
                show_value=True
            ).classes('w-full')
            
            # Progress message
            if job.progress.message:
                ui.label(job.progress.message).classes('text-caption text-grey-7')


def create_failed_job_item(job):
    """Create a failed job item"""
    with ui.card().classes('w-full bg-red-50'):
        with ui.column().classes('w-full p-3 gap-2'):
            with ui.row().classes('w-full items-center justify-between'):
                ui.label(job.name).classes('text-subtitle2 text-weight-bold')
                ui.icon('error').classes('text-negative')
            
            if job.error:
                ui.label(f'Error: {job.error}').classes('text-caption text-negative')

def create_result_item(job):
    """Create a result item card"""
    with ui.card().classes('w-full '):
        with ui.row().classes('w-full items-center justify-between p-3'):
            with ui.column().classes('flex-grow'):
                # Filename
                filename = Path(job.result).name if job.result else 'Unknown'
                ui.label(filename).classes('text-subtitle2 text-weight-bold')
                
                # Timestamp
                time_str = job.completed_at.strftime('%Y-%m-%d %H:%M:%S') if job.completed_at else 'Unknown'
                ui.label(time_str).classes('text-caption text-grey-7')
            
            # Action buttons
            with ui.row().classes('gap-2'):
                ui.button(
                    icon='folder_open',
                    on_click=lambda: open_file_location(job)
                ).props('flat dense color=primary').tooltip('Open folder')
                
                ui.button(
                    icon='download',
                    on_click=lambda: download_to_folder(job)
                ).props('flat dense color=positive').tooltip('Move to Downloads')


def download_to_folder(job):
    """Move file to Downloads folder and open it"""
    try:
        import shutil
        from pathlib import Path
        
        source_path = Path(job.result)
        
        # Get user's Downloads folder
        if os.name == 'nt':  # Windows
            downloads_folder = Path.home() / 'Downloads'
        elif sys.platform == 'darwin':  # Mac
            downloads_folder = Path.home() / 'Downloads'
        else:  # Linux
            downloads_folder = Path.home() / 'Downloads'
        
        # Ensure Downloads folder exists
        downloads_folder.mkdir(exist_ok=True)
        
        # Destination path
        dest_path = downloads_folder / source_path.name
        
        # Handle duplicate filenames
        counter = 1
        while dest_path.exists():
            stem = source_path.stem
            suffix = source_path.suffix
            dest_path = downloads_folder / f"{stem}_{counter}{suffix}"
            counter += 1
        
        # Move file
        shutil.move(str(source_path), str(dest_path))
        
        # Update job result path
        job.result = str(dest_path)
        
        logger.info(f"Moved file to: {dest_path}")
        
        # Open the Downloads folder
        if os.name == 'nt':  # Windows
            subprocess.Popen(f'explorer /select,"{dest_path}"')
        elif sys.platform == 'darwin':  # Mac
            subprocess.Popen(['open', '-R', str(dest_path)])
        else:  # Linux
            subprocess.Popen(['xdg-open', str(downloads_folder)])
        
        ui.notify(f'File moved to Downloads folder', type='positive')
        
    except Exception as e:
        logger.error(f"Error moving file to Downloads: {e}")
        ui.notify(f'Error: {str(e)}', type='negative')


def open_file_location(job):
    """Open file location"""
    try:
        file_path = job.result
        
        if os.name == 'nt':  # Windows
            subprocess.Popen(f'explorer /select,"{file_path}"')
        elif sys.platform == 'darwin':  # Mac
            subprocess.Popen(['open', '-R', file_path])
        else:  # Linux
            subprocess.Popen(['xdg-open', os.path.dirname(file_path)])
    except Exception as e:
        logger.error(f"Error opening location: {e}")
        ui.notify(f'Error: {str(e)}', type='negative')