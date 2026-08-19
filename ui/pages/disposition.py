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
from core import session
from core.session import auth_manager  # resolves to the calling browser's session
from core.job_manager import job_manager, JobStatus
from modules.disposition.module import DispositionModule
from config.settings import settings
from core.logger import logger
from modules.disposition.hmh_module import HMHDispositionModule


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


def show_login_dialog(auth_status=None, login_btn=None, logout_btn=None):
    """Show login dialog"""
    with ui.dialog() as dialog, ui.card().classes('p-6').style('min-width: 400px;'):
        with ui.column().classes('w-full gap-4'):
            with ui.row().classes('items-center gap-2'):
                ui.icon('login').classes('text-primary text-2xl')
                ui.label('Login').classes('text-h5 text-weight-bold')
            
            ui.separator()
            
            email_input = ui.input(
                label='Email',
                placeholder='your@email.com',
                value=session.remembered_email() or ''
            ).props('outlined dense').classes('w-full')
            
            password_input = ui.input(
                label='Password',
                password=True,
                password_toggle_button=True
            ).props('outlined dense').classes('w-full')
            
            remember_me = ui.checkbox('Remember me', value=True).props('dense')
            
            login_message = ui.label().classes('text-caption text-center')
            
            with ui.row().classes('w-full justify-end gap-2'):
                ui.button('Cancel', on_click=dialog.close).props('flat')
                ui.button(
                    'Login',
                    icon='login',
                    on_click=lambda: do_login(
                        email_input.value,
                        password_input.value,
                        remember_me.value,
                        auth_status,
                        login_message,
                        dialog,
                        login_btn,      # ← ADD
                        logout_btn      # ← ADD
                    )
                ).props('color=primary')
    
    dialog.open()

def do_login(email, password, remember, auth_status, login_message, dialog, login_btn, logout_btn):
    """Perform login"""
    if not email or not password:
        login_message.text = '⚠️ Please enter email and password'
        login_message.classes(replace='text-caption text-warning text-center')
        return
    
    login_message.text = 'Logging in...'
    login_message.classes(replace='text-caption text-info text-center')
    
    asyncio.create_task(async_do_login(
        email, password, remember, auth_status, login_message, dialog, login_btn, logout_btn
    ))

async def async_do_login(email, password, remember, auth_status, login_message, dialog, login_btn, logout_btn, site_select=None):
    """Async login"""
    
    success = await asyncio.get_event_loop().run_in_executor(
        None,
        auth_manager.login,
        email,
        password,
        remember
    )
    
    if success:
        _build_modules()
        
        if auth_status:
            auth_status.text = f'{email.split("@")[0]}'
        
        if login_btn:
            login_btn.visible = False
        if logout_btn:
            logout_btn.visible = True
        
        logger.info(f"User logged in: {email}")
        dialog.close()
        
        # ⭐ ADD: Refresh sites after login
        if site_select:
            await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: refresh_sites(site_select, session.get_auth())
            )
    else:
        login_message.text = '⚠️ Invalid email or password'
        login_message.classes(replace='text-caption text-negative text-center')

def fetch_and_save_sites(auth) -> list:
    """
    Fetch sites from the API and cache them.

    Takes the AuthManager explicitly: this is reached from a worker thread,
    where the request context -- and therefore the session -- is unavailable.
    """
    try:
        if not auth.is_authenticated():
            logger.warning("Cannot fetch sites - not authenticated")
            return load_sites()  # Fall back to cached

        # Create API client and fetch sites
        from core.api_client import MeritAPIClient
        api = MeritAPIClient(auth)
        sites = api.get_sites()
        
        if sites:
            # Save to JSON file
            with open(settings.SITES_FILE, 'w') as f:
                json.dump(sites, f, indent=2)
            logger.info(f"Saved {len(sites)} sites to {settings.SITES_FILE}")
            return sites
        else:
            logger.warning("No sites fetched, using cached data")
            return load_sites()
            
    except Exception as e:
        logger.error(f"Error fetching sites: {e}")
        return load_sites()  # Fall back to cached

def load_sites():
    """
    The cached site roster -- empty unless this browser is signed in.

    The roster names real customers and rigs, and the dropdown used to be
    populated while the page was being built, before any authentication check.
    On a public URL that showed the client list to anyone who opened the page.

    Gated here rather than at each call site so a new caller cannot reintroduce
    the leak by forgetting the check. Inside a worker thread there is no request
    context to consult; callers there (fetch_and_save_sites) have already
    verified authentication, so the cache is returned.
    """
    try:
        if not session.current().auth.is_authenticated():
            return []
    except session.NoRequestContext:
        pass

    try:
        if settings.SITES_FILE.exists():
            with open(settings.SITES_FILE, 'r') as f:
                return json.load(f)
    except Exception as e:
        logger.error(f"Error loading sites: {e}")
    return []

def create_disposition_page():
    """Create professional disposition page"""
    ui_state = {'login_btn': None, 'logout_btn': None, 'auth_status': None, 'site_select': None} 

    # Compact professional header
    with ui.header().classes('items-center justify-between shadow-md').style('background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 0.75rem 2rem;'):
        with ui.row().classes('items-center gap-3'):
            ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat dense').classes('text-white')
            ui.icon('assessment').classes('text-2xl')
            ui.label('Disposition Report Generator').classes('text-h6 text-weight-medium')
        
        with ui.row().classes('items-center gap-2 px-3 py-1 rounded').style('background: rgba(255,255,255,0.25);'):
            ui.icon('account_circle').classes('text-xl').style('color: white;')
            auth_status = ui.label('Not logged in').classes('text-body2 text-weight-bold').style('color: white;')
            
            # Login button
            login_btn = ui.button(
                'Login', 
                icon='login', 
                on_click=lambda: show_login_dialog(auth_status, login_btn, logout_btn)  # ← Pass buttons
            ).props('flat dense size=sm').style('color: white;')
            
            # Logout button  
            logout_btn = ui.button(
                'Logout', 
                icon='logout', 
                on_click=lambda: handle_logout(auth_status, login_btn, logout_btn)
            ).props('flat dense size=sm').style('color: white;')
            logout_btn.visible = False

            ui_state['auth_status'] = auth_status
            ui_state['login_btn'] = login_btn
            ui_state['logout_btn'] = logout_btn

    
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
                            on_click=lambda: refresh_sites(ui_state['site_select'], session.get_auth())
                        ).props('flat dense size=sm').tooltip('Refresh sites from server')
                    
                    sites = load_sites()
                    site_select = ui.select(
                        label='Search and select sites',
                        options={site['id']: f"{site['name']} ({site.get('account', '')})" for site in sites},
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


async def async_login_and_refresh_sites(email, password, remember, ui_state):
    """Async login handler that also refreshes sites"""
    
    success = await asyncio.get_event_loop().run_in_executor(
        None,
        auth_manager.login,
        email,
        password,
        remember
    )
    
    if success:
        if remember:
            session.remember_email(email)  # address only; never the password
        if ui_state.get('auth_status'):
            ui_state['auth_status'].text = f'{email.split("@")[0]}'
        
        if ui_state.get('login_btn'):
            ui_state['login_btn'].visible = False
        if ui_state.get('logout_btn'):
            ui_state['logout_btn'].visible = True
        
        _build_modules()
        
        logger.info(f"User logged in: {email}")
        
        # ⭐ Refresh sites after login
        auth = session.get_auth()
        await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: refresh_sites(ui_state.get('site_select'), auth)
        )


def refresh_sites(site_select, auth):
    """Refresh sites from API and update dropdown. `auth` per fetch_and_save_sites."""
    try:
        sites = fetch_and_save_sites(auth)
        
        if sites and site_select:
            # Update dropdown options
            site_select.options = {
                site['id']: f"{site['name']} ({site.get('account', '')})" 
                for site in sites
            }
            site_select.update()
            logger.info(f"Updated site dropdown with {len(sites)} sites")
        
    except Exception as e:
        logger.error(f"Error refreshing sites: {e}")


async def async_login(email, password, remember, auth_status, login_btn, logout_btn):
    """Async login handler"""
    
    success = await asyncio.get_event_loop().run_in_executor(
        None,
        auth_manager.login,
        email,
        password,
        remember
    )
    
    if success:
        auth_status.text = f'{email.split("@")[0]}'
        auth_status.classes(replace='text-body2 text-weight-bold')
        _build_modules()
        
        # Update button visibility
        if login_btn:
            login_btn.visible = False
        if logout_btn:
            logout_btn.visible = True
        
        logger.info(f"User logged in: {email}")


def handle_logout(auth_status, login_btn=None, logout_btn=None):
    """Handle logout"""

    # Discards this browser's session entirely: Merit cookies and the report
    # modules bound to them. (The previous assignments here were local
    # variables that did nothing, since the globals were never rebound.)
    session.end_current()

    auth_status.text = 'Not logged in'
    auth_status.classes(replace='text-body2 text-weight-medium')
    
    # Update button visibility
    if login_btn:
        login_btn.visible = True
    if logout_btn:
        logout_btn.visible = False
    
    ui.notify('Logged out', type='info')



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
        show_login_dialog(ui_state['auth_status'], ui_state['login_btn'], ui_state['logout_btn'])
        return
    
    if not site_ids:
        status_message.text = '⚠️ Please select at least one site'
        status_message.classes(replace='text-caption text-warning text-center')
        return
    
    
    
    # Check at least one inspection type selected
    if not include_adhoc and not include_annual and not include_major:
        status_message.text = '⚠️ Please select at least one inspection type'
        status_message.classes(replace='text-caption text-warning text-center')
        return
    
    status_message.text = '✓ Job started! Check "Generated Reports" for progress.'
    status_message.classes(replace='text-caption text-info text-center')
    
    # Start async generation
    asyncio.create_task(async_generate_report(
        site_ids=site_ids,
        start_date=start_date_input.value,
        end_date=end_date_input.value,
        report_type=report_type,
        include_images=include_images,
        min_riser_condition=min_riser_condition,
        min_notes_condition=min_notes_condition,
        include_adhoc=include_adhoc,
        include_annual=include_annual,
        include_major=include_major,
        confirmed_only=confirmed_only,
        latest_only=latest_only,
        results_container=results_container,
        disposition_module=user.disposition_module,
        hmh_module=user.hmh_module,
        owner=user.id,
    ))



async def async_generate_report(
    site_ids, start_date, end_date, report_type, include_images,
    min_riser_condition, min_notes_condition,
    include_adhoc, include_annual, include_major,
    confirmed_only, latest_only, results_container,
    disposition_module, hmh_module, owner,
):
    """
    Generate report in background.

    The report modules are passed in rather than resolved here: this runs as a
    detached task and the work is handed to a thread pool, neither of which
    carries the request context the session lookup needs.
    """
    try:
        # Create job
        # `owner` is passed in: this task is detached from the request, so the
        # session cannot be resolved here.
        job = job_manager.create_job(f'{report_type} Disposition Report', owner=owner)
        start_dt = datetime.strptime(start_date, '%Y-%m-%d')
        end_dt = datetime.strptime(end_date, '%Y-%m-%d')
        
        logger.info(f"Generating report for date range: {start_date} to {end_date}")

        if report_type == 'HMH':
            # HMH Report
            template_path = str(settings.HMH_TEMPLATE_FILE)
            
            # Generate filename
            from pathlib import Path
            sites = load_sites()
            site_names = []
            for site_id in site_ids[:2]:
                site_name = next((s['name'] for s in sites if s['id'] == site_id), 'Unknown')
                clean_name = site_name.split('(')[0].strip().replace(' ', '_')
                site_names.append(clean_name)
            
            site_part = '_'.join(site_names)
            if len(site_ids) > 2:
                site_part += f"_and_{len(site_ids)-2}_more"
            
            timestamp = datetime.now().strftime('%Y%m%d_%H%M')
            output_filename = f"{site_part}_HMH_Disposition_{timestamp}.xlsx"
            
            await job_manager.submit_job(
                job,
                hmh_module.run_hmh_report,
                site_ids=site_ids,
                template_path=template_path,
                output_filename=output_filename,
                start_date=start_dt,
                end_date=end_dt,
                min_notes_condition=min_notes_condition,  # ← Notes filter only
                include_adhoc=include_adhoc,
                include_annual=include_annual,
                include_major=include_major,
                confirmed_only=confirmed_only,
                latest_only=latest_only,
            )
        else:
            # Transocean Report
            template_path = str(settings.TEMPLATE_FILE)
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            
            await job_manager.submit_job(
                job,
                disposition_module.run_disposition_report,
                site_ids=site_ids,
                year_filter=True,
                start_date=start_dt,
                condition_filter=True,
                min_condition=min_riser_condition,
                sub_component_condition=min_notes_condition,
                template_path=template_path,
                include_images=include_images,
                end_date=end_dt,
                include_adhoc=include_adhoc,           # ← ADD
                include_annual=include_annual,         # ← ADD
                include_major=include_major,           # ← ADD
                confirmed_only=confirmed_only  
            )

        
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