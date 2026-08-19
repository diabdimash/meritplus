"""
Form Components for UI
Reusable form elements for consistent design
"""

from nicegui import ui
from typing import Callable, List, Dict, Any


def create_text_input(
    label: str,
    placeholder: str = "",
    password: bool = False,
    value: str = "",
    on_change: Callable = None
) -> ui.input:
    """
    Create a styled text input
    
    Args:
        label: Input label
        placeholder: Placeholder text
        password: Whether this is a password field
        value: Initial value
        on_change: Change callback
    
    Returns:
        Input element
    """
    input_elem = ui.input(
        label=label,
        placeholder=placeholder,
        password=password,
        value=value
    ).props('outlined dense').classes('w-full')
    
    if on_change:
        input_elem.on('change', on_change)
    
    return input_elem


def create_number_input(
    label: str,
    value: float = 0,
    min_val: float = None,
    max_val: float = None,
    step: float = 1,
    on_change: Callable = None
) -> ui.number:
    """
    Create a styled number input
    
    Args:
        label: Input label
        value: Initial value
        min_val: Minimum value
        max_val: Maximum value
        step: Step increment
        on_change: Change callback
    
    Returns:
        Number input element
    """
    number_elem = ui.number(
        label=label,
        value=value,
        min=min_val,
        max=max_val,
        step=step
    ).props('outlined dense').classes('w-full')
    
    if on_change:
        number_elem.on('change', on_change)
    
    return number_elem


def create_select(
    label: str,
    options: List[Any],
    value: Any = None,
    multiple: bool = False,
    on_change: Callable = None
) -> ui.select:
    """
    Create a styled select dropdown
    
    Args:
        label: Select label
        options: List of options
        value: Initial value
        multiple: Allow multiple selection
        on_change: Change callback
    
    Returns:
        Select element
    """
    select_elem = ui.select(
        label=label,
        options=options,
        value=value,
        multiple=multiple
    ).props('outlined dense').classes('w-full')
    
    if on_change:
        select_elem.on('change', on_change)
    
    return select_elem


def create_checkbox(
    text: str,
    value: bool = False,
    on_change: Callable = None
) -> ui.checkbox:
    """
    Create a styled checkbox
    
    Args:
        text: Checkbox label
        value: Initial value
        on_change: Change callback
    
    Returns:
        Checkbox element
    """
    checkbox_elem = ui.checkbox(text=text, value=value)
    
    if on_change:
        checkbox_elem.on('change', on_change)
    
    return checkbox_elem


def create_button(
    text: str,
    icon: str = None,
    color: str = "primary",
    on_click: Callable = None,
    disabled: bool = False
) -> ui.button:
    """
    Create a styled button
    
    Args:
        text: Button text
        icon: Optional icon name
        color: Button color
        on_click: Click callback
        disabled: Whether button is disabled
    
    Returns:
        Button element
    """
    button_elem = ui.button(
        text=text,
        icon=icon,
        color=color
    )
    
    if disabled:
        button_elem.props('disable')
    
    if on_click:
        button_elem.on('click', on_click)
    
    return button_elem


def create_file_upload(
    label: str = "Choose file",
    on_upload: Callable = None,
    accept: str = None,
    multiple: bool = False
) -> ui.upload:
    """
    Create a styled file upload
    
    Args:
        label: Upload button label
        on_upload: Upload callback
        accept: Accepted file types
        multiple: Allow multiple files
    
    Returns:
        Upload element
    """
    upload_elem = ui.upload(
        label=label,
        auto_upload=True,
        multiple=multiple
    ).props('outlined')
    
    if accept:
        upload_elem.props(f'accept="{accept}"')
    
    if on_upload:
        upload_elem.on('upload', on_upload)
    
    return upload_elem


def create_card(title: str = None, classes: str = "") -> ui.card:
    """
    Create a styled card container
    
    Args:
        title: Optional card title
        classes: Additional CSS classes
    
    Returns:
        Card element
    """
    card = ui.card().classes(f'w-full {classes}')
    
    if title:
        with card:
            ui.label(title).classes('text-h6 text-weight-bold')
            ui.separator()
    
    return card


def create_section_header(text: str, icon: str = None):
    """
    Create a section header
    
    Args:
        text: Header text
        icon: Optional icon name
    """
    with ui.row().classes('items-center gap-2 mb-4'):
        if icon:
            ui.icon(icon).classes('text-2xl text-primary')
        ui.label(text).classes('text-h5 text-weight-medium')
