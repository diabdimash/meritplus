# """
# COS Generator Page - Generate Certificate of Service documents
# """

# import json
# import asyncio
# import os
# import subprocess
# import sys
# from pathlib import Path
# from nicegui import ui, events
# from datetime import datetime
# from core.logger import logger
# from config.settings import settings
# from modules.cos.cos_generator import COSGenerator

# # Initialize generator
# cos_generator = COSGenerator()


# def create_cos_page():
#     """Create COS Generator page"""
    
#     # State
#     ui_state = {
#         'data_rows': [],
#         'headers': [],
#         'template_path': None,
#         'table': None
#     }
    
#     # Header
#     with ui.header().classes('items-center justify-between shadow-md').style(
#         'background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); padding: 0.75rem 2rem;'
#     ):
#         with ui.row().classes('items-center gap-3'):
#             ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat dense').classes('text-white')
#             ui.icon('description').classes('text-2xl')
#             ui.label('COS Generator').classes('text-h6 text-weight-medium')
    
#     # Main container
#     with ui.row().classes('w-full max-w-7xl mx-auto p-6 gap-6'):
        
#         # LEFT: Configuration
#         with ui.card().classes('w-96').style('min-height: 750px;'):
#             with ui.row().classes('w-full items-center p-4 bg-grey-1'):
#                 ui.icon('settings').classes('text-h5 text-primary')
#                 ui.label('Configuration').classes('text-h6 text-weight-bold')
            
#             with ui.column().classes('w-full p-4 gap-4'):
                
#                 # Template Selection
#                 with ui.column().classes('w-full gap-2'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('article').classes('text-primary')
#                         ui.label('Word Template').classes('text-subtitle1 text-weight-medium')
#                         ui.button(
#                             icon='folder_open',
#                             on_click=lambda: open_template_folder()
#                         ).props('flat dense size=sm').tooltip('Open templates folder')
                    
#                     templates = cos_generator.get_available_templates()
#                     template_select = ui.select(
#                         label='Select template',
#                         options=templates if templates else ['No templates found'],
#                         value=templates[0] if templates else None
#                     ).props('outlined dense').classes('w-full')
                    
#                     # Update template path when selected
#                     def on_template_change(e):
#                         if e.value and e.value != 'No templates found':
#                             ui_state['template_path'] = cos_generator.template_dir / e.value
#                             # Extract and show placeholders
#                             placeholders = cos_generator.extract_placeholders(str(ui_state['template_path']))
#                             placeholder_label.text = f"Placeholders: {', '.join(placeholders[:5])}{'...' if len(placeholders) > 5 else ''}"
                    
#                     template_select.on('update:model-value', on_template_change)
                    
#                     placeholder_label = ui.label('Select a template to see placeholders').classes('text-caption text-grey-7')
                
#                 ui.separator()
                
#                 # Data Source
#                 with ui.column().classes('w-full gap-2'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('upload_file').classes('text-primary')
#                         ui.label('Data Source').classes('text-subtitle1 text-weight-medium')
                    
#                     ui.label('Upload Excel file or add rows manually').classes('text-caption text-grey-7')
                    
#                     async def handle_upload(e: events.UploadEventArguments):
#                         """Handle Excel upload"""
#                         try:
#                             # Save uploaded file temporarily
#                             content = e.content.read()
#                             temp_path = settings.BASE_DIR / 'temp_upload.xlsx'
#                             with open(temp_path, 'wb') as f:
#                                 f.write(content)
                            
#                             # Parse Excel
#                             headers, data_rows = cos_generator.parse_excel_data(str(temp_path))
                            
#                             if data_rows:
#                                 ui_state['headers'] = headers
#                                 ui_state['data_rows'] = data_rows
#                                 update_data_table(data_table, ui_state['data_rows'], ui_state) 
#                                 row_count_label.text = f'{len(data_rows)} rows loaded'
#                                 ui.notify(f'Loaded {len(data_rows)} rows from Excel', type='positive')
#                             else:
#                                 ui.notify('No data found in Excel file', type='warning')
                            
#                             # Cleanup
#                             temp_path.unlink(missing_ok=True)
                            
#                         except Exception as ex:
#                             logger.error(f"Upload error: {ex}")
#                             ui.notify(f'Error: {str(ex)}', type='negative')
                    
#                     ui.upload(
#                         label='Upload Excel',
#                         on_upload=handle_upload,
#                         auto_upload=True
#                     ).props('accept=".xlsx,.xls" flat bordered').classes('w-full')
                    
#                     row_count_label = ui.label('0 rows loaded').classes('text-caption text-grey-7')
                
#                 ui.separator()
                
#                 # Output Options
#                 with ui.column().classes('w-full gap-2'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('output').classes('text-primary')
#                         ui.label('Output Options').classes('text-subtitle1 text-weight-medium')
                    
#                     output_pdf = ui.checkbox('Generate PDF', value=True).props('dense')
#                     output_word = ui.checkbox('Generate Word (.docx)', value=False).props('dense')
                    
#                     # Name field selection
#                     name_field = ui.select(
#                         label='Filename from field',
#                         options=['certNum', 'SerialNum', 'CustomerRefNum'],
#                         value='certNum'
#                     ).props('outlined dense').classes('w-full')
                
#                 ui.separator()
                
#                 # Status
#                 status_message = ui.label().classes('text-caption text-center')
                
#                 # Generate Button
#                 generate_btn = ui.button(
#                     'Generate Documents',
#                     icon='play_arrow',
#                     color='positive',
#                     on_click=lambda: start_generation(
#                         ui_state, template_select.value, 
#                         output_pdf.value, output_word.value,
#                         name_field.value, status_message, progress_bar
#                     )
#                 ).props('no-caps').classes('w-full').style('height: 44px;')
                
#                 progress_bar = ui.linear_progress(value=0, show_value=False).classes('w-full')
#                 progress_bar.visible = False
        
#         # RIGHT: Data Table
#         with ui.card().classes('flex-1').style('min-height: 750px;'):
#             with ui.row().classes('w-full items-center justify-between p-4 bg-grey-1'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('table_chart').classes('text-h5 text-teal')
#                     ui.label('Certificate Data').classes('text-h6 text-weight-bold')
                
#                 with ui.row().classes('gap-2'):
#                     ui.button(
#                         'Add Row',
#                         icon='add',
#                         on_click=lambda: add_row(ui_state, data_table)
#                     ).props('flat dense color=primary')
                    
#                     ui.button(
#                         'Clear All',
#                         icon='delete_sweep',
#                         on_click=lambda: clear_data(ui_state, data_table, row_count_label)
#                     ).props('flat dense color=negative')
            
#             # Data table container
#             with ui.column().classes('w-full p-4'):
#                 data_table = ui.column().classes('w-full gap-2')
                
#                 with data_table:
#                     ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
    
#     # Initialize template path if templates exist
#     if templates:
#         ui_state['template_path'] = cos_generator.template_dir / templates[0]


# def open_template_folder():
#     """Open templates folder in explorer"""
#     try:
#         folder = cos_generator.template_dir
#         folder.mkdir(parents=True, exist_ok=True)
        
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#         elif sys.platform == 'darwin':
#             subprocess.Popen(['open', str(folder)])
#         else:
#             subprocess.Popen(['xdg-open', str(folder)])
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# # def update_data_table(container, data_rows: list):
# #     """Update data table with rows"""
# #     container.clear()
    
# #     if not data_rows:
# #         with container:
# #             ui.label('No data loaded').classes('text-center text-grey-6 py-8')
# #         return
    
# #     # Column headers
# #     columns = ['certNum', 'SerialNum', 'RFID', 'CustomerRefNum', 'BuoyRating', 'Zones', 'IssueDate', 'NextInspectDate']
    
# #     with container:
# #         # Header row
# #         with ui.row().classes('w-full gap-2 p-2 bg-grey-2 rounded'):
# #             ui.label('#').classes('w-8 text-weight-bold text-center')
# #             for col in columns:
# #                 ui.label(col).classes('flex-1 text-weight-bold text-caption')
# #             ui.label('').classes('w-16')  # Actions column
        
# #         # Data rows
# #         for idx, row in enumerate(data_rows):
# #             create_data_row(container, idx, row, columns, data_rows)


# # def create_data_row(container, idx: int, row: dict, columns: list, data_rows: list):
# #     """Create a single data row"""
# #     with ui.row().classes('w-full gap-2 p-2 items-center hover:bg-grey-1 rounded'):
# #         # Row number
# #         ui.label(str(idx + 1)).classes('w-8 text-center text-grey-7')
        
# #         # Data fields
# #         for col in columns:
# #             value = row.get(col, '')
# #             if isinstance(value, datetime):
# #                 value = value.strftime('%d-%b-%y')
            
# #             inp = ui.input(value=str(value) if value else '').props('dense outlined').classes('flex-1')
            
# #             # ⭐ FIX: Use bind_value or capture input reference
# #             def make_updater(input_ref, column, index):
# #                 def update_value():
# #                     data_rows[index][column] = input_ref.value
# #                 return update_value
            
# #             inp.on('blur', make_updater(inp, col, idx))
        
# #         # Delete button
# #         ui.button(
# #             icon='delete',
# #             on_click=lambda i=idx: delete_row(i, data_rows, container, columns)
# #         ).props('flat dense color=negative size=sm')


# # def add_row(ui_state: dict, container):
# #     """Add a new empty row"""
# #     columns = ['certNum', 'SerialNum', 'RFID', 'CustomerRefNum', 'BuoyRating', 'Zones', 'IssueDate', 'NextInspectDate']
    
# #     new_row = {col: '' for col in columns}
# #     new_row['IssueDate'] = datetime.now().strftime('%d-%b-%y')
    
# #     ui_state['data_rows'].append(new_row)
# #     update_data_table(container, ui_state['data_rows'])


# # def delete_row(idx: int, data_rows: list, container, columns: list):
# #     """Delete a row"""
# #     if 0 <= idx < len(data_rows):
# #         data_rows.pop(idx)
# #         update_data_table(container, data_rows)


# # def clear_data(ui_state: dict, container, row_count_label):
# #     """Clear all data"""
# #     ui_state['data_rows'] = []
# #     update_data_table(container, [])
# #     row_count_label.text = '0 rows loaded'


# def update_data_table(container, data_rows: list, ui_state: dict):
#     """Update data table with rows"""
#     container.clear()
    
#     if not data_rows:
#         with container:
#             ui.label('No data loaded').classes('text-center text-grey-6 py-8')
#         return
    
#     with container:
#         # ⭐ Header row with proper grid
#         with ui.row().classes('w-full gap-1 p-2 bg-grey-2 rounded items-center'):
#             ui.label('#').classes('w-8 text-weight-bold text-center text-caption')
#             ui.label('certNum').classes('w-48 text-weight-bold text-caption')
#             ui.label('SerialNum').classes('w-32 text-weight-bold text-caption')
#             ui.label('RFID').classes('w-20 text-weight-bold text-caption')
#             ui.label('CustomerRefNum').classes('w-24 text-weight-bold text-caption')
#             ui.label('BuoyRating').classes('w-20 text-weight-bold text-caption')
#             ui.label('Zones').classes('w-32 text-weight-bold text-caption')
#             ui.label('IssueDate').classes('w-28 text-weight-bold text-caption')
#             ui.label('NextInspect').classes('w-28 text-weight-bold text-caption')
#             ui.label('').classes('w-8')  # Delete button column
        
#         # Data rows
#         for idx, row in enumerate(data_rows):
#             create_data_row(container, idx, row, data_rows, ui_state)


# def create_data_row(container, idx: int, row: dict, data_rows: list, ui_state: dict):
#     """Create a single data row with proper inputs"""
    
#     with ui.row().classes('w-full gap-1 p-2 items-center hover:bg-grey-1 rounded'):
#         # Row number
#         ui.label(str(idx + 1)).classes('w-8 text-center text-grey-7')
        
#         # certNum - text input (wider)
#         cert_input = ui.input(value=str(row.get('certNum', '') or '')).props('dense outlined').classes('w-48')
#         def update_cert(inp=cert_input, i=idx):
#             data_rows[i]['certNum'] = inp.value
#         cert_input.on('blur', update_cert)
        
#         # SerialNum - text input
#         serial_input = ui.input(value=str(row.get('SerialNum', '') or '')).props('dense outlined').classes('w-32')
#         def update_serial(inp=serial_input, i=idx):
#             data_rows[i]['SerialNum'] = inp.value
#         serial_input.on('blur', update_serial)
        
#         # RFID - text input (smaller)
#         rfid_input = ui.input(value=str(row.get('RFID', '') or '')).props('dense outlined').classes('w-20')
#         def update_rfid(inp=rfid_input, i=idx):
#             data_rows[i]['RFID'] = inp.value
#         rfid_input.on('blur', update_rfid)
        
#         # CustomerRefNum - text input
#         cust_input = ui.input(value=str(row.get('CustomerRefNum', '') or '')).props('dense outlined').classes('w-24')
#         def update_cust(inp=cust_input, i=idx):
#             data_rows[i]['CustomerRefNum'] = inp.value
#         cust_input.on('blur', update_cust)
        
#         # BuoyRating - text input
#         buoy_input = ui.input(value=str(row.get('BuoyRating', '') or '')).props('dense outlined').classes('w-20')
#         def update_buoy(inp=buoy_input, i=idx):
#             data_rows[i]['BuoyRating'] = inp.value
#         buoy_input.on('blur', update_buoy)
        
#         # ⭐ Zones - multi-select with chips
#         current_zones = row.get('Zones', '') or ''
#         if isinstance(current_zones, str):
#             # Parse "A, B, C" format to list
#             zone_list = [z.strip() for z in current_zones.split(',') if z.strip()]
#         else:
#             zone_list = list(current_zones) if current_zones else []
        
#         zones_select = ui.select(
#             options=['A', 'B', 'C', 'D', 'E'],
#             value=zone_list,
#             multiple=True
#         ).props('dense outlined use-chips').classes('w-32')
        
#         def update_zones(sel=zones_select, i=idx):
#             # Store as "A, B, C" format
#             data_rows[i]['Zones'] = ', '.join(sorted(sel.value)) if sel.value else ''
#         zones_select.on('update:model-value', update_zones)
        
#         # ⭐ IssueDate - date picker
#         issue_val = row.get('IssueDate', '') or ''
#         if isinstance(issue_val, datetime):
#             issue_val = issue_val.strftime('%Y-%m-%d')
#         elif isinstance(issue_val, str) and issue_val:
#             # Try to parse and reformat
#             try:
#                 parsed = datetime.strptime(issue_val, '%d-%b-%y')
#                 issue_val = parsed.strftime('%Y-%m-%d')
#             except:
#                 try:
#                     parsed = datetime.strptime(issue_val, '%Y-%m-%d')
#                     issue_val = parsed.strftime('%Y-%m-%d')
#                 except:
#                     issue_val = datetime.now().strftime('%Y-%m-%d')
#         else:
#             issue_val = datetime.now().strftime('%Y-%m-%d')
        
#         with ui.input(value=issue_val).props('dense outlined').classes('w-28') as issue_input:
#             with ui.menu().props('no-parent-event') as issue_menu:
#                 with ui.date().bind_value(issue_input) as issue_date:
#                     pass
#             with issue_input.add_slot('append'):
#                 ui.icon('event').on('click', issue_menu.open).classes('cursor-pointer text-sm')
        
#         def update_issue(inp=issue_input, i=idx, next_input=None):
#             data_rows[i]['IssueDate'] = inp.value
#             # ⭐ Auto-calculate NextInspectDate (1 year later)
#             if inp.value and ui_state.get('next_inputs') and i in ui_state['next_inputs']:
#                 try:
#                     issue_dt = datetime.strptime(inp.value, '%Y-%m-%d')
#                     next_dt = issue_dt.replace(year=issue_dt.year + 1)
#                     ui_state['next_inputs'][i].value = next_dt.strftime('%Y-%m-%d')
#                     data_rows[i]['NextInspectDate'] = next_dt.strftime('%Y-%m-%d')
#                 except:
#                     pass
        
#         issue_input.on('blur', update_issue)
        
#         # ⭐ NextInspectDate - date picker (auto-calculated but editable)
#         next_val = row.get('NextInspectDate', '') or ''
#         if isinstance(next_val, datetime):
#             next_val = next_val.strftime('%Y-%m-%d')
#         elif isinstance(next_val, str) and next_val:
#             try:
#                 parsed = datetime.strptime(next_val, '%d-%b-%y')
#                 next_val = parsed.strftime('%Y-%m-%d')
#             except:
#                 try:
#                     parsed = datetime.strptime(next_val, '%Y-%m-%d')
#                     next_val = parsed.strftime('%Y-%m-%d')
#                 except:
#                     # Calculate from IssueDate
#                     try:
#                         issue_dt = datetime.strptime(issue_val, '%Y-%m-%d')
#                         next_val = issue_dt.replace(year=issue_dt.year + 1).strftime('%Y-%m-%d')
#                     except:
#                         next_val = ''
#         else:
#             # Calculate from IssueDate
#             try:
#                 issue_dt = datetime.strptime(issue_val, '%Y-%m-%d')
#                 next_val = issue_dt.replace(year=issue_dt.year + 1).strftime('%Y-%m-%d')
#             except:
#                 next_val = ''
        
#         with ui.input(value=next_val).props('dense outlined').classes('w-28') as next_input:
#             with ui.menu().props('no-parent-event') as next_menu:
#                 with ui.date().bind_value(next_input):
#                     pass
#             with next_input.add_slot('append'):
#                 ui.icon('event').on('click', next_menu.open).classes('cursor-pointer text-sm')
        
#         # Store reference for auto-update
#         if 'next_inputs' not in ui_state:
#             ui_state['next_inputs'] = {}
#         ui_state['next_inputs'][idx] = next_input
        
#         def update_next(inp=next_input, i=idx):
#             data_rows[i]['NextInspectDate'] = inp.value
#         next_input.on('blur', update_next)
        
#         # Delete button
#         ui.button(
#             icon='delete',
#             on_click=lambda i=idx: delete_row(i, data_rows, container, ui_state)
#         ).props('flat dense color=negative size=sm').classes('w-8')


# def add_row(ui_state: dict, container):
#     """Add a new empty row"""
#     today = datetime.now()
#     next_year = today.replace(year=today.year + 1)
    
#     new_row = {
#         'certNum': '',
#         'SerialNum': '',
#         'RFID': '',
#         'CustomerRefNum': '',
#         'BuoyRating': '',
#         'Zones': '',
#         'IssueDate': today.strftime('%Y-%m-%d'),
#         'NextInspectDate': next_year.strftime('%Y-%m-%d')
#     }
    
#     ui_state['data_rows'].append(new_row)
#     update_data_table(container, ui_state['data_rows'], ui_state)


# def delete_row(idx: int, data_rows: list, container, ui_state: dict):
#     """Delete a row"""
#     if 0 <= idx < len(data_rows):
#         data_rows.pop(idx)
#         # Clear next_inputs cache
#         if 'next_inputs' in ui_state:
#             ui_state['next_inputs'] = {}
#         update_data_table(container, data_rows, ui_state)


# def clear_data(ui_state: dict, container, row_count_label):
#     """Clear all data"""
#     ui_state['data_rows'] = []
#     if 'next_inputs' in ui_state:
#         ui_state['next_inputs'] = {}
#     update_data_table(container, [], ui_state)
#     row_count_label.text = '0 rows loaded'


# async def start_generation(ui_state, template_name, output_pdf, output_word, name_field, status_message, progress_bar):
#     """Start document generation"""
    
#     if not template_name or template_name == 'No templates found':
#         status_message.text = '⚠️ Please select a template'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not ui_state['data_rows']:
#         status_message.text = '⚠️ Please add data rows'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not output_pdf and not output_word:
#         status_message.text = '⚠️ Select at least one output format'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     template_path = cos_generator.template_dir / template_name
    
#     status_message.text = 'Generating...'
#     status_message.classes(replace='text-caption text-info text-center')
#     progress_bar.visible = True
#     progress_bar.value = 0
    
#     try:
#         # Run generation in executor
#         def run_generation():
#             def progress_cb(current, total, name):
#                 progress_bar.value = current / total
#                 status_message.text = f'Generating {current}/{total}: {name}'
            
#             return cos_generator.generate_bulk(
#                 template_path=str(template_path),
#                 data_rows=ui_state['data_rows'],
#                 name_field=name_field,
#                 output_pdf=output_pdf,
#                 output_word=output_word,
#                 progress_callback=progress_cb
#             )
        
#         results = await asyncio.get_event_loop().run_in_executor(None, run_generation)
        
#         # Show results
#         success_count = sum(1 for r in results if r['success'])
#         total = len(results)
        
#         if success_count == total:
#             status_message.text = f'✓ Generated {success_count} documents!'
#             status_message.classes(replace='text-caption text-positive text-center')
            
#             # Open output folder
#             if os.name == 'nt':
#                 subprocess.Popen(f'explorer "{cos_generator.output_dir}"')
#         else:
#             status_message.text = f'⚠️ {success_count}/{total} successful'
#             status_message.classes(replace='text-caption text-warning text-center')
        
#     except Exception as e:
#         logger.error(f"Generation error: {e}")
#         status_message.text = f'✗ Error: {str(e)}'
#         status_message.classes(replace='text-caption text-negative text-center')
    
#     finally:
#         progress_bar.visible = False


# """
# COS Generator Page - Generate Certificate of Service documents
# """

# import json
# import asyncio
# import os
# import subprocess
# import sys
# from pathlib import Path
# from nicegui import ui, events
# from datetime import datetime
# from core.logger import logger
# from config.settings import settings
# from modules.cos.cos_generator import COSGenerator

# # Initialize generator
# cos_generator = COSGenerator()


# def create_cos_page():
#     """Create COS Generator page"""
    
#     # State
#     ui_state = {
#         'data_rows': [],
#         'headers': [],
#         'template_path': None,
#     }
    
#     # Header
#     with ui.header().classes('items-center justify-between shadow-md').style(
#         'background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); padding: 0.75rem 2rem;'
#     ):
#         with ui.row().classes('items-center gap-3'):
#             ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat dense').classes('text-white')
#             ui.icon('description').classes('text-2xl')
#             ui.label('COS Generator').classes('text-h6 text-weight-medium')
    
#     # Main container - wider
#     with ui.row().classes('w-full p-6 gap-6').style('max-width: 1800px; margin: 0 auto;'):
        
#         # LEFT: Configuration Card (narrower)
#         with ui.card().style('width: 320px; min-height: 700px;'):
#             with ui.row().classes('w-full items-center p-4 bg-grey-1'):
#                 ui.icon('settings').classes('text-h5 text-primary')
#                 ui.label('Configuration').classes('text-h6 text-weight-bold')
            
#             with ui.column().classes('w-full p-4 gap-4'):
                
#                 # Template Selection
#                 with ui.column().classes('w-full gap-2'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('article').classes('text-primary')
#                         ui.label('Word Template').classes('text-subtitle1 text-weight-medium')
#                         ui.button(
#                             icon='folder_open',
#                             on_click=lambda: open_template_folder()
#                         ).props('flat dense size=sm').tooltip('Open templates folder')
                    
#                     templates = cos_generator.get_available_templates()
#                     template_select = ui.select(
#                         label='Select template',
#                         options=templates if templates else ['No templates found'],
#                         value=templates[0] if templates else None
#                     ).props('outlined dense').classes('w-full')
                
#                 ui.separator()
                
#                 # Data Source
#                 with ui.column().classes('w-full gap-2'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('upload_file').classes('text-primary')
#                         ui.label('Data Source').classes('text-subtitle1 text-weight-medium')
                    
#                     ui.label('Upload Excel or add rows manually').classes('text-caption text-grey-7')
                    
#                     async def handle_upload(e: events.UploadEventArguments):
#                         try:
#                             content = e.content.read()
#                             temp_path = settings.BASE_DIR / 'temp_upload.xlsx'
#                             with open(temp_path, 'wb') as f:
#                                 f.write(content)
                            
#                             headers, data_rows = cos_generator.parse_excel_data(str(temp_path))
                            
#                             if data_rows:
#                                 ui_state['headers'] = headers
#                                 ui_state['data_rows'] = data_rows
#                                 update_data_table(data_table, ui_state['data_rows'])
#                                 row_count_label.text = f'{len(data_rows)} rows loaded'
#                                 ui.notify(f'Loaded {len(data_rows)} rows', type='positive')
#                             else:
#                                 ui.notify('No data found', type='warning')
                            
#                             temp_path.unlink(missing_ok=True)
#                         except Exception as ex:
#                             logger.error(f"Upload error: {ex}")
#                             ui.notify(f'Error: {str(ex)}', type='negative')
                    
#                     ui.upload(
#                         label='Upload Excel',
#                         on_upload=handle_upload,
#                         auto_upload=True
#                     ).props('accept=".xlsx,.xls" flat bordered').classes('w-full')
                    
#                     row_count_label = ui.label('0 rows loaded').classes('text-caption text-grey-7')
                
#                 ui.separator()
                
#                 # Output Options
#                 with ui.column().classes('w-full gap-2'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('output').classes('text-primary')
#                         ui.label('Output Options').classes('text-subtitle1 text-weight-medium')
                    
#                     output_pdf = ui.checkbox('Generate PDF', value=True).props('dense')
#                     output_word = ui.checkbox('Generate Word (.docx)', value=False).props('dense')
                    
#                     name_field = ui.select(
#                         label='Filename from field',
#                         options=['certNum', 'SerialNum', 'CustomerRefNum'],
#                         value='certNum'
#                     ).props('outlined dense').classes('w-full')
                
#                 ui.separator()
                
#                 # Status
#                 status_message = ui.label().classes('text-caption text-center')
                
#                 # Generate Button
#                 generate_btn = ui.button(
#                     'Generate Documents',
#                     icon='play_arrow',
#                     color='positive',
#                     on_click=lambda: asyncio.create_task(start_generation(
#                         ui_state, template_select.value,
#                         output_pdf.value, output_word.value,
#                         name_field.value, status_message, progress_bar
#                     ))
#                 ).props('no-caps').classes('w-full').style('height: 44px;')
                
#                 progress_bar = ui.linear_progress(value=0).classes('w-full')
#                 progress_bar.visible = False
        
#         # RIGHT: Data Table (wider - flex to fill remaining space)
#         with ui.card().classes('flex-1').style('min-height: 700px;'):
#             with ui.row().classes('w-full items-center justify-between p-4 bg-grey-1'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('table_chart').classes('text-h5 text-teal')
#                     ui.label('Certificate Data').classes('text-h6 text-weight-bold')
                
#                 with ui.row().classes('gap-2'):
#                     ui.button('Add Row', icon='add', on_click=lambda: add_row(ui_state, data_table)).props('flat dense color=primary')
#                     ui.button('Clear All', icon='delete_sweep', on_click=lambda: clear_data(ui_state, data_table, row_count_label)).props('flat dense color=negative')
            
#             # Data table with horizontal scroll
#             with ui.scroll_area().classes('w-full').style('height: 600px;'):
#                 data_table = ui.column().classes('w-full')
#                 with data_table:
#                     ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
    
#     # Initialize template path
#     if templates:
#         ui_state['template_path'] = cos_generator.template_dir / templates[0]


# def open_template_folder():
#     """Open templates folder"""
#     try:
#         folder = cos_generator.template_dir
#         folder.mkdir(parents=True, exist_ok=True)
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#         elif sys.platform == 'darwin':
#             subprocess.Popen(['open', str(folder)])
#         else:
#             subprocess.Popen(['xdg-open', str(folder)])
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# def update_data_table(container, data_rows: list):
#     """Update data table with rows"""
#     container.clear()
    
#     if not data_rows:
#         with container:
#             ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
#         return
    
#     # Define column widths (same for header and data)
#     cols = [
#         ('#', 35),
#         ('Cert Number', 230),
#         ('Serial Number', 150),
#         ('RFID', 70),
#         ('Customer Ref', 100),
#         ('Buoy Rating', 90),
#         ('Zones', 200),
#         ('Issue Date', 135),
#         ('Next Inspect', 135),
#         ('', 45),
#     ]
    
#     with container:
#         # Header row
#         with ui.row().classes('gap-0 p-2 bg-grey-2 items-center flex-nowrap'):
#             for label, width in cols:
#                 ui.label(label).style(f'width: {width}px; min-width: {width}px;').classes('text-weight-bold text-caption px-1')
        
#         # Data rows
#         for idx, row in enumerate(data_rows):
#             create_data_row(idx, row, data_rows, container, cols)


# def create_data_row(idx: int, row: dict, data_rows: list, container, cols):
#     """Create a single data row"""
    
#     with ui.row().classes('gap-0 p-1 items-center flex-nowrap hover:bg-grey-1'):
#         # Row number
#         ui.label(str(idx + 1)).style(f'width: {cols[0][1]}px; min-width: {cols[0][1]}px;').classes('text-center text-grey-7 px-1')
        
#         # certNum
#         with ui.element('div').style(f'width: {cols[1][1]}px; min-width: {cols[1][1]}px; padding: 0 4px;'):
#             cert = ui.input(value=str(row.get('certNum', '') or '')).props('dense outlined').classes('w-full')
#             cert.on('blur', lambda e, i=idx, inp=cert: set_value(data_rows, i, 'certNum', inp.value))
        
#         # SerialNum
#         with ui.element('div').style(f'width: {cols[2][1]}px; min-width: {cols[2][1]}px; padding: 0 4px;'):
#             serial = ui.input(value=str(row.get('SerialNum', '') or '')).props('dense outlined').classes('w-full')
#             serial.on('blur', lambda e, i=idx, inp=serial: set_value(data_rows, i, 'SerialNum', inp.value))
        
#         # RFID
#         with ui.element('div').style(f'width: {cols[3][1]}px; min-width: {cols[3][1]}px; padding: 0 4px;'):
#             rfid = ui.input(value=str(row.get('RFID', '') or '')).props('dense outlined').classes('w-full')
#             rfid.on('blur', lambda e, i=idx, inp=rfid: set_value(data_rows, i, 'RFID', inp.value))
        
#         # CustomerRefNum
#         with ui.element('div').style(f'width: {cols[4][1]}px; min-width: {cols[4][1]}px; padding: 0 4px;'):
#             cust = ui.input(value=str(row.get('CustomerRefNum', '') or '')).props('dense outlined').classes('w-full')
#             cust.on('blur', lambda e, i=idx, inp=cust: set_value(data_rows, i, 'CustomerRefNum', inp.value))
        
#         # BuoyRating
#         with ui.element('div').style(f'width: {cols[5][1]}px; min-width: {cols[5][1]}px; padding: 0 4px;'):
#             buoy = ui.input(value=str(row.get('BuoyRating', '') or '')).props('dense outlined').classes('w-full')
#             buoy.on('blur', lambda e, i=idx, inp=buoy: set_value(data_rows, i, 'BuoyRating', inp.value))
        
#         # Zones
#         with ui.element('div').style(f'width: {cols[6][1]}px; min-width: {cols[6][1]}px; padding: 0 4px;'):
#             current_zones = row.get('Zones', '') or ''
#             if isinstance(current_zones, str):
#                 zone_list = [z.strip() for z in current_zones.split(',') if z.strip()]
#             else:
#                 zone_list = list(current_zones) if current_zones else []
            
#             zones = ui.select(
#                 options=['A', 'B', 'C', 'D', 'E'],
#                 value=zone_list,
#                 multiple=True
#             ).props('dense outlined use-chips options-dense').classes('w-full')
#             zones.on('update:model-value', lambda e, i=idx, sel=zones: set_value(
#                 data_rows, i, 'Zones', ', '.join(sorted(sel.value)) if sel.value else ''
#             ))
        
#         # IssueDate
#         with ui.element('div').style(f'width: {cols[7][1]}px; min-width: {cols[7][1]}px; padding: 0 4px;'):
#             issue_val = format_date_for_input(row.get('IssueDate', ''))
#             with ui.input(value=issue_val).props('dense outlined').classes('w-full') as issue:
#                 with ui.menu().props('no-parent-event') as menu:
#                     ui.date().bind_value(issue)
#                 with issue.add_slot('append'):
#                     ui.icon('event').on('click', menu.open).classes('cursor-pointer').style('font-size: 14px;')
#             issue.on('blur', lambda e, i=idx, inp=issue: set_value(data_rows, i, 'IssueDate', inp.value))
        
#         # NextInspectDate
#         with ui.element('div').style(f'width: {cols[8][1]}px; min-width: {cols[8][1]}px; padding: 0 4px;'):
#             next_val = format_date_for_input(row.get('NextInspectDate', ''))
#             with ui.input(value=next_val).props('dense outlined').classes('w-full') as next_inp:
#                 with ui.menu().props('no-parent-event') as menu2:
#                     ui.date().bind_value(next_inp)
#                 with next_inp.add_slot('append'):
#                     ui.icon('event').on('click', menu2.open).classes('cursor-pointer').style('font-size: 14px;')
#             next_inp.on('blur', lambda e, i=idx, inp=next_inp: set_value(data_rows, i, 'NextInspectDate', inp.value))
        
#         # Delete button
#         with ui.element('div').style(f'width: {cols[9][1]}px; min-width: {cols[9][1]}px; padding: 0 4px;'):
#             ui.button(icon='delete', on_click=lambda e, i=idx: delete_row(i, data_rows, container)).props('flat dense color=negative size=sm')


# def set_value(data_rows: list, idx: int, field: str, value):
#     """Set a value in data_rows"""
#     if 0 <= idx < len(data_rows):
#         data_rows[idx][field] = value


# def format_date_for_input(value) -> str:
#     """Format date for input field (YYYY-MM-DD)"""
#     if not value:
#         return ''
#     if isinstance(value, datetime):
#         return value.strftime('%Y-%m-%d')
#     if isinstance(value, str):
#         for fmt in ['%Y-%m-%d', '%d-%b-%y', '%d-%b-%Y']:
#             try:
#                 return datetime.strptime(value, fmt).strftime('%Y-%m-%d')
#             except:
#                 continue
#     return str(value) if value else ''


# def add_row(ui_state: dict, container):
#     """Add a new empty row"""
#     new_row = {
#         'certNum': '',
#         'SerialNum': '',
#         'RFID': '',
#         'CustomerRefNum': '',
#         'BuoyRating': '',
#         'Zones': '',
#         'IssueDate': datetime.now().strftime('%Y-%m-%d'),
#         'NextInspectDate': ''
#     }
#     ui_state['data_rows'].append(new_row)
#     update_data_table(container, ui_state['data_rows'])


# def delete_row(idx: int, data_rows: list, container):
#     """Delete a row"""
#     if 0 <= idx < len(data_rows):
#         data_rows.pop(idx)
#         update_data_table(container, data_rows)


# def clear_data(ui_state: dict, container, row_count_label):
#     """Clear all data"""
#     ui_state['data_rows'] = []
#     update_data_table(container, [])
#     row_count_label.text = '0 rows loaded'


# async def start_generation(ui_state, template_name, output_pdf, output_word, name_field, status_message, progress_bar):
#     """Start document generation"""
    
#     if not template_name or template_name == 'No templates found':
#         status_message.text = '⚠️ Please select a template'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not ui_state['data_rows']:
#         status_message.text = '⚠️ Please add data rows'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not output_pdf and not output_word:
#         status_message.text = '⚠️ Select at least one output format'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     template_path = cos_generator.template_dir / template_name
    
#     status_message.text = 'Generating...'
#     status_message.classes(replace='text-caption text-info text-center')
#     progress_bar.visible = True
#     progress_bar.value = 0
    
#     try:
#         def run_generation():
#             def progress_cb(current, total, name):
#                 progress_bar.value = current / total
#                 status_message.text = f'Generating {current}/{total}'
            
#             return cos_generator.generate_bulk(
#                 template_path=str(template_path),
#                 data_rows=ui_state['data_rows'],
#                 name_field=name_field,
#                 output_pdf=output_pdf,
#                 output_word=output_word,
#                 progress_callback=progress_cb
#             )
        
#         results = await asyncio.get_event_loop().run_in_executor(None, run_generation)
        
#         success_count = sum(1 for r in results if r['success'])
#         total = len(results)
        
#         if success_count == total:
#             status_message.text = f'✓ Generated {success_count} documents!'
#             status_message.classes(replace='text-caption text-positive text-center')
#             if os.name == 'nt':
#                 subprocess.Popen(f'explorer "{cos_generator.output_dir}"')
#         else:
#             status_message.text = f'⚠️ {success_count}/{total} successful'
#             status_message.classes(replace='text-caption text-warning text-center')
        
#     except Exception as e:
#         logger.error(f"Generation error: {e}")
#         status_message.text = f'✗ Error: {str(e)}'
#         status_message.classes(replace='text-caption text-negative text-center')
    
#     finally:
#         progress_bar.visible = False


# """
# COS Generator Page - Generate Certificate of Service documents
# """

# import json
# import asyncio
# import os
# import subprocess
# import sys
# from pathlib import Path
# from nicegui import ui, events
# from datetime import datetime
# from core.logger import logger
# from config.settings import settings
# from modules.cos.cos_generator import COSGenerator

# # Initialize generator
# cos_generator = COSGenerator()


# def create_cos_page():
#     """Create COS Generator page"""
    
#     # State
#     ui_state = {
#         'data_rows': [],
#         'headers': [],
#         'template_path': None,
#         'common_fields': {
#             'RiserType': '',
#             'Customer': '',
#             'ProjectNo': '',
#             'Rig': ''
#         }
#     }
    
#     # Header
#     with ui.header().classes('items-center justify-between shadow-md').style(
#         'background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); padding: 0.75rem 2rem;'
#     ):
#         with ui.row().classes('items-center gap-3'):
#             ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat dense').classes('text-white')
#             ui.icon('description').classes('text-2xl')
#             ui.label('COS Generator').classes('text-h6 text-weight-medium')
    
#     # Main container
#     with ui.row().classes('w-full p-6 gap-6').style('max-width: 1800px; margin: 0 auto;'):
        
#         # LEFT: Configuration Card
#         with ui.card().style('width: 320px; min-height: 750px;'):
#             with ui.row().classes('w-full items-center p-4 bg-grey-1'):
#                 ui.icon('settings').classes('text-h5 text-primary')
#                 ui.label('Configuration').classes('text-h6 text-weight-bold')
            
#             with ui.column().classes('w-full p-4 gap-4'):
                
#                 # Template Selection
#                 with ui.column().classes('w-full gap-2'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('article').classes('text-primary')
#                         ui.label('Word Template').classes('text-subtitle1 text-weight-medium')
#                         ui.button(
#                             icon='folder_open',
#                             on_click=lambda: open_template_folder()
#                         ).props('flat dense size=sm').tooltip('Open templates folder')
                    
#                     templates = cos_generator.get_available_templates()
#                     template_select = ui.select(
#                         label='Select template',
#                         options=templates if templates else ['No templates found'],
#                         value=templates[0] if templates else None
#                     ).props('outlined dense').classes('w-full')
                
#                 ui.separator()
                
#                 # ⭐ Common Fields - Apply to all documents
#                 with ui.column().classes('w-full gap-2'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('content_copy').classes('text-primary')
#                         ui.label('Common Fields').classes('text-subtitle1 text-weight-medium')
                    
#                     ui.label('Applied to all documents').classes('text-caption text-grey-7')
                    
#                     # RiserType
#                     riser_input = ui.input(
#                         label='Riser Type',
#                         value=ui_state['common_fields']['RiserType']
#                     ).props('outlined dense').classes('w-full')
#                     riser_input.on('blur', lambda e: set_common_field(ui_state, 'RiserType', riser_input.value))
                    
#                     # Customer
#                     customer_input = ui.input(
#                         label='Customer',
#                         value=ui_state['common_fields']['Customer']
#                     ).props('outlined dense').classes('w-full')
#                     customer_input.on('blur', lambda e: set_common_field(ui_state, 'Customer', customer_input.value))
                    
#                     # ProjectNo
#                     project_input = ui.input(
#                         label='Project No',
#                         value=ui_state['common_fields']['ProjectNo']
#                     ).props('outlined dense').classes('w-full')
#                     project_input.on('blur', lambda e: set_common_field(ui_state, 'ProjectNo', project_input.value))
                    
#                     # Rig
#                     rig_input = ui.input(
#                         label='Rig',
#                         value=ui_state['common_fields']['Rig']
#                     ).props('outlined dense').classes('w-full')
#                     rig_input.on('blur', lambda e: set_common_field(ui_state, 'Rig', rig_input.value))
                
#                 ui.separator()
                
#                 # Data Source
#                 with ui.column().classes('w-full gap-2'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('upload_file').classes('text-primary')
#                         ui.label('Data Source').classes('text-subtitle1 text-weight-medium')
                    
#                     ui.label('Upload Excel or add rows manually').classes('text-caption text-grey-7')
                    
#                     async def handle_upload(e: events.UploadEventArguments):
#                         try:
#                             content = e.content.read()
#                             temp_path = settings.BASE_DIR / 'temp_upload.xlsx'
#                             with open(temp_path, 'wb') as f:
#                                 f.write(content)
                            
#                             headers, data_rows = cos_generator.parse_excel_data(str(temp_path))
                            
#                             if data_rows:
#                                 ui_state['headers'] = headers
#                                 ui_state['data_rows'] = data_rows
#                                 update_data_table(data_table, ui_state['data_rows'])
#                                 row_count_label.text = f'{len(data_rows)} rows loaded'
#                                 ui.notify(f'Loaded {len(data_rows)} rows', type='positive')
#                             else:
#                                 ui.notify('No data found', type='warning')
                            
#                             temp_path.unlink(missing_ok=True)
#                         except Exception as ex:
#                             logger.error(f"Upload error: {ex}")
#                             ui.notify(f'Error: {str(ex)}', type='negative')
                    
#                     ui.upload(
#                         label='Upload Excel',
#                         on_upload=handle_upload,
#                         auto_upload=True
#                     ).props('accept=".xlsx,.xls" flat bordered').classes('w-full')
                    
#                     row_count_label = ui.label('0 rows loaded').classes('text-caption text-grey-7')
                
#                 ui.separator()
                
#                 # Output Options
#                 with ui.column().classes('w-full gap-2'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('output').classes('text-primary')
#                         ui.label('Output Options').classes('text-subtitle1 text-weight-medium')
                    
#                     output_pdf = ui.checkbox('Generate PDF', value=True).props('dense')
#                     output_word = ui.checkbox('Generate Word (.docx)', value=False).props('dense')
                    
#                     name_field = ui.select(
#                         label='Filename from field',
#                         options=['certNum', 'SerialNum', 'CustomerRefNum'],
#                         value='certNum'
#                     ).props('outlined dense').classes('w-full')
                
#                 ui.separator()
                
#                 # Status
#                 status_message = ui.label().classes('text-caption text-center')
                
#                 # Generate Button
#                 generate_btn = ui.button(
#                     'Generate Documents',
#                     icon='play_arrow',
#                     color='positive',
#                     on_click=lambda: asyncio.create_task(start_generation(
#                         ui_state, template_select.value,
#                         output_pdf.value, output_word.value,
#                         name_field.value, status_message, progress_bar
#                     ))
#                 ).props('no-caps').classes('w-full').style('height: 44px;')
                
#                 progress_bar = ui.linear_progress(value=0).classes('w-full')
#                 progress_bar.visible = False
        
#         # RIGHT: Data Table
#         with ui.card().classes('flex-1').style('min-height: 750px;'):
#             with ui.row().classes('w-full items-center justify-between p-4 bg-grey-1'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('table_chart').classes('text-h5 text-teal')
#                     ui.label('Certificate Data').classes('text-h6 text-weight-bold')
#                     ui.label('(per-document fields)').classes('text-caption text-grey-6')
                
#                 with ui.row().classes('gap-2'):
#                     ui.button('Add Row', icon='add', on_click=lambda: add_row(ui_state, data_table)).props('flat dense color=primary')
#                     ui.button('Clear All', icon='delete_sweep', on_click=lambda: clear_data(ui_state, data_table, row_count_label)).props('flat dense color=negative')
            
#             # Data table with horizontal scroll
#             with ui.scroll_area().classes('w-full').style('height: 600px;'):
#                 data_table = ui.column().classes('w-full')
#                 with data_table:
#                     ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
    
#     # Initialize template path
#     if templates:
#         ui_state['template_path'] = cos_generator.template_dir / templates[0]


# def set_common_field(ui_state: dict, field: str, value: str):
#     """Set a common field value"""
#     ui_state['common_fields'][field] = value


# def open_template_folder():
#     """Open templates folder"""
#     try:
#         folder = cos_generator.template_dir
#         folder.mkdir(parents=True, exist_ok=True)
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#         elif sys.platform == 'darwin':
#             subprocess.Popen(['open', str(folder)])
#         else:
#             subprocess.Popen(['xdg-open', str(folder)])
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# def update_data_table(container, data_rows: list):
#     """Update data table with rows"""
#     container.clear()
    
#     if not data_rows:
#         with container:
#             ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
#         return
    
#     # Column definitions: (label, width)
#     cols = [
#         ('#', 35),
#         ('Cert Number', 230),
#         ('Serial Number', 150),
#         ('RFID', 70),
#         ('Customer Ref', 100),
#         ('Buoy Rating', 90),
#         ('Zones', 150),
#         ('Issue Date', 135),
#         ('Next Inspect', 135),
#         ('', 45),
#     ]
    
#     with container:
#         # Header row
#         with ui.row().classes('gap-0 p-2 bg-grey-2 items-center flex-nowrap'):
#             for label, width in cols:
#                 ui.label(label).style(f'width: {width}px; min-width: {width}px;').classes('text-weight-bold text-caption px-1')
        
#         # Data rows
#         for idx, row in enumerate(data_rows):
#             create_data_row(idx, row, data_rows, container, cols)


# def create_data_row(idx: int, row: dict, data_rows: list, container, cols):
#     """Create a single data row"""
    
#     with ui.row().classes('gap-0 p-1 items-center flex-nowrap hover:bg-grey-1'):
#         # Row number
#         ui.label(str(idx + 1)).style(f'width: {cols[0][1]}px; min-width: {cols[0][1]}px;').classes('text-center text-grey-7 px-1')
        
#         # certNum
#         with ui.element('div').style(f'width: {cols[1][1]}px; min-width: {cols[1][1]}px; padding: 0 4px;'):
#             cert = ui.input(value=str(row.get('certNum', '') or '')).props('dense outlined').classes('w-full')
#             cert.on('blur', lambda e, i=idx, inp=cert: set_value(data_rows, i, 'certNum', inp.value))
        
#         # SerialNum
#         with ui.element('div').style(f'width: {cols[2][1]}px; min-width: {cols[2][1]}px; padding: 0 4px;'):
#             serial = ui.input(value=str(row.get('SerialNum', '') or '')).props('dense outlined').classes('w-full')
#             serial.on('blur', lambda e, i=idx, inp=serial: set_value(data_rows, i, 'SerialNum', inp.value))
        
#         # RFID
#         with ui.element('div').style(f'width: {cols[3][1]}px; min-width: {cols[3][1]}px; padding: 0 4px;'):
#             rfid = ui.input(value=str(row.get('RFID', '') or '')).props('dense outlined').classes('w-full')
#             rfid.on('blur', lambda e, i=idx, inp=rfid: set_value(data_rows, i, 'RFID', inp.value))
        
#         # CustomerRefNum
#         with ui.element('div').style(f'width: {cols[4][1]}px; min-width: {cols[4][1]}px; padding: 0 4px;'):
#             cust = ui.input(value=str(row.get('CustomerRefNum', '') or '')).props('dense outlined').classes('w-full')
#             cust.on('blur', lambda e, i=idx, inp=cust: set_value(data_rows, i, 'CustomerRefNum', inp.value))
        
#         # BuoyRating
#         with ui.element('div').style(f'width: {cols[5][1]}px; min-width: {cols[5][1]}px; padding: 0 4px;'):
#             buoy = ui.input(value=str(row.get('BuoyRating', '') or '')).props('dense outlined').classes('w-full')
#             buoy.on('blur', lambda e, i=idx, inp=buoy: set_value(data_rows, i, 'BuoyRating', inp.value))
        
#         # Zones
#         with ui.element('div').style(f'width: {cols[6][1]}px; min-width: {cols[6][1]}px; padding: 0 4px;'):
#             current_zones = row.get('Zones', '') or ''
#             if isinstance(current_zones, str):
#                 zone_list = [z.strip() for z in current_zones.split(',') if z.strip()]
#             else:
#                 zone_list = list(current_zones) if current_zones else []
            
#             zones = ui.select(
#                 options=['A', 'B', 'C', 'D', 'E'],
#                 value=zone_list,
#                 multiple=True
#             ).props('dense outlined use-chips options-dense').classes('w-full')
#             zones.on('update:model-value', lambda e, i=idx, sel=zones: set_value(
#                 data_rows, i, 'Zones', ', '.join(sorted(sel.value)) if sel.value else ''
#             ))
        
#         # IssueDate
#         with ui.element('div').style(f'width: {cols[7][1]}px; min-width: {cols[7][1]}px; padding: 0 4px;'):
#             issue_val = format_date_for_input(row.get('IssueDate', ''))
#             with ui.input(value=issue_val).props('dense outlined').classes('w-full') as issue:
#                 with ui.menu().props('no-parent-event') as menu:
#                     ui.date().bind_value(issue)
#                 with issue.add_slot('append'):
#                     ui.icon('event').on('click', menu.open).classes('cursor-pointer').style('font-size: 14px;')
#             issue.on('blur', lambda e, i=idx, inp=issue: set_value(data_rows, i, 'IssueDate', inp.value))
        
#         # NextInspectDate
#         with ui.element('div').style(f'width: {cols[8][1]}px; min-width: {cols[8][1]}px; padding: 0 4px;'):
#             next_val = format_date_for_input(row.get('NextInspectDate', ''))
#             with ui.input(value=next_val).props('dense outlined').classes('w-full') as next_inp:
#                 with ui.menu().props('no-parent-event') as menu2:
#                     ui.date().bind_value(next_inp)
#                 with next_inp.add_slot('append'):
#                     ui.icon('event').on('click', menu2.open).classes('cursor-pointer').style('font-size: 14px;')
#             next_inp.on('blur', lambda e, i=idx, inp=next_inp: set_value(data_rows, i, 'NextInspectDate', inp.value))
        
#         # Delete button
#         with ui.element('div').style(f'width: {cols[9][1]}px; min-width: {cols[9][1]}px; padding: 0 4px;'):
#             ui.button(icon='delete', on_click=lambda e, i=idx: delete_row(i, data_rows, container)).props('flat dense color=negative size=sm')


# def set_value(data_rows: list, idx: int, field: str, value):
#     """Set a value in data_rows"""
#     if 0 <= idx < len(data_rows):
#         data_rows[idx][field] = value


# def format_date_for_input(value) -> str:
#     """Format date for input field (YYYY-MM-DD)"""
#     if not value:
#         return ''
#     if isinstance(value, datetime):
#         return value.strftime('%Y-%m-%d')
#     if isinstance(value, str):
#         for fmt in ['%Y-%m-%d', '%d-%b-%y', '%d-%b-%Y']:
#             try:
#                 return datetime.strptime(value, fmt).strftime('%Y-%m-%d')
#             except:
#                 continue
#     return str(value) if value else ''


# def add_row(ui_state: dict, container):
#     """Add a new empty row"""
#     new_row = {
#         'certNum': '',
#         'SerialNum': '',
#         'RFID': '',
#         'CustomerRefNum': '',
#         'BuoyRating': '',
#         'Zones': '',
#         'IssueDate': datetime.now().strftime('%Y-%m-%d'),
#         'NextInspectDate': ''
#     }
#     ui_state['data_rows'].append(new_row)
#     update_data_table(container, ui_state['data_rows'])


# def delete_row(idx: int, data_rows: list, container):
#     """Delete a row"""
#     if 0 <= idx < len(data_rows):
#         data_rows.pop(idx)
#         update_data_table(container, data_rows)


# def clear_data(ui_state: dict, container, row_count_label):
#     """Clear all data"""
#     ui_state['data_rows'] = []
#     update_data_table(container, [])
#     row_count_label.text = '0 rows loaded'


# async def start_generation(ui_state, template_name, output_pdf, output_word, name_field, status_message, progress_bar):
#     """Start document generation"""
    
#     if not template_name or template_name == 'No templates found':
#         status_message.text = '⚠️ Please select a template'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not ui_state['data_rows']:
#         status_message.text = '⚠️ Please add data rows'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not output_pdf and not output_word:
#         status_message.text = '⚠️ Select at least one output format'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     template_path = cos_generator.template_dir / template_name
    
#     status_message.text = 'Generating...'
#     status_message.classes(replace='text-caption text-info text-center')
#     progress_bar.visible = True
#     progress_bar.value = 0
    
#     try:
#         # ⭐ Merge common fields with each row's data
#         common_fields = ui_state['common_fields']
#         merged_rows = []
#         for row in ui_state['data_rows']:
#             merged = {**common_fields, **row}  # Row data overrides common fields if same key
#             merged_rows.append(merged)
        
#         def run_generation():
#             def progress_cb(current, total, name):
#                 progress_bar.value = current / total
#                 status_message.text = f'Generating {current}/{total}'
            
#             return cos_generator.generate_bulk(
#                 template_path=str(template_path),
#                 data_rows=merged_rows,  # ⭐ Use merged data
#                 name_field=name_field,
#                 output_pdf=output_pdf,
#                 output_word=output_word,
#                 progress_callback=progress_cb
#             )
        
#         results = await asyncio.get_event_loop().run_in_executor(None, run_generation)
        
#         success_count = sum(1 for r in results if r['success'])
#         total = len(results)
        
#         if success_count == total:
#             status_message.text = f'✓ Generated {success_count} documents!'
#             status_message.classes(replace='text-caption text-positive text-center')
#             if os.name == 'nt':
#                 subprocess.Popen(f'explorer "{cos_generator.output_dir}"')
#         else:
#             status_message.text = f'⚠️ {success_count}/{total} successful'
#             status_message.classes(replace='text-caption text-warning text-center')
        
#     except Exception as e:
#         logger.error(f"Generation error: {e}")
#         status_message.text = f'✗ Error: {str(e)}'
#         status_message.classes(replace='text-caption text-negative text-center')
    
#     finally:
#         progress_bar.visible = False











# """
# COS Generator Page - Generate Certificate of Service documents
# """

# import json
# import asyncio
# import os
# import subprocess
# import sys
# from pathlib import Path
# from nicegui import ui, events
# from datetime import datetime
# from core.logger import logger
# from config.settings import settings
# from modules.cos.cos_generator import COSGenerator

# # Initialize generator
# cos_generator = COSGenerator()


# def create_cos_page():
#     """Create COS Generator page"""
    
#     # State
#     ui_state = {
#         'data_rows': [],
#         'headers': [],
#         'template_path': None,
#         'common_fields': {
#             'RiserType': '',
#             'Customer': '',
#             'ProjectNo': '',
#             'Rig': ''
#         }
#     }
    
#     # Header
#     with ui.header().classes('items-center justify-between shadow-md').style(
#         'background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); padding: 0.75rem 2rem;'
#     ):
#         with ui.row().classes('items-center gap-3'):
#             ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat dense').classes('text-white')
#             ui.icon('description').classes('text-2xl')
#             ui.label('COS Generator').classes('text-h6 text-weight-medium')
    
#     # Main container
#     with ui.row().classes('w-full p-6 gap-6').style('max-width: 1700px; margin: 0 auto;'):
        
#         # LEFT: Configuration Card (wider)
#         with ui.card().style('width: 380px; min-height: 710px;'):
#             with ui.row().classes('w-full items-center p-4 bg-grey-1'):
#                 ui.icon('settings').classes('text-h5 text-primary')
#                 ui.label('Configuration').classes('text-h6 text-weight-bold')
            
#             with ui.column().classes('w-full gap-0'):
                
#                 # Template Selection (collapsible)
#                 with ui.expansion('Word Template', icon='article').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         with ui.row().classes('w-full items-center gap-2'):
#                             templates = cos_generator.get_available_templates()
#                             template_select = ui.select(
#                                 label='Select template',
#                                 options=templates if templates else ['No templates found'],
#                                 value=templates[0] if templates else None
#                             ).props('outlined dense').classes('flex-1')
                            
#                             ui.button(
#                                 icon='folder_open',
#                                 on_click=lambda: open_template_folder()
#                             ).props('flat dense').tooltip('Open templates folder')
                
#                 # Common Fields (collapsible)
#                 with ui.expansion('Common Fields', icon='content_copy').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         ui.label('Applied to all documents').classes('text-caption text-grey-7')
                        
#                         # RiserType
#                         riser_input = ui.input(
#                             label='Riser Type',
#                             value=ui_state['common_fields']['RiserType']
#                         ).props('outlined dense').classes('w-full')
#                         riser_input.on('blur', lambda e: set_common_field(ui_state, 'RiserType', riser_input.value))
                        
#                         # Customer
#                         customer_input = ui.input(
#                             label='Customer',
#                             value=ui_state['common_fields']['Customer']
#                         ).props('outlined dense').classes('w-full')
#                         customer_input.on('blur', lambda e: set_common_field(ui_state, 'Customer', customer_input.value))
                        
#                         # ProjectNo
#                         project_input = ui.input(
#                             label='Project No',
#                             value=ui_state['common_fields']['ProjectNo']
#                         ).props('outlined dense').classes('w-full')
#                         project_input.on('blur', lambda e: set_common_field(ui_state, 'ProjectNo', project_input.value))
                        
#                         # Rig
#                         rig_input = ui.input(
#                             label='Rig',
#                             value=ui_state['common_fields']['Rig']
#                         ).props('outlined dense').classes('w-full')
#                         rig_input.on('blur', lambda e: set_common_field(ui_state, 'Rig', rig_input.value))
                
#                 # Data Source (collapsible)
#                 with ui.expansion('Data Source', icon='upload_file').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         ui.label('Upload Excel or add rows manually').classes('text-caption text-grey-7')
                        
#                         async def handle_upload(e: events.UploadEventArguments):
#                             try:
#                                 content = e.content.read()
#                                 temp_path = settings.BASE_DIR / 'temp_upload.xlsx'
#                                 with open(temp_path, 'wb') as f:
#                                     f.write(content)
                                
#                                 headers, data_rows = cos_generator.parse_excel_data(str(temp_path))
                                
#                                 if data_rows:
#                                     ui_state['headers'] = headers
#                                     ui_state['data_rows'] = data_rows
#                                     update_data_table(data_table, ui_state['data_rows'])
#                                     row_count_label.text = f'{len(data_rows)} rows loaded'
#                                     ui.notify(f'Loaded {len(data_rows)} rows', type='positive')
#                                 else:
#                                     ui.notify('No data found', type='warning')
                                
#                                 temp_path.unlink(missing_ok=True)
#                             except Exception as ex:
#                                 logger.error(f"Upload error: {ex}")
#                                 ui.notify(f'Error: {str(ex)}', type='negative')
                        
#                         ui.upload(
#                             label='Upload Excel',
#                             on_upload=handle_upload,
#                             auto_upload=True
#                         ).props('accept=".xlsx,.xls" flat bordered').classes('w-full')
                        
#                         row_count_label = ui.label('0 rows loaded').classes('text-caption text-grey-7')
                
#                 # Output Options (collapsible)
#                 with ui.expansion('Output Options', icon='output').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         with ui.row().classes('gap-4'):
#                             output_pdf = ui.checkbox('PDF', value=True).props('dense')
#                             output_word = ui.checkbox('Word (.docx)', value=False).props('dense')
                        
#                         name_field = ui.select(
#                             label='Filename from field',
#                             options=['certNum', 'SerialNum', 'CustomerRefNum'],
#                             value='certNum'
#                         ).props('outlined dense').classes('w-full')
                
#                 # Generate Section
#                 with ui.column().classes('w-full p-4 gap-2'):
#                     status_message = ui.label().classes('text-caption text-center')
                    
#                     generate_btn = ui.button(
#                         'Generate Documents',
#                         icon='play_arrow',
#                         color='positive',
#                         on_click=lambda: asyncio.create_task(start_generation(
#                             ui_state, template_select.value,
#                             output_pdf.value, output_word.value,
#                             name_field.value, status_message, progress_bar
#                         ))
#                     ).props('no-caps').classes('w-full').style('height: 44px;')
                    
#                     progress_bar = ui.linear_progress(value=0).classes('w-full')
#                     progress_bar.visible = False
        
#         # RIGHT: Data Table (narrower)
#         with ui.card().classes('flex-1').style('min-height: 710px; max-width: 1400px;'):
#             with ui.row().classes('w-full items-center justify-between p-4 bg-grey-1'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('table_chart').classes('text-h5 text-teal')
#                     ui.label('Certificate Data').classes('text-h6 text-weight-bold')
#                     ui.label('(per-document fields)').classes('text-caption text-grey-6')
                
#                 with ui.row().classes('gap-2'):
#                     ui.button('Add Row', icon='add', on_click=lambda: add_row(ui_state, data_table)).props('flat dense color=primary')
#                     ui.button('Clear All', icon='delete_sweep', on_click=lambda: clear_data(ui_state, data_table, row_count_label)).props('flat dense color=negative')
            
#             # Data table with horizontal scroll
#             with ui.scroll_area().classes('w-full').style('height: 600px;'):
#                 data_table = ui.column().classes('w-full')
#                 with data_table:
#                     ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
    
#     # Initialize template path
#     if templates:
#         ui_state['template_path'] = cos_generator.template_dir / templates[0]


# def set_common_field(ui_state: dict, field: str, value: str):
#     """Set a common field value"""
#     ui_state['common_fields'][field] = value


# def open_template_folder():
#     """Open templates folder"""
#     try:
#         folder = cos_generator.template_dir
#         folder.mkdir(parents=True, exist_ok=True)
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#         elif sys.platform == 'darwin':
#             subprocess.Popen(['open', str(folder)])
#         else:
#             subprocess.Popen(['xdg-open', str(folder)])
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# def update_data_table(container, data_rows: list):
#     """Update data table with rows"""
#     container.clear()
    
#     if not data_rows:
#         with container:
#             ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
#         return
    
#     # Column definitions: (label, width)
#     cols = [
#         ('#', 20),
#         ('Cert Number', 210),
#         ('Serial Number', 160),
#         ('RFID', 60),
#         ('Customer Ref', 90),
#         ('Buoy Rating', 80),
#         ('Zones', 200),
#         ('Issue Date', 140),
#         ('Next Inspect', 140),
#         ('', 40),
#     ]
    
#     with container:
#         # Header row
#         with ui.row().classes('gap-0 p-2 bg-grey-2 items-center flex-nowrap'):
#             for label, width in cols:
#                 ui.label(label).style(f'width: {width}px; min-width: {width}px;').classes('text-weight-bold text-caption px-1')
        
#         # Data rows
#         for idx, row in enumerate(data_rows):
#             create_data_row(idx, row, data_rows, container, cols)


# def create_data_row(idx: int, row: dict, data_rows: list, container, cols):
#     """Create a single data row"""
    
#     with ui.row().classes('gap-0 p-1 items-center flex-nowrap hover:bg-grey-1'):
#         # Row number
#         ui.label(str(idx + 1)).style(f'width: {cols[0][1]}px; min-width: {cols[0][1]}px;').classes('text-center text-grey-7 px-1')
        
#         # certNum
#         with ui.element('div').style(f'width: {cols[1][1]}px; min-width: {cols[1][1]}px; padding: 0 2px;'):
#             cert = ui.input(value=str(row.get('certNum', '') or '')).props('dense outlined').classes('w-full')
#             cert.on('blur', lambda e, i=idx, inp=cert: set_value(data_rows, i, 'certNum', inp.value))
        
#         # SerialNum
#         with ui.element('div').style(f'width: {cols[2][1]}px; min-width: {cols[2][1]}px; padding: 0 2px;'):
#             serial = ui.input(value=str(row.get('SerialNum', '') or '')).props('dense outlined').classes('w-full')
#             serial.on('blur', lambda e, i=idx, inp=serial: set_value(data_rows, i, 'SerialNum', inp.value))
        
#         # RFID
#         with ui.element('div').style(f'width: {cols[3][1]}px; min-width: {cols[3][1]}px; padding: 0 2px;'):
#             rfid = ui.input(value=str(row.get('RFID', '') or '')).props('dense outlined').classes('w-full')
#             rfid.on('blur', lambda e, i=idx, inp=rfid: set_value(data_rows, i, 'RFID', inp.value))
        
#         # CustomerRefNum
#         with ui.element('div').style(f'width: {cols[4][1]}px; min-width: {cols[4][1]}px; padding: 0 2px;'):
#             cust = ui.input(value=str(row.get('CustomerRefNum', '') or '')).props('dense outlined').classes('w-full')
#             cust.on('blur', lambda e, i=idx, inp=cust: set_value(data_rows, i, 'CustomerRefNum', inp.value))
        
#         # BuoyRating
#         with ui.element('div').style(f'width: {cols[5][1]}px; min-width: {cols[5][1]}px; padding: 0 2px;'):
#             buoy = ui.input(value=str(row.get('BuoyRating', '') or '')).props('dense outlined').classes('w-full')
#             buoy.on('blur', lambda e, i=idx, inp=buoy: set_value(data_rows, i, 'BuoyRating', inp.value))
        
#         # Zones
#         with ui.element('div').style(f'width: {cols[6][1]}px; min-width: {cols[6][1]}px; padding: 0 2px;'):
#             current_zones = row.get('Zones', '') or ''
#             if isinstance(current_zones, str):
#                 zone_list = [z.strip() for z in current_zones.split(',') if z.strip()]
#             else:
#                 zone_list = list(current_zones) if current_zones else []
            
#             zones = ui.select(
#                 options=['A', 'B', 'C', 'D', 'E'],
#                 value=zone_list,
#                 multiple=True
#             ).props('dense outlined use-chips options-dense').classes('w-full')
#             zones.on('update:model-value', lambda e, i=idx, sel=zones: set_value(
#                 data_rows, i, 'Zones', ', '.join(sorted(sel.value)) if sel.value else ''
#             ))
        
#         # IssueDate
#         with ui.element('div').style(f'width: {cols[7][1]}px; min-width: {cols[7][1]}px; padding: 0 2px;'):
#             issue_val = format_date_for_input(row.get('IssueDate', ''))
#             with ui.input(value=issue_val).props('dense outlined').classes('w-full') as issue:
#                 with ui.menu().props('no-parent-event') as menu:
#                     ui.date().bind_value(issue)
#                 with issue.add_slot('append'):
#                     ui.icon('event').on('click', menu.open).classes('cursor-pointer').style('font-size: 14px;')
#             issue.on('blur', lambda e, i=idx, inp=issue: set_value(data_rows, i, 'IssueDate', inp.value))
        
#         # NextInspectDate
#         with ui.element('div').style(f'width: {cols[8][1]}px; min-width: {cols[8][1]}px; padding: 0 2px;'):
#             next_val = format_date_for_input(row.get('NextInspectDate', ''))
#             with ui.input(value=next_val).props('dense outlined').classes('w-full') as next_inp:
#                 with ui.menu().props('no-parent-event') as menu2:
#                     ui.date().bind_value(next_inp)
#                 with next_inp.add_slot('append'):
#                     ui.icon('event').on('click', menu2.open).classes('cursor-pointer').style('font-size: 14px;')
#             next_inp.on('blur', lambda e, i=idx, inp=next_inp: set_value(data_rows, i, 'NextInspectDate', inp.value))
        
#         # Delete button
#         with ui.element('div').style(f'width: {cols[9][1]}px; min-width: {cols[9][1]}px; padding: 0 2px;'):
#             ui.button(icon='delete', on_click=lambda e, i=idx: delete_row(i, data_rows, container)).props('flat dense color=negative size=sm')


# def set_value(data_rows: list, idx: int, field: str, value):
#     """Set a value in data_rows"""
#     if 0 <= idx < len(data_rows):
#         data_rows[idx][field] = value


# def format_date_for_input(value) -> str:
#     """Format date for input field (YYYY-MM-DD)"""
#     if not value:
#         return ''
#     if isinstance(value, datetime):
#         return value.strftime('%Y-%m-%d')
#     if isinstance(value, str):
#         for fmt in ['%Y-%m-%d', '%d-%b-%y', '%d-%b-%Y']:
#             try:
#                 return datetime.strptime(value, fmt).strftime('%Y-%m-%d')
#             except:
#                 continue
#     return str(value) if value else ''


# def add_row(ui_state: dict, container):
#     """Add a new empty row"""
#     new_row = {
#         'certNum': '',
#         'SerialNum': '',
#         'RFID': '',
#         'CustomerRefNum': '',
#         'BuoyRating': '',
#         'Zones': '',
#         'IssueDate': datetime.now().strftime('%Y-%m-%d'),
#         'NextInspectDate': ''
#     }
#     ui_state['data_rows'].append(new_row)
#     update_data_table(container, ui_state['data_rows'])


# def delete_row(idx: int, data_rows: list, container):
#     """Delete a row"""
#     if 0 <= idx < len(data_rows):
#         data_rows.pop(idx)
#         update_data_table(container, data_rows)


# def clear_data(ui_state: dict, container, row_count_label):
#     """Clear all data"""
#     ui_state['data_rows'] = []
#     update_data_table(container, [])
#     row_count_label.text = '0 rows loaded'


# async def start_generation(ui_state, template_name, output_pdf, output_word, name_field, status_message, progress_bar):
#     """Start document generation"""
    
#     if not template_name or template_name == 'No templates found':
#         status_message.text = '⚠️ Please select a template'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not ui_state['data_rows']:
#         status_message.text = '⚠️ Please add data rows'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not output_pdf and not output_word:
#         status_message.text = '⚠️ Select at least one output format'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     template_path = cos_generator.template_dir / template_name
    
#     status_message.text = 'Generating...'
#     status_message.classes(replace='text-caption text-info text-center')
#     progress_bar.visible = True
#     progress_bar.value = 0
    
#     try:
#         # Merge common fields with each row's data
#         common_fields = ui_state['common_fields']
#         merged_rows = []
#         for row in ui_state['data_rows']:
#             merged = {**common_fields, **row}
#             merged_rows.append(merged)
        
#         def run_generation():
#             def progress_cb(current, total, name):
#                 progress_bar.value = current / total
#                 status_message.text = f'Generating {current}/{total}'
            
#             return cos_generator.generate_bulk(
#                 template_path=str(template_path),
#                 data_rows=merged_rows,
#                 name_field=name_field,
#                 output_pdf=output_pdf,
#                 output_word=output_word,
#                 progress_callback=progress_cb
#             )
        
#         results = await asyncio.get_event_loop().run_in_executor(None, run_generation)
        
#         success_count = sum(1 for r in results if r['success'])
#         total = len(results)
        
#         if success_count == total:
#             status_message.text = f'✓ Generated {success_count} documents!'
#             status_message.classes(replace='text-caption text-positive text-center')
#             if os.name == 'nt':
#                 subprocess.Popen(f'explorer "{cos_generator.output_dir}"')
#         else:
#             status_message.text = f'⚠️ {success_count}/{total} successful'
#             status_message.classes(replace='text-caption text-warning text-center')
        
#     except Exception as e:
#         logger.error(f"Generation error: {e}")
#         status_message.text = f'✗ Error: {str(e)}'
#         status_message.classes(replace='text-caption text-negative text-center')
    
#     finally:
#         progress_bar.visible = False











# """
# COS Generator Page - Generate Certificate of Service documents
# """

# import json
# import asyncio
# import os
# import subprocess
# import sys
# from pathlib import Path
# from nicegui import ui, events
# from datetime import datetime
# from core.logger import logger
# from config.settings import settings
# from modules.cos.cos_generator import COSGenerator
# from modules.cos.cos_uploader import COSUploader  # New uploader module

# # Initialize generator
# cos_generator = COSGenerator()


# def create_cos_page():
#     """Create COS Generator page"""
    
#     # State
#     ui_state = {
#         'data_rows': [],
#         'headers': [],
#         'template_path': None,
#         'common_fields': {
#             'RiserType': '',
#             'Customer': '',
#             'ProjectNo': '',
#             'Rig': ''
#         },
#         'generated_files': [],  # Track generated PDFs
#         'upload_credentials': {
#             'username': '',
#             'password': '',
#             'site_id': '',
#             'issued_by': 'Drew Freeman'
#         }
#     }
    
#     # Add responsive CSS
#     ui.add_head_html('''
#     <style>
#         .config-card { width: 380px; min-width: 380px; min-height: 700px; }
#         .table-card { flex: 1; min-height: 700px; min-width: 600px; }
#         .results-card { width: 350px; min-width: 350px; min-height: 700px; }
        
#         @media (min-width: 1920px) {
#             .main-container { max-width: 95vw !important; }
#             .table-card { min-width: 800px; }
#         }
#         @media (min-width: 2560px) {
#             .main-container { max-width: 90vw !important; }
#             .config-card { width: 420px; min-width: 420px; }
#             .results-card { width: 400px; min-width: 400px; }
#         }
        
#         .pdf-preview-item {
#             transition: all 0.2s;
#             border: 1px solid #e0e0e0;
#             border-radius: 8px;
#         }
#         .pdf-preview-item:hover {
#             border-color: #1976d2;
#             background: #f5f5f5;
#         }
#         .upload-status-success { color: #4caf50; }
#         .upload-status-failed { color: #f44336; }
#         .upload-status-pending { color: #ff9800; }
#     </style>
#     ''')
    
#     # Header
#     with ui.header().classes('items-center justify-between shadow-md').style(
#         'background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); padding: 0.75rem 2rem;'
#     ):
#         with ui.row().classes('items-center gap-3'):
#             ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat dense').classes('text-white')
#             ui.icon('description').classes('text-2xl')
#             ui.label('COS Generator').classes('text-h6 text-weight-medium')
    
#     # Main container - 3 columns
#     with ui.row().classes('w-full p-6 gap-4 main-container').style('max-width: 1800px; margin: 0 auto;'):
        
#         # LEFT: Configuration Card
#         with ui.card().classes('config-card'):
#             with ui.row().classes('w-full items-center p-4 bg-grey-1'):
#                 ui.icon('settings').classes('text-h5 text-primary')
#                 ui.label('Configuration').classes('text-h6 text-weight-bold')
            
#             with ui.column().classes('w-full gap-0'):
                
#                 # Template Selection
#                 with ui.expansion('Word Template', icon='article').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         with ui.row().classes('w-full items-center gap-2'):
#                             templates = cos_generator.get_available_templates()
#                             template_select = ui.select(
#                                 label='Select template',
#                                 options=templates if templates else ['No templates found'],
#                                 value=templates[0] if templates else None
#                             ).props('outlined dense').classes('flex-1')
                            
#                             ui.button(icon='folder_open', on_click=lambda: open_template_folder()).props('flat dense').tooltip('Open templates folder')
                
#                 # Common Fields
#                 with ui.expansion('Common Fields', icon='content_copy').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         ui.label('Applied to all documents').classes('text-caption text-grey-7')
                        
#                         riser_input = ui.input(label='Riser Type', value=ui_state['common_fields']['RiserType']).props('outlined dense').classes('w-full')
#                         riser_input.on('blur', lambda e: set_common_field(ui_state, 'RiserType', riser_input.value))
                        
#                         customer_input = ui.input(label='Customer', value=ui_state['common_fields']['Customer']).props('outlined dense').classes('w-full')
#                         customer_input.on('blur', lambda e: set_common_field(ui_state, 'Customer', customer_input.value))
                        
#                         project_input = ui.input(label='Project No', value=ui_state['common_fields']['ProjectNo']).props('outlined dense').classes('w-full')
#                         project_input.on('blur', lambda e: set_common_field(ui_state, 'ProjectNo', project_input.value))
                        
#                         rig_input = ui.input(label='Rig', value=ui_state['common_fields']['Rig']).props('outlined dense').classes('w-full')
#                         rig_input.on('blur', lambda e: set_common_field(ui_state, 'Rig', rig_input.value))
                
#                 # Data Source
#                 with ui.expansion('Data Source', icon='upload_file').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         ui.label('Upload Excel or add rows manually').classes('text-caption text-grey-7')
                        
#                         async def handle_upload(e: events.UploadEventArguments):
#                             try:
#                                 content = e.content.read()
#                                 temp_path = settings.BASE_DIR / 'temp_upload.xlsx'
#                                 with open(temp_path, 'wb') as f:
#                                     f.write(content)
                                
#                                 headers, data_rows = cos_generator.parse_excel_data(str(temp_path))
                                
#                                 if data_rows:
#                                     ui_state['headers'] = headers
#                                     ui_state['data_rows'] = data_rows
#                                     update_data_table(data_table, ui_state['data_rows'])
#                                     row_count_label.text = f'{len(data_rows)} rows loaded'
#                                     ui.notify(f'Loaded {len(data_rows)} rows', type='positive')
#                                 else:
#                                     ui.notify('No data found', type='warning')
                                
#                                 temp_path.unlink(missing_ok=True)
#                             except Exception as ex:
#                                 logger.error(f"Upload error: {ex}")
#                                 ui.notify(f'Error: {str(ex)}', type='negative')
                        
#                         ui.upload(label='Upload Excel', on_upload=handle_upload, auto_upload=True).props('accept=".xlsx,.xls" flat bordered').classes('w-full')
#                         row_count_label = ui.label('0 rows loaded').classes('text-caption text-grey-7')
                
#                 # Output Options
#                 with ui.expansion('Output Options', icon='output').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         with ui.row().classes('gap-4'):
#                             output_pdf = ui.checkbox('PDF', value=True).props('dense')
#                             output_word = ui.checkbox('Word (.docx)', value=False).props('dense')
                        
#                         name_field = ui.select(
#                             label='Filename from field',
#                             options=['certNum', 'SerialNum', 'CustomerRefNum'],
#                             value='certNum'
#                         ).props('outlined dense').classes('w-full')
                
#                 # Upload to Merit
#                 with ui.expansion('Upload to Merit', icon='cloud_upload').classes('w-full').props('dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         ui.label('Credentials for Merit system').classes('text-caption text-grey-7')
                        
#                         merit_user = ui.input(label='Username/Email').props('outlined dense').classes('w-full')
#                         merit_user.on('blur', lambda e: set_upload_cred(ui_state, 'username', merit_user.value))
                        
#                         merit_pass = ui.input(label='Password').props('outlined dense type=password').classes('w-full')
#                         merit_pass.on('blur', lambda e: set_upload_cred(ui_state, 'password', merit_pass.value))
                        
#                         merit_site = ui.input(label='Site ID').props('outlined dense').classes('w-full')
#                         merit_site.on('blur', lambda e: set_upload_cred(ui_state, 'site_id', merit_site.value))
                        
#                         merit_issued_by = ui.input(label='Issued By', value='Drew Freeman').props('outlined dense').classes('w-full')
#                         merit_issued_by.on('blur', lambda e: set_upload_cred(ui_state, 'issued_by', merit_issued_by.value))
                
#                 # Generate Section
#                 with ui.column().classes('w-full p-4 gap-2'):
#                     status_message = ui.label().classes('text-caption text-center')
                    
#                     generate_btn = ui.button(
#                         'Generate Documents',
#                         icon='play_arrow',
#                         color='positive',
#                         on_click=lambda: asyncio.create_task(start_generation(
#                             ui_state, template_select.value,
#                             output_pdf.value, output_word.value,
#                             name_field.value, status_message, progress_bar,
#                             results_container, results_card
#                         ))
#                     ).props('no-caps').classes('w-full').style('height: 44px;')
                    
#                     progress_bar = ui.linear_progress(value=0).classes('w-full')
#                     progress_bar.visible = False
        
#         # MIDDLE: Data Table
#         with ui.card().classes('table-card'):
#             with ui.row().classes('w-full items-center justify-between p-4 bg-grey-1'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('table_chart').classes('text-h5 text-teal')
#                     ui.label('Certificate Data').classes('text-h6 text-weight-bold')
#                     ui.label('(per-document fields)').classes('text-caption text-grey-6')
                
#                 with ui.row().classes('gap-2'):
#                     ui.button('Add Row', icon='add', on_click=lambda: add_row(ui_state, data_table)).props('flat dense color=primary')
#                     ui.button('Clear All', icon='delete_sweep', on_click=lambda: clear_data(ui_state, data_table, row_count_label)).props('flat dense color=negative')
            
#             with ui.scroll_area().classes('w-full').style('height: calc(100vh - 250px); min-height: 500px;'):
#                 data_table = ui.column().classes('w-full')
#                 with data_table:
#                     ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
        
#         # RIGHT: Results & Preview Card
#         with ui.card().classes('results-card') as results_card:
#             results_card.visible = False
            
#             with ui.row().classes('w-full items-center justify-between p-4 bg-grey-1'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('folder_open').classes('text-h5 text-orange')
#                     ui.label('Generated Files').classes('text-h6 text-weight-bold')
                
#                 with ui.row().classes('gap-1'):
#                     ui.button(icon='folder', on_click=lambda: open_output_folder()).props('flat dense').tooltip('Open folder')
#                     upload_all_btn = ui.button(icon='cloud_upload', on_click=lambda: asyncio.create_task(
#                         upload_all_to_merit(ui_state, results_container, upload_status)
#                     )).props('flat dense color=primary').tooltip('Upload all to Merit')
            
#             upload_status = ui.label().classes('text-caption text-center px-4')
            
#             with ui.scroll_area().classes('w-full').style('height: calc(100vh - 300px); min-height: 450px;'):
#                 results_container = ui.column().classes('w-full p-2 gap-2')
    
#     # Initialize template path
#     if templates:
#         ui_state['template_path'] = cos_generator.template_dir / templates[0]


# def set_common_field(ui_state: dict, field: str, value: str):
#     ui_state['common_fields'][field] = value


# def set_upload_cred(ui_state: dict, field: str, value: str):
#     ui_state['upload_credentials'][field] = value


# def open_template_folder():
#     try:
#         folder = cos_generator.template_dir
#         folder.mkdir(parents=True, exist_ok=True)
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# def open_output_folder():
#     try:
#         folder = cos_generator.output_dir
#         folder.mkdir(parents=True, exist_ok=True)
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# def update_data_table(container, data_rows: list):
#     """Update data table with rows"""
#     container.clear()
    
#     if not data_rows:
#         with container:
#             ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
#         return
    
#     cols = [
#         ('#', 30), ('Cert Number', 200), ('Serial Number', 130), ('RFID', 60),
#         ('Customer Ref', 90), ('Buoy Rating', 80), ('Zones', 130),
#         ('Issue Date', 115), ('Next Inspect', 115), ('', 40),
#     ]
    
#     total_width = sum(w for _, w in cols)
    
#     with container:
#         with ui.row().classes('gap-0 p-2 bg-grey-2 items-center flex-nowrap').style(f'min-width: {total_width + 100}px;'):
#             for label, width in cols:
#                 ui.label(label).style(f'width: {width}px; min-width: {width}px; flex-shrink: 0;').classes('text-weight-bold text-caption px-1')
        
#         for idx, row in enumerate(data_rows):
#             create_data_row(idx, row, data_rows, container, cols, total_width)


# def create_data_row(idx: int, row: dict, data_rows: list, container, cols, total_width: int):
#     """Create a single data row"""
#     with ui.row().classes('gap-0 p-1 items-center flex-nowrap hover:bg-grey-1').style(f'min-width: {total_width + 100}px;'):
#         with ui.element('div').style(f'width: {cols[0][1]}px; min-width: {cols[0][1]}px; flex-shrink: 0;'):
#             ui.label(str(idx + 1)).classes('text-center text-grey-7 px-1')
        
#         # certNum
#         with ui.element('div').style(f'width: {cols[1][1]}px; min-width: {cols[1][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             cert = ui.input(value=str(row.get('certNum', '') or '')).props('dense outlined').classes('w-full')
#             cert.on('blur', lambda e, i=idx, inp=cert: set_value(data_rows, i, 'certNum', inp.value))
        
#         # SerialNum
#         with ui.element('div').style(f'width: {cols[2][1]}px; min-width: {cols[2][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             serial = ui.input(value=str(row.get('SerialNum', '') or '')).props('dense outlined').classes('w-full')
#             serial.on('blur', lambda e, i=idx, inp=serial: set_value(data_rows, i, 'SerialNum', inp.value))
        
#         # RFID
#         with ui.element('div').style(f'width: {cols[3][1]}px; min-width: {cols[3][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             rfid = ui.input(value=str(row.get('RFID', '') or '')).props('dense outlined').classes('w-full')
#             rfid.on('blur', lambda e, i=idx, inp=rfid: set_value(data_rows, i, 'RFID', inp.value))
        
#         # CustomerRefNum
#         with ui.element('div').style(f'width: {cols[4][1]}px; min-width: {cols[4][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             cust = ui.input(value=str(row.get('CustomerRefNum', '') or '')).props('dense outlined').classes('w-full')
#             cust.on('blur', lambda e, i=idx, inp=cust: set_value(data_rows, i, 'CustomerRefNum', inp.value))
        
#         # BuoyRating
#         with ui.element('div').style(f'width: {cols[5][1]}px; min-width: {cols[5][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             buoy = ui.input(value=str(row.get('BuoyRating', '') or '')).props('dense outlined').classes('w-full')
#             buoy.on('blur', lambda e, i=idx, inp=buoy: set_value(data_rows, i, 'BuoyRating', inp.value))
        
#         # Zones
#         with ui.element('div').style(f'width: {cols[6][1]}px; min-width: {cols[6][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             current_zones = row.get('Zones', '') or ''
#             zone_list = [z.strip() for z in current_zones.split(',') if z.strip()] if isinstance(current_zones, str) else list(current_zones) if current_zones else []
#             zones = ui.select(options=['A', 'B', 'C', 'D', 'E'], value=zone_list, multiple=True).props('dense outlined use-chips options-dense').classes('w-full')
#             zones.on('update:model-value', lambda e, i=idx, sel=zones: set_value(data_rows, i, 'Zones', ', '.join(sorted(sel.value)) if sel.value else ''))
        
#         # IssueDate
#         with ui.element('div').style(f'width: {cols[7][1]}px; min-width: {cols[7][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             issue_val = format_date_for_input(row.get('IssueDate', ''))
#             with ui.input(value=issue_val).props('dense outlined').classes('w-full') as issue:
#                 with ui.menu().props('no-parent-event') as menu:
#                     ui.date().bind_value(issue)
#                 with issue.add_slot('append'):
#                     ui.icon('event').on('click', menu.open).classes('cursor-pointer').style('font-size: 14px;')
#             issue.on('blur', lambda e, i=idx, inp=issue: set_value(data_rows, i, 'IssueDate', inp.value))
        
#         # NextInspectDate
#         with ui.element('div').style(f'width: {cols[8][1]}px; min-width: {cols[8][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             next_val = format_date_for_input(row.get('NextInspectDate', ''))
#             with ui.input(value=next_val).props('dense outlined').classes('w-full') as next_inp:
#                 with ui.menu().props('no-parent-event') as menu2:
#                     ui.date().bind_value(next_inp)
#                 with next_inp.add_slot('append'):
#                     ui.icon('event').on('click', menu2.open).classes('cursor-pointer').style('font-size: 14px;')
#             next_inp.on('blur', lambda e, i=idx, inp=next_inp: set_value(data_rows, i, 'NextInspectDate', inp.value))
        
#         # Delete
#         with ui.element('div').style(f'width: {cols[9][1]}px; min-width: {cols[9][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             ui.button(icon='delete', on_click=lambda e, i=idx: delete_row(i, data_rows, container)).props('flat dense color=negative size=sm')


# def set_value(data_rows: list, idx: int, field: str, value):
#     if 0 <= idx < len(data_rows):
#         data_rows[idx][field] = value


# def format_date_for_input(value) -> str:
#     if not value:
#         return ''
#     if isinstance(value, datetime):
#         return value.strftime('%Y-%m-%d')
#     if isinstance(value, str):
#         for fmt in ['%Y-%m-%d', '%d-%b-%y', '%d-%b-%Y']:
#             try:
#                 return datetime.strptime(value, fmt).strftime('%Y-%m-%d')
#             except:
#                 continue
#     return str(value) if value else ''


# def add_row(ui_state: dict, container):
#     new_row = {
#         'certNum': '', 'SerialNum': '', 'RFID': '', 'CustomerRefNum': '',
#         'BuoyRating': '', 'Zones': '', 'IssueDate': datetime.now().strftime('%Y-%m-%d'), 'NextInspectDate': ''
#     }
#     ui_state['data_rows'].append(new_row)
#     update_data_table(container, ui_state['data_rows'])


# def delete_row(idx: int, data_rows: list, container):
#     if 0 <= idx < len(data_rows):
#         data_rows.pop(idx)
#         update_data_table(container, data_rows)


# def clear_data(ui_state: dict, container, row_count_label):
#     ui_state['data_rows'] = []
#     update_data_table(container, [])
#     row_count_label.text = '0 rows loaded'


# def update_results_panel(container, generated_files: list, ui_state: dict):
#     """Update the results panel with generated files"""
#     container.clear()
    
#     if not generated_files:
#         with container:
#             ui.label('No files generated yet').classes('text-center text-grey-6 py-4')
#         return
    
#     with container:
#         for file_info in generated_files:
#             with ui.card().classes('w-full pdf-preview-item p-2'):
#                 with ui.row().classes('w-full items-center justify-between'):
#                     with ui.column().classes('flex-1 gap-0'):
#                         # File name
#                         ui.label(file_info['name']).classes('text-subtitle2 text-weight-medium')
                        
#                         # Serial number for reference
#                         if file_info.get('serial'):
#                             ui.label(f"Serial: {file_info['serial']}").classes('text-caption text-grey-7')
                        
#                         # Upload status
#                         status = file_info.get('upload_status', 'pending')
#                         status_class = f'upload-status-{status}'
#                         status_icon = {'pending': 'schedule', 'success': 'check_circle', 'failed': 'error'}.get(status, 'schedule')
                        
#                         with ui.row().classes('items-center gap-1'):
#                             ui.icon(status_icon).classes(f'text-sm {status_class}')
#                             ui.label(status.capitalize()).classes(f'text-caption {status_class}')
                    
#                     # Action buttons
#                     with ui.row().classes('gap-1'):
#                         # Preview button
#                         ui.button(
#                             icon='visibility',
#                             on_click=lambda f=file_info['path']: preview_pdf(f)
#                         ).props('flat dense size=sm').tooltip('Preview PDF')
                        
#                         # Open file
#                         ui.button(
#                             icon='open_in_new',
#                             on_click=lambda f=file_info['path']: open_file(f)
#                         ).props('flat dense size=sm').tooltip('Open file')


# def preview_pdf(file_path: str):
#     """Open PDF preview dialog"""
#     with ui.dialog() as dialog, ui.card().style('width: 900px; max-width: 95vw; height: 85vh;'):
#         with ui.row().classes('w-full items-center justify-between p-2 bg-grey-1'):
#             ui.label(Path(file_path).name).classes('text-subtitle1 text-weight-medium')
#             ui.button(icon='close', on_click=dialog.close).props('flat dense')
        
#         # PDF viewer using iframe
#         file_url = f'file:///{file_path.replace(chr(92), "/")}'
        
#         # Use object tag for PDF embedding
#         ui.html(f'''
#             <iframe 
#                 src="{file_url}" 
#                 style="width: 100%; height: calc(85vh - 60px); border: none;"
#                 type="application/pdf">
#             </iframe>
#         ''').classes('w-full')
    
#     dialog.open()


# def open_file(file_path: str):
#     """Open file with default application"""
#     try:
#         if os.name == 'nt':
#             os.startfile(file_path)
#         elif sys.platform == 'darwin':
#             subprocess.Popen(['open', file_path])
#         else:
#             subprocess.Popen(['xdg-open', file_path])
#     except Exception as e:
#         logger.error(f"Error opening file: {e}")
#         ui.notify(f'Error opening file: {e}', type='negative')


# async def start_generation(ui_state, template_name, output_pdf, output_word, name_field, status_message, progress_bar, results_container, results_card):
#     """Start document generation"""
    
#     if not template_name or template_name == 'No templates found':
#         status_message.text = '⚠️ Please select a template'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not ui_state['data_rows']:
#         status_message.text = '⚠️ Please add data rows'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not output_pdf and not output_word:
#         status_message.text = '⚠️ Select at least one output format'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     template_path = cos_generator.template_dir / template_name
    
#     status_message.text = 'Generating...'
#     status_message.classes(replace='text-caption text-info text-center')
#     progress_bar.visible = True
#     progress_bar.value = 0
    
#     # Clear previous results
#     ui_state['generated_files'] = []
    
#     try:
#         common_fields = ui_state['common_fields']
#         merged_rows = [{**common_fields, **row} for row in ui_state['data_rows']]
        
#         def run_generation():
#             def progress_cb(current, total, name):
#                 progress_bar.value = current / total
#                 status_message.text = f'Generating {current}/{total}'
            
#             return cos_generator.generate_bulk(
#                 template_path=str(template_path),
#                 data_rows=merged_rows,
#                 name_field=name_field,
#                 output_pdf=output_pdf,
#                 output_word=output_word,
#                 progress_callback=progress_cb
#             )
        
#         results = await asyncio.get_event_loop().run_in_executor(None, run_generation)
        
#         success_count = sum(1 for r in results if r['success'])
#         total = len(results)
        
#         # Build generated files list for results panel
#         for i, result in enumerate(results):
#             row_data = ui_state['data_rows'][i] if i < len(ui_state['data_rows']) else {}
            
#             if result.get('pdf'):
#                 ui_state['generated_files'].append({
#                     'name': Path(result['pdf']).name,
#                     'path': result['pdf'],
#                     'type': 'pdf',
#                     'serial': row_data.get('SerialNum', ''),
#                     'cert_num': row_data.get('certNum', ''),
#                     'issue_date': row_data.get('IssueDate', ''),
#                     'expiry_date': row_data.get('NextInspectDate', ''),
#                     'upload_status': 'pending',
#                     'row_data': row_data
#                 })
            
#             if result.get('word'):
#                 ui_state['generated_files'].append({
#                     'name': Path(result['word']).name,
#                     'path': result['word'],
#                     'type': 'word',
#                     'serial': row_data.get('SerialNum', ''),
#                     'upload_status': 'pending',
#                     'row_data': row_data
#                 })
        
#         # Update results panel
#         update_results_panel(results_container, ui_state['generated_files'], ui_state)
#         results_card.visible = True
        
#         if success_count == total:
#             status_message.text = f'✓ Generated {success_count} documents!'
#             status_message.classes(replace='text-caption text-positive text-center')
#         else:
#             status_message.text = f'⚠️ {success_count}/{total} successful'
#             status_message.classes(replace='text-caption text-warning text-center')
        
#     except Exception as e:
#         logger.error(f"Generation error: {e}")
#         status_message.text = f'✗ Error: {str(e)}'
#         status_message.classes(replace='text-caption text-negative text-center')
    
#     finally:
#         progress_bar.visible = False


# async def upload_all_to_merit(ui_state: dict, results_container, upload_status):
#     """Upload all generated PDFs to Merit system"""
    
#     creds = ui_state['upload_credentials']
    
#     if not creds['username'] or not creds['password']:
#         ui.notify('Please enter Merit credentials', type='warning')
#         return
    
#     if not creds['site_id']:
#         ui.notify('Please enter Site ID', type='warning')
#         return
    
#     pdf_files = [f for f in ui_state['generated_files'] if f['type'] == 'pdf']
    
#     if not pdf_files:
#         ui.notify('No PDF files to upload', type='warning')
#         return
    
#     upload_status.text = 'Connecting to Merit...'
    
#     try:
#         def run_upload():
#             uploader = COSUploader()
            
#             # Login
#             if not uploader.login(creds['username'], creds['password']):
#                 return {'success': False, 'error': 'Login failed'}
            
#             results = []
#             for file_info in pdf_files:
#                 try:
#                     # Find riser by serial number
#                     riser_info = uploader.find_riser_by_serial(creds['site_id'], file_info['serial'])
                    
#                     if not riser_info:
#                         file_info['upload_status'] = 'failed'
#                         file_info['upload_error'] = f"Riser not found for serial: {file_info['serial']}"
#                         results.append({'file': file_info['name'], 'success': False, 'error': file_info['upload_error']})
#                         continue
                    
#                     # Parse dates
#                     issue_date = datetime.strptime(file_info['issue_date'], '%Y-%m-%d') if file_info['issue_date'] else datetime.now()
#                     expiry_date = datetime.strptime(file_info['expiry_date'], '%Y-%m-%d') if file_info['expiry_date'] else issue_date.replace(year=issue_date.year + 1)
                    
#                     # Upload certificate
#                     success = uploader.create_certificate(
#                         riser_id=riser_info['id'],
#                         site_id=creds['site_id'],
#                         file_path=file_info['path'],
#                         certificate_number=file_info['cert_num'],
#                         issue_date=issue_date,
#                         expiry_date=expiry_date,
#                         issued_by=creds['issued_by']
#                     )
                    
#                     if success:
#                         file_info['upload_status'] = 'success'
#                         results.append({'file': file_info['name'], 'success': True})
#                     else:
#                         file_info['upload_status'] = 'failed'
#                         file_info['upload_error'] = 'Upload failed'
#                         results.append({'file': file_info['name'], 'success': False, 'error': 'Upload failed'})
                
#                 except Exception as e:
#                     file_info['upload_status'] = 'failed'
#                     file_info['upload_error'] = str(e)
#                     results.append({'file': file_info['name'], 'success': False, 'error': str(e)})
            
#             return {'success': True, 'results': results}
        
#         result = await asyncio.get_event_loop().run_in_executor(None, run_upload)
        
#         if not result['success']:
#             upload_status.text = f'✗ {result.get("error", "Upload failed")}'
#             upload_status.classes(replace='text-caption text-negative text-center px-4')
#             ui.notify(result.get('error', 'Upload failed'), type='negative')
#         else:
#             success_count = sum(1 for r in result['results'] if r['success'])
#             total = len(result['results'])
            
#             upload_status.text = f'✓ Uploaded {success_count}/{total}'
#             upload_status.classes(replace='text-caption text-positive text-center px-4')
            
#             # Update results panel
#             update_results_panel(results_container, ui_state['generated_files'], ui_state)
            
#             ui.notify(f'Uploaded {success_count}/{total} certificates', type='positive' if success_count == total else 'warning')
    
#     except Exception as e:
#         logger.error(f"Upload error: {e}")
#         upload_status.text = f'✗ Error: {str(e)}'
#         upload_status.classes(replace='text-caption text-negative text-center px-4')
#         ui.notify(f'Upload error: {str(e)}', type='negative')








# """
# COS Generator Page - Generate Certificate of Service documents
# """

# import json
# import asyncio
# import os
# import subprocess
# import sys
# from pathlib import Path
# from nicegui import ui, events
# from datetime import datetime
# from core.logger import logger
# from config.settings import settings
# from core.auth import auth_service  # Use shared auth
# from modules.cos.cos_generator import COSGenerator
# from modules.cos.cos_uploader import COSUploader

# # Initialize generator
# cos_generator = COSGenerator()


# def create_cos_page():
#     """Create COS Generator page"""
    
#     # State
#     ui_state = {
#         'data_rows': [],
#         'headers': [],
#         'template_path': None,
#         'common_fields': {
#             'RiserType': '',
#             'Customer': '',
#             'ProjectNo': '',
#             'Rig': ''
#         },
#         'generated_files': [],
#         'selected_site': None,  # Single site selection
#         'sites': [],  # Available sites
#         'issued_by': 'Drew Freeman'
#     }
    
#     # Add responsive CSS
#     ui.add_head_html('''
#     <style>
#         .config-card { width: 380px; min-width: 380px; min-height: 700px; }
#         .table-card { flex: 1; min-height: 700px; min-width: 600px; }
#         .results-card { width: 350px; min-width: 350px; min-height: 700px; }
        
#         @media (min-width: 1920px) {
#             .main-container { max-width: 95vw !important; }
#             .table-card { min-width: 800px; }
#         }
#         @media (min-width: 2560px) {
#             .main-container { max-width: 90vw !important; }
#             .config-card { width: 420px; min-width: 420px; }
#             .results-card { width: 400px; min-width: 400px; }
#         }
        
#         .pdf-preview-item {
#             transition: all 0.2s;
#             border: 1px solid #e0e0e0;
#             border-radius: 8px;
#         }
#         .pdf-preview-item:hover {
#             border-color: #1976d2;
#             background: #f5f5f5;
#         }
#         .upload-status-success { color: #4caf50; }
#         .upload-status-failed { color: #f44336; }
#         .upload-status-pending { color: #ff9800; }
#         .auth-logged-in { background: #e8f5e9; border-left: 3px solid #4caf50; }
#         .auth-logged-out { background: #ffebee; border-left: 3px solid #f44336; }
#     </style>
#     ''')
    
#     # Header
#     with ui.header().classes('items-center justify-between shadow-md').style(
#         'background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); padding: 0.75rem 2rem;'
#     ):
#         with ui.row().classes('items-center gap-3'):
#             ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat dense').classes('text-white')
#             ui.icon('description').classes('text-2xl')
#             ui.label('COS Generator').classes('text-h6 text-weight-medium')
        
#         # Auth status in header
#         with ui.row().classes('items-center gap-2'):
#             auth_status_icon = ui.icon('person').classes('text-white')
#             auth_status_label = ui.label().classes('text-white text-caption')
            
#             def update_header_auth():
#                 if auth_service.is_logged_in():
#                     auth_status_icon.name = 'person'
#                     auth_status_label.text = f'Logged in as {auth_service.get_user_email() or "User"}'
#                 else:
#                     auth_status_icon.name = 'person_outline'
#                     auth_status_label.text = 'Not logged in'
            
#             update_header_auth()
    
#     # Main container - 3 columns
#     with ui.row().classes('w-full p-6 gap-4 main-container').style('max-width: 1800px; margin: 0 auto;'):
        
#         # LEFT: Configuration Card
#         with ui.card().classes('config-card'):
#             with ui.row().classes('w-full items-center p-4 bg-grey-1'):
#                 ui.icon('settings').classes('text-h5 text-primary')
#                 ui.label('Configuration').classes('text-h6 text-weight-bold')
            
#             with ui.column().classes('w-full gap-0'):
                
#                 # Auth Section (collapsible)
#                 with ui.expansion('Merit Connection', icon='cloud').classes('w-full').props('default-opened dense') as auth_expansion:
#                     auth_container = ui.column().classes('w-full gap-2 py-2')
                    
#                     def build_auth_section():
#                         auth_container.clear()
                        
#                         with auth_container:
#                             if auth_service.is_logged_in():
#                                 # Logged in view
#                                 with ui.row().classes('w-full items-center p-2 rounded auth-logged-in'):
#                                     ui.icon('check_circle').classes('text-positive')
#                                     with ui.column().classes('flex-1 gap-0'):
#                                         ui.label('Connected').classes('text-weight-medium text-positive')
#                                         ui.label(auth_service.get_user_email() or '').classes('text-caption text-grey-7')
                                
#                                 # Site Selection
#                                 ui.label('Select Site for Upload').classes('text-caption text-weight-medium mt-2')
                                
#                                 with ui.row().classes('w-full gap-2 items-end'):
#                                     site_search = ui.input(
#                                         label='Search sites',
#                                         placeholder='Type to search...'
#                                     ).props('outlined dense').classes('flex-1')
                                    
#                                     ui.button(
#                                         icon='search',
#                                         on_click=lambda: asyncio.create_task(search_sites(site_search.value, site_select, ui_state))
#                                     ).props('flat dense')
                                
#                                 # Site dropdown
#                                 site_options = {s['id']: s['name'] for s in ui_state['sites']} if ui_state['sites'] else {}
#                                 site_select = ui.select(
#                                     label='Select site',
#                                     options=site_options,
#                                     value=ui_state['selected_site']['id'] if ui_state['selected_site'] else None
#                                 ).props('outlined dense').classes('w-full')
                                
#                                 def on_site_change(e):
#                                     if e.value:
#                                         site = next((s for s in ui_state['sites'] if s['id'] == e.value), None)
#                                         ui_state['selected_site'] = site
#                                         ui.notify(f'Selected: {site["name"]}' if site else 'Site selected', type='info')
                                
#                                 site_select.on('update:model-value', on_site_change)
                                
#                                 # Issued By field
#                                 issued_by_input = ui.input(
#                                     label='Issued By',
#                                     value=ui_state['issued_by']
#                                 ).props('outlined dense').classes('w-full')
#                                 issued_by_input.on('blur', lambda e: ui_state.update({'issued_by': issued_by_input.value}))
                                
#                                 # Logout button
#                                 ui.button(
#                                     'Logout',
#                                     icon='logout',
#                                     on_click=lambda: handle_logout(build_auth_section, update_header_auth)
#                                 ).props('flat dense color=negative').classes('mt-2')
                                
#                                 # Auto-load sites if not loaded
#                                 if not ui_state['sites']:
#                                     asyncio.create_task(load_sites(site_select, ui_state))
                            
#                             else:
#                                 # Login form
#                                 with ui.row().classes('w-full items-center p-2 rounded auth-logged-out'):
#                                     ui.icon('cloud_off').classes('text-negative')
#                                     ui.label('Not connected to Merit').classes('text-caption text-grey-7')
                                
#                                 login_email = ui.input(label='Email').props('outlined dense').classes('w-full')
#                                 login_pass = ui.input(label='Password').props('outlined dense type=password').classes('w-full')
                                
#                                 login_status = ui.label().classes('text-caption text-center')
                                
#                                 async def do_login():
#                                     if not login_email.value or not login_pass.value:
#                                         login_status.text = '⚠️ Enter credentials'
#                                         login_status.classes(replace='text-caption text-warning text-center')
#                                         return
                                    
#                                     login_status.text = 'Connecting...'
#                                     login_status.classes(replace='text-caption text-info text-center')
                                    
#                                     success = await asyncio.get_event_loop().run_in_executor(
#                                         None,
#                                         lambda: auth_service.login(login_email.value, login_pass.value)
#                                     )
                                    
#                                     if success:
#                                         login_status.text = '✓ Connected!'
#                                         login_status.classes(replace='text-caption text-positive text-center')
#                                         # Don't call ui.notify here - use status label instead
#                                         build_auth_section()
#                                         update_header_auth()
#                                     else:
#                                         login_status.text = '✗ Login failed'
#                                         login_status.classes(replace='text-caption text-negative text-center')
                                
#                                 ui.button(
#                                     'Connect to Merit',
#                                     icon='login',
#                                     on_click=lambda: asyncio.create_task(do_login())
#                                 ).props('no-caps color=primary').classes('w-full')
                    
#                     build_auth_section()
                
#                 # Template Selection
#                 with ui.expansion('Word Template', icon='article').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         with ui.row().classes('w-full items-center gap-2'):
#                             templates = cos_generator.get_available_templates()
#                             template_select = ui.select(
#                                 label='Select template',
#                                 options=templates if templates else ['No templates found'],
#                                 value=templates[0] if templates else None
#                             ).props('outlined dense').classes('flex-1')
                            
#                             ui.button(icon='folder_open', on_click=lambda: open_template_folder()).props('flat dense').tooltip('Open templates folder')
                
#                 # Common Fields
#                 with ui.expansion('Common Fields', icon='content_copy').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         ui.label('Applied to all documents').classes('text-caption text-grey-7')
                        
#                         riser_input = ui.input(label='Riser Type', value=ui_state['common_fields']['RiserType']).props('outlined dense').classes('w-full')
#                         riser_input.on('blur', lambda e: set_common_field(ui_state, 'RiserType', riser_input.value))
                        
#                         customer_input = ui.input(label='Customer', value=ui_state['common_fields']['Customer']).props('outlined dense').classes('w-full')
#                         customer_input.on('blur', lambda e: set_common_field(ui_state, 'Customer', customer_input.value))
                        
#                         project_input = ui.input(label='Project No', value=ui_state['common_fields']['ProjectNo']).props('outlined dense').classes('w-full')
#                         project_input.on('blur', lambda e: set_common_field(ui_state, 'ProjectNo', project_input.value))
                        
#                         rig_input = ui.input(label='Rig', value=ui_state['common_fields']['Rig']).props('outlined dense').classes('w-full')
#                         rig_input.on('blur', lambda e: set_common_field(ui_state, 'Rig', rig_input.value))
                
#                 # Data Source
#                 with ui.expansion('Data Source', icon='upload_file').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         ui.label('Upload Excel or add rows manually').classes('text-caption text-grey-7')
                        
#                         async def handle_upload(e: events.UploadEventArguments):
#                             try:
#                                 content = e.content.read()
#                                 temp_path = settings.BASE_DIR / 'temp_upload.xlsx'
#                                 with open(temp_path, 'wb') as f:
#                                     f.write(content)
                                
#                                 headers, data_rows = cos_generator.parse_excel_data(str(temp_path))
                                
#                                 if data_rows:
#                                     ui_state['headers'] = headers
#                                     ui_state['data_rows'] = data_rows
#                                     update_data_table(data_table, ui_state['data_rows'])
#                                     row_count_label.text = f'{len(data_rows)} rows loaded'
#                                     ui.notify(f'Loaded {len(data_rows)} rows', type='positive')
#                                 else:
#                                     ui.notify('No data found', type='warning')
                                
#                                 temp_path.unlink(missing_ok=True)
#                             except Exception as ex:
#                                 logger.error(f"Upload error: {ex}")
#                                 ui.notify(f'Error: {str(ex)}', type='negative')
                        
#                         ui.upload(label='Upload Excel', on_upload=handle_upload, auto_upload=True).props('accept=".xlsx,.xls" flat bordered').classes('w-full')
#                         row_count_label = ui.label('0 rows loaded').classes('text-caption text-grey-7')
                
#                 # Output Options
#                 with ui.expansion('Output Options', icon='output').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         with ui.row().classes('gap-4'):
#                             output_pdf = ui.checkbox('PDF', value=True).props('dense')
#                             output_word = ui.checkbox('Word (.docx)', value=False).props('dense')
                        
#                         name_field = ui.select(
#                             label='Filename from field',
#                             options=['certNum', 'SerialNum', 'CustomerRefNum'],
#                             value='certNum'
#                         ).props('outlined dense').classes('w-full')
                
#                 # Generate Section
#                 with ui.column().classes('w-full p-4 gap-2'):
#                     status_message = ui.label().classes('text-caption text-center')
                    
#                     generate_btn = ui.button(
#                         'Generate Documents',
#                         icon='play_arrow',
#                         color='positive',
#                         on_click=lambda: asyncio.create_task(start_generation(
#                             ui_state, template_select.value,
#                             output_pdf.value, output_word.value,
#                             name_field.value, status_message, progress_bar,
#                             results_container, results_card
#                         ))
#                     ).props('no-caps').classes('w-full').style('height: 44px;')
                    
#                     progress_bar = ui.linear_progress(value=0).classes('w-full')
#                     progress_bar.visible = False
        
#         # MIDDLE: Data Table
#         with ui.card().classes('table-card'):
#             with ui.row().classes('w-full items-center justify-between p-4 bg-grey-1'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('table_chart').classes('text-h5 text-teal')
#                     ui.label('Certificate Data').classes('text-h6 text-weight-bold')
#                     ui.label('(per-document fields)').classes('text-caption text-grey-6')
                
#                 with ui.row().classes('gap-2'):
#                     ui.button('Add Row', icon='add', on_click=lambda: add_row(ui_state, data_table)).props('flat dense color=primary')
#                     ui.button('Clear All', icon='delete_sweep', on_click=lambda: clear_data(ui_state, data_table, row_count_label)).props('flat dense color=negative')
            
#             with ui.scroll_area().classes('w-full').style('height: calc(100vh - 250px); min-height: 500px;'):
#                 data_table = ui.column().classes('w-full')
#                 with data_table:
#                     ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
        
#         # RIGHT: Results & Preview Card
#         with ui.card().classes('results-card') as results_card:
#             results_card.visible = False
            
#             with ui.row().classes('w-full items-center justify-between p-4 bg-grey-1'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('folder_open').classes('text-h5 text-orange')
#                     ui.label('Generated Files').classes('text-h6 text-weight-bold')
                
#                 with ui.row().classes('gap-1'):
#                     ui.button(icon='folder', on_click=lambda: open_output_folder()).props('flat dense').tooltip('Open folder')
#                     upload_all_btn = ui.button(
#                         icon='cloud_upload',
#                         on_click=lambda: asyncio.create_task(upload_all_to_merit(ui_state, results_container, upload_status))
#                     ).props('flat dense color=primary').tooltip('Upload all to Merit')
            
#             upload_status = ui.label().classes('text-caption text-center px-4')
            
#             with ui.scroll_area().classes('w-full').style('height: calc(100vh - 300px); min-height: 450px;'):
#                 results_container = ui.column().classes('w-full p-2 gap-2')
    
#     # Initialize template path
#     if templates:
#         ui_state['template_path'] = cos_generator.template_dir / templates[0]


# def handle_logout(rebuild_auth_fn, update_header_fn):
#     """Handle logout"""
#     auth_service.logout()
#     rebuild_auth_fn()
#     update_header_fn()
#     ui.notify('Logged out', type='info')


# async def load_sites(site_select, ui_state: dict):
#     """Load all sites from API"""
#     try:
#         sites = await asyncio.get_event_loop().run_in_executor(
#             None,
#             auth_service.get_sites
#         )
        
#         if sites:
#             ui_state['sites'] = sites
#             site_options = {s['id']: s['name'] for s in sites}
#             site_select.options = site_options
#             site_select.update()
#             logger.info(f"Loaded {len(sites)} sites")
#     except Exception as e:
#         logger.error(f"Error loading sites: {e}")


# async def search_sites(search_term: str, site_select, ui_state: dict):
#     """Search and filter sites"""
#     try:
#         if not ui_state['sites']:
#             sites = await asyncio.get_event_loop().run_in_executor(
#                 None,
#                 auth_service.get_sites
#             )
#             ui_state['sites'] = sites or []
        
#         if search_term:
#             filtered = [s for s in ui_state['sites'] if search_term.lower() in s['name'].lower()]
#         else:
#             filtered = ui_state['sites']
        
#         site_options = {s['id']: s['name'] for s in filtered}
#         site_select.options = site_options
#         site_select.update()
        
#         # Update a label instead of ui.notify
#         logger.info(f'Found {len(filtered)} sites')
#     except Exception as e:
#         logger.error(f"Error searching sites: {e}")


# def set_common_field(ui_state: dict, field: str, value: str):
#     ui_state['common_fields'][field] = value


# def open_template_folder():
#     try:
#         folder = cos_generator.template_dir
#         folder.mkdir(parents=True, exist_ok=True)
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# def open_output_folder():
#     try:
#         folder = cos_generator.output_dir
#         folder.mkdir(parents=True, exist_ok=True)
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# def update_data_table(container, data_rows: list):
#     """Update data table with rows"""
#     container.clear()
    
#     if not data_rows:
#         with container:
#             ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
#         return
    
#     cols = [
#         ('#', 30), ('Cert Number', 200), ('Serial Number', 130), ('RFID', 60),
#         ('Customer Ref', 90), ('Buoy Rating', 80), ('Zones', 130),
#         ('Issue Date', 115), ('Next Inspect', 115), ('', 40),
#     ]
    
#     total_width = sum(w for _, w in cols)
    
#     with container:
#         with ui.row().classes('gap-0 p-2 bg-grey-2 items-center flex-nowrap').style(f'min-width: {total_width + 100}px;'):
#             for label, width in cols:
#                 ui.label(label).style(f'width: {width}px; min-width: {width}px; flex-shrink: 0;').classes('text-weight-bold text-caption px-1')
        
#         for idx, row in enumerate(data_rows):
#             create_data_row(idx, row, data_rows, container, cols, total_width)


# def create_data_row(idx: int, row: dict, data_rows: list, container, cols, total_width: int):
#     """Create a single data row"""
#     with ui.row().classes('gap-0 p-1 items-center flex-nowrap hover:bg-grey-1').style(f'min-width: {total_width + 100}px;'):
#         with ui.element('div').style(f'width: {cols[0][1]}px; min-width: {cols[0][1]}px; flex-shrink: 0;'):
#             ui.label(str(idx + 1)).classes('text-center text-grey-7 px-1')
        
#         # certNum
#         with ui.element('div').style(f'width: {cols[1][1]}px; min-width: {cols[1][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             cert = ui.input(value=str(row.get('certNum', '') or '')).props('dense outlined').classes('w-full')
#             cert.on('blur', lambda e, i=idx, inp=cert: set_value(data_rows, i, 'certNum', inp.value))
        
#         # SerialNum
#         with ui.element('div').style(f'width: {cols[2][1]}px; min-width: {cols[2][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             serial = ui.input(value=str(row.get('SerialNum', '') or '')).props('dense outlined').classes('w-full')
#             serial.on('blur', lambda e, i=idx, inp=serial: set_value(data_rows, i, 'SerialNum', inp.value))
        
#         # RFID
#         with ui.element('div').style(f'width: {cols[3][1]}px; min-width: {cols[3][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             rfid = ui.input(value=str(row.get('RFID', '') or '')).props('dense outlined').classes('w-full')
#             rfid.on('blur', lambda e, i=idx, inp=rfid: set_value(data_rows, i, 'RFID', inp.value))
        
#         # CustomerRefNum
#         with ui.element('div').style(f'width: {cols[4][1]}px; min-width: {cols[4][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             cust = ui.input(value=str(row.get('CustomerRefNum', '') or '')).props('dense outlined').classes('w-full')
#             cust.on('blur', lambda e, i=idx, inp=cust: set_value(data_rows, i, 'CustomerRefNum', inp.value))
        
#         # BuoyRating
#         with ui.element('div').style(f'width: {cols[5][1]}px; min-width: {cols[5][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             buoy = ui.input(value=str(row.get('BuoyRating', '') or '')).props('dense outlined').classes('w-full')
#             buoy.on('blur', lambda e, i=idx, inp=buoy: set_value(data_rows, i, 'BuoyRating', inp.value))
        
#         # Zones
#         with ui.element('div').style(f'width: {cols[6][1]}px; min-width: {cols[6][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             current_zones = row.get('Zones', '') or ''
#             zone_list = [z.strip() for z in current_zones.split(',') if z.strip()] if isinstance(current_zones, str) else list(current_zones) if current_zones else []
#             zones = ui.select(options=['A', 'B', 'C', 'D', 'E'], value=zone_list, multiple=True).props('dense outlined use-chips options-dense').classes('w-full')
#             zones.on('update:model-value', lambda e, i=idx, sel=zones: set_value(data_rows, i, 'Zones', ', '.join(sorted(sel.value)) if sel.value else ''))
        
#         # IssueDate
#         with ui.element('div').style(f'width: {cols[7][1]}px; min-width: {cols[7][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             issue_val = format_date_for_input(row.get('IssueDate', ''))
#             with ui.input(value=issue_val).props('dense outlined').classes('w-full') as issue:
#                 with ui.menu().props('no-parent-event') as menu:
#                     ui.date().bind_value(issue)
#                 with issue.add_slot('append'):
#                     ui.icon('event').on('click', menu.open).classes('cursor-pointer').style('font-size: 14px;')
#             issue.on('blur', lambda e, i=idx, inp=issue: set_value(data_rows, i, 'IssueDate', inp.value))
        
#         # NextInspectDate
#         with ui.element('div').style(f'width: {cols[8][1]}px; min-width: {cols[8][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             next_val = format_date_for_input(row.get('NextInspectDate', ''))
#             with ui.input(value=next_val).props('dense outlined').classes('w-full') as next_inp:
#                 with ui.menu().props('no-parent-event') as menu2:
#                     ui.date().bind_value(next_inp)
#                 with next_inp.add_slot('append'):
#                     ui.icon('event').on('click', menu2.open).classes('cursor-pointer').style('font-size: 14px;')
#             next_inp.on('blur', lambda e, i=idx, inp=next_inp: set_value(data_rows, i, 'NextInspectDate', inp.value))
        
#         # Delete
#         with ui.element('div').style(f'width: {cols[9][1]}px; min-width: {cols[9][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             ui.button(icon='delete', on_click=lambda e, i=idx: delete_row(i, data_rows, container)).props('flat dense color=negative size=sm')


# def set_value(data_rows: list, idx: int, field: str, value):
#     if 0 <= idx < len(data_rows):
#         data_rows[idx][field] = value


# def format_date_for_input(value) -> str:
#     if not value:
#         return ''
#     if isinstance(value, datetime):
#         return value.strftime('%Y-%m-%d')
#     if isinstance(value, str):
#         for fmt in ['%Y-%m-%d', '%d-%b-%y', '%d-%b-%Y']:
#             try:
#                 return datetime.strptime(value, fmt).strftime('%Y-%m-%d')
#             except:
#                 continue
#     return str(value) if value else ''


# def add_row(ui_state: dict, container):
#     new_row = {
#         'certNum': '', 'SerialNum': '', 'RFID': '', 'CustomerRefNum': '',
#         'BuoyRating': '', 'Zones': '', 'IssueDate': datetime.now().strftime('%Y-%m-%d'), 'NextInspectDate': ''
#     }
#     ui_state['data_rows'].append(new_row)
#     update_data_table(container, ui_state['data_rows'])


# def delete_row(idx: int, data_rows: list, container):
#     if 0 <= idx < len(data_rows):
#         data_rows.pop(idx)
#         update_data_table(container, data_rows)


# def clear_data(ui_state: dict, container, row_count_label):
#     ui_state['data_rows'] = []
#     update_data_table(container, [])
#     row_count_label.text = '0 rows loaded'


# def update_results_panel(container, generated_files: list, ui_state: dict):
#     """Update the results panel with generated files"""
#     container.clear()
    
#     if not generated_files:
#         with container:
#             ui.label('No files generated yet').classes('text-center text-grey-6 py-4')
#         return
    
#     with container:
#         for file_info in generated_files:
#             with ui.card().classes('w-full pdf-preview-item p-2'):
#                 with ui.row().classes('w-full items-center justify-between'):
#                     with ui.column().classes('flex-1 gap-0'):
#                         ui.label(file_info['name']).classes('text-subtitle2 text-weight-medium')
                        
#                         if file_info.get('serial'):
#                             ui.label(f"Serial: {file_info['serial']}").classes('text-caption text-grey-7')
                        
#                         status = file_info.get('upload_status', 'pending')
#                         status_class = f'upload-status-{status}'
#                         status_icon = {'pending': 'schedule', 'success': 'check_circle', 'failed': 'error'}.get(status, 'schedule')
                        
#                         with ui.row().classes('items-center gap-1'):
#                             ui.icon(status_icon).classes(f'text-sm {status_class}')
#                             ui.label(status.capitalize()).classes(f'text-caption {status_class}')
                            
#                             if file_info.get('upload_error'):
#                                 ui.label(f"- {file_info['upload_error']}").classes('text-caption text-grey-6')
                    
#                     with ui.row().classes('gap-1'):
#                         ui.button(icon='visibility', on_click=lambda f=file_info['path']: open_file(f)).props('flat dense size=sm').tooltip('Open PDF')
#                         ui.button(icon='folder_open', on_click=lambda f=file_info['path']: open_file_location(f)).props('flat dense size=sm').tooltip('Show in folder')


# def open_file(file_path: str):
#     """Open file with default application"""
#     try:
#         if os.name == 'nt':
#             os.startfile(file_path)
#         elif sys.platform == 'darwin':
#             subprocess.Popen(['open', file_path])
#         else:
#             subprocess.Popen(['xdg-open', file_path])
#     except Exception as e:
#         logger.error(f"Error opening file: {e}")
#         ui.notify(f'Error opening file: {e}', type='negative')


# def open_file_location(file_path: str):
#     """Open file location in explorer"""
#     try:
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer /select,"{file_path}"')
#         elif sys.platform == 'darwin':
#             subprocess.Popen(['open', '-R', file_path])
#         else:
#             subprocess.Popen(['xdg-open', str(Path(file_path).parent)])
#     except Exception as e:
#         logger.error(f"Error opening location: {e}")


# async def start_generation(ui_state, template_name, output_pdf, output_word, name_field, status_message, progress_bar, results_container, results_card):
#     """Start document generation"""
    
#     if not template_name or template_name == 'No templates found':
#         status_message.text = '⚠️ Please select a template'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not ui_state['data_rows']:
#         status_message.text = '⚠️ Please add data rows'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not output_pdf and not output_word:
#         status_message.text = '⚠️ Select at least one output format'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     template_path = cos_generator.template_dir / template_name
    
#     status_message.text = 'Generating...'
#     status_message.classes(replace='text-caption text-info text-center')
#     progress_bar.visible = True
#     progress_bar.value = 0
    
#     ui_state['generated_files'] = []
    
#     try:
#         common_fields = ui_state['common_fields']
#         merged_rows = [{**common_fields, **row} for row in ui_state['data_rows']]
        
#         def run_generation():
#             def progress_cb(current, total, name):
#                 # Can't update UI from executor - just log
#                 pass
            
#             return cos_generator.generate_bulk(
#                 template_path=str(template_path),
#                 data_rows=merged_rows,
#                 name_field=name_field,
#                 output_pdf=output_pdf,
#                 output_word=output_word,
#                 progress_callback=progress_cb
#             )
        
#         results = await asyncio.get_event_loop().run_in_executor(None, run_generation)
        
#         success_count = sum(1 for r in results if r['success'])
#         total = len(results)
        
#         for i, result in enumerate(results):
#             row_data = ui_state['data_rows'][i] if i < len(ui_state['data_rows']) else {}
            
#             if result.get('pdf'):
#                 ui_state['generated_files'].append({
#                     'name': Path(result['pdf']).name,
#                     'path': result['pdf'],
#                     'type': 'pdf',
#                     'serial': row_data.get('SerialNum', ''),
#                     'cert_num': row_data.get('certNum', ''),
#                     'issue_date': row_data.get('IssueDate', ''),
#                     'expiry_date': row_data.get('NextInspectDate', ''),
#                     'upload_status': 'pending',
#                     'row_data': row_data
#                 })
            
#             if result.get('word'):
#                 ui_state['generated_files'].append({
#                     'name': Path(result['word']).name,
#                     'path': result['word'],
#                     'type': 'word',
#                     'serial': row_data.get('SerialNum', ''),
#                     'upload_status': 'n/a',
#                     'row_data': row_data
#                 })
        
#         update_results_panel(results_container, ui_state['generated_files'], ui_state)
#         results_card.visible = True
        
#         if success_count == total:
#             status_message.text = f'✓ Generated {success_count} documents!'
#             status_message.classes(replace='text-caption text-positive text-center')
#         else:
#             status_message.text = f'⚠️ {success_count}/{total} successful'
#             status_message.classes(replace='text-caption text-warning text-center')
        
#     except Exception as e:
#         logger.error(f"Generation error: {e}")
#         status_message.text = f'✗ Error: {str(e)}'
#         status_message.classes(replace='text-caption text-negative text-center')
    
#     finally:
#         progress_bar.visible = False


# async def upload_all_to_merit(ui_state: dict, results_container, upload_status):
#     """Upload all generated PDFs to Merit system"""
    
#     if not auth_service.is_logged_in():
#         upload_status.text = '⚠️ Please login to Merit first'
#         upload_status.classes(replace='text-caption text-warning text-center px-4')
#         return
    
#     if not ui_state['selected_site']:
#         upload_status.text = '⚠️ Please select a site'
#         upload_status.classes(replace='text-caption text-warning text-center px-4')
#         return
    
#     pdf_files = [f for f in ui_state['generated_files'] if f['type'] == 'pdf']
    
#     if not pdf_files:
#         upload_status.text = '⚠️ No PDF files to upload'
#         upload_status.classes(replace='text-caption text-warning text-center px-4')
#         return
    
#     site_id = ui_state['selected_site']['id']
#     issued_by = ui_state.get('issued_by', 'Drew Freeman')
    
#     upload_status.text = 'Uploading to Merit...'
#     upload_status.classes(replace='text-caption text-info text-center px-4')
    
#     try:
#         def run_upload():
#             from modules.cos.cos_uploader import COSUploader
            
#             uploader = COSUploader()
#             uploader.cookies = auth_service.get_cookies()
#             uploader.session.cookies.update(auth_service.get_cookies())
            
#             results = []
#             for file_info in pdf_files:
#                 try:
#                     riser_info = uploader.find_riser_by_serial(site_id, file_info['serial'])
                    
#                     if not riser_info:
#                         file_info['upload_status'] = 'failed'
#                         file_info['upload_error'] = f"Riser not found: {file_info['serial']}"
#                         results.append({'file': file_info['name'], 'success': False, 'error': file_info['upload_error']})
#                         continue
                    
#                     issue_date = datetime.strptime(file_info['issue_date'], '%Y-%m-%d') if file_info['issue_date'] else datetime.now()
#                     expiry_date = datetime.strptime(file_info['expiry_date'], '%Y-%m-%d') if file_info['expiry_date'] else issue_date.replace(year=issue_date.year + 1)
                    
#                     success = uploader.create_certificate(
#                         riser_id=riser_info['id'],
#                         site_id=site_id,
#                         file_path=file_info['path'],
#                         certificate_number=file_info['cert_num'],
#                         issue_date=issue_date,
#                         expiry_date=expiry_date,
#                         issued_by=issued_by
#                     )
                    
#                     if success:
#                         file_info['upload_status'] = 'success'
#                         results.append({'file': file_info['name'], 'success': True})
#                     else:
#                         file_info['upload_status'] = 'failed'
#                         file_info['upload_error'] = 'Upload failed'
#                         results.append({'file': file_info['name'], 'success': False, 'error': 'Upload failed'})
                
#                 except Exception as e:
#                     file_info['upload_status'] = 'failed'
#                     file_info['upload_error'] = str(e)
#                     results.append({'file': file_info['name'], 'success': False, 'error': str(e)})
            
#             return {'success': True, 'results': results}
        
#         result = await asyncio.get_event_loop().run_in_executor(None, run_upload)
        
#         success_count = sum(1 for r in result['results'] if r['success'])
#         total = len(result['results'])
        
#         if success_count == total:
#             upload_status.text = f'✓ Uploaded {success_count}/{total}'
#             upload_status.classes(replace='text-caption text-positive text-center px-4')
#         else:
#             upload_status.text = f'⚠️ Uploaded {success_count}/{total}'
#             upload_status.classes(replace='text-caption text-warning text-center px-4')
        
#         update_results_panel(results_container, ui_state['generated_files'], ui_state)
    
#     except Exception as e:
#         logger.error(f"Upload error: {e}")
#         upload_status.text = f'✗ Error: {str(e)}'
#         upload_status.classes(replace='text-caption text-negative text-center px-4')


















# """
# COS Generator Page - Generate Certificate of Service documents
# """

# import json
# import asyncio
# import os
# import subprocess
# import sys
# from pathlib import Path
# from nicegui import ui, events, app
# from datetime import datetime
# from core.logger import logger
# from config.settings import settings
# from core.auth import AuthManager
# from modules.cos.cos_generator import COSGenerator
# from modules.cos.cos_uploader import COSUploader

# # Global state - singleton auth like disposition
# auth_manager = AuthManager()
# cos_generator = COSGenerator()


# def load_sites():
#     """Load sites from JSON (cached) - same as disposition"""
#     try:
#         if settings.SITES_FILE.exists():
#             with open(settings.SITES_FILE, 'r') as f:
#                 return json.load(f)
#     except Exception as e:
#         logger.error(f"Error loading sites: {e}")
#     return []


# def fetch_and_save_sites() -> list:
#     """Fetch sites from API and save to JSON file - same as disposition"""
#     try:
#         if not auth_manager.is_authenticated():
#             logger.warning("Cannot fetch sites - not authenticated")
#             return load_sites()
        
#         from core.api_client import MeritAPIClient
#         api = MeritAPIClient(auth_manager)
#         sites = api.get_sites()
        
#         if sites:
#             with open(settings.SITES_FILE, 'w') as f:
#                 json.dump(sites, f, indent=2)
#             logger.info(f"Saved {len(sites)} sites to {settings.SITES_FILE}")
#             return sites
#         else:
#             logger.warning("No sites fetched, using cached data")
#             return load_sites()
            
#     except Exception as e:
#         logger.error(f"Error fetching sites: {e}")
#         return load_sites()


# def create_cos_page():
#     """Create COS Generator page"""
    
#     # State
#     ui_state = {
#         'data_rows': [],
#         'headers': [],
#         'template_path': None,
#         'common_fields': {
#             'RiserType': '',
#             'Customer': '',
#             'ProjectNo': '',
#             'Rig': ''
#         },
#         'generated_files': [],
#         'login_btn': None,
#         'logout_btn': None,
#         'auth_status': None,
#     }
    
#     # CSS - Fixed equal height columns
#     ui.add_head_html('''
#     <style>
#         /* Main container */
#         .cos-main-container {
#             display: flex;
#             align-items: stretch;
#             gap: 16px;
#             padding: 16px 32px;
#             height: calc(100vh - 60px);
#             width: 100%;
#         }
        
#         .config-card,
#         .results-card {
#             width: 300px;
#             min-width: 300px;
#             max-width: 300px;
#             display: flex;
#             flex-direction: column;
#             flex-shrink: 0;
#         }
        
#         .table-card {
#             flex: 1;
#             display: flex;
#             flex-direction: column;
#             min-width: 0;
#         }
        
#         .card-content {
#             flex: 1;
#             overflow-y: auto;
#         }
        
#         .file-card {
#             border: 1px solid #e0e0e0;
#             border-radius: 6px;
#         }
#         .file-card:hover {
#             border-color: #1976d2;
#             background: #fafafa;
#         }
        
#         /* ========== SCALE WRAPPER ========== */
#         .scale-wrapper {
#             transform-origin: top left;
#             width: 100%;
#             height: 100%;
#         }
        
#         /* Small screens */
#         @media (max-width: 1400px) {
#             .scale-wrapper {
#                 transform: scale(0.9);
#                 width: 111.11%;
#                 height: 111.11%;
#             }
#         }
        
#         @media (max-width: 1200px) {
#             .scale-wrapper {
#                 transform: scale(0.85);
#                 width: 117.65%;
#                 height: 117.65%;
#             }
#         }
        
#         @media (max-width: 1000px) {
#             .scale-wrapper {
#                 transform: scale(0.75);
#                 width: 133.33%;
#                 height: 133.33%;
#             }
#         }
        
#         /* Large screens */
#         @media (min-width: 1920px) {
#             .scale-wrapper {
#                 transform: scale(1.05);
#                 width: 95.24%;
#                 height: 95.24%;
#             }
#         }
        
#         @media (min-width: 2560px) {
#             .scale-wrapper {
#                 transform: scale(1.15);
#                 width: 86.96%;
#                 height: 86.96%;
#             }
#         }
#     </style>
#     ''')
            
#     # Header with login (same pattern as disposition)
#     with ui.header().classes('items-center justify-between shadow-md').style(
#         'background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); padding: 0.75rem 2rem;'
#     ):
#         with ui.row().classes('items-center gap-3'):
#             ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat dense').classes('text-white')
#             ui.icon('description').classes('text-2xl')
#             ui.label('COS Generator').classes('text-h6 text-weight-medium')
        
#         # Auth section (top right - like disposition)
#         with ui.row().classes('items-center gap-2 px-3 py-1 rounded').style('background: rgba(255,255,255,0.25);'):
#             ui.icon('account_circle').classes('text-xl').style('color: white;')
#             auth_status = ui.label('Not logged in').classes('text-body2 text-weight-bold').style('color: white;')
            
#             login_btn = ui.button(
#                 'Login',
#                 icon='login',
#                 on_click=lambda: show_login_dialog(ui_state)
#             ).props('flat dense size=sm').style('color: white;')
            
#             logout_btn = ui.button(
#                 'Logout',
#                 icon='logout',
#                 on_click=lambda: handle_logout(ui_state)
#             ).props('flat dense size=sm').style('color: white;')
#             logout_btn.visible = False
            
#             ui_state['auth_status'] = auth_status
#             ui_state['login_btn'] = login_btn
#             ui_state['logout_btn'] = logout_btn
    
#     # # Main container - 3 columns with equal heights
#     # with ui.element('div').classes('cos-main-container'):
        
#     #     # LEFT: Configuration Card
#     #     with ui.card().classes('config-card'):
#     #         with ui.row().classes('w-full items-center p-3 bg-grey-1'):
#     #             ui.icon('settings').classes('text-h5 text-primary')
#     #             ui.label('Configuration').classes('text-h6 text-weight-bold')
            
#     #         with ui.column().classes('w-full gap-0 flex-1'):
                
#     #             # Template Selection
#     #             with ui.expansion('Word Template', icon='article').classes('w-full').props('default-opened dense'):
#     #                 with ui.column().classes('w-full gap-2 py-2'):
#     #                     with ui.row().classes('w-full items-center gap-2'):
#     #                         templates = cos_generator.get_available_templates()
#     #                         template_select = ui.select(
#     #                             label='Select template',
#     #                             options=templates if templates else ['No templates found'],
#     #                             value=templates[0] if templates else None
#     #                         ).props('outlined dense').classes('flex-1')
                            
#     #                         ui.button(icon='folder_open', on_click=lambda: open_template_folder()).props('flat dense').tooltip('Open templates folder')
                
#     #             # Common Fields
#     #             with ui.expansion('Common Fields', icon='content_copy').classes('w-full').props('default-opened dense'):
#     #                 with ui.column().classes('w-full gap-2 py-2'):
#     #                     ui.label('Applied to all documents').classes('text-caption text-grey-7')
                        
#     #                     riser_input = ui.input(label='Riser Type', value=ui_state['common_fields']['RiserType']).props('outlined dense').classes('w-full')
#     #                     riser_input.on('blur', lambda e: set_common_field(ui_state, 'RiserType', riser_input.value))
                        
#     #                     customer_input = ui.input(label='Customer', value=ui_state['common_fields']['Customer']).props('outlined dense').classes('w-full')
#     #                     customer_input.on('blur', lambda e: set_common_field(ui_state, 'Customer', customer_input.value))
                        
#     #                     project_input = ui.input(label='Project No', value=ui_state['common_fields']['ProjectNo']).props('outlined dense').classes('w-full')
#     #                     project_input.on('blur', lambda e: set_common_field(ui_state, 'ProjectNo', project_input.value))
                        
#     #                     rig_input = ui.input(label='Rig', value=ui_state['common_fields']['Rig']).props('outlined dense').classes('w-full')
#     #                     rig_input.on('blur', lambda e: set_common_field(ui_state, 'Rig', rig_input.value))
                
#     #             # Data Source
#     #             with ui.expansion('Data Source', icon='upload_file').classes('w-full').props('default-opened dense'):
#     #                 with ui.column().classes('w-full gap-2 py-2'):
#     #                     ui.label('Upload Excel or add rows manually').classes('text-caption text-grey-7')
                        
#     #                     async def handle_upload(e: events.UploadEventArguments):
#     #                         try:
#     #                             content = e.content.read()
#     #                             temp_path = settings.BASE_DIR / 'temp_upload.xlsx'
#     #                             with open(temp_path, 'wb') as f:
#     #                                 f.write(content)
                                
#     #                             headers, data_rows = cos_generator.parse_excel_data(str(temp_path))
                                
#     #                             if data_rows:
#     #                                 ui_state['headers'] = headers
#     #                                 ui_state['data_rows'] = data_rows
#     #                                 update_data_table(data_table, ui_state['data_rows'])
#     #                                 row_count_label.text = f'{len(data_rows)} rows loaded'
#     #                             else:
#     #                                 row_count_label.text = 'No data found'
                                
#     #                             temp_path.unlink(missing_ok=True)
#     #                         except Exception as ex:
#     #                             logger.error(f"Upload error: {ex}")
#     #                             row_count_label.text = f'Error: {str(ex)}'
                        
#     #                     ui.upload(label='Upload Excel', on_upload=handle_upload, auto_upload=True).props('accept=".xlsx,.xls" flat bordered').classes('w-full')
#     #                     row_count_label = ui.label('0 rows loaded').classes('text-caption text-grey-7')
                
#     #             # Output Options
#     #             with ui.expansion('Output Options', icon='output').classes('w-full').props('default-opened dense'):
#     #                 with ui.column().classes('w-full gap-2 py-2'):
#     #                     with ui.row().classes('gap-4'):
#     #                         output_pdf = ui.checkbox('PDF', value=True).props('dense')
#     #                         output_word = ui.checkbox('Word (.docx)', value=False).props('dense')
                        
#     #                     name_field = ui.select(
#     #                         label='Filename from field',
#     #                         options=['certNum', 'SerialNum', 'CustomerRefNum'],
#     #                         value='certNum'
#     #                     ).props('outlined dense').classes('w-full')
                
#     #             # Spacer to push generate button to bottom
#     #             ui.element('div').classes('flex-1')
                
#     #             # Generate Section
#     #             with ui.column().classes('w-full p-4 gap-2'):
#     #                 status_message = ui.label().classes('text-caption text-center')
                    
#     #                 generate_btn = ui.button(
#     #                     'Generate Documents',
#     #                     icon='play_arrow',
#     #                     color='positive',
#     #                     on_click=lambda: asyncio.create_task(start_generation(
#     #                         ui_state, template_select.value,
#     #                         output_pdf.value, output_word.value,
#     #                         name_field.value, status_message, progress_bar,
#     #                         results_container, results_card
#     #                     ))
#     #                 ).props('no-caps').classes('w-full').style('height: 44px;')
                    
#     #                 progress_bar = ui.linear_progress(value=0).classes('w-full')
#     #                 progress_bar.visible = False
        
#     #     # MIDDLE: Data Table
#     #     with ui.card().classes('table-card'):
#     #         with ui.row().classes('w-full items-center justify-between p-4 bg-grey-1'):
#     #             with ui.row().classes('items-center gap-2'):
#     #                 ui.icon('table_chart').classes('text-h5 text-teal')
#     #                 ui.label('Certificate Data').classes('text-h6 text-weight-bold')
                
#     #             with ui.row().classes('gap-2'):
#     #                 ui.button('Add Row', icon='add', on_click=lambda: add_row(ui_state, data_table)).props('flat dense color=primary')
#     #                 ui.button('Clear All', icon='delete_sweep', on_click=lambda: clear_data(ui_state, data_table, row_count_label)).props('flat dense color=negative')
            
#     #         with ui.scroll_area().classes('w-full flex-1'):
#     #             data_table = ui.column().classes('w-full')
#     #             with data_table:
#     #                 ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
        
#     #     # RIGHT: Results Card
#     #     with ui.card().classes('results-card') as results_card:
#     #         results_card.visible = False
            
#     #         with ui.row().classes('w-full items-center justify-between p-4 bg-grey-1'):
#     #             with ui.row().classes('items-center gap-2'):
#     #                 ui.icon('folder_open').classes('text-h5 text-orange')
#     #                 ui.label('Generated Files').classes('text-h6 text-weight-bold')
                
#     #             with ui.row().classes('gap-1'):
#     #                 ui.button(icon='folder', on_click=lambda: open_output_folder()).props('flat dense').tooltip('Open folder')
#     #                 ui.button(
#     #                     icon='cloud_upload',
#     #                     on_click=lambda: show_upload_dialog(ui_state, results_container)
#     #                 ).props('flat dense color=primary').tooltip('Upload to Merit')
            
#     #         with ui.scroll_area().classes('w-full flex-1'):
#     #             results_container = ui.column().classes('w-full p-2 gap-2')
#     # Main container - 3 columns
#     with ui.element('div').classes('cos-main-container'):
        
#         # LEFT: Configuration Card
#         with ui.card().classes('config-card'):
#             # Header
#             with ui.row().classes('w-full items-center p-3 bg-grey-1'):
#                 ui.icon('settings').classes('text-primary')
#                 ui.label('Configuration').classes('text-subtitle1 text-weight-bold')
            
#             # Content - scrollable
#             with ui.column().classes('w-full gap-0 card-content p-2'):
                
#                 # Template Selection
#                 with ui.expansion('Word Template', icon='article').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         templates = cos_generator.get_available_templates()
#                         with ui.row().classes('w-full items-center gap-2'):
#                             template_select = ui.select(
#                                 label='Select template',
#                                 options=templates if templates else ['No templates found'],
#                                 value=templates[0] if templates else None
#                             ).props('outlined dense').classes('flex-1')
#                             ui.button(icon='folder_open', on_click=lambda: open_template_folder()).props('flat dense')
                
#                 # Common Fields
#                 with ui.expansion('Common Fields', icon='content_copy').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         ui.label('Applied to all documents').classes('text-caption text-grey-7')
                        
#                         riser_input = ui.input(label='Riser Type').props('outlined dense').classes('w-full')
#                         riser_input.on('blur', lambda e: set_common_field(ui_state, 'RiserType', riser_input.value))
                        
#                         customer_input = ui.input(label='Customer').props('outlined dense').classes('w-full')
#                         customer_input.on('blur', lambda e: set_common_field(ui_state, 'Customer', customer_input.value))
                        
#                         project_input = ui.input(label='Project No').props('outlined dense').classes('w-full')
#                         project_input.on('blur', lambda e: set_common_field(ui_state, 'ProjectNo', project_input.value))
                        
#                         rig_input = ui.input(label='Rig').props('outlined dense').classes('w-full')
#                         rig_input.on('blur', lambda e: set_common_field(ui_state, 'Rig', rig_input.value))
                
#                 # Data Source
#                 with ui.expansion('Data Source', icon='upload_file').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         ui.label('Upload Excel or add rows manually').classes('text-caption text-grey-7')
                        
#                         async def handle_upload(e: events.UploadEventArguments):
#                             try:
#                                 content = e.content.read()
#                                 temp_path = settings.BASE_DIR / 'temp_upload.xlsx'
#                                 with open(temp_path, 'wb') as f:
#                                     f.write(content)
                                
#                                 headers, data_rows = cos_generator.parse_excel_data(str(temp_path))
                                
#                                 if data_rows:
#                                     ui_state['headers'] = headers
#                                     ui_state['data_rows'] = data_rows
#                                     update_data_table(data_table, ui_state['data_rows'])
#                                     row_count_label.text = f'{len(data_rows)} rows loaded'
#                                 else:
#                                     row_count_label.text = 'No data found'
                                
#                                 temp_path.unlink(missing_ok=True)
#                             except Exception as ex:
#                                 logger.error(f"Upload error: {ex}")
#                                 row_count_label.text = f'Error: {str(ex)}'
                        
#                         ui.upload(label='Upload Excel', on_upload=handle_upload, auto_upload=True).props('accept=".xlsx,.xls" flat bordered').classes('w-full')
#                         row_count_label = ui.label('0 rows loaded').classes('text-caption text-grey-7')
                
#                 # Output Options
#                 with ui.expansion('Output Options', icon='output').classes('w-full').props('default-opened dense'):
#                     with ui.column().classes('w-full gap-2 py-2'):
#                         with ui.row().classes('gap-4'):
#                             output_pdf = ui.checkbox('PDF', value=True).props('dense')
#                             output_word = ui.checkbox('Word (.docx)', value=False).props('dense')
                        
#                         name_field = ui.select(
#                             label='Filename from field',
#                             options=['certNum', 'SerialNum', 'CustomerRefNum'],
#                             value='certNum'
#                         ).props('outlined dense').classes('w-full')
            
#             # Footer - Generate button (always at bottom)
#             with ui.column().classes('w-full p-3 gap-2 border-t'):
#                 status_message = ui.label().classes('text-caption text-center')
                
#                 progress_bar = ui.linear_progress(value=0).classes('w-full')
#                 progress_bar.visible = False
                
#                 ui.button(
#                     'Generate Documents',
#                     icon='play_arrow',
#                     color='positive',
#                     on_click=lambda: asyncio.create_task(start_generation(
#                         ui_state, template_select.value,
#                         output_pdf.value, output_word.value,
#                         name_field.value, status_message, progress_bar,
#                         results_container, results_card
#                     ))
#                 ).props('no-caps').classes('w-full')
        
#         # MIDDLE: Data Table
#         with ui.card().classes('table-card' ):
#             # Header
#             with ui.row().classes('w-full items-center justify-between p-3 bg-grey-1'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('table_chart').classes('text-teal')
#                     ui.label('Certificate Data').classes('text-subtitle1 text-weight-bold')
                
#                 with ui.row().classes('gap-2'):
#                     ui.button('Add Row', icon='add', on_click=lambda: add_row(ui_state, data_table)).props('flat dense')
#                     ui.button('Clear All', icon='delete_sweep', on_click=lambda: clear_data(ui_state, data_table, row_count_label)).props('flat dense color=negative')
            
#             # Content - scrollable
#             with ui.scroll_area().classes('w-full card-content'):
#                 data_table = ui.column().classes('w-full p-2')
#                 with data_table:
#                     ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
        
#         # RIGHT: Results Card (hidden until files generated)
#         with ui.card().classes('results-card') as results_card:
#             results_card.visible = False
            
#             # Header
#             with ui.row().classes('w-full items-center justify-between p-3 bg-grey-1'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('folder_open').classes('text-orange')
#                     ui.label('Generated Files').classes('text-subtitle1 text-weight-bold')
                
#                 with ui.row().classes('gap-1'):
#                     ui.button(icon='folder', on_click=lambda: open_output_folder()).props('flat dense')
#                     ui.button(icon='cloud_upload', on_click=lambda: show_upload_dialog(ui_state, results_container)).props('flat dense color=primary')
            
#             # Content - scrollable
#             with ui.scroll_area().classes('w-full card-content'):
#                 results_container = ui.column().classes('w-full p-2 gap-2')

    
#     # Initialize template path
#     if templates:
#         ui_state['template_path'] = cos_generator.template_dir / templates[0]
    
#     # Auto-login with saved credentials
#     creds = auth_manager.load_saved_credentials()
#     if creds:
#         asyncio.create_task(auto_login(creds['email'], creds['password'], ui_state))


# def show_login_dialog(ui_state: dict):
#     """Show login dialog (same as disposition)"""
#     with ui.dialog() as dialog, ui.card().classes('p-6').style('min-width: 400px;'):
#         with ui.column().classes('w-full gap-4'):
#             with ui.row().classes('items-center gap-2'):
#                 ui.icon('login').classes('text-primary text-2xl')
#                 ui.label('Login to Merit').classes('text-h5 text-weight-bold')
            
#             ui.separator()
            
#             email_input = ui.input(label='Email', placeholder='your@email.com').props('outlined dense').classes('w-full')
#             password_input = ui.input(label='Password', password=True, password_toggle_button=True).props('outlined dense').classes('w-full')
#             remember_me = ui.checkbox('Remember me', value=True).props('dense')
            
#             login_message = ui.label().classes('text-caption text-center')
            
#             with ui.row().classes('w-full justify-end gap-2'):
#                 ui.button('Cancel', on_click=dialog.close).props('flat')
#                 ui.button(
#                     'Login',
#                     icon='login',
#                     on_click=lambda: do_login(
#                         email_input.value, password_input.value, remember_me.value,
#                         login_message, dialog, ui_state
#                     )
#                 ).props('color=primary')
    
#     dialog.open()


# def do_login(email: str, password: str, remember: bool, login_message, dialog, ui_state: dict):
#     """Perform login"""
#     if not email or not password:
#         login_message.text = '⚠️ Please enter email and password'
#         login_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     login_message.text = 'Logging in...'
#     login_message.classes(replace='text-caption text-info text-center')
    
#     asyncio.create_task(async_do_login(email, password, remember, login_message, dialog, ui_state))


# async def async_do_login(email: str, password: str, remember: bool, login_message, dialog, ui_state: dict):
#     """Async login"""
#     success = await asyncio.get_event_loop().run_in_executor(
#         None,
#         lambda: auth.login(email, password, remember)
#     )
    
#     if success:
#         login_message.text = '✓ Login successful!'
#         login_message.classes(replace='text-caption text-positive text-center')
        
#         if ui_state.get('auth_status'):
#             ui_state['auth_status'].text = email.split('@')[0]
#         if ui_state.get('login_btn'):
#             ui_state['login_btn'].visible = False
#         if ui_state.get('logout_btn'):
#             ui_state['logout_btn'].visible = True
        
#         logger.info(f"User logged in: {email}")
        
#         # Refresh sites after login
#         await asyncio.get_event_loop().run_in_executor(None, lambda: fetch_and_save_sites(auth))
        
#         dialog.close()
#     else:
#         login_message.text = '✗ Invalid email or password'
#         login_message.classes(replace='text-caption text-negative text-center')


# async def auto_login(email: str, password: str, ui_state: dict):
#     """Auto login with saved credentials"""
#     success = await asyncio.get_event_loop().run_in_executor(
#         None,
#         lambda: auth.login(email, password, True)
#     )
    
#     if success:
#         if ui_state.get('auth_status'):
#             ui_state['auth_status'].text = email.split('@')[0]
#         if ui_state.get('login_btn'):
#             ui_state['login_btn'].visible = False
#         if ui_state.get('logout_btn'):
#             ui_state['logout_btn'].visible = True
        
#         # Refresh sites after login
#         await asyncio.get_event_loop().run_in_executor(None, lambda: fetch_and_save_sites(auth))
        
#         logger.info(f"Auto-login successful: {email}")


# def handle_logout(ui_state: dict):
#     """Handle logout"""
#     session.end_current()
    
#     if ui_state.get('auth_status'):
#         ui_state['auth_status'].text = 'Not logged in'
#     if ui_state.get('login_btn'):
#         ui_state['login_btn'].visible = True
#     if ui_state.get('logout_btn'):
#         ui_state['logout_btn'].visible = False
    
#     logger.info("User logged out")


# def show_upload_dialog(ui_state: dict, results_container):
#     """Show upload dialog with site selection - same pattern as disposition"""
#     if not auth_manager.is_authenticated():
#         show_login_dialog(ui_state)
#         return
    
#     pdf_files = [f for f in ui_state['generated_files'] if f['type'] == 'pdf' and f.get('upload_status') != 'success']
    
#     if not pdf_files:
#         return
    
#     with ui.dialog() as dialog, ui.card().classes('p-6').style('min-width: 550px;'):
#         with ui.column().classes('w-full gap-4'):
#             with ui.row().classes('items-center gap-2'):
#                 ui.icon('cloud_upload').classes('text-primary text-2xl')
#                 ui.label('Upload to Merit').classes('text-h5 text-weight-bold')
            
#             ui.separator()
            
#             ui.label(f'{len(pdf_files)} certificates ready to upload').classes('text-body2')
            
#             # Site selection - SAME PATTERN AS DISPOSITION
#             with ui.column().classes('w-full gap-2'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('location_on').classes('text-primary')
#                     ui.label('Select Target Site').classes('text-subtitle1 text-weight-medium')
                    
#                     # Refresh button
#                     def do_refresh():
#                         sites = fetch_and_save_sites()
#                         if sites:
#                             site_select.options = {site['id']: f"{site['name']} ({site.get('account', '')})" for site in sites}
#                             site_select.update()
                    
#                     ui.button(icon='refresh', on_click=do_refresh).props('flat dense size=sm').tooltip('Refresh sites from server')
                
#                 # Load sites from JSON (cached)
#                 sites = load_sites()
#                 site_select = ui.select(
#                     label='Search and select site',
#                     options={site['id']: f"{site['name']} ({site.get('account', '')})" for site in sites},
#                     with_input=True  # ← KEY: Enables search/filter
#                 ).props('outlined use-input').classes('w-full')
            
#             # Issued By
#             issued_by_input = ui.input(label='Issued By', value='Drew Freeman').props('outlined dense').classes('w-full')
            
#             upload_status = ui.label().classes('text-caption text-center')
#             upload_progress = ui.linear_progress(value=0).classes('w-full')
#             upload_progress.visible = False
            
#             ui.separator()
            
#             with ui.row().classes('w-full justify-end gap-2'):
#                 ui.button('Cancel', on_click=dialog.close).props('flat')
                
#                 async def do_upload():
#                     if not site_select.value:
#                         upload_status.text = '⚠️ Please select a site'
#                         upload_status.classes(replace='text-caption text-warning text-center')
#                         return
                    
#                     upload_progress.visible = True
#                     upload_status.text = 'Uploading...'
#                     upload_status.classes(replace='text-caption text-info text-center')
                    
#                     result = await asyncio.get_event_loop().run_in_executor(
#                         None,
#                         lambda: run_upload(pdf_files, site_select.value, issued_by_input.value)
#                     )
                    
#                     upload_progress.visible = False
                    
#                     success_count = result['success']
#                     total = result['total']
                    
#                     if success_count == total:
#                         upload_status.text = f'✓ Uploaded {success_count}/{total} certificates!'
#                         upload_status.classes(replace='text-caption text-positive text-center')
#                     else:
#                         upload_status.text = f'⚠️ Uploaded {success_count}/{total}'
#                         upload_status.classes(replace='text-caption text-warning text-center')
                    
#                     # Update results panel
#                     update_results_panel(results_container, ui_state['generated_files'])
                
#                 ui.button('Upload', icon='cloud_upload', on_click=lambda: asyncio.create_task(do_upload())).props('color=primary')
    
#     dialog.open()


# def run_upload(pdf_files: list, site_id: str, issued_by: str) -> dict:
#     """Run upload to Merit"""
#     uploader = COSUploader()
#     uploader.cookies = auth_manager.cookies
#     uploader.session.cookies.update(auth_manager.cookies)
    
#     success_count = 0
    
#     for file_info in pdf_files:
#         try:
#             riser_info = uploader.find_riser_by_serial(site_id, file_info['serial'])
            
#             if not riser_info:
#                 file_info['upload_status'] = 'failed'
#                 file_info['upload_error'] = f"Riser not found: {file_info['serial']}"
#                 continue
            
#             issue_date = datetime.strptime(file_info['issue_date'], '%Y-%m-%d') if file_info['issue_date'] else datetime.now()
#             expiry_date = datetime.strptime(file_info['expiry_date'], '%Y-%m-%d') if file_info['expiry_date'] else issue_date.replace(year=issue_date.year + 1)
            
#             success = uploader.create_certificate(
#                 riser_id=riser_info['id'],
#                 site_id=site_id,
#                 file_path=file_info['path'],
#                 certificate_number=file_info['cert_num'],
#                 issue_date=issue_date,
#                 expiry_date=expiry_date,
#                 issued_by=issued_by
#             )
            
#             if success:
#                 file_info['upload_status'] = 'success'
#                 success_count += 1
#             else:
#                 file_info['upload_status'] = 'failed'
#                 file_info['upload_error'] = 'Upload failed'
        
#         except Exception as e:
#             file_info['upload_status'] = 'failed'
#             file_info['upload_error'] = str(e)
    
#     return {'success': success_count, 'total': len(pdf_files)}


# def show_pdf_preview(file_path: str, file_name: str):
#     """Show PDF preview dialog"""
#     with ui.dialog() as dialog, ui.card().classes('pdf-preview-dialog'):
#         with ui.column().classes('w-full h-full gap-0'):
#             # Header
#             with ui.row().classes('w-full items-center justify-between p-3 bg-grey-1'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('picture_as_pdf').classes('text-red-600')
#                     ui.label(file_name).classes('text-subtitle1 text-weight-medium')
                
#                 with ui.row().classes('gap-2'):
#                     ui.button(icon='open_in_new', on_click=lambda: open_file(file_path)).props('flat dense').tooltip('Open in external app')
#                     ui.button(icon='close', on_click=dialog.close).props('flat dense')
            
#             # PDF Embed - using object tag for better compatibility
#             ui.html(f'''
#                 <object 
#                     data="file:///{file_path.replace(os.sep, '/')}" 
#                     type="application/pdf" 
#                     style="width: 100%; height: calc(85vh - 60px); border: none;">
#                     <p>Unable to display PDF. <a href="file:///{file_path.replace(os.sep, '/')}" target="_blank">Click here to open</a></p>
#                 </object>
#             ''').classes('w-full flex-1')
    
#     dialog.open()


# def set_common_field(ui_state: dict, field: str, value: str):
#     ui_state['common_fields'][field] = value


# def open_template_folder():
#     try:
#         folder = cos_generator.template_dir
#         folder.mkdir(parents=True, exist_ok=True)
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# def open_output_folder():
#     try:
#         folder = cos_generator.output_dir
#         folder.mkdir(parents=True, exist_ok=True)
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# def update_data_table(container, data_rows: list):
#     """Update data table with rows"""
#     container.clear()
    
#     if not data_rows:
#         with container:
#             ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
#         return
    
#     # Column widths - Zone at 200
#     cols = [
#         ('#', 30), ('Cert Number', 220), ('Serial Number', 180), ('RFID', 60),
#         ('Customer Ref', 90), ('Buoy Rating', 80), ('Zones', 200),
#         ('Issue Date', 130), ('Next Inspect', 130), ('', 40),
#     ]
    
#     total_width = sum(w for _, w in cols)
    
#     with container:
#         with ui.row().classes('gap-0 p-2 bg-grey-2 items-center flex-nowrap').style(f'min-width: {total_width + 100}px;'):
#             for label, width in cols:
#                 ui.label(label).style(f'width: {width}px; min-width: {width}px; flex-shrink: 0;').classes('text-weight-bold text-caption px-1')
        
#         for idx, row in enumerate(data_rows):
#             create_data_row(idx, row, data_rows, container, cols, total_width)


# def create_data_row(idx: int, row: dict, data_rows: list, container, cols, total_width: int):
#     """Create a single data row"""
#     with ui.row().classes('gap-0 p-1 items-center flex-nowrap hover:bg-grey-1').style(f'min-width: {total_width + 100}px;'):
#         with ui.element('div').style(f'width: {cols[0][1]}px; min-width: {cols[0][1]}px; flex-shrink: 0;'):
#             ui.label(str(idx + 1)).classes('text-center text-grey-7 px-1')
        
#         # certNum
#         with ui.element('div').style(f'width: {cols[1][1]}px; min-width: {cols[1][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             cert = ui.input(value=str(row.get('certNum', '') or '')).props('dense outlined').classes('w-full')
#             cert.on('blur', lambda e, i=idx, inp=cert: set_value(data_rows, i, 'certNum', inp.value))
        
#         # SerialNum
#         with ui.element('div').style(f'width: {cols[2][1]}px; min-width: {cols[2][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             serial = ui.input(value=str(row.get('SerialNum', '') or '')).props('dense outlined').classes('w-full')
#             serial.on('blur', lambda e, i=idx, inp=serial: set_value(data_rows, i, 'SerialNum', inp.value))
        
#         # RFID
#         with ui.element('div').style(f'width: {cols[3][1]}px; min-width: {cols[3][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             rfid = ui.input(value=str(row.get('RFID', '') or '')).props('dense outlined').classes('w-full')
#             rfid.on('blur', lambda e, i=idx, inp=rfid: set_value(data_rows, i, 'RFID', inp.value))
        
#         # CustomerRefNum
#         with ui.element('div').style(f'width: {cols[4][1]}px; min-width: {cols[4][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             cust = ui.input(value=str(row.get('CustomerRefNum', '') or '')).props('dense outlined').classes('w-full')
#             cust.on('blur', lambda e, i=idx, inp=cust: set_value(data_rows, i, 'CustomerRefNum', inp.value))
        
#         # BuoyRating
#         with ui.element('div').style(f'width: {cols[5][1]}px; min-width: {cols[5][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             buoy = ui.input(value=str(row.get('BuoyRating', '') or '')).props('dense outlined').classes('w-full')
#             buoy.on('blur', lambda e, i=idx, inp=buoy: set_value(data_rows, i, 'BuoyRating', inp.value))
        
#         # Zones (width 200)
#         with ui.element('div').style(f'width: {cols[6][1]}px; min-width: {cols[6][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             current_zones = row.get('Zones', '') or ''
#             zone_list = [z.strip() for z in current_zones.split(',') if z.strip()] if isinstance(current_zones, str) else list(current_zones) if current_zones else []
#             zones = ui.select(options=['A', 'B', 'C', 'D', 'E'], value=zone_list, multiple=True).props('dense outlined use-chips options-dense').classes('w-full')
#             zones.on('update:model-value', lambda e, i=idx, sel=zones: set_value(data_rows, i, 'Zones', ', '.join(sorted(sel.value)) if sel.value else ''))
        
#         # IssueDate
#         with ui.element('div').style(f'width: {cols[7][1]}px; min-width: {cols[7][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             issue_val = format_date_for_input(row.get('IssueDate', ''))
#             with ui.input(value=issue_val).props('dense outlined').classes('w-full') as issue:
#                 with ui.menu().props('no-parent-event') as menu:
#                     ui.date().bind_value(issue)
#                 with issue.add_slot('append'):
#                     ui.icon('event').on('click', menu.open).classes('cursor-pointer').style('font-size: 14px;')
#             issue.on('blur', lambda e, i=idx, inp=issue: set_value(data_rows, i, 'IssueDate', inp.value))
        
#         # NextInspectDate
#         with ui.element('div').style(f'width: {cols[8][1]}px; min-width: {cols[8][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             next_val = format_date_for_input(row.get('NextInspectDate', ''))
#             with ui.input(value=next_val).props('dense outlined').classes('w-full') as next_inp:
#                 with ui.menu().props('no-parent-event') as menu2:
#                     ui.date().bind_value(next_inp)
#                 with next_inp.add_slot('append'):
#                     ui.icon('event').on('click', menu2.open).classes('cursor-pointer').style('font-size: 14px;')
#             next_inp.on('blur', lambda e, i=idx, inp=next_inp: set_value(data_rows, i, 'NextInspectDate', inp.value))
        
#         # Delete
#         with ui.element('div').style(f'width: {cols[9][1]}px; min-width: {cols[9][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             ui.button(icon='delete', on_click=lambda e, i=idx: delete_row(i, data_rows, container)).props('flat dense color=negative size=sm')


# def set_value(data_rows: list, idx: int, field: str, value):
#     if 0 <= idx < len(data_rows):
#         data_rows[idx][field] = value


# def format_date_for_input(value) -> str:
#     if not value:
#         return ''
#     if isinstance(value, datetime):
#         return value.strftime('%Y-%m-%d')
#     if isinstance(value, str):
#         for fmt in ['%Y-%m-%d', '%d-%b-%y', '%d-%b-%Y']:
#             try:
#                 return datetime.strptime(value, fmt).strftime('%Y-%m-%d')
#             except:
#                 continue
#     return str(value) if value else ''


# def add_row(ui_state: dict, container):
#     new_row = {
#         'certNum': '', 'SerialNum': '', 'RFID': '', 'CustomerRefNum': '',
#         'BuoyRating': '', 'Zones': '', 'IssueDate': datetime.now().strftime('%Y-%m-%d'), 'NextInspectDate': ''
#     }
#     ui_state['data_rows'].append(new_row)
#     update_data_table(container, ui_state['data_rows'])


# def delete_row(idx: int, data_rows: list, container):
#     if 0 <= idx < len(data_rows):
#         data_rows.pop(idx)
#         update_data_table(container, data_rows)


# def clear_data(ui_state: dict, container, row_count_label):
#     ui_state['data_rows'] = []
#     update_data_table(container, [])
#     row_count_label.text = '0 rows loaded'


# def update_results_panel(container, generated_files: list):
#     """Update the results panel with generated files - with preview button"""
#     container.clear()
    
#     if not generated_files:
#         with container:
#             ui.label('No files generated yet').classes('text-center text-grey-6 py-4')
#         return
    
#     with container:
#         for file_info in generated_files:
#             # Fixed height card
#             with ui.card().classes('w-full file-card p-2'):
#                 with ui.row().classes('w-full h-full items-center gap-2'):
#                     # File icon
#                     icon_name = 'picture_as_pdf' if file_info['type'] == 'pdf' else 'description'
#                     icon_color = 'text-red-600' if file_info['type'] == 'pdf' else 'text-blue-600'
#                     ui.icon(icon_name).classes(f'text-2xl {icon_color}')
                    
#                     # File info
#                     with ui.column().classes('flex-1 gap-0 overflow-hidden'):
#                         ui.label(file_info['name']).classes('text-body2 text-weight-medium truncate')
#                         ui.label(f"Serial: {file_info.get('serial', 'N/A')}").classes('text-caption text-grey-7')
                    
#                     # Status indicator
#                     status = file_info.get('upload_status', 'ready')
#                     if status == 'success':
#                         ui.icon('cloud_done').classes('text-positive').tooltip('Uploaded')
#                     elif status == 'failed':
#                         ui.icon('cloud_off').classes('text-negative').tooltip(file_info.get('upload_error', 'Failed'))
#                     else:
#                         ui.icon('cloud_queue').classes('text-grey-5').tooltip('Ready to upload')
                    
#                     # Action buttons
#                     if file_info['type'] == 'pdf':
#                         ui.button(
#                             icon='visibility',
#                             on_click=lambda f=file_info: show_pdf_preview(f['path'], f['name'])
#                         ).props('flat dense size=sm').tooltip('Preview')
                    
#                     ui.button(
#                         icon='open_in_new',
#                         on_click=lambda f=file_info['path']: open_file(f)
#                     ).props('flat dense size=sm').tooltip('Open')


# def open_file(file_path: str):
#     """Open file with default application"""
#     try:
#         if os.name == 'nt':
#             os.startfile(file_path)
#         elif sys.platform == 'darwin':
#             subprocess.Popen(['open', file_path])
#         else:
#             subprocess.Popen(['xdg-open', file_path])
#     except Exception as e:
#         logger.error(f"Error opening file: {e}")


# async def start_generation(ui_state, template_name, output_pdf, output_word, name_field, status_message, progress_bar, results_container, results_card):
#     """Start document generation"""
    
#     if not template_name or template_name == 'No templates found':
#         status_message.text = '⚠️ Please select a template'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not ui_state['data_rows']:
#         status_message.text = '⚠️ Please add data rows'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not output_pdf and not output_word:
#         status_message.text = '⚠️ Select at least one output format'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     template_path = cos_generator.template_dir / template_name
    
#     status_message.text = 'Generating...'
#     status_message.classes(replace='text-caption text-info text-center')
#     progress_bar.visible = True
#     progress_bar.value = 0
    
#     ui_state['generated_files'] = []
    
#     try:
#         common_fields = ui_state['common_fields']
#         merged_rows = [{**common_fields, **row} for row in ui_state['data_rows']]
        
#         def run_generation():
#             return cos_generator.generate_bulk(
#                 template_path=str(template_path),
#                 data_rows=merged_rows,
#                 name_field=name_field,
#                 output_pdf=output_pdf,
#                 output_word=output_word,
#                 progress_callback=None
#             )
        
#         results = await asyncio.get_event_loop().run_in_executor(None, run_generation)
        
#         success_count = sum(1 for r in results if r['success'])
#         total = len(results)
        
#         for i, result in enumerate(results):
#             row_data = ui_state['data_rows'][i] if i < len(ui_state['data_rows']) else {}
            
#             if result.get('pdf'):
#                 ui_state['generated_files'].append({
#                     'name': Path(result['pdf']).name,
#                     'path': result['pdf'],
#                     'type': 'pdf',
#                     'serial': row_data.get('SerialNum', ''),
#                     'cert_num': row_data.get('certNum', ''),
#                     'issue_date': row_data.get('IssueDate', ''),
#                     'expiry_date': row_data.get('NextInspectDate', ''),
#                     'upload_status': 'ready',
#                 })
            
#             if result.get('word'):
#                 ui_state['generated_files'].append({
#                     'name': Path(result['word']).name,
#                     'path': result['word'],
#                     'type': 'word',
#                     'serial': row_data.get('SerialNum', ''),
#                     'upload_status': 'n/a',
#                 })
        
#         update_results_panel(results_container, ui_state['generated_files'])
#         results_card.visible = True
        
#         if success_count == total:
#             status_message.text = f'✓ Generated {success_count} documents!'
#             status_message.classes(replace='text-caption text-positive text-center')
#         else:
#             status_message.text = f'⚠️ {success_count}/{total} successful'
#             status_message.classes(replace='text-caption text-warning text-center')
        
#     except Exception as e:
#         logger.error(f"Generation error: {e}")
#         status_message.text = f'✗ Error: {str(e)}'
#         status_message.classes(replace='text-caption text-negative text-center')
    
#     finally:
#         progress_bar.visible = False




# """
# COS Generator Page - Generate Certificate of Service documents
# """

# import json
# import asyncio
# import os
# import subprocess
# import sys
# from pathlib import Path
# from nicegui import ui, events, app
# from datetime import datetime
# from core.logger import logger
# from config.settings import settings
# from core.auth import AuthManager
# from modules.cos.cos_generator import COSGenerator
# from modules.cos.cos_uploader import COSUploader

# # Global state - singleton auth like disposition
# auth_manager = AuthManager()
# cos_generator = COSGenerator()


# def load_sites():
#     """Load sites from JSON (cached) - same as disposition"""
#     try:
#         if settings.SITES_FILE.exists():
#             with open(settings.SITES_FILE, 'r') as f:
#                 return json.load(f)
#     except Exception as e:
#         logger.error(f"Error loading sites: {e}")
#     return []


# def fetch_and_save_sites() -> list:
#     """Fetch sites from API and save to JSON file - same as disposition"""
#     try:
#         if not auth_manager.is_authenticated():
#             logger.warning("Cannot fetch sites - not authenticated")
#             return load_sites()
        
#         from core.api_client import MeritAPIClient
#         api = MeritAPIClient(auth_manager)
#         sites = api.get_sites()
        
#         if sites:
#             with open(settings.SITES_FILE, 'w') as f:
#                 json.dump(sites, f, indent=2)
#             logger.info(f"Saved {len(sites)} sites to {settings.SITES_FILE}")
#             return sites
#         else:
#             logger.warning("No sites fetched, using cached data")
#             return load_sites()
            
#     except Exception as e:
#         logger.error(f"Error fetching sites: {e}")
#         return load_sites()


# def create_cos_page():
#     """Create COS Generator page"""
    
#     # State
#     ui_state = {
#         'data_rows': [],
#         'headers': [],
#         'template_path': None,
#         'common_fields': {
#             'RiserType': '',
#             'Customer': '',
#             'ProjectNo': '',
#             'Rig': ''
#         },
#         'generated_files': [],
#         'login_btn': None,
#         'logout_btn': None,
#         'auth_status': None,
#     }
    
#     # CSS - Simple zoom-based responsive scaling
#     # 2560x1440 = baseline (zoom: 1), smaller screens zoom out proportionally
#     ui.add_head_html('''
#     <style>
#         /* Base layout - designed for 2560x1440 */
#         .cos-page-wrapper {
#             zoom: 1;
#         }
        
#         .cos-main-container {
#             display: flex;
#             align-items: stretch;
#             gap: 16px;
#             padding: 16px 24px;
#             height: calc(100vh - 52px);
#             width: 100%;
#             box-sizing: border-box;
#         }
        
#         .config-card,
#         .results-card {
#             width: 320px;
#             min-width: 320px;
#             max-width: 320px;
#             display: flex;
#             flex-direction: column;
#             flex-shrink: 0;
#         }
        
#         .table-card {
#             flex: 1;
#             display: flex;
#             flex-direction: column;
#             min-width: 0;
#         }
        
#         .card-content {
#             flex: 1;
#             overflow-y: auto;
#         }
        
#         .file-card {
#             border: 1px solid #e0e0e0;
#             border-radius: 6px;
#         }
#         .file-card:hover {
#             border-color: #1976d2;
#             background: #fafafa;
#         }
        
#         /* ========== ZOOM-BASED RESPONSIVE SCALING ========== */
#         /* Everything scales uniformly - fonts, inputs, icons, padding */
        
#         /* Extra large screens (2560px+) - baseline, no zoom */
#         @media (min-width: 2560px) {
#             .cos-page-wrapper {
#                 zoom: 1;
#             }
#         }
        
#         /* Large screens (1920px - 2559px) - for 1080p monitors */
#         @media (min-width: 1920px) and (max-width: 2559px) {
#             .cos-page-wrapper {
#                 zoom: 0.82;
#             }
#         }
        
#         /* Standard HD (1600px - 1919px) */
#         @media (min-width: 1600px) and (max-width: 1919px) {
#             .cos-page-wrapper {
#                 zoom: 0.72;
#             }
#         }
        
#         /* Smaller laptops (1366px - 1599px) */
#         @media (min-width: 1366px) and (max-width: 1599px) {
#             .cos-page-wrapper {
#                 zoom: 0.96;
#             }
#         }
        
#         /* Small screens (1200px - 1365px) */
#         @media (min-width: 1200px) and (max-width: 1365px) {
#             .cos-page-wrapper {
#                 zoom: 0.55;
#             }
#         }
        
#         /* Very small screens (<1200px) - stack layout */
#         @media (max-width: 1199px) {
#             .cos-page-wrapper {
#                 zoom: 0.5;
#             }
            
#             .cos-main-container {
#                 flex-direction: column;
#                 overflow-y: auto;
#                 height: auto;
#                 min-height: calc((100vh - 52px) / 0.5);
#             }
            
#             .config-card,
#             .results-card {
#                 width: 100%;
#                 max-width: 100%;
#                 min-width: 100%;
#             }
            
#             .table-card {
#                 width: 100%;
#                 max-width: 100%;
#                 min-height: 400px;
#             }
#         }
#     </style>
#     ''')
    
#     # Header with login (must be at top level, not inside wrapper)
#     with ui.header().classes('items-center justify-between shadow-md').style(
#         'background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); padding: 0.5rem 1.5rem;'
#     ):
#         with ui.row().classes('items-center gap-2'):
#             ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat dense').classes('text-white')
#             ui.icon('description').classes('text-xl')
#             ui.label('COS Generator').classes('text-h6 text-weight-medium')
        
#         # Auth section
#         with ui.row().classes('items-center gap-2 px-2 py-1 rounded').style('background: rgba(255,255,255,0.25);'):
#             ui.icon('account_circle').classes('text-lg').style('color: white;')
#             auth_status = ui.label('Not logged in').classes('text-body2 text-weight-bold').style('color: white;')
            
#             login_btn = ui.button(
#                 'Login',
#                 icon='login',
#                 on_click=lambda: show_login_dialog(ui_state)
#             ).props('flat dense size=sm').style('color: white;')
            
#             logout_btn = ui.button(
#                 'Logout',
#                 icon='logout',
#                 on_click=lambda: handle_logout(ui_state)
#             ).props('flat dense size=sm').style('color: white;')
#             logout_btn.visible = False
            
#             ui_state['auth_status'] = auth_status
#             ui_state['login_btn'] = login_btn
#             ui_state['logout_btn'] = logout_btn
    
#     # Wrapper for zoom-based scaling (main content only)
#     with ui.element('div').classes('cos-page-wrapper'):
        
#         # Main container - 3 columns
#         with ui.element('div').classes('cos-main-container'):
            
#             # LEFT: Configuration Card
#             with ui.card().classes('config-card'):
#                 # Header
#                 with ui.row().classes('w-full items-center p-3 bg-grey-1'):
#                     ui.icon('settings').classes('text-primary')
#                     ui.label('Configuration').classes('text-subtitle1 text-weight-bold')
                
#                 # Content - scrollable
#                 with ui.column().classes('w-full gap-0 card-content p-2'):
                    
#                     # Template Selection
#                     with ui.expansion('Word Template', icon='article').classes('w-full').props('default-opened dense'):
#                         with ui.column().classes('w-full gap-2 py-2'):
#                             templates = cos_generator.get_available_templates()
#                             with ui.row().classes('w-full items-center gap-2'):
#                                 template_select = ui.select(
#                                     label='Select template',
#                                     options=templates if templates else ['No templates found'],
#                                     value=templates[0] if templates else None
#                                 ).props('outlined dense').classes('flex-1')
#                                 ui.button(icon='folder_open', on_click=lambda: open_template_folder()).props('flat dense')
                    
#                     # Common Fields
#                     with ui.expansion('Common Fields', icon='content_copy').classes('w-full').props('default-opened dense'):
#                         with ui.column().classes('w-full gap-2 py-2'):
#                             ui.label('Applied to all documents').classes('text-caption text-grey-7')
                            
#                             riser_input = ui.input(label='Riser Type').props('outlined dense').classes('w-full')
#                             riser_input.on('blur', lambda e: set_common_field(ui_state, 'RiserType', riser_input.value))
                            
#                             customer_input = ui.input(label='Customer').props('outlined dense').classes('w-full')
#                             customer_input.on('blur', lambda e: set_common_field(ui_state, 'Customer', customer_input.value))
                            
#                             project_input = ui.input(label='Project No').props('outlined dense').classes('w-full')
#                             project_input.on('blur', lambda e: set_common_field(ui_state, 'ProjectNo', project_input.value))
                            
#                             rig_input = ui.input(label='Rig').props('outlined dense').classes('w-full')
#                             rig_input.on('blur', lambda e: set_common_field(ui_state, 'Rig', rig_input.value))
                    
#                     # Data Source
#                     with ui.expansion('Data Source', icon='upload_file').classes('w-full').props('default-opened dense'):
#                         with ui.column().classes('w-full gap-2 py-2'):
#                             ui.label('Upload Excel or add rows manually').classes('text-caption text-grey-7')
                            
#                             async def handle_upload(e: events.UploadEventArguments):
#                                 try:
#                                     content = e.content.read()
#                                     temp_path = settings.BASE_DIR / 'temp_upload.xlsx'
#                                     with open(temp_path, 'wb') as f:
#                                         f.write(content)
                                    
#                                     headers, data_rows = cos_generator.parse_excel_data(str(temp_path))
                                    
#                                     if data_rows:
#                                         ui_state['headers'] = headers
#                                         ui_state['data_rows'] = data_rows
#                                         update_data_table(data_table, ui_state['data_rows'])
#                                         row_count_label.text = f'{len(data_rows)} rows loaded'
#                                     else:
#                                         row_count_label.text = 'No data found'
                                    
#                                     temp_path.unlink(missing_ok=True)
#                                 except Exception as ex:
#                                     logger.error(f"Upload error: {ex}")
#                                     row_count_label.text = f'Error: {str(ex)}'
                            
#                             ui.upload(label='Upload Excel', on_upload=handle_upload, auto_upload=True).props('accept=".xlsx,.xls" flat bordered').classes('w-full')
#                             row_count_label = ui.label('0 rows loaded').classes('text-caption text-grey-7')
                    
#                     # Output Options
#                     with ui.expansion('Output Options', icon='output').classes('w-full').props('default-opened dense'):
#                         with ui.column().classes('w-full gap-2 py-2'):
#                             with ui.row().classes('gap-4'):
#                                 output_pdf = ui.checkbox('PDF', value=True).props('dense')
#                                 output_word = ui.checkbox('Word (.docx)', value=False).props('dense')
                            
#                             name_field = ui.select(
#                                 label='Filename from field',
#                                 options=['certNum', 'SerialNum', 'CustomerRefNum'],
#                                 value='certNum'
#                             ).props('outlined dense').classes('w-full')
                
#                 # Footer - Generate button (always at bottom)
#                 with ui.column().classes('w-full p-3 gap-2 border-t'):
#                     status_message = ui.label().classes('text-caption text-center')
                    
#                     progress_bar = ui.linear_progress(value=0).classes('w-full')
#                     progress_bar.visible = False
                    
#                     ui.button(
#                         'Generate Documents',
#                         icon='play_arrow',
#                         color='positive',
#                         on_click=lambda: asyncio.create_task(start_generation(
#                             ui_state, template_select.value,
#                             output_pdf.value, output_word.value,
#                             name_field.value, status_message, progress_bar,
#                             results_container, results_card
#                         ))
#                     ).props('no-caps').classes('w-full')
            
#             # MIDDLE: Data Table
#             with ui.card().classes('table-card'):
#                 # Header
#                 with ui.row().classes('w-full items-center justify-between p-3 bg-grey-1'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('table_chart').classes('text-teal')
#                         ui.label('Certificate Data').classes('text-subtitle1 text-weight-bold')
                    
#                     with ui.row().classes('gap-2'):
#                         ui.button('Add Row', icon='add', on_click=lambda: add_row(ui_state, data_table)).props('flat dense')
#                         ui.button('Clear All', icon='delete_sweep', on_click=lambda: clear_data(ui_state, data_table, row_count_label)).props('flat dense color=negative')
                
#                 # Content - scrollable
#                 with ui.scroll_area().classes('w-full card-content'):
#                     data_table = ui.column().classes('w-full p-2')
#                     with data_table:
#                         ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
            
#             # RIGHT: Results Card (hidden until files generated)
#             with ui.card().classes('results-card') as results_card:
#                 results_card.visible = False
                
#                 # Header
#                 with ui.row().classes('w-full items-center justify-between p-3 bg-grey-1'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('folder_open').classes('text-orange')
#                         ui.label('Generated Files').classes('text-subtitle1 text-weight-bold')
                    
#                     with ui.row().classes('gap-1'):
#                         ui.button(icon='folder', on_click=lambda: open_output_folder()).props('flat dense')
#                         ui.button(icon='cloud_upload', on_click=lambda: show_upload_dialog(ui_state, results_container)).props('flat dense color=primary')
                
#                 # Content - scrollable
#                 with ui.scroll_area().classes('w-full card-content'):
#                     results_container = ui.column().classes('w-full p-2 gap-2')
    
#     # Initialize template path
#     if templates:
#         ui_state['template_path'] = cos_generator.template_dir / templates[0]
    
#     # Auto-login with saved credentials
#     creds = auth_manager.load_saved_credentials()
#     if creds:
#         asyncio.create_task(auto_login(creds['email'], creds['password'], ui_state))


# def show_login_dialog(ui_state: dict):
#     """Show login dialog (same as disposition)"""
#     with ui.dialog() as dialog, ui.card().classes('p-6').style('min-width: 400px;'):
#         with ui.column().classes('w-full gap-4'):
#             with ui.row().classes('items-center gap-2'):
#                 ui.icon('login').classes('text-primary text-2xl')
#                 ui.label('Login to Merit').classes('text-h5 text-weight-bold')
            
#             ui.separator()
            
#             email_input = ui.input(label='Email', placeholder='your@email.com').props('outlined dense').classes('w-full')
#             password_input = ui.input(label='Password', password=True, password_toggle_button=True).props('outlined dense').classes('w-full')
#             remember_me = ui.checkbox('Remember me', value=True).props('dense')
            
#             login_message = ui.label().classes('text-caption text-center')
            
#             with ui.row().classes('w-full justify-end gap-2'):
#                 ui.button('Cancel', on_click=dialog.close).props('flat')
#                 ui.button(
#                     'Login',
#                     icon='login',
#                     on_click=lambda: do_login(
#                         email_input.value, password_input.value, remember_me.value,
#                         login_message, dialog, ui_state
#                     )
#                 ).props('color=primary')
    
#     dialog.open()


# def do_login(email: str, password: str, remember: bool, login_message, dialog, ui_state: dict):
#     """Perform login"""
#     if not email or not password:
#         login_message.text = '⚠️ Please enter email and password'
#         login_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     login_message.text = 'Logging in...'
#     login_message.classes(replace='text-caption text-info text-center')
    
#     asyncio.create_task(async_do_login(email, password, remember, login_message, dialog, ui_state))


# async def async_do_login(email: str, password: str, remember: bool, login_message, dialog, ui_state: dict):
#     """Async login"""
#     success = await asyncio.get_event_loop().run_in_executor(
#         None,
#         lambda: auth.login(email, password, remember)
#     )
    
#     if success:
#         login_message.text = '✓ Login successful!'
#         login_message.classes(replace='text-caption text-positive text-center')
        
#         if ui_state.get('auth_status'):
#             ui_state['auth_status'].text = email.split('@')[0]
#         if ui_state.get('login_btn'):
#             ui_state['login_btn'].visible = False
#         if ui_state.get('logout_btn'):
#             ui_state['logout_btn'].visible = True
        
#         logger.info(f"User logged in: {email}")
        
#         # Refresh sites after login
#         await asyncio.get_event_loop().run_in_executor(None, lambda: fetch_and_save_sites(auth))
        
#         dialog.close()
#     else:
#         login_message.text = '✗ Invalid email or password'
#         login_message.classes(replace='text-caption text-negative text-center')


# async def auto_login(email: str, password: str, ui_state: dict):
#     """Auto login with saved credentials"""
#     success = await asyncio.get_event_loop().run_in_executor(
#         None,
#         lambda: auth.login(email, password, True)
#     )
    
#     if success:
#         if ui_state.get('auth_status'):
#             ui_state['auth_status'].text = email.split('@')[0]
#         if ui_state.get('login_btn'):
#             ui_state['login_btn'].visible = False
#         if ui_state.get('logout_btn'):
#             ui_state['logout_btn'].visible = True
        
#         # Refresh sites after login
#         await asyncio.get_event_loop().run_in_executor(None, lambda: fetch_and_save_sites(auth))
        
#         logger.info(f"Auto-login successful: {email}")


# def handle_logout(ui_state: dict):
#     """Handle logout"""
#     session.end_current()
    
#     if ui_state.get('auth_status'):
#         ui_state['auth_status'].text = 'Not logged in'
#     if ui_state.get('login_btn'):
#         ui_state['login_btn'].visible = True
#     if ui_state.get('logout_btn'):
#         ui_state['logout_btn'].visible = False
    
#     logger.info("User logged out")


# def show_upload_dialog(ui_state: dict, results_container):
#     """Show upload dialog with site selection - same pattern as disposition"""
#     if not auth_manager.is_authenticated():
#         show_login_dialog(ui_state)
#         return
    
#     pdf_files = [f for f in ui_state['generated_files'] if f['type'] == 'pdf' and f.get('upload_status') != 'success']
    
#     if not pdf_files:
#         return
    
#     with ui.dialog() as dialog, ui.card().classes('p-6').style('min-width: 550px;'):
#         with ui.column().classes('w-full gap-4'):
#             with ui.row().classes('items-center gap-2'):
#                 ui.icon('cloud_upload').classes('text-primary text-2xl')
#                 ui.label('Upload to Merit').classes('text-h5 text-weight-bold')
            
#             ui.separator()
            
#             ui.label(f'{len(pdf_files)} certificates ready to upload').classes('text-body2')
            
#             # Site selection
#             with ui.column().classes('w-full gap-2'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('location_on').classes('text-primary')
#                     ui.label('Select Target Site').classes('text-subtitle1 text-weight-medium')
                    
#                     # Refresh button
#                     def do_refresh():
#                         sites = fetch_and_save_sites()
#                         if sites:
#                             site_select.options = {site['id']: f"{site['name']} ({site.get('account', '')})" for site in sites}
#                             site_select.update()
                    
#                     ui.button(icon='refresh', on_click=do_refresh).props('flat dense size=sm').tooltip('Refresh sites from server')
                
#                 # Load sites from JSON (cached)
#                 sites = load_sites()
#                 site_select = ui.select(
#                     label='Search and select site',
#                     options={site['id']: f"{site['name']} ({site.get('account', '')})" for site in sites},
#                     with_input=True
#                 ).props('outlined use-input').classes('w-full')
            
#             # Issued By
#             issued_by_input = ui.input(label='Issued By', value='Drew Freeman').props('outlined dense').classes('w-full')
            
#             upload_status = ui.label().classes('text-caption text-center')
#             upload_progress = ui.linear_progress(value=0).classes('w-full')
#             upload_progress.visible = False
            
#             ui.separator()
            
#             with ui.row().classes('w-full justify-end gap-2'):
#                 ui.button('Cancel', on_click=dialog.close).props('flat')
                
#                 async def do_upload():
#                     if not site_select.value:
#                         upload_status.text = '⚠️ Please select a site'
#                         upload_status.classes(replace='text-caption text-warning text-center')
#                         return
                    
#                     upload_progress.visible = True
#                     upload_status.text = 'Uploading...'
#                     upload_status.classes(replace='text-caption text-info text-center')
                    
#                     result = await asyncio.get_event_loop().run_in_executor(
#                         None,
#                         lambda: run_upload(pdf_files, site_select.value, issued_by_input.value)
#                     )
                    
#                     upload_progress.visible = False
                    
#                     success_count = result['success']
#                     total = result['total']
                    
#                     if success_count == total:
#                         upload_status.text = f'✓ Uploaded {success_count}/{total} certificates!'
#                         upload_status.classes(replace='text-caption text-positive text-center')
#                     else:
#                         upload_status.text = f'⚠️ Uploaded {success_count}/{total}'
#                         upload_status.classes(replace='text-caption text-warning text-center')
                    
#                     # Update results panel
#                     update_results_panel(results_container, ui_state['generated_files'])
                
#                 ui.button('Upload', icon='cloud_upload', on_click=lambda: asyncio.create_task(do_upload())).props('color=primary')
    
#     dialog.open()


# def run_upload(pdf_files: list, site_id: str, issued_by: str) -> dict:
#     """Run upload to Merit"""
#     uploader = COSUploader()
#     uploader.cookies = auth_manager.cookies
#     uploader.session.cookies.update(auth_manager.cookies)
    
#     success_count = 0
    
#     for file_info in pdf_files:
#         try:
#             riser_info = uploader.find_riser_by_serial(site_id, file_info['serial'])
            
#             if not riser_info:
#                 file_info['upload_status'] = 'failed'
#                 file_info['upload_error'] = f"Riser not found: {file_info['serial']}"
#                 continue
            
#             issue_date = datetime.strptime(file_info['issue_date'], '%Y-%m-%d') if file_info['issue_date'] else datetime.now()
#             expiry_date = datetime.strptime(file_info['expiry_date'], '%Y-%m-%d') if file_info['expiry_date'] else issue_date.replace(year=issue_date.year + 1)
            
#             success = uploader.create_certificate(
#                 riser_id=riser_info['id'],
#                 site_id=site_id,
#                 file_path=file_info['path'],
#                 certificate_number=file_info['cert_num'],
#                 issue_date=issue_date,
#                 expiry_date=expiry_date,
#                 issued_by=issued_by
#             )
            
#             if success:
#                 file_info['upload_status'] = 'success'
#                 success_count += 1
#             else:
#                 file_info['upload_status'] = 'failed'
#                 file_info['upload_error'] = 'Upload failed'
        
#         except Exception as e:
#             file_info['upload_status'] = 'failed'
#             file_info['upload_error'] = str(e)
    
#     return {'success': success_count, 'total': len(pdf_files)}


# def show_pdf_preview(file_path: str, file_name: str):
#     """Show PDF preview dialog"""
#     with ui.dialog() as dialog, ui.card().classes('pdf-preview-dialog'):
#         with ui.column().classes('w-full h-full gap-0'):
#             # Header
#             with ui.row().classes('w-full items-center justify-between p-3 bg-grey-1'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('picture_as_pdf').classes('text-red-600')
#                     ui.label(file_name).classes('text-subtitle1 text-weight-medium')
                
#                 with ui.row().classes('gap-2'):
#                     ui.button(icon='open_in_new', on_click=lambda: open_file(file_path)).props('flat dense').tooltip('Open in external app')
#                     ui.button(icon='close', on_click=dialog.close).props('flat dense')
            
#             # PDF Embed
#             ui.html(f'''
#                 <object 
#                     data="file:///{file_path.replace(os.sep, '/')}" 
#                     type="application/pdf" 
#                     style="width: 100%; height: calc(85vh - 60px); border: none;">
#                     <p>Unable to display PDF. <a href="file:///{file_path.replace(os.sep, '/')}" target="_blank">Click here to open</a></p>
#                 </object>
#             ''').classes('w-full flex-1')
    
#     dialog.open()


# def set_common_field(ui_state: dict, field: str, value: str):
#     ui_state['common_fields'][field] = value


# def open_template_folder():
#     try:
#         folder = cos_generator.template_dir
#         folder.mkdir(parents=True, exist_ok=True)
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# def open_output_folder():
#     try:
#         folder = cos_generator.output_dir
#         folder.mkdir(parents=True, exist_ok=True)
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# def update_data_table(container, data_rows: list):
#     """Update data table with rows"""
#     container.clear()
    
#     if not data_rows:
#         with container:
#             ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
#         return
    
#     # Column widths
#     cols = [
#         ('#', 30), ('Cert Number', 200), ('Serial Number', 160), ('RFID', 55),
#         ('Customer Ref', 85), ('Buoy Rating', 75), ('Zones', 180),
#         ('Issue Date', 120), ('Next Inspect', 120), ('', 35),
#     ]
    
#     total_width = sum(w for _, w in cols)
    
#     with container:
#         with ui.row().classes('gap-0 p-2 bg-grey-2 items-center flex-nowrap').style(f'min-width: {total_width + 50}px;'):
#             for label, width in cols:
#                 ui.label(label).style(f'width: {width}px; min-width: {width}px; flex-shrink: 0;').classes('text-weight-bold text-caption px-1')
        
#         for idx, row in enumerate(data_rows):
#             create_data_row(idx, row, data_rows, container, cols, total_width)


# def create_data_row(idx: int, row: dict, data_rows: list, container, cols, total_width: int):
#     """Create a single data row"""
#     with ui.row().classes('gap-0 p-1 items-center flex-nowrap hover:bg-grey-1').style(f'min-width: {total_width + 50}px;'):
#         with ui.element('div').style(f'width: {cols[0][1]}px; min-width: {cols[0][1]}px; flex-shrink: 0;'):
#             ui.label(str(idx + 1)).classes('text-center text-grey-7 px-1')
        
#         # certNum
#         with ui.element('div').style(f'width: {cols[1][1]}px; min-width: {cols[1][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             cert = ui.input(value=str(row.get('certNum', '') or '')).props('dense outlined').classes('w-full')
#             cert.on('blur', lambda e, i=idx, inp=cert: set_value(data_rows, i, 'certNum', inp.value))
        
#         # SerialNum
#         with ui.element('div').style(f'width: {cols[2][1]}px; min-width: {cols[2][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             serial = ui.input(value=str(row.get('SerialNum', '') or '')).props('dense outlined').classes('w-full')
#             serial.on('blur', lambda e, i=idx, inp=serial: set_value(data_rows, i, 'SerialNum', inp.value))
        
#         # RFID
#         with ui.element('div').style(f'width: {cols[3][1]}px; min-width: {cols[3][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             rfid = ui.input(value=str(row.get('RFID', '') or '')).props('dense outlined').classes('w-full')
#             rfid.on('blur', lambda e, i=idx, inp=rfid: set_value(data_rows, i, 'RFID', inp.value))
        
#         # CustomerRefNum
#         with ui.element('div').style(f'width: {cols[4][1]}px; min-width: {cols[4][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             cust = ui.input(value=str(row.get('CustomerRefNum', '') or '')).props('dense outlined').classes('w-full')
#             cust.on('blur', lambda e, i=idx, inp=cust: set_value(data_rows, i, 'CustomerRefNum', inp.value))
        
#         # BuoyRating
#         with ui.element('div').style(f'width: {cols[5][1]}px; min-width: {cols[5][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             buoy = ui.input(value=str(row.get('BuoyRating', '') or '')).props('dense outlined').classes('w-full')
#             buoy.on('blur', lambda e, i=idx, inp=buoy: set_value(data_rows, i, 'BuoyRating', inp.value))
        
#         # Zones
#         with ui.element('div').style(f'width: {cols[6][1]}px; min-width: {cols[6][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             current_zones = row.get('Zones', '') or ''
#             zone_list = [z.strip() for z in current_zones.split(',') if z.strip()] if isinstance(current_zones, str) else list(current_zones) if current_zones else []
#             zones = ui.select(options=['A', 'B', 'C', 'D', 'E'], value=zone_list, multiple=True).props('dense outlined use-chips options-dense').classes('w-full')
#             zones.on('update:model-value', lambda e, i=idx, sel=zones: set_value(data_rows, i, 'Zones', ', '.join(sorted(sel.value)) if sel.value else ''))
        
#         # IssueDate
#         with ui.element('div').style(f'width: {cols[7][1]}px; min-width: {cols[7][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             issue_val = format_date_for_input(row.get('IssueDate', ''))
#             with ui.input(value=issue_val).props('dense outlined').classes('w-full') as issue:
#                 with ui.menu().props('no-parent-event') as menu:
#                     ui.date().bind_value(issue)
#                 with issue.add_slot('append'):
#                     ui.icon('event').on('click', menu.open).classes('cursor-pointer').style('font-size: 14px;')
#             issue.on('blur', lambda e, i=idx, inp=issue: set_value(data_rows, i, 'IssueDate', inp.value))
        
#         # NextInspectDate
#         with ui.element('div').style(f'width: {cols[8][1]}px; min-width: {cols[8][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             next_val = format_date_for_input(row.get('NextInspectDate', ''))
#             with ui.input(value=next_val).props('dense outlined').classes('w-full') as next_inp:
#                 with ui.menu().props('no-parent-event') as menu2:
#                     ui.date().bind_value(next_inp)
#                 with next_inp.add_slot('append'):
#                     ui.icon('event').on('click', menu2.open).classes('cursor-pointer').style('font-size: 14px;')
#             next_inp.on('blur', lambda e, i=idx, inp=next_inp: set_value(data_rows, i, 'NextInspectDate', inp.value))
        
#         # Delete
#         with ui.element('div').style(f'width: {cols[9][1]}px; min-width: {cols[9][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             ui.button(icon='delete', on_click=lambda e, i=idx: delete_row(i, data_rows, container)).props('flat dense color=negative size=sm')


# def set_value(data_rows: list, idx: int, field: str, value):
#     if 0 <= idx < len(data_rows):
#         data_rows[idx][field] = value


# def format_date_for_input(value) -> str:
#     if not value:
#         return ''
#     if isinstance(value, datetime):
#         return value.strftime('%Y-%m-%d')
#     if isinstance(value, str):
#         for fmt in ['%Y-%m-%d', '%d-%b-%y', '%d-%b-%Y']:
#             try:
#                 return datetime.strptime(value, fmt).strftime('%Y-%m-%d')
#             except:
#                 continue
#     return str(value) if value else ''


# def add_row(ui_state: dict, container):
#     new_row = {
#         'certNum': '', 'SerialNum': '', 'RFID': '', 'CustomerRefNum': '',
#         'BuoyRating': '', 'Zones': '', 'IssueDate': datetime.now().strftime('%Y-%m-%d'), 'NextInspectDate': ''
#     }
#     ui_state['data_rows'].append(new_row)
#     update_data_table(container, ui_state['data_rows'])


# def delete_row(idx: int, data_rows: list, container):
#     if 0 <= idx < len(data_rows):
#         data_rows.pop(idx)
#         update_data_table(container, data_rows)


# def clear_data(ui_state: dict, container, row_count_label):
#     ui_state['data_rows'] = []
#     update_data_table(container, [])
#     row_count_label.text = '0 rows loaded'


# def update_results_panel(container, generated_files: list):
#     """Update the results panel with generated files"""
#     container.clear()
    
#     if not generated_files:
#         with container:
#             ui.label('No files generated yet').classes('text-center text-grey-6 py-4')
#         return
    
#     with container:
#         for file_info in generated_files:
#             with ui.card().classes('w-full file-card p-2'):
#                 with ui.row().classes('w-full h-full items-center gap-2'):
#                     # File icon
#                     icon_name = 'picture_as_pdf' if file_info['type'] == 'pdf' else 'description'
#                     icon_color = 'text-red-600' if file_info['type'] == 'pdf' else 'text-blue-600'
#                     ui.icon(icon_name).classes(f'text-2xl {icon_color}')
                    
#                     # File info
#                     with ui.column().classes('flex-1 gap-0 overflow-hidden'):
#                         ui.label(file_info['name']).classes('text-body2 text-weight-medium truncate')
#                         ui.label(f"Serial: {file_info.get('serial', 'N/A')}").classes('text-caption text-grey-7')
                    
#                     # Status indicator
#                     status = file_info.get('upload_status', 'ready')
#                     if status == 'success':
#                         ui.icon('cloud_done').classes('text-positive').tooltip('Uploaded')
#                     elif status == 'failed':
#                         ui.icon('cloud_off').classes('text-negative').tooltip(file_info.get('upload_error', 'Failed'))
#                     else:
#                         ui.icon('cloud_queue').classes('text-grey-5').tooltip('Ready to upload')
                    
#                     # Action buttons
#                     if file_info['type'] == 'pdf':
#                         ui.button(
#                             icon='visibility',
#                             on_click=lambda f=file_info: show_pdf_preview(f['path'], f['name'])
#                         ).props('flat dense size=sm').tooltip('Preview')
                    
#                     ui.button(
#                         icon='open_in_new',
#                         on_click=lambda f=file_info['path']: open_file(f)
#                     ).props('flat dense size=sm').tooltip('Open')


# def open_file(file_path: str):
#     """Open file with default application"""
#     try:
#         if os.name == 'nt':
#             os.startfile(file_path)
#         elif sys.platform == 'darwin':
#             subprocess.Popen(['open', file_path])
#         else:
#             subprocess.Popen(['xdg-open', file_path])
#     except Exception as e:
#         logger.error(f"Error opening file: {e}")


# async def start_generation(ui_state, template_name, output_pdf, output_word, name_field, status_message, progress_bar, results_container, results_card):
#     """Start document generation"""
    
#     if not template_name or template_name == 'No templates found':
#         status_message.text = '⚠️ Please select a template'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not ui_state['data_rows']:
#         status_message.text = '⚠️ Please add data rows'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not output_pdf and not output_word:
#         status_message.text = '⚠️ Select at least one output format'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     template_path = cos_generator.template_dir / template_name
    
#     status_message.text = 'Generating...'
#     status_message.classes(replace='text-caption text-info text-center')
#     progress_bar.visible = True
#     progress_bar.value = 0
    
#     ui_state['generated_files'] = []
    
#     try:
#         common_fields = ui_state['common_fields']
#         merged_rows = [{**common_fields, **row} for row in ui_state['data_rows']]
        
#         def run_generation():
#             return cos_generator.generate_bulk(
#                 template_path=str(template_path),
#                 data_rows=merged_rows,
#                 name_field=name_field,
#                 output_pdf=output_pdf,
#                 output_word=output_word,
#                 progress_callback=None
#             )
        
#         results = await asyncio.get_event_loop().run_in_executor(None, run_generation)
        
#         success_count = sum(1 for r in results if r['success'])
#         total = len(results)
        
#         for i, result in enumerate(results):
#             row_data = ui_state['data_rows'][i] if i < len(ui_state['data_rows']) else {}
            
#             if result.get('pdf'):
#                 ui_state['generated_files'].append({
#                     'name': Path(result['pdf']).name,
#                     'path': result['pdf'],
#                     'type': 'pdf',
#                     'serial': row_data.get('SerialNum', ''),
#                     'cert_num': row_data.get('certNum', ''),
#                     'issue_date': row_data.get('IssueDate', ''),
#                     'expiry_date': row_data.get('NextInspectDate', ''),
#                     'upload_status': 'ready',
#                 })
            
#             if result.get('word'):
#                 ui_state['generated_files'].append({
#                     'name': Path(result['word']).name,
#                     'path': result['word'],
#                     'type': 'word',
#                     'serial': row_data.get('SerialNum', ''),
#                     'upload_status': 'n/a',
#                 })
        
#         update_results_panel(results_container, ui_state['generated_files'])
#         results_card.visible = True
        
#         if success_count == total:
#             status_message.text = f'✓ Generated {success_count} documents!'
#             status_message.classes(replace='text-caption text-positive text-center')
#         else:
#             status_message.text = f'⚠️ {success_count}/{total} successful'
#             status_message.classes(replace='text-caption text-warning text-center')
        
#     except Exception as e:
#         logger.error(f"Generation error: {e}")
#         status_message.text = f'✗ Error: {str(e)}'
#         status_message.classes(replace='text-caption text-negative text-center')
    
#     finally:
#         progress_bar.visible = False


















































# """
# COS Generator Page - Generate Certificate of Service documents
# """

# import json
# import asyncio
# import os
# import subprocess
# import sys
# from pathlib import Path
# from nicegui import ui, events, app
# from datetime import datetime
# from core.logger import logger
# from config.settings import settings
# from core.auth import AuthManager
# from modules.cos.cos_generator import COSGenerator
# from modules.cos.cos_uploader import COSUploader

# # Global state - singleton auth like disposition
# auth_manager = AuthManager()
# cos_generator = COSGenerator()


# def load_sites():
#     """Load sites from JSON (cached) - same as disposition"""
#     try:
#         if settings.SITES_FILE.exists():
#             with open(settings.SITES_FILE, 'r') as f:
#                 return json.load(f)
#     except Exception as e:
#         logger.error(f"Error loading sites: {e}")
#     return []


# def fetch_and_save_sites() -> list:
#     """Fetch sites from API and save to JSON file - same as disposition"""
#     try:
#         if not auth_manager.is_authenticated():
#             logger.warning("Cannot fetch sites - not authenticated")
#             return load_sites()
        
#         from core.api_client import MeritAPIClient
#         api = MeritAPIClient(auth_manager)
#         sites = api.get_sites()
        
#         if sites:
#             with open(settings.SITES_FILE, 'w') as f:
#                 json.dump(sites, f, indent=2)
#             logger.info(f"Saved {len(sites)} sites to {settings.SITES_FILE}")
#             return sites
#         else:
#             logger.warning("No sites fetched, using cached data")
#             return load_sites()
            
#     except Exception as e:
#         logger.error(f"Error fetching sites: {e}")
#         return load_sites()


# def create_cos_page():
#     """Create COS Generator page"""
    
#     # State
#     ui_state = {
#         'data_rows': [],
#         'headers': [],
#         'template_path': None,
#         'common_fields': {
#             'RiserType': '',
#             'Customer': '',
#             'ProjectNo': '',
#             'Rig': ''
#         },
#         'generated_files': [],
#         'login_btn': None,
#         'logout_btn': None,
#         'auth_status': None,
#     }
    
#     # CSS - Simple zoom-based responsive scaling
#     # 2560x1440 = baseline (zoom: 1), smaller screens zoom out proportionally
#     ui.add_head_html('''
#     <style>
#         /* Base layout - designed for 2560x1440 */
#         .cos-page-wrapper {
#             zoom: 1;
#             width: 100%;
#             display: flex;
#             justify-content: center;
#         }
        
#         .cos-main-container {
#             display: flex;
#             align-items: center; 
#             justify-content: center;  
#             gap: 16px;
#             padding: 24px;
#             height: calc(100vh - 52px);
#             width: 100%;
#             box-sizing: border-box;
            
#             margin: 0 auto;  
            
#         }
        
#         .config-card,
#         .results-card {
#             width: 500px;
#             min-width: 400px;
#             max-width: 400px;
#             display: flex;
#             flex-direction: column;
#             flex-shrink: 0;
#             align-self: stretch;  /* Make side panels full height */
#         }
        
#         .table-card {
#             flex: 1;
#             display: flex;
#             flex-direction: column;
#             min-width: 1190px;  /* Ensure minimum width */
#             max-width: 1190px;  /* Cap maximum width */
#             align-self: stretch;  /* Make table full height */
#         }
        
#         .card-content {
#             flex: 1;
#             overflow-y: auto;
#         }
        
#         .file-card {
#             border: 1px solid #e0e0e0;
#             border-radius: 6px;
#             max-width: 400px;
#         }
#         .file-card:hover {
#             border-color: #1976d2;
#             background: #fafafa;
#         }
        
#         /* ========== ZOOM-BASED RESPONSIVE SCALING ========== */
#         /* Everything scales uniformly - fonts, inputs, icons, padding */
        
#         /* Extra large screens (2560px+) - baseline, no zoom */
#         @media (min-width: 2560px) {
#             .cos-page-wrapper {
#                 zoom: 1;
#             }
#         }
        
#         /* Large screens (1920px - 2559px) - for 1080p monitors */
#         @media (min-width: 1920px) and (max-width: 2559px) {
#             .cos-page-wrapper {
#                 zoom: 0.9
#             }
#             .cos-main-container {
#                 height: calc((100vh - 52px) / 0.9);  /* Adjust for zoom */
#             }
#         }
        
#         /* Standard HD (1600px - 1919px) */
#         @media (min-width: 1600px) and (max-width: 1919px) {
#             .cos-page-wrapper {
#                 zoom: 0.7;
#             }
#             .cos-main-container {
                
#             }
                     
#         }
        
#         /* Smaller laptops (1366px - 1599px) */
#         @media (min-width: 1366px) and (max-width: 1599px) {
#             .cos-page-wrapper {
#                 zoom: 0.8;
#             }
#             .cos-main-container {
#                 max-width: 100%;
#                 padding: 16px;
#                 height: calc((100vh - 52px) / 0.83);  /* Adjust for zoom */
#             }
#             .table-card {
#                 min-width: 1200px;
#             }
#             .config-card,
#             .results-card {
#                 width: 280px;
#                 min-width: 280px;
#                 max-width: 280px;
#                 display: flex;
#                 flex-direction: column;
#                 flex-shrink: 0;
#                 align-self: stretch;  /* Make side panels full height */
#             }
#             .file-card {
#                 border: 1px solid #e0e0e0;
#                 border-radius: 6px;
#                 max-width: 220px;
#             }
                     
#         }
        
#         /* Small screens (1200px - 1365px) */
#         @media (min-width: 1200px) and (max-width: 1365px) {
#             .cos-page-wrapper {
#                 zoom: 0.55;
#             }
#             .cos-main-container {
#                 max-width: 1300px;
#             }
#             .table-card {
#                 min-width: 400px;
#             }
#         }
        
#         /* Very small screens (<1200px) - stack layout */
#         @media (max-width: 1199px) {
#             .cos-page-wrapper {
#                 zoom: 0.5;
#             }
            
#             .cos-main-container {
#                 flex-direction: column;
#                 overflow-y: auto;
#                 height: auto;
#                 min-height: calc((100vh - 52px) / 0.5);
#                 align-items: stretch;
#                 justify-content: flex-start;
#             }
            
#             .config-card,
#             .results-card {
#                 width: 100%;
#                 max-width: 100%;
#                 min-width: 100%;
#             }
            
#             .table-card {
#                 width: 100%;
#                 max-width: 100%;
#                 min-width: 100%;
#                 min-height: 400px;
#             }
#         }
#     </style>
#     ''')
    
#     # Header with login (must be at top level, not inside wrapper)
#     with ui.header().classes('items-center justify-between shadow-md').style(
#         'background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); padding: 0.5rem 1.5rem;'
#     ):
#         with ui.row().classes('items-center gap-2'):
#             ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat dense').classes('text-white')
#             ui.icon('description').classes('text-xl')
#             ui.label('COS Generator').classes('text-h6 text-weight-medium')
        
#         # Auth section
#         with ui.row().classes('items-center gap-2 px-2 py-1 rounded').style('background: rgba(255,255,255,0.25);'):
#             ui.icon('account_circle').classes('text-lg').style('color: white;')
#             auth_status = ui.label('Not logged in').classes('text-body2 text-weight-bold').style('color: white;')
            
#             login_btn = ui.button(
#                 'Login',
#                 icon='login',
#                 on_click=lambda: show_login_dialog(ui_state)
#             ).props('flat dense size=sm').style('color: white;')
            
#             logout_btn = ui.button(
#                 'Logout',
#                 icon='logout',
#                 on_click=lambda: handle_logout(ui_state)
#             ).props('flat dense size=sm').style('color: white;')
#             logout_btn.visible = False
            
#             ui_state['auth_status'] = auth_status
#             ui_state['login_btn'] = login_btn
#             ui_state['logout_btn'] = logout_btn
    
#     # Wrapper for zoom-based scaling (main content only)
#     with ui.element('div').classes('cos-page-wrapper'):
        
#         # Main container - 3 columns
#         with ui.element('div').classes('cos-main-container'):
            
#             # LEFT: Configuration Card
#             with ui.card().classes('config-card'):
#                 # Header
#                 with ui.row().classes('w-full items-center p-3 bg-grey-1'):
#                     ui.icon('settings').classes('text-primary')
#                     ui.label('Configuration').classes('text-subtitle1 text-weight-bold')
                
#                 # Content - scrollable
#                 with ui.column().classes('w-full gap-0 card-content p-2'):
                    
#                     # Template Selection
#                     with ui.expansion('Word Template', icon='article').classes('w-full').props('default-opened dense'):
#                         with ui.column().classes('w-full gap-2 py-2'):
#                             templates = cos_generator.get_available_templates()
#                             with ui.row().classes('w-full items-center gap-2'):
#                                 template_select = ui.select(
#                                     label='Select template',
#                                     options=templates if templates else ['No templates found'],
#                                     value=templates[0] if templates else None
#                                 ).props('outlined dense').classes('flex-1')
#                                 ui.button(icon='folder_open', on_click=lambda: open_template_folder()).props('flat dense')
                    
#                     # Common Fields
#                     with ui.expansion('Common Fields', icon='content_copy').classes('w-full').props('default-opened dense'):
#                         with ui.column().classes('w-full gap-2 py-2'):
#                             ui.label('Applied to all documents').classes('text-caption text-grey-7')
                            
#                             riser_input = ui.input(label='Riser Type').props('outlined dense').classes('w-full')
#                             riser_input.on('blur', lambda e: set_common_field(ui_state, 'RiserType', riser_input.value))
                            
#                             customer_input = ui.input(label='Customer').props('outlined dense').classes('w-full')
#                             customer_input.on('blur', lambda e: set_common_field(ui_state, 'Customer', customer_input.value))
                            
#                             project_input = ui.input(label='Project No').props('outlined dense').classes('w-full')
#                             project_input.on('blur', lambda e: set_common_field(ui_state, 'ProjectNo', project_input.value))
                            
#                             rig_input = ui.input(label='Rig').props('outlined dense').classes('w-full')
#                             rig_input.on('blur', lambda e: set_common_field(ui_state, 'Rig', rig_input.value))
                    
#                     # Data Source
#                     with ui.expansion('Data Source', icon='upload_file').classes('w-full').props('default-opened dense'):
#                         with ui.column().classes('w-full gap-2 py-2'):
#                             ui.label('Upload Excel or add rows manually').classes('text-caption text-grey-7')
                            
#                             async def handle_upload(e: events.UploadEventArguments):
#                                 try:
#                                     content = e.content.read()
#                                     temp_path = settings.BASE_DIR / 'temp_upload.xlsx'
#                                     with open(temp_path, 'wb') as f:
#                                         f.write(content)
                                    
#                                     headers, data_rows = cos_generator.parse_excel_data(str(temp_path))
                                    
#                                     if data_rows:
#                                         ui_state['headers'] = headers
#                                         ui_state['data_rows'] = data_rows
#                                         update_data_table(data_table, ui_state['data_rows'])
#                                         row_count_label.text = f'{len(data_rows)} rows loaded'
#                                     else:
#                                         row_count_label.text = 'No data found'
                                    
#                                     temp_path.unlink(missing_ok=True)
#                                 except Exception as ex:
#                                     logger.error(f"Upload error: {ex}")
#                                     row_count_label.text = f'Error: {str(ex)}'
                            
#                             ui.upload(label='Upload Excel', on_upload=handle_upload, auto_upload=True).props('accept=".xlsx,.xls" flat bordered').classes('w-full')
#                             row_count_label = ui.label('0 rows loaded').classes('text-caption text-grey-7')
                    
#                     # Output Options
#                     with ui.expansion('Output Options', icon='output').classes('w-full').props('default-opened dense'):
#                         with ui.column().classes('w-full gap-2 py-2'):
#                             with ui.row().classes('gap-4'):
#                                 output_pdf = ui.checkbox('PDF', value=True).props('dense')
#                                 output_word = ui.checkbox('Word (.docx)', value=False).props('dense')
                            
#                             name_field = ui.select(
#                                 label='Filename from field',
#                                 options=['certNum', 'SerialNum', 'CustomerRefNum'],
#                                 value='certNum'
#                             ).props('outlined dense').classes('w-full')
                
#                 # Footer - Generate button (always at bottom)
#                 with ui.column().classes('w-full p-3 gap-2 border-t'):
#                     status_message = ui.label().classes('text-caption text-center')
                    
#                     progress_bar = ui.linear_progress(value=0).classes('w-full')
#                     progress_bar.visible = False
                    
#                     ui.button(
#                         'Generate Documents',
#                         icon='play_arrow',
#                         color='positive',
#                         on_click=lambda: asyncio.create_task(start_generation(
#                             ui_state, template_select.value,
#                             output_pdf.value, output_word.value,
#                             name_field.value, status_message, progress_bar,
#                             results_container, results_card
#                         ))
#                     ).props('no-caps').classes('w-full')
            
#             # MIDDLE: Data Table
#             with ui.card().classes('table-card'):
#                 # Header
#                 with ui.row().classes('w-full items-center justify-between p-3 bg-grey-1'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('table_chart').classes('text-teal')
#                         ui.label('Certificate Data').classes('text-subtitle1 text-weight-bold')
                    
#                     with ui.row().classes('gap-2'):
#                         ui.button('Add Row', icon='add', on_click=lambda: add_row(ui_state, data_table)).props('flat dense')
#                         ui.button('Clear All', icon='delete_sweep', on_click=lambda: clear_data(ui_state, data_table, row_count_label)).props('flat dense color=negative')
                
#                 # Content - scrollable
#                 with ui.scroll_area().classes('w-full card-content'):
#                     data_table = ui.column().classes('w-full p-2')
#                     with data_table:
#                         ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
            
#             # RIGHT: Results Card (hidden until files generated)
#             with ui.card().classes('results-card') as results_card:
#                 results_card.visible = False
                
#                 # Header
#                 with ui.row().classes('w-full items-center justify-between p-3 bg-grey-1'):
#                     with ui.row().classes('items-center gap-2'):
#                         ui.icon('folder_open').classes('text-orange')
#                         ui.label('Generated Files').classes('text-subtitle1 text-weight-bold')
                    
#                     with ui.row().classes('gap-1'):
#                         ui.button(icon='folder', on_click=lambda: open_output_folder()).props('flat dense')
#                         ui.button(icon='cloud_upload', on_click=lambda: show_upload_dialog(ui_state, results_container)).props('flat dense color=primary')
                
#                 # Content - scrollable
#                 with ui.scroll_area().classes('w-full card-content'):
#                     results_container = ui.column().classes('w-full p-2 gap-2')
    
#     # Initialize template path
#     if templates:
#         ui_state['template_path'] = cos_generator.template_dir / templates[0]
    
#     # Auto-login with saved credentials
#     creds = auth_manager.load_saved_credentials()
#     if creds:
#         asyncio.create_task(auto_login(creds['email'], creds['password'], ui_state))


# def show_login_dialog(ui_state: dict):
#     """Show login dialog (same as disposition)"""
#     with ui.dialog() as dialog, ui.card().classes('p-6').style('min-width: 400px;'):
#         with ui.column().classes('w-full gap-4'):
#             with ui.row().classes('items-center gap-2'):
#                 ui.icon('login').classes('text-primary text-2xl')
#                 ui.label('Login to Merit').classes('text-h5 text-weight-bold')
            
#             ui.separator()
            
#             email_input = ui.input(label='Email', placeholder='your@email.com').props('outlined dense').classes('w-full')
#             password_input = ui.input(label='Password', password=True, password_toggle_button=True).props('outlined dense').classes('w-full')
#             remember_me = ui.checkbox('Remember me', value=True).props('dense')
            
#             login_message = ui.label().classes('text-caption text-center')
            
#             with ui.row().classes('w-full justify-end gap-2'):
#                 ui.button('Cancel', on_click=dialog.close).props('flat')
#                 ui.button(
#                     'Login',
#                     icon='login',
#                     on_click=lambda: do_login(
#                         email_input.value, password_input.value, remember_me.value,
#                         login_message, dialog, ui_state
#                     )
#                 ).props('color=primary')
    
#     dialog.open()


# def do_login(email: str, password: str, remember: bool, login_message, dialog, ui_state: dict):
#     """Perform login"""
#     if not email or not password:
#         login_message.text = '⚠️ Please enter email and password'
#         login_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     login_message.text = 'Logging in...'
#     login_message.classes(replace='text-caption text-info text-center')
    
#     asyncio.create_task(async_do_login(email, password, remember, login_message, dialog, ui_state))


# async def async_do_login(email: str, password: str, remember: bool, login_message, dialog, ui_state: dict):
#     """Async login"""
#     success = await asyncio.get_event_loop().run_in_executor(
#         None,
#         lambda: auth.login(email, password, remember)
#     )
    
#     if success:
#         login_message.text = '✓ Login successful!'
#         login_message.classes(replace='text-caption text-positive text-center')
        
#         if ui_state.get('auth_status'):
#             ui_state['auth_status'].text = email.split('@')[0]
#         if ui_state.get('login_btn'):
#             ui_state['login_btn'].visible = False
#         if ui_state.get('logout_btn'):
#             ui_state['logout_btn'].visible = True
        
#         logger.info(f"User logged in: {email}")
        
#         # Refresh sites after login
#         await asyncio.get_event_loop().run_in_executor(None, lambda: fetch_and_save_sites(auth))
        
#         dialog.close()
#     else:
#         login_message.text = '✗ Invalid email or password'
#         login_message.classes(replace='text-caption text-negative text-center')


# async def auto_login(email: str, password: str, ui_state: dict):
#     """Auto login with saved credentials"""
#     success = await asyncio.get_event_loop().run_in_executor(
#         None,
#         lambda: auth.login(email, password, True)
#     )
    
#     if success:
#         if ui_state.get('auth_status'):
#             ui_state['auth_status'].text = email.split('@')[0]
#         if ui_state.get('login_btn'):
#             ui_state['login_btn'].visible = False
#         if ui_state.get('logout_btn'):
#             ui_state['logout_btn'].visible = True
        
#         # Refresh sites after login
#         await asyncio.get_event_loop().run_in_executor(None, lambda: fetch_and_save_sites(auth))
        
#         logger.info(f"Auto-login successful: {email}")


# def handle_logout(ui_state: dict):
#     """Handle logout"""
#     session.end_current()
    
#     if ui_state.get('auth_status'):
#         ui_state['auth_status'].text = 'Not logged in'
#     if ui_state.get('login_btn'):
#         ui_state['login_btn'].visible = True
#     if ui_state.get('logout_btn'):
#         ui_state['logout_btn'].visible = False
    
#     logger.info("User logged out")


# def show_upload_dialog(ui_state: dict, results_container):
#     """Show upload dialog with site selection - same pattern as disposition"""
#     if not auth_manager.is_authenticated():
#         show_login_dialog(ui_state)
#         return
    
#     pdf_files = [f for f in ui_state['generated_files'] if f['type'] == 'pdf' and f.get('upload_status') != 'success']
    
#     if not pdf_files:
#         return
    
#     with ui.dialog() as dialog, ui.card().classes('p-6').style('min-width: 550px;'):
#         with ui.column().classes('w-full gap-4'):
#             with ui.row().classes('items-center gap-2'):
#                 ui.icon('cloud_upload').classes('text-primary text-2xl')
#                 ui.label('Upload to Merit').classes('text-h5 text-weight-bold')
            
#             ui.separator()
            
#             ui.label(f'{len(pdf_files)} certificates ready to upload').classes('text-body2')
            
#             # Site selection
#             with ui.column().classes('w-full gap-2'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('location_on').classes('text-primary')
#                     ui.label('Select Target Site').classes('text-subtitle1 text-weight-medium')
                    
#                     # Refresh button
#                     def do_refresh():
#                         sites = fetch_and_save_sites()
#                         if sites:
#                             site_select.options = {site['id']: f"{site['name']} ({site.get('account', '')})" for site in sites}
#                             site_select.update()
                    
#                     ui.button(icon='refresh', on_click=do_refresh).props('flat dense size=sm').tooltip('Refresh sites from server')
                
#                 # Load sites from JSON (cached)
#                 sites = load_sites()
#                 site_select = ui.select(
#                     label='Search and select site',
#                     options={site['id']: f"{site['name']} ({site.get('account', '')})" for site in sites},
#                     with_input=True
#                 ).props('outlined use-input').classes('w-full')
            
#             # Issued By
#             issued_by_input = ui.input(label='Issued By', value='Drew Freeman').props('outlined dense').classes('w-full')
            
#             upload_status = ui.label().classes('text-caption text-center')
#             upload_progress = ui.linear_progress(value=0).classes('w-full')
#             upload_progress.visible = False
            
#             ui.separator()
            
#             with ui.row().classes('w-full justify-end gap-2'):
#                 ui.button('Cancel', on_click=dialog.close).props('flat')
                
#                 async def do_upload():
#                     if not site_select.value:
#                         upload_status.text = '⚠️ Please select a site'
#                         upload_status.classes(replace='text-caption text-warning text-center')
#                         return
                    
#                     upload_progress.visible = True
#                     upload_status.text = 'Uploading...'
#                     upload_status.classes(replace='text-caption text-info text-center')
                    
#                     result = await asyncio.get_event_loop().run_in_executor(
#                         None,
#                         lambda: run_upload(pdf_files, site_select.value, issued_by_input.value)
#                     )
                    
#                     upload_progress.visible = False
                    
#                     success_count = result['success']
#                     total = result['total']
                    
#                     if success_count == total:
#                         upload_status.text = f'✓ Uploaded {success_count}/{total} certificates!'
#                         upload_status.classes(replace='text-caption text-positive text-center')
#                     else:
#                         upload_status.text = f'⚠️ Uploaded {success_count}/{total}'
#                         upload_status.classes(replace='text-caption text-warning text-center')
                    
#                     # Update results panel
#                     update_results_panel(results_container, ui_state['generated_files'])
                
#                 ui.button('Upload', icon='cloud_upload', on_click=lambda: asyncio.create_task(do_upload())).props('color=primary')
    
#     dialog.open()


# def run_upload(pdf_files: list, site_id: str, issued_by: str) -> dict:
#     """Run upload to Merit"""
#     uploader = COSUploader()
#     uploader.cookies = auth_manager.cookies
#     uploader.session.cookies.update(auth_manager.cookies)
    
#     success_count = 0
    
#     for file_info in pdf_files:
#         try:
#             riser_info = uploader.find_riser_by_serial(site_id, file_info['serial'])
            
#             if not riser_info:
#                 file_info['upload_status'] = 'failed'
#                 file_info['upload_error'] = f"Riser not found: {file_info['serial']}"
#                 continue
            
#             issue_date = datetime.strptime(file_info['issue_date'], '%Y-%m-%d') if file_info['issue_date'] else datetime.now()
#             expiry_date = datetime.strptime(file_info['expiry_date'], '%Y-%m-%d') if file_info['expiry_date'] else issue_date.replace(year=issue_date.year + 1)
            
#             success = uploader.create_certificate(
#                 riser_id=riser_info['id'],
#                 site_id=site_id,
#                 file_path=file_info['path'],
#                 certificate_number=file_info['cert_num'],
#                 issue_date=issue_date,
#                 expiry_date=expiry_date,
#                 issued_by=issued_by
#             )
            
#             if success:
#                 file_info['upload_status'] = 'success'
#                 success_count += 1
#             else:
#                 file_info['upload_status'] = 'failed'
#                 file_info['upload_error'] = 'Upload failed'
        
#         except Exception as e:
#             file_info['upload_status'] = 'failed'
#             file_info['upload_error'] = str(e)
    
#     return {'success': success_count, 'total': len(pdf_files)}


# def show_pdf_preview(file_path: str, file_name: str):
#     """Show PDF preview dialog"""
#     with ui.dialog() as dialog, ui.card().classes('pdf-preview-dialog'):
#         with ui.column().classes('w-full h-full gap-0'):
#             # Header
#             with ui.row().classes('w-full items-center justify-between p-3 bg-grey-1'):
#                 with ui.row().classes('items-center gap-2'):
#                     ui.icon('picture_as_pdf').classes('text-red-600')
#                     ui.label(file_name).classes('text-subtitle1 text-weight-medium')
                
#                 with ui.row().classes('gap-2'):
#                     ui.button(icon='open_in_new', on_click=lambda: open_file(file_path)).props('flat dense').tooltip('Open in external app')
#                     ui.button(icon='close', on_click=dialog.close).props('flat dense')
            
#             # PDF Embed
#             ui.html(f'''
#                 <object 
#                     data="file:///{file_path.replace(os.sep, '/')}" 
#                     type="application/pdf" 
#                     style="width: 100%; height: calc(85vh - 60px); border: none;">
#                     <p>Unable to display PDF. <a href="file:///{file_path.replace(os.sep, '/')}" target="_blank">Click here to open</a></p>
#                 </object>
#             ''').classes('w-full flex-1')
    
#     dialog.open()


# def set_common_field(ui_state: dict, field: str, value: str):
#     ui_state['common_fields'][field] = value


# def open_template_folder():
#     try:
#         folder = cos_generator.template_dir
#         folder.mkdir(parents=True, exist_ok=True)
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# def open_output_folder():
#     try:
#         folder = cos_generator.output_dir
#         folder.mkdir(parents=True, exist_ok=True)
#         if os.name == 'nt':
#             subprocess.Popen(f'explorer "{folder}"')
#     except Exception as e:
#         logger.error(f"Error opening folder: {e}")


# def update_data_table(container, data_rows: list):
#     """Update data table with rows"""
#     container.clear()
    
#     if not data_rows:
#         with container:
#             ui.label('Upload Excel or add rows manually').classes('text-center text-grey-6 py-8')
#         return
    
#     # Column widths
#     cols = [
#         ('#', 30), ('Cert Number', 210), ('Serial Number', 150), ('RFID', 55),
#         ('Customer Ref', 85), ('Buoy Rating', 75), ('Zones', 200),
#         ('Issue Date', 120), ('Next Inspect', 120), ('', 35),
#     ]
    
#     total_width = sum(w for _, w in cols)
    
#     with container:
#         with ui.row().classes('gap-0 p-2 bg-grey-2 items-center flex-nowrap').style(f'min-width: {total_width + 50}px;'):
#             for label, width in cols:
#                 ui.label(label).style(f'width: {width}px; min-width: {width}px; flex-shrink: 0;').classes('text-weight-bold text-caption px-1')
        
#         for idx, row in enumerate(data_rows):
#             create_data_row(idx, row, data_rows, container, cols, total_width)


# def create_data_row(idx: int, row: dict, data_rows: list, container, cols, total_width: int):
#     """Create a single data row"""
#     with ui.row().classes('gap-0 p-1 items-center flex-nowrap hover:bg-grey-1').style(f'min-width: {total_width + 50}px;'):
#         with ui.element('div').style(f'width: {cols[0][1]}px; min-width: {cols[0][1]}px; flex-shrink: 0;'):
#             ui.label(str(idx + 1)).classes('text-center text-grey-7 px-1')
        
#         # certNum
#         with ui.element('div').style(f'width: {cols[1][1]}px; min-width: {cols[1][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             cert = ui.input(value=str(row.get('certNum', '') or '')).props('dense outlined').classes('w-full')
#             cert.on('blur', lambda e, i=idx, inp=cert: set_value(data_rows, i, 'certNum', inp.value))
        
#         # SerialNum
#         with ui.element('div').style(f'width: {cols[2][1]}px; min-width: {cols[2][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             serial = ui.input(value=str(row.get('SerialNum', '') or '')).props('dense outlined').classes('w-full')
#             serial.on('blur', lambda e, i=idx, inp=serial: set_value(data_rows, i, 'SerialNum', inp.value))
        
#         # RFID
#         with ui.element('div').style(f'width: {cols[3][1]}px; min-width: {cols[3][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             rfid = ui.input(value=str(row.get('RFID', '') or '')).props('dense outlined').classes('w-full')
#             rfid.on('blur', lambda e, i=idx, inp=rfid: set_value(data_rows, i, 'RFID', inp.value))
        
#         # CustomerRefNum
#         with ui.element('div').style(f'width: {cols[4][1]}px; min-width: {cols[4][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             cust = ui.input(value=str(row.get('CustomerRefNum', '') or '')).props('dense outlined').classes('w-full')
#             cust.on('blur', lambda e, i=idx, inp=cust: set_value(data_rows, i, 'CustomerRefNum', inp.value))
        
#         # BuoyRating
#         with ui.element('div').style(f'width: {cols[5][1]}px; min-width: {cols[5][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             buoy = ui.input(value=str(row.get('BuoyRating', '') or '')).props('dense outlined').classes('w-full')
#             buoy.on('blur', lambda e, i=idx, inp=buoy: set_value(data_rows, i, 'BuoyRating', inp.value))
        
#         # Zones
#         with ui.element('div').style(f'width: {cols[6][1]}px; min-width: {cols[6][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             current_zones = row.get('Zones', '') or ''
#             zone_list = [z.strip() for z in current_zones.split(',') if z.strip()] if isinstance(current_zones, str) else list(current_zones) if current_zones else []
#             zones = ui.select(options=['A', 'B', 'C', 'D', 'E'], value=zone_list, multiple=True).props('dense outlined use-chips options-dense').classes('w-full')
#             zones.on('update:model-value', lambda e, i=idx, sel=zones: set_value(data_rows, i, 'Zones', ', '.join(sorted(sel.value)) if sel.value else ''))
        
#         # IssueDate
#         with ui.element('div').style(f'width: {cols[7][1]}px; min-width: {cols[7][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             issue_val = format_date_for_input(row.get('IssueDate', ''))
#             with ui.input(value=issue_val).props('dense outlined').classes('w-full') as issue:
#                 with ui.menu().props('no-parent-event') as menu:
#                     ui.date().bind_value(issue)
#                 with issue.add_slot('append'):
#                     ui.icon('event').on('click', menu.open).classes('cursor-pointer').style('font-size: 14px;')
#             issue.on('blur', lambda e, i=idx, inp=issue: set_value(data_rows, i, 'IssueDate', inp.value))
        
#         # NextInspectDate
#         with ui.element('div').style(f'width: {cols[8][1]}px; min-width: {cols[8][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             next_val = format_date_for_input(row.get('NextInspectDate', ''))
#             with ui.input(value=next_val).props('dense outlined').classes('w-full') as next_inp:
#                 with ui.menu().props('no-parent-event') as menu2:
#                     ui.date().bind_value(next_inp)
#                 with next_inp.add_slot('append'):
#                     ui.icon('event').on('click', menu2.open).classes('cursor-pointer').style('font-size: 14px;')
#             next_inp.on('blur', lambda e, i=idx, inp=next_inp: set_value(data_rows, i, 'NextInspectDate', inp.value))
        
#         # Delete
#         with ui.element('div').style(f'width: {cols[9][1]}px; min-width: {cols[9][1]}px; flex-shrink: 0; padding: 0 2px;'):
#             ui.button(icon='delete', on_click=lambda e, i=idx: delete_row(i, data_rows, container)).props('flat dense color=negative size=sm')


# def set_value(data_rows: list, idx: int, field: str, value):
#     if 0 <= idx < len(data_rows):
#         data_rows[idx][field] = value


# def format_date_for_input(value) -> str:
#     if not value:
#         return ''
#     if isinstance(value, datetime):
#         return value.strftime('%Y-%m-%d')
#     if isinstance(value, str):
#         for fmt in ['%Y-%m-%d', '%d-%b-%y', '%d-%b-%Y']:
#             try:
#                 return datetime.strptime(value, fmt).strftime('%Y-%m-%d')
#             except:
#                 continue
#     return str(value) if value else ''


# def add_row(ui_state: dict, container):
#     new_row = {
#         'certNum': '', 'SerialNum': '', 'RFID': '', 'CustomerRefNum': '',
#         'BuoyRating': '', 'Zones': '', 'IssueDate': datetime.now().strftime('%Y-%m-%d'), 'NextInspectDate': ''
#     }
#     ui_state['data_rows'].append(new_row)
#     update_data_table(container, ui_state['data_rows'])


# def delete_row(idx: int, data_rows: list, container):
#     if 0 <= idx < len(data_rows):
#         data_rows.pop(idx)
#         update_data_table(container, data_rows)


# def clear_data(ui_state: dict, container, row_count_label):
#     ui_state['data_rows'] = []
#     update_data_table(container, [])
#     row_count_label.text = '0 rows loaded'


# def update_results_panel(container, generated_files: list):
#     """Update the results panel with generated files"""
#     container.clear()
    
#     if not generated_files:
#         with container:
#             ui.label('No files generated yet').classes('text-center text-grey-6 py-4')
#         return
    
#     with container:
#         for file_info in generated_files:
#             with ui.card().classes('w-full file-card p-2'):
#                 with ui.row().classes('w-full h-full items-center gap-2'):
#                     # File icon
#                     icon_name = 'picture_as_pdf' if file_info['type'] == 'pdf' else 'description'
#                     icon_color = 'text-red-600' if file_info['type'] == 'pdf' else 'text-blue-600'
#                     ui.icon(icon_name).classes(f'text-2xl {icon_color}')
                    
#                     # File info
#                     with ui.column().classes('flex-1 gap-0 overflow-hidden'):
#                         ui.label(file_info['name']).classes('text-body2 text-weight-medium truncate')
#                         ui.label(f"Serial: {file_info.get('serial', 'N/A')}").classes('text-caption text-grey-7')
                    
#                     # Status indicator
#                     status = file_info.get('upload_status', 'ready')
#                     if status == 'success':
#                         ui.icon('cloud_done').classes('text-positive').tooltip('Uploaded')
#                     elif status == 'failed':
#                         ui.icon('cloud_off').classes('text-negative').tooltip(file_info.get('upload_error', 'Failed'))
#                     else:
#                         ui.icon('cloud_queue').classes('text-grey-5').tooltip('Ready to upload')
                    
#                     # Action buttons
#                     if file_info['type'] == 'pdf':
#                         ui.button(
#                             icon='visibility',
#                             on_click=lambda f=file_info: show_pdf_preview(f['path'], f['name'])
#                         ).props('flat dense size=sm').tooltip('Preview')
                    
#                     ui.button(
#                         icon='open_in_new',
#                         on_click=lambda f=file_info['path']: open_file(f)
#                     ).props('flat dense size=sm').tooltip('Open')


# def open_file(file_path: str):
#     """Open file with default application"""
#     try:
#         if os.name == 'nt':
#             os.startfile(file_path)
#         elif sys.platform == 'darwin':
#             subprocess.Popen(['open', file_path])
#         else:
#             subprocess.Popen(['xdg-open', file_path])
#     except Exception as e:
#         logger.error(f"Error opening file: {e}")


# async def start_generation(ui_state, template_name, output_pdf, output_word, name_field, status_message, progress_bar, results_container, results_card):
#     """Start document generation"""
    
#     if not template_name or template_name == 'No templates found':
#         status_message.text = '⚠️ Please select a template'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not ui_state['data_rows']:
#         status_message.text = '⚠️ Please add data rows'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     if not output_pdf and not output_word:
#         status_message.text = '⚠️ Select at least one output format'
#         status_message.classes(replace='text-caption text-warning text-center')
#         return
    
#     template_path = cos_generator.template_dir / template_name
    
#     status_message.text = 'Generating...'
#     status_message.classes(replace='text-caption text-info text-center')
#     progress_bar.visible = True
#     progress_bar.value = 0
    
#     ui_state['generated_files'] = []
    
#     try:
#         common_fields = ui_state['common_fields']
#         merged_rows = [{**common_fields, **row} for row in ui_state['data_rows']]
        
#         def run_generation():
#             return cos_generator.generate_bulk(
#                 template_path=str(template_path),
#                 data_rows=merged_rows,
#                 name_field=name_field,
#                 output_pdf=output_pdf,
#                 output_word=output_word,
#                 progress_callback=None
#             )
        
#         results = await asyncio.get_event_loop().run_in_executor(None, run_generation)
        
#         success_count = sum(1 for r in results if r['success'])
#         total = len(results)
        
#         for i, result in enumerate(results):
#             row_data = ui_state['data_rows'][i] if i < len(ui_state['data_rows']) else {}
            
#             if result.get('pdf'):
#                 ui_state['generated_files'].append({
#                     'name': Path(result['pdf']).name,
#                     'path': result['pdf'],
#                     'type': 'pdf',
#                     'serial': row_data.get('SerialNum', ''),
#                     'cert_num': row_data.get('certNum', ''),
#                     'issue_date': row_data.get('IssueDate', ''),
#                     'expiry_date': row_data.get('NextInspectDate', ''),
#                     'upload_status': 'ready',
#                 })
            
#             if result.get('word'):
#                 ui_state['generated_files'].append({
#                     'name': Path(result['word']).name,
#                     'path': result['word'],
#                     'type': 'word',
#                     'serial': row_data.get('SerialNum', ''),
#                     'upload_status': 'n/a',
#                 })
        
#         update_results_panel(results_container, ui_state['generated_files'])
#         results_card.visible = True
        
#         if success_count == total:
#             status_message.text = f'✓ Generated {success_count} documents!'
#             status_message.classes(replace='text-caption text-positive text-center')
#         else:
#             status_message.text = f'⚠️ {success_count}/{total} successful'
#             status_message.classes(replace='text-caption text-warning text-center')
        
#     except Exception as e:
#         logger.error(f"Generation error: {e}")
#         status_message.text = f'✗ Error: {str(e)}'
#         status_message.classes(replace='text-caption text-negative text-center')
    
#     finally:
#         progress_bar.visible = False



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


# def switch_tab(ui_state: dict, tab: str, input_btn, results_btn):
#     """Switch between Input and Results tabs"""
#     ui_state['current_tab'] = tab
    
#     if tab == 'input':
#         input_btn.classes(add='tab-active')
#         results_btn.classes(remove='tab-active')
#         ui_state['input_container'].visible = True
#         ui_state['results_container'].visible = False
#         ui_state['input_actions'].visible = True
#         ui_state['results_actions'].visible = False
#     else:
#         input_btn.classes(remove='tab-active')
#         results_btn.classes(add='tab-active')
#         ui_state['input_container'].visible = False
#         ui_state['results_container'].visible = True
#         ui_state['input_actions'].visible = False
#         ui_state['results_actions'].visible = True
#         # Refresh results view
#         update_results_table(ui_state)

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
            
        # try:
        #     issue_date = datetime.strptime(issue_date_str, '%Y-%m-%d') if issue_date_str else datetime.now()
        # except:
        #     issue_date = datetime.now()
        
        # try:
        #     expiry_date = datetime.strptime(expiry_date_str, '%Y-%m-%d') if expiry_date_str else issue_date.replace(year=issue_date.year + 1)
        # except:
        #     expiry_date = issue_date.replace(year=issue_date.year + 1)
        
        # Upload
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