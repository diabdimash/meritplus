"""
Card Components for UI
Reusable card elements for consistent design
"""

from nicegui import ui
from typing import Callable, Optional


def create_module_card(
    title: str,
    description: str,
    icon: str,
    route: str,
    color: str = "primary"
) -> ui.card:
    """
    Create a module card
    
    Args:
        title: Module title
        description: Module description
        icon: Icon name
        route: Navigation route
        color: Card accent color
    
    Returns:
        Card element
    """
    card = ui.card().classes('module-card cursor-pointer hover:shadow-lg transition-all')
    
    with card:
        with ui.row().classes('w-full items-center gap-4 p-4'):
            # Icon
            ui.icon(icon).classes(f'text-6xl text-{color}')
            
            # Content
            with ui.column().classes('flex-grow'):
                ui.label(title).classes('text-h5 text-weight-bold')
                ui.label(description).classes('text-body2 text-grey-7')
            
            # Arrow
            ui.icon('arrow_forward').classes('text-2xl text-grey-5')
    
    # Make card clickable
    card.on('click', lambda: ui.navigate.to(route))
    
    return card


def create_info_card(
    title: str,
    value: str,
    icon: str = None,
    color: str = "primary"
) -> ui.card:
    """
    Create an info card for displaying statistics
    
    Args:
        title: Card title
        value: Value to display
        icon: Optional icon name
        color: Card color
    
    Returns:
        Card element
    """
    card = ui.card().classes('p-4')
    
    with card:
        with ui.row().classes('w-full items-center justify-between'):
            with ui.column():
                ui.label(title).classes('text-caption text-grey-7')
                ui.label(value).classes(f'text-h4 text-{color} text-weight-bold')
            
            if icon:
                ui.icon(icon).classes(f'text-5xl text-{color} opacity-20')
    
    return card


def create_feature_card(
    title: str,
    description: str,
    icon: str = None,
    items: list = None
) -> ui.card:
    """
    Create a feature card
    
    Args:
        title: Feature title
        description: Feature description
        icon: Optional icon name
        items: List of feature items
    
    Returns:
        Card element
    """
    card = ui.card().classes('w-full p-6')
    
    with card:
        # Header
        with ui.row().classes('items-center gap-3 mb-4'):
            if icon:
                ui.icon(icon).classes('text-3xl text-primary')
            ui.label(title).classes('text-h6 text-weight-bold')
        
        # Description
        ui.label(description).classes('text-body2 mb-4')
        
        # Items
        if items:
            with ui.column().classes('gap-2'):
                for item in items:
                    with ui.row().classes('items-center gap-2'):
                        ui.icon('check_circle').classes('text-green text-sm')
                        ui.label(item).classes('text-body2')
    
    return card


def create_alert(
    message: str,
    type: str = "info",
    icon: str = None,
    dismissible: bool = False
) -> ui.element:
    """
    Create an alert banner
    
    Args:
        message: Alert message
        type: Alert type (info, success, warning, error)
        icon: Optional icon name
        dismissible: Whether alert can be dismissed
    
    Returns:
        Alert element
    """
    type_config = {
        'info': ('blue', 'info', 'info'),
        'success': ('green', 'check_circle', 'positive'),
        'warning': ('orange', 'warning', 'warning'),
        'error': ('red', 'error', 'negative')
    }
    
    color, default_icon, q_color = type_config.get(type, type_config['info'])
    display_icon = icon or default_icon
    
    banner = ui.banner(message).props(f'inline-actions {q_color}')
    
    with banner:
        ui.icon(display_icon).props('left')
        
        if dismissible:
            ui.button('Close', on_click=lambda: banner.delete()).props('flat')
    
    return banner


def create_stat_card(
    label: str,
    value: str,
    trend: Optional[str] = None,
    trend_positive: bool = True
) -> ui.card:
    """
    Create a statistics card with optional trend
    
    Args:
        label: Stat label
        value: Stat value
        trend: Optional trend indicator
        trend_positive: Whether trend is positive
    
    Returns:
        Card element
    """
    card = ui.card().classes('p-4 text-center')
    
    with card:
        ui.label(label).classes('text-caption text-grey-7 mb-2')
        ui.label(value).classes('text-h3 text-weight-bold mb-2')
        
        if trend:
            trend_color = 'green' if trend_positive else 'red'
            trend_icon = 'trending_up' if trend_positive else 'trending_down'
            
            with ui.row().classes('items-center justify-center gap-1'):
                ui.icon(trend_icon).classes(f'text-{trend_color}')
                ui.label(trend).classes(f'text-{trend_color} text-caption')
    
    return card
