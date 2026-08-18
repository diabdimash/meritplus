"""
Progress Components for UI
Display job progress and status
"""

from nicegui import ui
from core.job_manager import Job, JobStatus
from typing import Optional


class ProgressDisplay:
    """Progress display component"""
    
    def __init__(self, job: Optional[Job] = None):
        self.job = job
        self.container = None
        self.progress_bar = None
        self.status_label = None
        self.message_label = None
        self.cancel_button = None
        
        self._create_ui()
    
    def _create_ui(self):
        """Create the UI elements"""
        self.container = ui.card().classes('w-full')
        
        with self.container:
            with ui.row().classes('w-full items-center justify-between'):
                self.status_label = ui.label().classes('text-h6')
                self.cancel_button = ui.button(
                    'Cancel',
                    icon='cancel',
                    color='negative'
                ).props('flat dense')
            
            self.progress_bar = ui.linear_progress(
                value=0,
                show_value=True
            ).classes('w-full')
            
            self.message_label = ui.label().classes('text-caption text-grey-7')
        
        if self.job:
            self.update(self.job)
    
    def update(self, job: Job):
        """
        Update the progress display
        
        Args:
            job: Job instance to display
        """
        self.job = job
        
        # Update status
        status_text = self._get_status_text()
        status_color = self._get_status_color()
        self.status_label.text = status_text
        self.status_label.classes(replace=f'text-{status_color}')
        
        # Update progress
        progress_value = job.progress.percentage / 100
        self.progress_bar.value = progress_value
        
        # Update message
        self.message_label.text = job.progress.message
        
        # Show/hide cancel button
        if job.status in [JobStatus.QUEUED, JobStatus.RUNNING]:
            self.cancel_button.visible = True
        else:
            self.cancel_button.visible = False
    
    def _get_status_text(self) -> str:
        """Get status display text"""
        if not self.job:
            return "No job"
        
        status_map = {
            JobStatus.QUEUED: "Queued",
            JobStatus.RUNNING: "Running",
            JobStatus.COMPLETED: "Completed",
            JobStatus.FAILED: "Failed",
            JobStatus.CANCELLED: "Cancelled"
        }
        
        return status_map.get(self.job.status, "Unknown")
    
    def _get_status_color(self) -> str:
        """Get status color"""
        if not self.job:
            return "grey"
        
        color_map = {
            JobStatus.QUEUED: "blue",
            JobStatus.RUNNING: "blue",
            JobStatus.COMPLETED: "green",
            JobStatus.FAILED: "red",
            JobStatus.CANCELLED: "orange"
        }
        
        return color_map.get(self.job.status, "grey")
    
    def hide(self):
        """Hide the progress display"""
        if self.container:
            self.container.visible = False
    
    def show(self):
        """Show the progress display"""
        if self.container:
            self.container.visible = True


def create_simple_progress(label: str = "Processing...") -> tuple[ui.card, ui.linear_progress]:
    """
    Create a simple progress indicator
    
    Args:
        label: Progress label
    
    Returns:
        Tuple of (container, progress_bar)
    """
    container = ui.card().classes('w-full')
    
    with container:
        ui.label(label).classes('text-subtitle1')
        progress = ui.linear_progress(
            value=0,
            show_value=False
        ).classes('w-full')
        progress.props('indeterminate')
    
    return container, progress


def create_status_badge(status: JobStatus) -> ui.badge:
    """
    Create a status badge
    
    Args:
        status: Job status
    
    Returns:
        Badge element
    """
    status_config = {
        JobStatus.QUEUED: ('Queued', 'grey'),
        JobStatus.RUNNING: ('Running', 'blue'),
        JobStatus.COMPLETED: ('Completed', 'green'),
        JobStatus.FAILED: ('Failed', 'red'),
        JobStatus.CANCELLED: ('Cancelled', 'orange')
    }
    
    text, color = status_config.get(status, ('Unknown', 'grey'))
    
    return ui.badge(text, color=color).classes('status-badge')

def create_job_list_item(job: Job, on_open_location=None, on_download=None) -> ui.card:
    """
    Create a job list item
    
    Args:
        job: Job instance
        on_open_location: Callback for opening file location
        on_download: Callback for downloading file
    
    Returns:
        Card element representing the job
    """
    card = ui.card().classes('w-full mb-2')
    
    with card:
        with ui.row().classes('w-full items-center justify-between'):
            with ui.column():
                ui.label(job.name).classes('text-subtitle1 text-weight-bold')
                ui.label(f"Created: {job.created_at.strftime('%Y-%m-%d %H:%M:%S')}").classes('text-caption text-grey-7')
            
            create_status_badge(job.status)
        
        if job.progress.message:
            ui.label(job.progress.message).classes('text-caption mt-2')
        
        if job.status == JobStatus.RUNNING and job.progress.total > 0:
            ui.linear_progress(
                value=job.progress.percentage / 100,
                show_value=True
            ).classes('w-full mt-2')
        
        # Download buttons for completed jobs
        if job.status == JobStatus.COMPLETED and job.result:
            with ui.row().classes('mt-2 gap-2'):
                if on_open_location:
                    ui.button(
                        'Open Folder',
                        icon='folder_open',
                        on_click=lambda: on_open_location(job.result)
                    ).props('flat color=primary size=sm')
                
                if on_download:
                    ui.button(
                        'Download',
                        icon='download',
                        on_click=lambda: on_download(job.result)
                    ).props('flat color=positive size=sm')
        
        if job.error:
            with ui.expansion('Error Details', icon='error').classes('w-full mt-2'):
                ui.label(job.error).classes('text-negative text-caption')
    
    return card



