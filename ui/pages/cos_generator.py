"""
COS Generator Page - Generate Certificate of Service documents
"""

import json
import asyncio
import os
import subprocess
import sys
from pathlib import Path
from nicegui import ui, events, app
from datetime import datetime
from core.logger import logger
from config.settings import settings
from core import session
from core.session import auth_manager  # resolves to the calling browser's session
from modules.cos.cos_generator import COSGenerator
from modules.cos.cos_uploader import COSUploader

# Stateless with respect to authentication (paths and templating only), so a
# single shared instance is fine; the Merit session is per browser.
cos_generator = COSGenerator()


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

def fetch_and_save_sites(auth) -> list:
    """
    Fetch sites from the API and cache them.

    Takes the AuthManager explicitly: reached from a worker thread, where the
    request context -- and therefore the session -- is unavailable.
    """
    try:
        if not auth.is_authenticated():
            logger.warning("Cannot fetch sites - not authenticated")
            return load_sites()

        from core.api_client import MeritAPIClient
        api = MeritAPIClient(auth)
        sites = api.get_sites()
        
        if sites:
            with open(settings.SITES_FILE, 'w') as f:
                json.dump(sites, f, indent=2)
            logger.info(f"Saved {len(sites)} sites to {settings.SITES_FILE}")
            return sites
        else:
            logger.warning("No sites fetched, using cached data")
            return load_sites()
            
    except Exception as e:
        logger.error(f"Error fetching sites: {e}")
        return load_sites()


def create_cos_page():
    """Create COS Generator page - 2 column layout with tabbed data view"""
    
    # State
    ui_state = {
        'data_rows': [],
        'headers': [],
        'template_path': None,
        'common_fields': {
            'RiserType': '',
            'Customer': '',
            'ProjectNo': '',
            'Rig': ''
        },
        'generated_files': [],
        'login_btn': None,
        'logout_btn': None,
        'auth_status': None,
        'current_tab': 'input',
        'input_container': None,
        'results_container': None,
    }
    
    # CSS - 2 column layout with tabs
    ui.add_head_html('''
    <style>
        /* Base layout - 2 columns */
        .cos-page-wrapper {
            zoom: 1;
            width: 100%;
            display: flex;
            justify-content: center;
        }
        
        .cos-main-container {
            display: flex;
            align-items: center; 
            justify-content: center;  
            gap: 16px;
            padding: 24px;
            height: calc(100vh - 52px);
            width: 100%;
            box-sizing: border-box;
            margin: 0 auto;  
        }
        
        .config-card {
            width: 400px;
            min-width: 400px;
            max-width: 400px;
            display: flex;
            flex-direction: column;
            flex-shrink: 0;
            align-self: stretch;
        }
        
        .table-card {
            flex: 1;
            display: flex;
            flex-direction: column;
            min-width: 1400px;
            max-width: 1450px;
            align-self: stretch;
        }
        
        .table-card.input-mode {
            min-width: 1400px;
            max-width: 1450px;
        }

        .table-card.results-mode {
            min-width: 1090px;
            max-width: 1200px;
        }
                     
        .card-content {
            flex: 1;
            overflow-y: auto;
        }
        
        /* Results table row styling */
        .result-row {
            border: 1px solid #e0e0e0;
            border-radius: 4px;
            transition: all 0.2s;
        }
        .result-row:hover {
            border-color: #1976d2;
            background: #fafafa;
        }
        .result-row.selected {
            border-color: #1976d2;
            background: #e3f2fd;
        }
        .result-row.uploaded {
            border-color: #4caf50;
            background: #e8f5e9;
        }
        .result-row.failed {
            border-color: #f44336;
            background: #ffebee;
        }
        
        /* Row status indicators */
        .row-generated {
            /* No special highlight */
        }
        
        /* Tab styling */
        .tab-active {
            border-bottom: 2px solid #1976d2;
            color: #1976d2;
        }
        
        /* ========== ZOOM-BASED RESPONSIVE SCALING ========== */
        @media (min-width: 2560px) {
            .cos-page-wrapper {
                zoom: 1;
            }
        }
        
        @media (min-width: 1920px) and (max-width: 2559px) {
            .cos-page-wrapper {
                zoom: 0.9;
            }
            .cos-main-container {
                height: calc((100vh - 52px) / 0.9);
            }
        }
        
        @media (min-width: 1600px) and (max-width: 1919px) {
            .cos-page-wrapper {
                zoom: 0.75;
            }
            .cos-main-container {
                height: calc((100vh - 52px) / 0.75);
            }
            .table-card {
                min-width: 1100px;
            }
        }
        
        @media (min-width: 1366px) and (max-width: 1599px) {
            .cos-page-wrapper {
                zoom: 0.75;
            }
            .cos-main-container {
                max-width: 100%;
                padding: 16px;
                height: calc((100vh - 52px) / 0.79);
            }
            .table-card {
                min-width: 800px;
                max-width: 1450px;
            }   
            .table-card.input-mode {
                min-width: 800px;
                max-width: 1450px;
            }
            .table-card.results-mode {
                min-width: 700px;
                max-width: 1200px;
            }
            .config-card {
                width: 320px;
                min-width: 320px;
                max-width: 320px;
            }
        }
        
        @media (min-width: 1200px) and (max-width: 1365px) {
            .cos-page-wrapper {
                zoom: 0.55;
            }
            .cos-main-container {
                max-width: 100%;
            }
            .table-card {
                min-width: 900px;
            }
        }
        
        @media (max-width: 1199px) {
            .cos-page-wrapper {
                zoom: 0.5;
            }
            .cos-main-container {
                flex-direction: column;
                overflow-y: auto;
                height: auto;
                min-height: calc((100vh - 52px) / 0.5);
                align-items: stretch;
                justify-content: flex-start;
            }
            .config-card {
                width: 100%;
                max-width: 100%;
                min-width: 100%;
            }
            .table-card {
                width: 100%;
                max-width: 100%;
                min-width: 100%;
                min-height: 500px;
            }
        }
    </style>
    ''')
    
    # Header with login
    with ui.header().classes('items-center justify-between shadow-md').style(
        'background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); padding: 0.5rem 1.5rem;'
    ):
        with ui.row().classes('items-center gap-2'):
            ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat dense').classes('text-white')
            ui.icon('description').classes('text-xl')
            ui.label('COS Generator').classes('text-h6 text-weight-medium')
        
        with ui.row().classes('items-center gap-2 px-2 py-1 rounded').style('background: rgba(255,255,255,0.25);'):
            ui.icon('account_circle').classes('text-lg').style('color: white;')
            auth_status = ui.label('Not logged in').classes('text-body2 text-weight-bold').style('color: white;')
            
            login_btn = ui.button(
                'Login',
                icon='login',
                on_click=lambda: show_login_dialog(ui_state)
            ).props('flat dense size=sm').style('color: white;')
            
            logout_btn = ui.button(
                'Logout',
                icon='logout',
                on_click=lambda: handle_logout(ui_state)
            ).props('flat dense size=sm').style('color: white;')
            logout_btn.visible = False
            
            ui_state['auth_status'] = auth_status
            ui_state['login_btn'] = login_btn
            ui_state['logout_btn'] = logout_btn
    
    # Wrapper for zoom-based scaling
    with ui.element('div').classes('cos-page-wrapper'):
        
        # Main container - 2 columns
        with ui.element('div').classes('cos-main-container'):
            
            # LEFT: Configuration Card
            with ui.card().classes('config-card'):
                with ui.row().classes('w-full items-center p-3 bg-grey-1'):
                    ui.icon('settings').classes('text-primary')
                    ui.label('Configuration').classes('text-subtitle1 text-weight-bold')
                
                with ui.column().classes('w-full gap-0 card-content p-2'):
                    
                    # Template Selection
                    with ui.expansion('Word Template', icon='article').classes('w-full').props('default-opened dense'):
                        with ui.column().classes('w-full gap-2 py-2'):
                            templates = cos_generator.get_available_templates()
                            with ui.row().classes('w-full items-center gap-2'):
                                template_select = ui.select(
                                    label='Select template',
                                    options=templates if templates else ['No templates found'],
                                    value=templates[0] if templates else None
                                ).props('outlined dense').classes('flex-1')
                                ui.button(icon='folder_open', on_click=lambda: open_template_folder()).props('flat dense')
                    
                    # Common Fields
                    with ui.expansion('Common Fields', icon='content_copy').classes('w-full').props('default-opened dense'):
                        with ui.column().classes('w-full gap-2 py-2'):
                            ui.label('Applied to all documents').classes('text-caption text-grey-7')
                            
                            riser_input = ui.input(label='Riser Type').props('outlined dense').classes('w-full')
                            riser_input.on('blur', lambda e: set_common_field(ui_state, 'RiserType', riser_input.value))
                            
                            customer_input = ui.input(label='Customer').props('outlined dense').classes('w-full')
                            customer_input.on('blur', lambda e: set_common_field(ui_state, 'Customer', customer_input.value))
                            
                            project_input = ui.input(label='Project No').props('outlined dense').classes('w-full')
                            project_input.on('blur', lambda e: set_common_field(ui_state, 'ProjectNo', project_input.value))
                            
                            rig_input = ui.input(label='Rig').props('outlined dense').classes('w-full')
                            rig_input.on('blur', lambda e: set_common_field(ui_state, 'Rig', rig_input.value))
                    
                    # Data Source
                    with ui.expansion('Data Source', icon='upload_file').classes('w-full').props('default-opened dense'):
                        with ui.column().classes('w-full gap-2 py-2'):
                            ui.label('Upload Excel or add rows manually').classes('text-caption text-grey-7')
                            
                            async def handle_upload(e: events.UploadEventArguments):
                                try:
                                    content = e.content.read()
                                    temp_path = settings.BASE_DIR / 'temp_upload.xlsx'
                                    with open(temp_path, 'wb') as f:
                                        f.write(content)
                                    
                                    headers, data_rows = cos_generator.parse_excel_data(str(temp_path))
                                    
                                    if data_rows:
                                        for row in data_rows:
                                            row['_generated'] = False
                                            row['_pdf_path'] = None
                                            row['_word_path'] = None
                                            row['_modified'] = False
                                            row['_selected'] = False
                                            row['_upload_status'] = 'ready'
                                            row['_upload_error'] = None
                                        
                                        ui_state['headers'] = headers
                                        ui_state['data_rows'] = data_rows
                                        update_input_table(ui_state['input_container'], ui_state)
                                        row_count_label.text = f'{len(data_rows)} rows loaded'
                                    else:
                                        row_count_label.text = 'No data found'
                                    
                                    temp_path.unlink(missing_ok=True)
                                except Exception as ex:
                                    logger.error(f"Upload error: {ex}")
                                    row_count_label.text = f'Error: {str(ex)}'
                            
                            ui.upload(label='Upload Excel', on_upload=handle_upload, auto_upload=True).props('accept=".xlsx,.xls" flat bordered').classes('w-full')
                            row_count_label = ui.label('0 rows loaded').classes('text-caption text-grey-7')
                    
                    # Output Options
                    with ui.expansion('Output Options', icon='output').classes('w-full').props('default-opened dense'):
                        with ui.column().classes('w-full gap-2 py-2'):
                            with ui.row().classes('gap-4'):
                                output_pdf = ui.checkbox('PDF', value=True).props('dense')
                                output_word = ui.checkbox('Word (.docx)', value=False).props('dense')
                            
                            name_field = ui.select(
                                label='Filename from field',
                                options=['certNum', 'SerialNum', 'CustomerRefNum'],
                                value='certNum'
                            ).props('outlined dense').classes('w-full')
                
                # Footer - Generate buttons
                with ui.column().classes('w-full p-3 gap-2 border-t'):
                    status_message = ui.label().classes('text-caption text-center')
                    
                    progress_bar = ui.linear_progress(value=0).classes('w-full')
                    progress_bar.visible = False
                    
                    with ui.row().classes('w-full gap-2'):
                        generate_new_btn = ui.button(
                            'Generate New',
                            icon='play_arrow',
                            color='positive',
                            on_click=lambda: asyncio.create_task(start_generation(
                                ui_state, template_select.value,
                                output_pdf.value, output_word.value,
                                name_field.value, status_message, progress_bar,
                                only_new=True
                            ))
                        ).props('no-caps').classes('flex-1').tooltip('Generate only new/modified rows')
                        
                        ui.button(
                            'Regen All',
                            icon='refresh',
                            color='warning',
                            on_click=lambda: asyncio.create_task(start_generation(
                                ui_state, template_select.value,
                                output_pdf.value, output_word.value,
                                name_field.value, status_message, progress_bar,
                                only_new=False
                            ))
                        ).props('no-caps flat dense').tooltip('Regenerate all documents')
            
            # RIGHT: Data Table with Tabs
            # with ui.card().classes('table-card'):
            with ui.card().classes('table-card input-mode') as table_card:
                ui_state['table_card'] = table_card
                # Tab Header
                with ui.row().classes('w-full items-center justify-between p-2 bg-grey-1 border-b'):
                    # Tab buttons
                    with ui.row().classes('gap-0'):
                        input_tab_btn = ui.button(
                            'Input Data',
                            icon='edit',
                            on_click=lambda: switch_tab(ui_state, 'input', input_tab_btn, results_tab_btn)
                        ).props('flat no-caps').classes('tab-active px-4')
                        
                        results_tab_btn = ui.button(
                            'Results',
                            icon='folder_open',
                            on_click=lambda: switch_tab(ui_state, 'results', input_tab_btn, results_tab_btn)
                        ).props('flat no-caps').classes('px-4')
                        
                        ui_state['input_tab_btn'] = input_tab_btn
                        ui_state['results_tab_btn'] = results_tab_btn
                    
                    # Tab-specific actions (will be shown/hidden based on active tab)
                    with ui.row().classes('gap-2') as input_actions:
                        ui.button('Add Row', icon='add', on_click=lambda: add_row(ui_state)).props('flat dense')
                        ui.button('Clear All', icon='delete_sweep', on_click=lambda: clear_data(ui_state, row_count_label)).props('flat dense color=negative')
                    ui_state['input_actions'] = input_actions
                    
                    # with ui.row().classes('gap-2') as results_actions:
                    with ui.row().classes('gap-2 items-center') as results_actions:
                        results_actions.visible = False
                        
                        selected_label = ui.label('0 selected').classes('text-caption text-grey-7')
                        ui_state['selected_label'] = selected_label
                        
                        ui.button(icon='folder', on_click=lambda: open_output_folder()).props('flat dense').tooltip('Open output folder')
                        
                        upload_btn = ui.button(
                            'Upload to Merit',
                            icon='cloud_upload',
                            on_click=lambda: show_upload_dialog(ui_state)
                        ).props('flat dense color=primary')
                    ui_state['results_actions'] = results_actions
                
                # Content area - switches between input and results
                with ui.scroll_area().classes('w-full card-content'):
                    # Input table container
                    with ui.column().classes('w-full p-2') as input_container:
                        ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
                    ui_state['input_container'] = input_container
                    
                    # Results table container (hidden initially)
                    # with ui.column().classes('w-full p-2') as results_container:
                    with ui.column().classes('w-full p-2 items-center') as results_container:
                        results_container.visible = False
                        ui.label('No documents generated yet').classes('text-center text-grey-6 py-8')
                    ui_state['results_container'] = results_container
    
    # Initialize template path
    if templates:
        ui_state['template_path'] = cos_generator.template_dir / templates[0]
    
    # No auto-login -- see the note in disposition.py. The remembered address
    # pre-fills the login dialog; the password is always typed.


def switch_tab(ui_state: dict, tab: str, input_btn, results_btn):
    """Switch between Input and Results tabs"""
    ui_state['current_tab'] = tab
    
    table_card = ui_state.get('table_card')
    
    if tab == 'input':
        input_btn.classes(add='tab-active')
        results_btn.classes(remove='tab-active')
        ui_state['input_container'].visible = True
        ui_state['results_container'].visible = False
        ui_state['input_actions'].visible = True
        ui_state['results_actions'].visible = False
        # Switch card size class
        if table_card:
            table_card.classes(remove='results-mode', add='input-mode')
    else:
        input_btn.classes(remove='tab-active')
        results_btn.classes(add='tab-active')
        ui_state['input_container'].visible = False
        ui_state['results_container'].visible = True
        ui_state['input_actions'].visible = False
        ui_state['results_actions'].visible = True
        # Switch card size class
        if table_card:
            table_card.classes(remove='input-mode', add='results-mode')
        # Refresh results view
        update_results_table(ui_state)


def toggle_select_all(ui_state: dict, selected: bool):
    """Toggle selection for all rows"""
    for row in ui_state['data_rows']:
        if row.get('_generated', False) and row.get('_upload_status') != 'success':
            row['_selected'] = selected
    
    update_results_table(ui_state)


def update_selected_count(ui_state: dict):
    """Update the selected count label"""
    selected = sum(1 for r in ui_state['data_rows'] if r.get('_selected', False))
    total = sum(1 for r in ui_state['data_rows'] if r.get('_generated', False))
    
    if ui_state.get('selected_label'):
        ui_state['selected_label'].text = f'{selected}/{total} selected'


def show_login_dialog(ui_state: dict):
    """Show login dialog"""
    with ui.dialog() as dialog, ui.card().classes('p-6').style('min-width: 400px;'):
        with ui.column().classes('w-full gap-4'):
            with ui.row().classes('items-center gap-2'):
                ui.icon('login').classes('text-primary text-2xl')
                ui.label('Login to Merit').classes('text-h5 text-weight-bold')
            
            ui.separator()
            
            email_input = ui.input(label='Email', placeholder='your@email.com',
                                   value=session.remembered_email() or '').props('outlined dense').classes('w-full')
            password_input = ui.input(label='Password', password=True, password_toggle_button=True).props('outlined dense').classes('w-full')
            remember_me = ui.checkbox('Remember me', value=True).props('dense')
            
            login_message = ui.label().classes('text-caption text-center')
            
            with ui.row().classes('w-full justify-end gap-2'):
                ui.button('Cancel', on_click=dialog.close).props('flat')
                ui.button(
                    'Login',
                    icon='login',
                    on_click=lambda: do_login(
                        email_input.value, password_input.value, remember_me.value,
                        login_message, dialog, ui_state
                    )
                ).props('color=primary')
    
    dialog.open()


def do_login(email: str, password: str, remember: bool, login_message, dialog, ui_state: dict):
    """Perform login"""
    if not email or not password:
        login_message.text = '⚠️ Please enter email and password'
        login_message.classes(replace='text-caption text-warning text-center')
        return
    
    login_message.text = 'Logging in...'
    login_message.classes(replace='text-caption text-info text-center')
    
    asyncio.create_task(async_do_login(email, password, remember, login_message, dialog, ui_state))


async def async_do_login(email: str, password: str, remember: bool, login_message, dialog, ui_state: dict):
    """Async login"""
    # Bind the concrete AuthManager while the request context still exists;
    # the lambdas below run in worker threads where it would not.
    auth = session.get_auth()
    success = await asyncio.get_event_loop().run_in_executor(
        None,
        lambda: auth.login(email, password, remember)
    )
    
    if success:
        if remember:
            session.remember_email(email)  # address only; never the password
        login_message.text = '✓ Login successful!'
        login_message.classes(replace='text-caption text-positive text-center')
        
        if ui_state.get('auth_status'):
            ui_state['auth_status'].text = email.split('@')[0]
        if ui_state.get('login_btn'):
            ui_state['login_btn'].visible = False
        if ui_state.get('logout_btn'):
            ui_state['logout_btn'].visible = True
        
        logger.info(f"User logged in: {email}")
        await asyncio.get_event_loop().run_in_executor(None, lambda: fetch_and_save_sites(auth))
        dialog.close()
    else:
        login_message.text = '✗ Invalid email or password'
        login_message.classes(replace='text-caption text-negative text-center')


def handle_logout(ui_state: dict):
    """Handle logout"""
    session.end_current()
    
    if ui_state.get('auth_status'):
        ui_state['auth_status'].text = 'Not logged in'
    if ui_state.get('login_btn'):
        ui_state['login_btn'].visible = True
    if ui_state.get('logout_btn'):
        ui_state['logout_btn'].visible = False
    
    logger.info("User logged out")


def show_upload_dialog(ui_state: dict):
    """Show upload dialog with file selection and individual status"""
    if not auth_manager.is_authenticated():
        show_login_dialog(ui_state)
        return
    
    # Get selected rows that haven't been uploaded
    selected_rows = [r for r in ui_state['data_rows'] 
                     if r.get('_selected', False) and r.get('_generated', False) and r.get('_upload_status') != 'success']
    
    if not selected_rows:
        ui.notify('Please select files to upload', type='warning')
        return
    
    with ui.dialog() as dialog, ui.card().classes('p-4').style('min-width: 700px; max-width: 900px; max-height: 80vh;'):
        with ui.column().classes('w-full gap-3'):
            # Header
            with ui.row().classes('items-center gap-2'):
                ui.icon('cloud_upload').classes('text-primary text-2xl')
                ui.label('Upload Certificates').classes('text-h5 text-weight-bold')
            
            ui.separator()
            
            # Site selection
            with ui.row().classes('w-full items-center gap-2'):
                ui.icon('location_on').classes('text-primary')
                ui.label('Target Site:').classes('text-subtitle2')
                
                sites = load_sites()
                site_select = ui.select(
                    options={site['id']: f"{site['name']} ({site.get('account', '')})" for site in sites},
                    with_input=True
                ).props('outlined dense use-input').classes('flex-1')
                
                def do_refresh():
                    new_sites = fetch_and_save_sites(session.get_auth())
                    if new_sites:
                        site_select.options = {site['id']: f"{site['name']} ({site.get('account', '')})" for site in new_sites}
                        site_select.update()
                
                ui.button(icon='refresh', on_click=do_refresh).props('flat dense')
            
            # Issued By
            with ui.row().classes('w-full items-center gap-2'):
                ui.label('Issued By:').classes('text-subtitle2')
                issued_by_input = ui.input(value='Drew Freeman').props('outlined dense').classes('flex-1')
            
            ui.separator()
            
            # Files list with individual status
            ui.label(f'{len(selected_rows)} certificates to upload:').classes('text-subtitle2')
            
            with ui.scroll_area().classes('w-full').style('max-height: 300px;'):
                file_status_container = ui.column().classes('w-full gap-1')
                
                with file_status_container:
                    for row in selected_rows:
                        with ui.row().classes('w-full items-center gap-2 p-2 bg-grey-1 rounded'):
                            ui.icon('picture_as_pdf').classes('text-red-600')
                            
                            with ui.column().classes('flex-1 gap-0'):
                                ui.label(Path(row.get('_pdf_path', '')).name if row.get('_pdf_path') else row.get('certNum', 'Unknown')).classes('text-body2 text-weight-medium')
                                ui.label(f"Serial: {row.get('SerialNum', 'N/A')}").classes('text-caption text-grey-7')
                            
                            # Status indicator (will be updated during upload)
                            status_icon = ui.icon('hourglass_empty').classes('text-grey-5')
                            status_label = ui.label('Pending').classes('text-caption text-grey-7')
                            
                            # Store references for updating
                            row['_dialog_status_icon'] = status_icon
                            row['_dialog_status_label'] = status_label
            
            ui.separator()
            
            # Overall progress
            overall_status = ui.label().classes('text-caption text-center')
            overall_progress = ui.linear_progress(value=0).classes('w-full')
            overall_progress.visible = False
            
            # Action buttons
            with ui.row().classes('w-full justify-end gap-2'):
                ui.button('Cancel', on_click=dialog.close).props('flat')
                
                async def do_upload():
                    # This browser's Merit session, bound before any work crosses onto a
                    # worker thread. Merit attributes an upload to whoever these cookies
                    # belong to, so they must be the pressing user's.
                    upload_auth = session.get_auth()
                    if not site_select.value:
                        overall_status.text = '⚠️ Please select a site'
                        overall_status.classes(replace='text-caption text-warning text-center')
                        return
                    
                    overall_progress.visible = True
                    overall_progress.value = 0
                    overall_status.text = 'Starting upload...'
                    overall_status.classes(replace='text-caption text-info text-center')
                    
                    # Upload each file individually with status updates
                    success_count = 0
                    total = len(selected_rows)
                    
                    for i, row in enumerate(selected_rows):
                        # Update UI to show current file
                        row['_dialog_status_icon'].classes(replace='text-blue-500')
                        row['_dialog_status_icon'].props(remove='name=hourglass_empty')
                        row['_dialog_status_icon'].props(add='name=sync')
                        row['_dialog_status_label'].text = 'Uploading...'
                        row['_dialog_status_label'].classes(replace='text-caption text-info')
                        
                        overall_status.text = f'Uploading {i+1}/{total}: {row.get("certNum", "")}'
                        
                        # Perform upload
                        result = await asyncio.get_event_loop().run_in_executor(
                            None,
                            lambda r=row: upload_single_row(r, site_select.value, issued_by_input.value, upload_auth)
                        )
                        
                        # Update file status
                        if result['success']:
                            row['_upload_status'] = 'success'
                            row['_dialog_status_icon'].props(remove='name=sync')
                            row['_dialog_status_icon'].props(add='name=check_circle')
                            row['_dialog_status_icon'].classes(replace='text-positive')
                            row['_dialog_status_label'].text = 'Uploaded!'
                            row['_dialog_status_label'].classes(replace='text-caption text-positive')
                            success_count += 1
                        else:
                            row['_upload_status'] = 'failed'
                            row['_upload_error'] = result['error']
                            row['_dialog_status_icon'].props(remove='name=sync')
                            row['_dialog_status_icon'].props(add='name=error')
                            row['_dialog_status_icon'].classes(replace='text-negative')
                            error_text = result['error'][:30] + '...' if len(result['error']) > 30 else result['error']
                            row['_dialog_status_label'].text = error_text
                            row['_dialog_status_label'].classes(replace='text-caption text-negative')
                        
                        overall_progress.value = (i + 1) / total
                    
                    # Final status
                    if success_count == total:
                        overall_status.text = f'✓ Successfully uploaded {success_count}/{total} certificates!'
                        overall_status.classes(replace='text-caption text-positive text-center')
                    elif success_count > 0:
                        overall_status.text = f'⚠️ Uploaded {success_count}/{total} - some failed'
                        overall_status.classes(replace='text-caption text-warning text-center')
                    else:
                        overall_status.text = f'✗ All uploads failed'
                        overall_status.classes(replace='text-caption text-negative text-center')
                    
                    # Update results table
                    update_results_table(ui_state)
                
                ui.button('Upload Selected', icon='cloud_upload', on_click=lambda: asyncio.create_task(do_upload())).props('color=primary')
    
    dialog.open()

def parse_date_from_row(value) -> datetime:
    """Safely parse date from row - handles datetime, Timestamp, and string"""
    if not value:
        return None
    
    # Already a datetime
    if isinstance(value, datetime):
        return value
    
    # Pandas Timestamp or anything with .to_pydatetime()
    if hasattr(value, 'to_pydatetime'):
        return value.to_pydatetime()
    
    # String - try known formats
    if isinstance(value, str) and value.strip():
        for fmt in ['%Y-%m-%d', '%d-%b-%y', '%d-%b-%Y', '%m/%d/%Y']:
            try:
                return datetime.strptime(value.strip(), fmt)
            except:
                continue
    
    return None

def upload_single_row(row: dict, site_id: str, issued_by: str, auth) -> dict:
    """
    Upload a single row's PDF and return result.

    Takes the AuthManager explicitly because this runs in a worker thread; the
    cookies must be this browser's, so that Merit attributes the upload to the
    person who actually pressed the button.
    """
    try:
        uploader = COSUploader()
        uploader.cookies = auth.cookies
        uploader.session.cookies.update(auth.cookies)
        
        serial = row.get('SerialNum', '')
        
        # Find riser
        riser_info = uploader.find_riser_by_serial(site_id, serial)
        
        if not riser_info:
            return {'success': False, 'error': f"Riser not found: {serial}"}
        
        # Parse dates
        # issue_date_str = row.get('IssueDate', '')
        # expiry_date_str = row.get('NextInspectDate', '')
        issue_date = parse_date_from_row(row.get('IssueDate'))
        expiry_date = parse_date_from_row(row.get('NextInspectDate'))
        
        if not issue_date:
            return {'success': False, 'error': 'Issue date missing or invalid'}

        if not expiry_date:
            expiry_date = issue_date.replace(year=issue_date.year + 1)
            
        success = uploader.create_certificate(
            riser_id=riser_info['id'],
            site_id=site_id,
            file_path=row.get('_pdf_path', ''),
            certificate_number=row.get('certNum', ''),
            issue_date=issue_date,
            expiry_date=expiry_date,
            issued_by=issued_by
        )
        
        if success:
            return {'success': True, 'error': None}
        else:
            return {'success': False, 'error': 'Upload failed - server error'}
    
    except Exception as e:
        logger.error(f"Upload error for {row.get('certNum', '')}: {e}")
        return {'success': False, 'error': str(e)}


def show_pdf_preview(file_path: str, file_name: str):
    """Show PDF preview dialog"""
    with ui.dialog() as dialog, ui.card().classes('pdf-preview-dialog'):
        with ui.column().classes('w-full h-full gap-0'):
            with ui.row().classes('w-full items-center justify-between p-3 bg-grey-1'):
                with ui.row().classes('items-center gap-2'):
                    ui.icon('picture_as_pdf').classes('text-red-600')
                    ui.label(file_name).classes('text-subtitle1 text-weight-medium')
                
                with ui.row().classes('gap-2'):
                    ui.button(icon='open_in_new', on_click=lambda: open_file(file_path)).props('flat dense').tooltip('Open in external app')
                    ui.button(icon='close', on_click=dialog.close).props('flat dense')
            
            ui.html(f'''
                <object 
                    data="file:///{file_path.replace(os.sep, '/')}" 
                    type="application/pdf" 
                    style="width: 100%; height: calc(85vh - 60px); border: none;">
                    <p>Unable to display PDF. <a href="file:///{file_path.replace(os.sep, '/')}" target="_blank">Click here to open</a></p>
                </object>
            ''').classes('w-full flex-1')
    
    dialog.open()


def set_common_field(ui_state: dict, field: str, value: str):
    ui_state['common_fields'][field] = value


def open_template_folder():
    try:
        folder = cos_generator.template_dir
        folder.mkdir(parents=True, exist_ok=True)
        if os.name == 'nt':
            subprocess.Popen(f'explorer "{folder}"')
    except Exception as e:
        logger.error(f"Error opening folder: {e}")


def open_output_folder():
    try:
        folder = cos_generator.output_dir
        folder.mkdir(parents=True, exist_ok=True)
        if os.name == 'nt':
            subprocess.Popen(f'explorer "{folder}"')
    except Exception as e:
        logger.error(f"Error opening folder: {e}")


def update_input_table(container, ui_state: dict):
    """Update input data table with rows"""
    container.clear()
    data_rows = ui_state.get('data_rows', [])
    
    if not data_rows:
        with container:
            ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
        return
    
    cols = [
        ('', 30), ('#', 35), ('Cert Number', 240), ('Serial Number', 170), ('RFID', 150),
        ('Customer Ref', 110), ('Buoy Rating', 110), ('Zones', 190),
        ('Issue Date', 125), ('Next Inspect', 125), ('', 35),
    ]
    
    total_width = sum(w for _, w in cols)
    
    with container:
        # Header row
        with ui.row().classes('gap-0 p-2 bg-grey-2 items-center flex-nowrap').style(f'min-width: {total_width + 50}px;'):
            for label, width in cols:
                ui.label(label).style(f'width: {width}px; min-width: {width}px; flex-shrink: 0;').classes('text-weight-bold text-caption px-1')
        
        for idx, row in enumerate(data_rows):
            create_input_row(idx, row, ui_state, cols, total_width)


def create_input_row(idx: int, row: dict, ui_state: dict, cols, total_width: int):
    """Create a single input data row with status indicator"""
    data_rows = ui_state['data_rows']
    is_generated = row.get('_generated', False)
    row_class = 'row-generated' if is_generated else ''
    
    with ui.row().classes(f'gap-0 p-1 items-center flex-nowrap hover:bg-grey-1 {row_class}').style(f'min-width: {total_width + 50}px;'):
        # Status indicator
        with ui.element('div').style(f'width: {cols[0][1]}px; min-width: {cols[0][1]}px; flex-shrink: 0;'):
            if is_generated:
                ui.icon('check_circle').classes('text-positive').style('font-size: 20px;').tooltip('Generated')
            else:
                ui.icon('radio_button_unchecked').classes('text-grey-5').style('font-size: 20px;').tooltip('Pending')
        
        # Row number
        with ui.element('div').style(f'width: {cols[1][1]}px; min-width: {cols[1][1]}px; flex-shrink: 0;'):
            ui.label(str(idx + 1)).classes('text-center text-grey-7 px-1')
        
        # certNum
        with ui.element('div').style(f'width: {cols[2][1]}px; min-width: {cols[2][1]}px; flex-shrink: 0; padding: 0 2px;'):
            cert = ui.input(value=str(row.get('certNum', '') or '')).props('dense outlined').classes('w-full')
            cert.on('blur', lambda e, i=idx, inp=cert: mark_modified(data_rows, i, 'certNum', inp.value))
        
        # SerialNum
        with ui.element('div').style(f'width: {cols[3][1]}px; min-width: {cols[3][1]}px; flex-shrink: 0; padding: 0 2px;'):
            serial = ui.input(value=str(row.get('SerialNum', '') or '')).props('dense outlined').classes('w-full')
            serial.on('blur', lambda e, i=idx, inp=serial: mark_modified(data_rows, i, 'SerialNum', inp.value))
        
        # RFID
        with ui.element('div').style(f'width: {cols[4][1]}px; min-width: {cols[4][1]}px; flex-shrink: 0; padding: 0 2px;'):
            rfid = ui.input(value=str(row.get('RFID', '') or '')).props('dense outlined').classes('w-full')
            rfid.on('blur', lambda e, i=idx, inp=rfid: mark_modified(data_rows, i, 'RFID', inp.value))
        
        # CustomerRefNum
        with ui.element('div').style(f'width: {cols[5][1]}px; min-width: {cols[5][1]}px; flex-shrink: 0; padding: 0 2px;'):
            cust = ui.input(value=str(row.get('CustomerRefNum', '') or '')).props('dense outlined').classes('w-full')
            cust.on('blur', lambda e, i=idx, inp=cust: mark_modified(data_rows, i, 'CustomerRefNum', inp.value))
        
        # BuoyRating
        with ui.element('div').style(f'width: {cols[6][1]}px; min-width: {cols[6][1]}px; flex-shrink: 0; padding: 0 2px;'):
            buoy = ui.input(value=str(row.get('BuoyRating', '') or '')).props('dense outlined').classes('w-full')
            buoy.on('blur', lambda e, i=idx, inp=buoy: mark_modified(data_rows, i, 'BuoyRating', inp.value))
        
        # Zones
        with ui.element('div').style(f'width: {cols[7][1]}px; min-width: {cols[7][1]}px; flex-shrink: 0; padding: 0 2px;'):
            current_zones = row.get('Zones', '') or ''
            zone_list = [z.strip() for z in current_zones.split(',') if z.strip()] if isinstance(current_zones, str) else list(current_zones) if current_zones else []
            zones = ui.select(options=['A', 'B', 'C', 'D', 'E'], value=zone_list, multiple=True).props('dense outlined use-chips options-dense').classes('w-full')
            zones.on('update:model-value', lambda e, i=idx, sel=zones: mark_modified(data_rows, i, 'Zones', ', '.join(sorted(sel.value)) if sel.value else ''))
        
        # IssueDate
        with ui.element('div').style(f'width: {cols[8][1]}px; min-width: {cols[8][1]}px; flex-shrink: 0; padding: 0 2px;'):
            issue_val = format_date_for_input(row.get('IssueDate', ''))
            with ui.input(value=issue_val).props('dense outlined').classes('w-full') as issue:
                with ui.menu().props('no-parent-event') as menu:
                    ui.date().bind_value(issue)
                with issue.add_slot('append'):
                    ui.icon('event').on('click', menu.open).classes('cursor-pointer').style('font-size: 14px;')
            issue.on('blur', lambda e, i=idx, inp=issue: mark_modified(data_rows, i, 'IssueDate', inp.value))
        
        # NextInspectDate
        with ui.element('div').style(f'width: {cols[9][1]}px; min-width: {cols[9][1]}px; flex-shrink: 0; padding: 0 2px;'):
            next_val = format_date_for_input(row.get('NextInspectDate', ''))
            with ui.input(value=next_val).props('dense outlined').classes('w-full') as next_inp:
                with ui.menu().props('no-parent-event') as menu2:
                    ui.date().bind_value(next_inp)
                with next_inp.add_slot('append'):
                    ui.icon('event').on('click', menu2.open).classes('cursor-pointer').style('font-size: 14px;')
            next_inp.on('blur', lambda e, i=idx, inp=next_inp: mark_modified(data_rows, i, 'NextInspectDate', inp.value))
        
        # Delete
        with ui.element('div').style(f'width: {cols[10][1]}px; min-width: {cols[10][1]}px; flex-shrink: 0; padding: 0 2px;'):
            ui.button(icon='delete', on_click=lambda e, i=idx: delete_row(i, ui_state)).props('flat dense color=negative size=sm')


def update_results_table(ui_state: dict):
    """Update results table showing generated files"""
    container = ui_state.get('results_container')
    if not container:
        return
    
    container.clear()
    
    # Filter only generated rows
    generated_rows = [(idx, row) for idx, row in enumerate(ui_state['data_rows']) if row.get('_generated', False)]
    
    if not generated_rows:
        with container:
            ui.label('No documents generated yet').classes('text-center text-grey-6 py-8')
        return
    
    # Column definitions for 
    cols = [
        ('', 40), ('#', 30), ('Certificate Number', 270), ('Serial', 190), 
        ('File', 320), ('Status', 120), ('Actions', 120),
    ]
    
    total_width = sum(w for _, w in cols)
    
    with container:
        # Header row with Select All
        with ui.row().classes('gap-0 p-2 bg-grey-2 items-center flex-nowrap').style(f'min-width: {total_width + 50}px;'):
            # First column - Select All checkbox
            with ui.element('div').style(f'width: {cols[0][1]}px; min-width: {cols[0][1]}px; flex-shrink: 0;'):
                # Check if all selectable rows are selected
                selectable_rows = [r for _, r in generated_rows if r.get('_upload_status') != 'success']
                all_selected = len(selectable_rows) > 0 and all(r.get('_selected', False) for r in selectable_rows)
                
                select_all_cb = ui.checkbox(value=all_selected, on_change=lambda e: toggle_select_all(ui_state, e.value)).props('dense :toggle-indeterminate="false"')
            
            # Rest of headers
            for i, (label, width) in enumerate(cols[1:], 1):
                ui.label(label).style(f'width: {width}px; min-width: {width}px; flex-shrink: 0;').classes('text-weight-bold text-caption px-1')
        
        for idx, row in generated_rows:
            create_result_row(idx, row, ui_state, cols, total_width)
    
    update_selected_count(ui_state)


def create_result_row(idx: int, row: dict, ui_state: dict, cols, total_width: int):
    """Create a single result row"""
    upload_status = row.get('_upload_status', 'ready')
    is_selected = row.get('_selected', False)
    
    # Determine row styling based on status
    row_class = 'result-row'
    if upload_status == 'success':
        row_class += ' uploaded'
    elif upload_status == 'failed':
        row_class += ' failed'
    elif is_selected:
        row_class += ' selected'
    
    with ui.row().classes(f'gap-0 p-2 items-center flex-nowrap {row_class}').style(f'min-width: {total_width + 50}px;'):
        # Checkbox (only for non-uploaded)
        with ui.element('div').style(f'width: {cols[0][1]}px; min-width: {cols[0][1]}px; flex-shrink: 0;'):
            if upload_status != 'success':
                def make_toggle(r):
                    def toggle(e):
                        r['_selected'] = e.value
                        update_selected_count(ui_state)
                    return toggle
                
                ui.checkbox(value=is_selected, on_change=make_toggle(row)).props('dense :toggle-indeterminate="false"')
            else:
                ui.icon('check_circle').classes('text-positive').style('font-size: 18px;')
        
        # Row number
        with ui.element('div').style(f'width: {cols[1][1]}px; min-width: {cols[1][1]}px; flex-shrink: 0;'):
            ui.label(str(idx + 1)).classes('text-center text-grey-7')
        
        # Cert Number
        with ui.element('div').style(f'width: {cols[2][1]}px; min-width: {cols[2][1]}px; flex-shrink: 0; padding: 0 4px;'):
            ui.label(str(row.get('certNum', '') or '')).classes('text-body2 truncate')
        
        # Serial
        with ui.element('div').style(f'width: {cols[3][1]}px; min-width: {cols[3][1]}px; flex-shrink: 0; padding: 0 4px;'):
            ui.label(str(row.get('SerialNum', '') or '')).classes('text-body2 truncate')
        
        # File name
        with ui.element('div').style(f'width: {cols[4][1]}px; min-width: {cols[4][1]}px; flex-shrink: 0; padding: 0 4px;'):
            pdf_path = row.get('_pdf_path', '')
            if pdf_path:
                with ui.row().classes('items-center gap-1'):
                    ui.icon('picture_as_pdf').classes('text-red-600').style('font-size: 16px;')
                    ui.label(Path(pdf_path).name).classes('text-body2 truncate')
            else:
                ui.label('—').classes('text-grey-5')
        
        # Upload Status
        with ui.element('div').style(f'width: {cols[5][1]}px; min-width: {cols[5][1]}px; flex-shrink: 0; padding: 0 4px;'):
            if upload_status == 'success':
                with ui.row().classes('items-center gap-1'):
                    ui.icon('cloud_done').classes('text-positive').style('font-size: 16px;')
                    ui.label('Uploaded').classes('text-caption text-positive')
            elif upload_status == 'failed':
                with ui.row().classes('items-center gap-1'):
                    ui.icon('error').classes('text-negative').style('font-size: 16px;')
                    ui.label('Failed').classes('text-caption text-negative').tooltip(row.get('_upload_error', 'Unknown error'))
            else:
                with ui.row().classes('items-center gap-1'):
                    ui.icon('cloud_queue').classes('text-grey-5').style('font-size: 16px;')
                    ui.label('Ready').classes('text-caption text-grey-7')
        
        # Actions
        with ui.element('div').style(f'width: {cols[6][1]}px; min-width: {cols[6][1]}px; flex-shrink: 0; padding: 0 4px;'):
            with ui.row().classes('gap-1'):
                pdf_path = row.get('_pdf_path', '')
                if pdf_path:
                    ui.button(
                        icon='visibility',
                        on_click=lambda p=pdf_path, n=row.get('certNum', ''): show_pdf_preview(p, n)
                    ).props('flat dense size=sm').tooltip('Preview PDF')
                    
                    ui.button(
                        icon='open_in_new',
                        on_click=lambda p=pdf_path: open_file(p)
                    ).props('flat dense size=sm').tooltip('Open in app')
                
                word_path = row.get('_word_path', '')
                if word_path:
                    ui.button(
                        icon='description',
                        on_click=lambda p=word_path: open_file(p)
                    ).props('flat dense size=sm color=blue').tooltip('Open Word')


def mark_modified(data_rows: list, idx: int, field: str, value):
    """Mark row as modified when user changes a field"""
    if 0 <= idx < len(data_rows):
        old_value = data_rows[idx].get(field, '')
        if old_value != value:
            data_rows[idx][field] = value
            data_rows[idx]['_modified'] = True
            # If row was generated before, mark it as needing regeneration
            if data_rows[idx].get('_generated', False):
                data_rows[idx]['_generated'] = False


def set_value(data_rows: list, idx: int, field: str, value):
    if 0 <= idx < len(data_rows):
        data_rows[idx][field] = value


def format_date_for_input(value) -> str:
    if not value:
        return ''
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d')
    if isinstance(value, str):
        for fmt in ['%Y-%m-%d', '%d-%b-%y', '%d-%b-%Y']:
            try:
                return datetime.strptime(value, fmt).strftime('%Y-%m-%d')
            except:
                continue
    return str(value) if value else ''


def add_row(ui_state: dict):
    new_row = {
        'certNum': '', 'SerialNum': '', 'RFID': '', 'CustomerRefNum': '',
        'BuoyRating': '', 'Zones': '', 'IssueDate': datetime.now().strftime('%Y-%m-%d'), 'NextInspectDate': '',
        '_generated': False,
        '_pdf_path': None,
        '_word_path': None,
        '_modified': False,
        '_selected': False,
        '_upload_status': 'ready',
        '_upload_error': None,
    }
    ui_state['data_rows'].append(new_row)
    update_input_table(ui_state['input_container'], ui_state)


def delete_row(idx: int, ui_state: dict):
    data_rows = ui_state['data_rows']
    if 0 <= idx < len(data_rows):
        data_rows.pop(idx)
        update_input_table(ui_state['input_container'], ui_state)


def clear_data(ui_state: dict, row_count_label):
    ui_state['data_rows'] = []
    ui_state['generated_files'] = []
    update_input_table(ui_state['input_container'], ui_state)
    update_results_table(ui_state)
    row_count_label.text = '0 rows loaded'



def open_file(file_path: str):
    """Open file with default application"""
    try:
        if os.name == 'nt':
            os.startfile(file_path)
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', file_path])
        else:
            subprocess.Popen(['xdg-open', file_path])
    except Exception as e:
        logger.error(f"Error opening file: {e}")


async def start_generation(ui_state, template_name, output_pdf, output_word, name_field, 
                           status_message, progress_bar, only_new=True):
    """Start document generation - optionally only for new/modified rows"""
    
    if not template_name or template_name == 'No templates found':
        status_message.text = '⚠️ Please select a template'
        status_message.classes(replace='text-caption text-warning text-center')
        return
    
    if not ui_state['data_rows']:
        status_message.text = '⚠️ Please add data rows'
        status_message.classes(replace='text-caption text-warning text-center')
        return
    
    if not output_pdf and not output_word:
        status_message.text = '⚠️ Select at least one output format'
        status_message.classes(replace='text-caption text-warning text-center')
        return
    
    # Determine which rows to generate
    if only_new:
        rows_to_generate = [
            (idx, row) for idx, row in enumerate(ui_state['data_rows'])
            if not row.get('_generated', False) or row.get('_modified', False)
        ]
    else:
        rows_to_generate = list(enumerate(ui_state['data_rows']))
        # Reset all generation status
        for row in ui_state['data_rows']:
            row['_generated'] = False
            row['_pdf_path'] = None
            row['_word_path'] = None
            row['_upload_status'] = 'ready'
            row['_upload_error'] = None
            row['_selected'] = False
    
    if not rows_to_generate:
        status_message.text = '✓ All documents already generated!'
        status_message.classes(replace='text-caption text-positive text-center')
        return
    
    template_path = cos_generator.template_dir / template_name
    
    status_message.text = f'Generating {len(rows_to_generate)} document(s)...'
    status_message.classes(replace='text-caption text-info text-center')
    progress_bar.visible = True
    progress_bar.value = 0
    
    try:
        common_fields = ui_state['common_fields']
        
        success_count = 0
        total = len(rows_to_generate)
        
        for i, (idx, row) in enumerate(rows_to_generate):
            # Merge common fields with row data
            merged_row = {**common_fields, **{k: v for k, v in row.items() if not k.startswith('_')}}
            
            # Generate single document
            def generate_single():
                return cos_generator.generate_bulk(
                    template_path=str(template_path),
                    data_rows=[merged_row],
                    name_field=name_field,
                    output_pdf=output_pdf,
                    output_word=output_word,
                    progress_callback=None
                )
            
            results = await asyncio.get_event_loop().run_in_executor(None, generate_single)
            
            if results and results[0].get('success'):
                result = results[0]
                row['_generated'] = True
                row['_modified'] = False
                
                if result.get('pdf'):
                    row['_pdf_path'] = result['pdf']
                
                if result.get('word'):
                    row['_word_path'] = result['word']
                
                success_count += 1
            
            progress_bar.value = (i + 1) / total
            status_message.text = f'Generated {i + 1}/{total}...'
        
        # Update both tables
        update_input_table(ui_state['input_container'], ui_state)
        update_results_table(ui_state)
        
        # Auto-switch to results tab if there are results
        if success_count > 0 and ui_state.get('current_tab') == 'input':
            switch_tab(ui_state, 'results', ui_state['input_tab_btn'], ui_state['results_tab_btn'])
        
        if success_count == total:
            status_message.text = f'✓ Generated {success_count} document(s)!'
            status_message.classes(replace='text-caption text-positive text-center')
        else:
            status_message.text = f'⚠️ {success_count}/{total} successful'
            status_message.classes(replace='text-caption text-warning text-center')
        
    except Exception as e:
        logger.error(f"Generation error: {e}")
        status_message.text = f'✗ Error: {str(e)}'
        status_message.classes(replace='text-caption text-negative text-center')
    
    finally:
        progress_bar.visible = False