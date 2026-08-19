"""
Home Page
Welcome screen and module selection
"""

from features import registry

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
            # Drawn from features/registry.py, which is also what main.py uses
            # to register routes -- so a card cannot point at a route that does
            # not exist, and a new tool appears here by being declared once.
            for feature in registry.FEATURES:
                create_module_card(
                    title=feature.title,
                    description=feature.description,
                    icon=feature.icon,
                    icon_color=feature.colour,
                    route=feature.route,
                    status=feature.status,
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