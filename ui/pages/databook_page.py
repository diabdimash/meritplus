"""
Data Book Uploader Page - Upload data books to Merit system
"""

import json
import asyncio
import os
import shutil
from pathlib import Path
from nicegui import ui, events, app
from datetime import datetime
from core.logger import logger
from config.settings import settings
from core import session
from core.session import auth_manager  # resolves to the calling browser's session
from modules.databook.databook_uploader import DataBookUploader


def load_sites():
    """Load sites from JSON (cached)"""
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

    Takes the AuthManager explicitly because this runs in a worker thread via
    run_in_executor, where the request context -- and therefore the session --
    is not available.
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


def create_databook_page():
    """Create Data Book Uploader page - 2 column layout"""
    
    # State
    ui_state = {
        'files': [],  # List of {path, filename, serial, serial_edited, status, error, riser_info, selected}
        'login_btn': None,
        'logout_btn': None,
        'auth_status': None,
        'files_container': None,
        'upload_area': None,
        'selected_label': None,
    }
    
    # CSS - 2 column layout matching COS style
    ui.add_head_html('''
    <style>
        /* Base layout - 2 columns */
        .databook-page-wrapper {
            zoom: 1;
            width: 100%;
            display: flex;
            justify-content: center;
        }
        
        .databook-main-container {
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
        
        .files-card {
            flex: 1;
            display: flex;
            flex-direction: column;
            min-width: 900px;
            max-width: 1000px;
            align-self: stretch;
        }
        
        .card-content {
            flex: 1;
            overflow-y: auto;
            overflow-x: hidden;
        }
        
        /* File row styling */
        .file-row {
            border: 1px solid #e0e0e0;
            border-radius: 4px;
            transition: all 0.2s;
            margin-bottom: 4px;
        }
        .file-row:hover {
            border-color: #1976d2;
            background: #fafafa;
        }
        .file-row.selected {
            border-color: #1976d2;
            background: #e3f2fd;
        }
        .file-row.uploaded {
            border-color: #4caf50;
            background: #e8f5e9;
        }
        .file-row.failed {
            border-color: #f44336;
            background: #ffebee;
        }
        .file-row.pending {
            border-color: #ff9800;
            background: #fff3e0;
        }
        
        /* Upload drop zone */
        .upload-zone {
            border: 2px dashed #ccc;
            border-radius: 8px;
            padding: 40px;
            text-align: center;
            transition: all 0.2s;
            cursor: pointer;
        }
        .upload-zone:hover {
            border-color: #1976d2;
            background: #f5f5f5;
        }
        .upload-zone.dragover {
            border-color: #1976d2;
            background: #e3f2fd;
        }
        
        /* ========== ZOOM-BASED RESPONSIVE SCALING ========== */
        @media (min-width: 2560px) {
            .databook-page-wrapper {
                zoom: 1;
            }
        }
        
        @media (min-width: 1920px) and (max-width: 2559px) {
            .databook-page-wrapper {
                zoom: 0.9;
            }
            .databook-main-container {
                height: calc((100vh - 52px) / 0.9);
            }
        }
        
        @media (min-width: 1600px) and (max-width: 1919px) {
            .databook-page-wrapper {
                zoom: 0.75;
            }
            .databook-main-container {
                height: calc((100vh - 52px) / 0.75);
            }
            .files-card {
                min-width: 800px;
            }
        }
        
        @media (min-width: 1366px) and (max-width: 1599px) {
            .databook-page-wrapper {
                zoom: 0.85;
            }
            .databook-main-container {
                max-width: 100%;
                padding: 16px;
                height: calc((100vh - 52px) / 0.85);
            }
            .files-card {
                min-width: 600px;
                max-width: 1000px;
            }
            .config-card {
                width: 320px;
                min-width: 320px;
                max-width: 320px;
            }
        }
        
        @media (min-width: 1200px) and (max-width: 1365px) {
            .databook-page-wrapper {
                zoom: 0.55;
            }
            .databook-main-container {
                max-width: 100%;
            }
            .files-card {
                min-width: 700px;
            }
        }
        
        @media (max-width: 1199px) {
            .databook-page-wrapper {
                zoom: 0.5;
            }
            .databook-main-container {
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
            .files-card {
                width: 100%;
                max-width: 100%;
                min-width: 100%;
                min-height: 500px;
            }
        }
    </style>
    ''')
    


    with ui.header().classes('items-center justify-between shadow-md').style(
        'background: linear-gradient(135deg, #f46b45 0%, #eea849 100%); padding: 0.5rem 1.5rem;'
    ):
        with ui.row().classes('items-center gap-2'):
            ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat dense').classes('text-white')
            ui.icon('cloud_upload').classes('text-xl')
            ui.label('Data Book Uploader').classes('text-h6 text-weight-medium')
        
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
    
    # Main wrapper
    with ui.element('div').classes('databook-page-wrapper'):
    # # Main wrapper
    # with ui.element('div').classes('databook-page-wrapper'):
        with ui.element('div').classes('databook-main-container'):
            
            # LEFT: Configuration Card
            with ui.card().classes('config-card'):
                # Header
                with ui.row().classes('w-full items-center justify-between p-2 bg-grey-1 border-b'):
                    with ui.row().classes('items-center gap-2'):
                        ui.icon('cloud_upload').classes('text-orange text-xl')
                        ui.label('Data Book Uploader').classes('text-weight-bold')
                    
                   
                
                # Config content
                with ui.scroll_area().classes('w-full card-content'):
                    with ui.column().classes('w-full p-4 gap-4'):
                        
                        # Site Selection
                        ui.label('Target Site').classes('text-caption text-grey-7')
                        sites = load_sites()
                        site_options = {s['id']: s['name'] for s in sites} if sites else {}
                        
                        site_select = ui.select(
                            options=site_options,
                            label='Select Site',
                            with_input=True
                        ).props('outlined dense clearable').classes('w-full')
                        ui_state['site_select'] = site_select
                        
                        ui.separator()
                        
                        # Issued By
                        ui.label('Document Settings').classes('text-caption text-grey-7')
                        issued_by_input = ui.input(
                            label='Issued By',
                            value='Drew Freeman'
                        ).props('outlined dense').classes('w-full')
                        ui_state['issued_by'] = issued_by_input
                        
                        ui.separator()
                        
                        # Serial Pattern Help
                        with ui.expansion('Serial Number Patterns', icon='help_outline').classes('w-full'):
                            ui.markdown('''
**Supported patterns:**
- `SN-XXXXXXXX-XXX-XXXXX`
- `SN-XXXXXXXX-XXX`
- `XXXXXXXX-XXX-XXXXX`

The serial number is extracted from the filename automatically. You can edit it manually if needed.
                            ''').classes('text-caption')
                        
                        ui.separator()
                        
                        # Instructions
                        with ui.expansion('Instructions', icon='info').classes('w-full'):
                            ui.markdown('''
1. **Login** to Merit system
2. **Select target site** from dropdown
3. **Upload PDF files** (drag & drop or click)
4. **Verify serial numbers** - edit if incorrect
5. **Select files** to upload
6. Click **Upload to Merit**
                            ''').classes('text-caption')
            
            # RIGHT: Files Card
            with ui.card().classes('files-card'):
                # Header
                with ui.row().classes('w-full items-center justify-between p-2 bg-grey-1 border-b'):
                    with ui.row().classes('items-center gap-2'):
                        ui.icon('description').classes('text-orange text-xl')
                        ui.label('Data Book Files').classes('text-weight-bold')
                    
                    # Actions
                    with ui.row().classes('gap-2 items-center'):
                        selected_label = ui.label('0 selected').classes('text-caption text-grey-7')
                        ui_state['selected_label'] = selected_label
                        
                        ui.button(
                            'Clear All',
                            icon='delete_sweep',
                            on_click=lambda: clear_all_files(ui_state)
                        ).props('flat dense').tooltip('Clear all files')
                        
                        ui.button(
                            'Upload to Merit',
                            icon='cloud_upload',
                            on_click=lambda: start_upload(ui_state)
                        ).props('flat dense color=primary')
                
                # Content area
                with ui.scroll_area().classes('w-full card-content'):
                    with ui.column().classes('w-full p-4 gap-4'):
                        
                        # Upload area
                        with ui.column().classes('w-full') as upload_area:
                            ui_state['upload_area'] = upload_area
                            
                            ui.upload(
                                label='Drop PDF files here or click to upload',
                                multiple=True,
                                auto_upload=True,
                                on_upload=lambda e: handle_file_upload(e, ui_state)
                            ).props('accept=".pdf" flat bordered').classes('w-full').style('min-height: 120px;')
                        
                        ui.separator()
                        
                        # Files table header
                        cols = [
                            ('', 40), ('#', 30), ('Filename', 400), ('Serial Number', 200), 
                            ('Status', 120), ('Actions', 80),
                        ]
                        total_width = sum(w for _, w in cols)
                        
                        # with ui.row().classes('gap-0 p-2 bg-grey-2 items-center flex-nowrap').style(f'min-width: {total_width + 50}px;'):
                        with ui.row().classes('gap-0 p-2 bg-grey-2 items-center flex-nowrap'):
                            # Select all checkbox
                            with ui.element('div').style(f'width: {cols[0][1]}px; min-width: {cols[0][1]}px; flex-shrink: 0;'):
                                select_all_cb = ui.checkbox(
                                    value=False, 
                                    on_change=lambda e: toggle_select_all(ui_state, e.value)
                                ).props('dense :toggle-indeterminate="false"')
                                ui_state['select_all_cb'] = select_all_cb
                            
                            for label, width in cols[1:]:
                                ui.label(label).style(f'width: {width}px; min-width: {width}px; flex-shrink: 0;').classes('text-weight-bold text-caption px-1')
                        
                        # Files container
                        with ui.column().classes('w-full gap-1') as files_container:
                            ui.label('No files uploaded yet').classes('text-center text-grey-6 py-4')
                        ui_state['files_container'] = files_container
    
    # Auto-login with saved credentials
    creds = auth_manager.load_saved_credentials()
    if creds:
        asyncio.create_task(auto_login(creds['email'], creds['password'], ui_state))


def handle_file_upload(e: events.UploadEventArguments, ui_state: dict):
    """Handle file upload event"""
    try:
        # Create temp directory for uploads
        temp_dir = settings.BASE_DIR / 'temp_databooks'
        temp_dir.mkdir(exist_ok=True)
        
        filename = e.name
        file_path = temp_dir / filename
        
        # Save file
        with open(file_path, 'wb') as f:
            f.write(e.content.read())
        
        logger.info(f"File uploaded: {filename}")
        
        # Extract serial from filename
        uploader = DataBookUploader(session.get_auth())
        extracted_serial = uploader.extract_serial_from_filename(filename)
        
        # Add to files list
        file_entry = {
            'path': str(file_path),
            'filename': filename,
            'serial': extracted_serial or '',
            'serial_edited': False,
            'status': 'ready',  # ready, uploading, success, failed
            'error': '',
            'riser_info': None,
            'selected': False,
        }
        
        ui_state['files'].append(file_entry)
        
        # Update display
        update_files_table(ui_state)
        update_selected_count(ui_state)
        
        ui.notify(f'Added: {filename}', type='positive')
        
    except Exception as ex:
        logger.error(f"Error handling upload: {ex}")
        ui.notify(f'Error: {ex}', type='negative')


def update_files_table(ui_state: dict):
    """Update the files table display"""
    container = ui_state.get('files_container')
    if not container:
        return
    
    container.clear()
    
    files = ui_state['files']
    
    if not files:
        with container:
            ui.label('No files uploaded yet').classes('text-center text-grey-6 py-4')
        return
    
    cols = [
        ('', 40), ('#', 30), ('Filename', 400), ('Serial Number', 200), 
        ('Status', 120), ('Actions', 80),
    ]
    # total_width = sum(w for _, w in cols)
    
    with container:
        for idx, file_entry in enumerate(files):
            create_file_row(idx, file_entry, ui_state, cols)


def create_file_row(idx: int, file_entry: dict, ui_state: dict, cols):
    """Create a single file row"""
    status = file_entry.get('status', 'ready')
    is_selected = file_entry.get('selected', False)
    
    # Row styling
    row_class = 'file-row'
    if status == 'success':
        row_class += ' uploaded'
    elif status == 'failed':
        row_class += ' failed'
    elif status == 'uploading':
        row_class += ' pending'
    elif is_selected:
        row_class += ' selected'
    
    # with ui.row().classes(f'gap-0 p-2 items-center flex-nowrap {row_class}').style(f'min-width: {total_width + 50}px;'):
    with ui.row().classes(f'gap-0 p-2 items-center flex-nowrap {row_class}'):
        # Checkbox
        with ui.element('div').style(f'width: {cols[0][1]}px; min-width: {cols[0][1]}px; flex-shrink: 0;'):
            if status not in ['success', 'uploading']:
                def make_toggle(f):
                    def toggle(e):
                        f['selected'] = e.value
                        update_selected_count(ui_state)
                    return toggle
                
                ui.checkbox(value=is_selected, on_change=make_toggle(file_entry)).props('dense :toggle-indeterminate="false"')
            elif status == 'success':
                ui.icon('check_circle').classes('text-positive').style('font-size: 18px;')
            else:
                ui.spinner(size='sm')
        
        # Row number
        with ui.element('div').style(f'width: {cols[1][1]}px; min-width: {cols[1][1]}px; flex-shrink: 0;'):
            ui.label(str(idx + 1)).classes('text-center text-grey-7')
        
        # Filename
        with ui.element('div').style(f'width: {cols[2][1]}px; min-width: {cols[2][1]}px; flex-shrink: 0; padding: 0 4px;'):
            with ui.row().classes('items-center gap-1'):
                ui.icon('picture_as_pdf').classes('text-red').style('font-size: 16px;')
                ui.label(file_entry['filename']).classes('text-body2').style(f'max-width: {cols[2][1] - 30}px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;')
        
        # Serial Number (editable)
        with ui.element('div').style(f'width: {cols[3][1]}px; min-width: {cols[3][1]}px; flex-shrink: 0; padding: 0 4px;'):
            if status not in ['success', 'uploading']:
                def make_serial_change(f):
                    def on_change(e):
                        f['serial'] = e.value
                        f['serial_edited'] = True
                    return on_change
                
                serial_input = ui.input(
                    value=file_entry['serial'],
                    placeholder='Enter serial...'
                ).props('outlined dense').classes('w-full').style('font-size: 12px;')
                serial_input.on('change', make_serial_change(file_entry))
                
                # Visual indicator if serial was auto-extracted or missing
                if not file_entry['serial']:
                    serial_input.props(add='error')
            else:
                ui.label(file_entry['serial'] or '-').classes('text-body2')
        
        # Status
        with ui.element('div').style(f'width: {cols[4][1]}px; min-width: {cols[4][1]}px; flex-shrink: 0; padding: 0 4px;'):
            if status == 'ready':
                with ui.row().classes('items-center gap-1'):
                    ui.icon('cloud_queue').classes('text-grey-5').style('font-size: 16px;')
                    ui.label('Ready').classes('text-caption text-grey-7')
            elif status == 'uploading':
                with ui.row().classes('items-center gap-1'):
                    ui.spinner(size='xs')
                    ui.label('Uploading...').classes('text-caption text-orange')
            elif status == 'success':
                with ui.row().classes('items-center gap-1'):
                    ui.icon('cloud_done').classes('text-positive').style('font-size: 16px;')
                    ui.label('Uploaded').classes('text-caption text-positive')
            elif status == 'failed':
                with ui.row().classes('items-center gap-1'):
                    error_icon = ui.icon('error').classes('text-negative').style('font-size: 16px;')
                    if file_entry.get('error'):
                        error_icon.tooltip(file_entry['error'])
                    ui.label('Failed').classes('text-caption text-negative')
        
        # Actions
        with ui.element('div').style(f'width: {cols[5][1]}px; min-width: {cols[5][1]}px; flex-shrink: 0;'):
            with ui.row().classes('gap-1'):
                if status != 'uploading':
                    ui.button(
                        icon='delete',
                        on_click=lambda f=file_entry: remove_file(f, ui_state)
                    ).props('flat dense round size=sm').tooltip('Remove')


def toggle_select_all(ui_state: dict, selected: bool):
    """Toggle selection for all files"""
    for file_entry in ui_state['files']:
        if file_entry['status'] not in ['success', 'uploading']:
            file_entry['selected'] = selected
    
    update_files_table(ui_state)


def update_selected_count(ui_state: dict):
    """Update the selected count label"""
    selected = sum(1 for f in ui_state['files'] if f.get('selected', False))
    total = sum(1 for f in ui_state['files'] if f['status'] not in ['success', 'uploading'])
    
    if ui_state.get('selected_label'):
        ui_state['selected_label'].text = f'{selected}/{total} selected'
    
    # Update select all checkbox
    if ui_state.get('select_all_cb'):
        all_selected = total > 0 and selected == total
        ui_state['select_all_cb'].value = all_selected


def remove_file(file_entry: dict, ui_state: dict):
    """Remove a file from the list"""
    try:
        # Remove temp file
        if os.path.exists(file_entry['path']):
            os.remove(file_entry['path'])
        
        # Remove from list
        ui_state['files'].remove(file_entry)
        
        update_files_table(ui_state)
        update_selected_count(ui_state)
        
        ui.notify(f'Removed: {file_entry["filename"]}')
        
    except Exception as e:
        logger.error(f"Error removing file: {e}")


def clear_all_files(ui_state: dict):
    """Clear all files"""
    try:
        # Remove temp files
        for file_entry in ui_state['files']:
            if os.path.exists(file_entry['path']):
                os.remove(file_entry['path'])
        
        ui_state['files'].clear()
        
        update_files_table(ui_state)
        update_selected_count(ui_state)
        
        ui.notify('All files cleared')
        
    except Exception as e:
        logger.error(f"Error clearing files: {e}")


def start_upload(ui_state: dict):
    """Start upload process for selected files"""
    # Validate
    if not auth_manager.is_authenticated():
        ui.notify('Please login first', type='warning')
        return
    
    site_id = ui_state.get('site_select', {})
    if hasattr(site_id, 'value'):
        site_id = site_id.value
    
    if not site_id:
        ui.notify('Please select a target site', type='warning')
        return
    
    selected_files = [f for f in ui_state['files'] if f.get('selected', False)]
    
    if not selected_files:
        ui.notify('No files selected', type='warning')
        return
    
    # Validate serials
    missing_serials = [f for f in selected_files if not f.get('serial')]
    if missing_serials:
        ui.notify(f'{len(missing_serials)} files have missing serial numbers', type='warning')
        return
    
    # Show confirmation dialog
    show_upload_dialog(ui_state, selected_files, site_id)


def show_upload_dialog(ui_state: dict, selected_files: list, site_id: str):
    """Show upload confirmation dialog"""
    issued_by = ui_state.get('issued_by', {})
    if hasattr(issued_by, 'value'):
        issued_by = issued_by.value or 'AFG'
    else:
        issued_by = 'AFG'
    
    sites = load_sites()
    site_name = next((s['name'] for s in sites if s['id'] == site_id), site_id)
    
    with ui.dialog() as dialog, ui.card().classes('p-4').style('min-width: 500px; max-width: 700px;'):
        with ui.column().classes('w-full gap-4'):
            with ui.row().classes('items-center gap-2'):
                ui.icon('cloud_upload').classes('text-primary text-2xl')
                ui.label('Upload Data Books').classes('text-h6 text-weight-bold')
            
            ui.separator()
            
            # Summary
            ui.label(f'Site: {site_name}').classes('text-body1')
            ui.label(f'Files: {len(selected_files)}').classes('text-body1')
            ui.label(f'Issued By: {issued_by}').classes('text-body1')
            
            ui.separator()
            
            # Files list
            ui.label('Files to upload:').classes('text-weight-bold')
            
            with ui.scroll_area().style('max-height: 300px;'):
                with ui.column().classes('w-full gap-1') as upload_list:
                    for f in selected_files:
                        with ui.row().classes('w-full items-center gap-2 p-2 bg-grey-1 rounded'):
                            ui.icon('description').classes('text-grey-6')
                            with ui.column().classes('flex-grow'):
                                ui.label(f['filename']).classes('text-body2 truncate')
                                ui.label(f'Serial: {f["serial"]}').classes('text-caption text-grey-6')
                            status_label = ui.label('⏳ Pending').classes('text-caption')
                            f['_dialog_status'] = status_label
            
            ui_state['upload_list'] = upload_list
            
            # Progress
            progress = ui.linear_progress(value=0, show_value=False).classes('w-full')
            progress_label = ui.label('').classes('text-caption text-center')
            
            ui.separator()
            
            with ui.row().classes('w-full justify-end gap-2'):
                cancel_btn = ui.button('Cancel', on_click=dialog.close).props('flat')
                start_btn = ui.button(
                    'Start Upload',
                    icon='cloud_upload',
                    on_click=lambda: asyncio.create_task(
                        do_upload(selected_files, site_id, issued_by, progress, progress_label, cancel_btn, start_btn, dialog, ui_state)
                    )
                ).props('color=primary')
    
    dialog.open()


async def do_upload(files: list, site_id: str, issued_by: str, progress, progress_label, cancel_btn, start_btn, dialog, ui_state: dict):
    """Perform the actual upload"""
    start_btn.disable()
    cancel_btn.disable()

    # Concrete AuthManager: upload_databook() below runs in a worker thread, so
    # the uploader must not hold the request-scoped proxy.
    uploader = DataBookUploader(session.get_auth())
    
    total = len(files)
    success_count = 0
    fail_count = 0
    
    for idx, file_entry in enumerate(files):
        # Update progress
        progress.value = idx / total
        progress_label.text = f'Uploading {idx + 1}/{total}: {file_entry["filename"]}'
        
        # Update status in dialog
        if '_dialog_status' in file_entry:
            file_entry['_dialog_status'].text = '🔄 Uploading...'
        
        file_entry['status'] = 'uploading'
        update_files_table(ui_state)
        
        # Do upload
        try:
            success, error, riser_info = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda f=file_entry: uploader.upload_databook(
                    f['path'],
                    f['serial'],
                    site_id,
                    issued_by
                )
            )
            
            if success:
                file_entry['status'] = 'success'
                file_entry['riser_info'] = riser_info
                file_entry['selected'] = False
                success_count += 1
                
                if '_dialog_status' in file_entry:
                    file_entry['_dialog_status'].text = '✓ Success'
                    file_entry['_dialog_status'].classes(replace='text-caption text-positive')
                
                logger.info(f"Upload success: {file_entry['filename']}")
            else:
                file_entry['status'] = 'failed'
                file_entry['error'] = error
                fail_count += 1
                
                if '_dialog_status' in file_entry:
                    file_entry['_dialog_status'].text = f'✗ {error}'
                    file_entry['_dialog_status'].classes(replace='text-caption text-negative')
                
                logger.error(f"Upload failed: {file_entry['filename']} - {error}")
                
        except Exception as e:
            file_entry['status'] = 'failed'
            file_entry['error'] = str(e)
            fail_count += 1
            
            if '_dialog_status' in file_entry:
                file_entry['_dialog_status'].text = f'✗ {e}'
                file_entry['_dialog_status'].classes(replace='text-caption text-negative')
            
            logger.error(f"Upload exception: {file_entry['filename']} - {e}")
        
        # Small delay
        await asyncio.sleep(0.5)
    
    # Complete
    progress.value = 1
    progress_label.text = f'Complete: {success_count} succeeded, {fail_count} failed'
    
    cancel_btn.enable()
    cancel_btn.text = 'Close'
    
    update_files_table(ui_state)
    update_selected_count(ui_state)
    
    if success_count > 0:
        ui.notify(f'{success_count} files uploaded successfully', type='positive')
    if fail_count > 0:
        ui.notify(f'{fail_count} files failed', type='negative')


# ==================== AUTH FUNCTIONS ====================

def show_login_dialog(ui_state: dict):
    """Show login dialog"""
    with ui.dialog() as dialog, ui.card().classes('p-6').style('min-width: 400px;'):
        with ui.column().classes('w-full gap-4'):
            with ui.row().classes('items-center gap-2'):
                ui.icon('login').classes('text-primary text-2xl')
                ui.label('Login to Merit').classes('text-h5 text-weight-bold')
            
            ui.separator()
            
            email_input = ui.input(label='Email', placeholder='your@email.com').props('outlined dense').classes('w-full')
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
    # Bind the concrete AuthManager here, while the request context still
    # exists; the lambda below runs in a worker thread where it would not.
    auth = session.get_auth()
    success = await asyncio.get_event_loop().run_in_executor(
        None,
        lambda: auth.login(email, password, remember)
    )

    if success:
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
        
        # Refresh site select
        sites = load_sites()
        site_options = {s['id']: s['name'] for s in sites} if sites else {}
        if ui_state.get('site_select'):
            ui_state['site_select'].options = site_options
        
        dialog.close()
    else:
        login_message.text = '✗ Invalid email or password'
        login_message.classes(replace='text-caption text-negative text-center')


async def auto_login(email: str, password: str, ui_state: dict):
    """Auto login with saved credentials"""
    auth = session.get_auth()
    success = await asyncio.get_event_loop().run_in_executor(
        None,
        lambda: auth.login(email, password, True)
    )

    if success:
        if ui_state.get('auth_status'):
            ui_state['auth_status'].text = email.split('@')[0]
        if ui_state.get('login_btn'):
            ui_state['login_btn'].visible = False
        if ui_state.get('logout_btn'):
            ui_state['logout_btn'].visible = True
        
        await asyncio.get_event_loop().run_in_executor(None, lambda: fetch_and_save_sites(auth))
        
        # Refresh site select
        sites = load_sites()
        site_options = {s['id']: s['name'] for s in sites} if sites else {}
        if ui_state.get('site_select'):
            ui_state['site_select'].options = site_options
        
        logger.info(f"Auto-login successful: {email}")


def handle_logout(ui_state: dict):
    """Handle logout"""
    # Discards this browser's whole session, not just the Merit cookies.
    session.end_current()

    if ui_state.get('auth_status'):
        ui_state['auth_status'].text = 'Not logged in'
    if ui_state.get('login_btn'):
        ui_state['login_btn'].visible = True
    if ui_state.get('logout_btn'):
        ui_state['logout_btn'].visible = False
    
    logger.info("User logged out")
    ui.notify('Logged out successfully')