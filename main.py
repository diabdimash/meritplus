"""
Riser Suite - Main Application Entry Point
Enterprise-grade modular application for riser inspection management
"""

from nicegui import ui, app
from features.home.page import create_home_page
from features.disposition.page import create_disposition_page
from core.logger import setup_logger
from config.settings import settings
from core.job_manager import job_manager
import asyncio
from features.cos.page import create_cos_page
from features.databook.page import create_databook_page

# Setup logging
logger = setup_logger()


def init_app():
    """Initialize the NiceGUI application"""
    # Add custom CSS for better UI
    ui.add_head_html('''
        <style>
            .q-card {
                transition: transform 0.2s, box-shadow 0.2s;
            }
            .q-card:hover {
                transform: translateY(-2px);
                box-shadow: 0 8px 16px rgba(0,0,0,0.1);
            }
            .status-badge {
                padding: 4px 12px;
                border-radius: 12px;
                font-size: 0.85rem;
                font-weight: 500;
            }
            .status-running {
                background: #e3f2fd;
                color: #1976d2;
            }
            .status-success {
                background: #e8f5e9;
                color: #388e3c;
            }
            .status-error {
                background: #ffebee;
                color: #d32f2f;
            }
            .module-card {
                border-left: 4px solid #1976d2;
            }
        </style>
    ''')
    
    # Start job cleanup task
    # asyncio.create_task(job_manager.start_cleanup_task())


@ui.page('/')
def home():
    """Home page route"""
    create_home_page()


@ui.page('/disposition')
def disposition():
    """Disposition module route"""
    create_disposition_page()

@ui.page('/cos')
def cos():
    create_cos_page() 

@ui.page('/databook')
def databook_page():
    create_databook_page()
    
def main():
    """Main entry point"""
    logger.info("Starting Merton Plus Application")
    logger.info(f"Version: {settings.VERSION}")
    logger.info(f"Port: {settings.PORT}")
    
    init_app()
    
    # Run the app
    ui.run(
        title=settings.APP_TITLE,
        host='0.0.0.0',      # containers must bind all interfaces, not loopback
        port=settings.PORT,
        reload=settings.DEBUG,
        show=settings.DEBUG,  # never try to open a browser on a server
        native=False,  # Set to True for desktop app
        favicon='🔧',
        dark=False,
        storage_secret=settings.STORAGE_SECRET,
    )


if __name__ in {"__main__", "__mp_main__"}:
    main()
