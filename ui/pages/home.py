# """
# Home Page
# Welcome screen and module selection
# """

# from nicegui import ui
# from ui.components.cards import create_module_card, create_feature_card
# from config.settings import settings


# def create_home_page():
#     """Create the home page"""
    
#     # Header
#     with ui.header().classes('items-center justify-between bg-primary text-white shadow-lg'):
#         with ui.row().classes('items-center gap-3'):
#             ui.icon('build').classes('text-3xl')
#             ui.label(settings.APP_TITLE).classes('text-h4 text-weight-bold')
        
#         with ui.row().classes('gap-2'):
#             ui.label(f'v{settings.VERSION}').classes('text-caption')
    
#     # Main content
#     with ui.column().classes('w-full max-w-6xl mx-auto p-8 gap-8'):
#         # Welcome section
#         with ui.card().classes('w-full p-8 bg-gradient-to-r from-primary to-secondary text-white'):
#             ui.label('Welcome to Riser Suite').classes('text-h3 text-weight-bold mb-2')
#             ui.label(
#                 'Your comprehensive solution for riser inspection management and reporting'
#             ).classes('text-h6 opacity-90')
        
#         # Modules section
#         with ui.column().classes('w-full gap-4'):
#             ui.label('Available Modules').classes('text-h4 text-weight-medium mb-2')
            
#             # Module cards
#             with ui.grid(columns=1).classes('w-full gap-4'):
#                 create_module_card(
#                     title='Disposition Report',
#                     description='Generate comprehensive riser joint disposition reports with inspection data, images, and condition assessments',
#                     icon='assessment',
#                     route='/disposition',
#                     color='primary'
#                 )
                
#                 # Placeholder for future modules
#                 with ui.card().classes('p-6 border-2 border-dashed border-grey-4'):
#                     with ui.row().classes('w-full items-center gap-4'):
#                         ui.icon('add_circle_outline').classes('text-5xl text-grey-5')
#                         with ui.column():
#                             ui.label('More Modules Coming Soon').classes('text-h6 text-grey-6')
#                             ui.label('Additional functionality will be added here').classes('text-body2 text-grey-5')
        
#         # Features section
#         with ui.column().classes('w-full gap-4 mt-8'):
#             ui.label('Key Features').classes('text-h4 text-weight-medium mb-2')
            
#             with ui.grid(columns=3).classes('w-full gap-4'):
#                 create_feature_card(
#                     title='Multi-Site Support',
#                     description='Process inspections across multiple sites simultaneously',
#                     icon='location_on',
#                     items=[
#                         'Select multiple sites',
#                         'Batch processing',
#                         'Unified reporting'
#                     ]
#                 )
                
#                 create_feature_card(
#                     title='Advanced Filtering',
#                     description='Flexible filtering options for precise data selection',
#                     icon='filter_alt',
#                     items=[
#                         'Year-based filtering',
#                         'Condition thresholds',
#                         'Custom criteria'
#                     ]
#                 )
                
#                 create_feature_card(
#                     title='Automated Reports',
#                     description='Generate professional Excel reports automatically',
#                     icon='description',
#                     items=[
#                         'Excel templates',
#                         'Image integration',
#                         'Summary overviews'
#                     ]
#                 )
        
#         # Footer
#         with ui.row().classes('w-full justify-center mt-12 gap-6 text-grey-6'):
#             with ui.row().classes('items-center gap-2'):
#                 ui.icon('info')
#                 ui.label('Documentation')
            
#             with ui.row().classes('items-center gap-2'):
#                 ui.icon('support')
#                 ui.label('Support')
            
#             with ui.row().classes('items-center gap-2'):
#                 ui.icon('settings')
#                 ui.label('Settings')


"""
Home Page
Welcome screen and module selection
"""

from nicegui import ui
from config.settings import settings


def create_home_page():
    """Create the home page"""
    
    # Compact professional header matching disposition page
    with ui.header().classes('items-center justify-between shadow-md').style('background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 0.75rem 2rem;'):
        with ui.row().classes('items-center gap-3'):
            ui.icon('build').classes('text-2xl')
            ui.label(settings.APP_TITLE).classes('text-h6 text-weight-medium')
        
        ui.label(f'v{settings.VERSION}').classes('text-body2').style('color: rgba(255,255,255,0.8);')
    
    # Main content
    with ui.column().classes('w-full max-w-7xl mx-auto p-6 gap-6'):
        
        # Welcome banner - minimal
        with ui.card().classes('w-full').style('background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 2rem;'):
            ui.label('Welcome to Merit Plus').classes('text-h5 text-weight-bold text-white')
            ui.label('Comprehensive backlog reliever').classes('text-subtitle1 text-white').style('opacity: 0.9;')
        
        # Modules gallery
        ui.label('Modules').classes('text-h5 text-weight-bold text-grey-8 px-2')
        
        with ui.grid(columns=3).classes('w-full gap-4'):
            
            # Module 1: Disposition Report (Active)
            create_module_card(
                title='Disposition Report',
                description='Generate comprehensive riser disposition reports with inspection data and condition assessments',
                icon='assessment',
                icon_color='primary',
                route='/disposition',
                status='active'
            )
            
            # Module 2: Assessment Creator (Coming Soon)
            create_module_card(
                title='Assessment Creator',
                description='Create and manage riser joint assessments with guided workflows and data validation',
                icon='edit_note',
                icon_color='secondary',
                route=None,
                status='coming_soon'
            )
            
            # Module 3: COS Generator + Uploader (Coming Soon)
            create_module_card(
                title='COS Generator',
                description='Generate Certificate of Service documents and upload them directly to the system',
                icon='upload_file',
                icon_color='positive',
                route='/cos',
                status='active'
            )
            
            # Module 4: Databook Uploader (Coming Soon)
            create_module_card(
                title='Databook Uploader',
                description='Upload and manage riser databooks with batch processing and validation',
                icon='cloud_upload',
                icon_color='orange',
                route='/databook',
                status='active'
            )
            
            # Module 5: Inspection Scheduler (Planned)
            create_module_card(
                title='Inspection Scheduler',
                description='Schedule and track upcoming inspections with automated reminders and notifications',
                icon='event',
                icon_color='info',
                route=None,
                status='planned'
            )
            
            # Module 6: Analytics Dashboard (Planned)
            create_module_card(
                title='Analytics Dashboard',
                description='Visualize inspection trends, condition statistics, and fleet health metrics',
                icon='bar_chart',
                icon_color='deep-purple',
                route=None,
                status='planned'
            )


def create_module_card(title, description, icon, icon_color, route=None, status='active'):
    """Create a module card"""
    
    # Determine card styling based on status
    if status == 'active':
        card_class = 'cursor-pointer hover:shadow-lg transition-shadow'
        opacity = '1'
    else:
        card_class = 'opacity-60'
        opacity = '0.6'
    
    with ui.card().classes(f'p-6 {card_class}').style(f'min-height: 200px; opacity: {opacity};') as card:
        
        # Header with icon and status badge
        with ui.row().classes('w-full items-start justify-between mb-3'):
            ui.icon(icon).classes(f'text-4xl text-{icon_color}')
            
            # Status badge
            if status == 'active':
                ui.badge('Active', color='positive').classes('text-xs')
            elif status == 'coming_soon':
                ui.badge('Coming Soon', color='orange').classes('text-xs')
            else:
                ui.badge('Planned', color='grey').classes('text-xs')
        
        # Title
        ui.label(title).classes('text-h6 text-weight-bold mb-2')
        
        # Description
        ui.label(description).classes('text-body2 text-grey-7').style('line-height: 1.4;')
        
        # Action button or status message
        ui.space()
        
        if status == 'active' and route:
            with ui.row().classes('w-full justify-end mt-3'):
                ui.button('Open', icon='arrow_forward', color=icon_color).props('flat dense no-caps').on('click', lambda: ui.navigate.to(route))
        elif status == 'coming_soon':
            ui.label('Available in next release').classes('text-caption text-grey-6 mt-3')
        else:
            ui.label('In development').classes('text-caption text-grey-5 mt-3')
        
        # Make entire card clickable if active
        if status == 'active' and route:
            card.on('click', lambda: ui.navigate.to(route))