"""
Riser Suite - Main Application Entry Point
Enterprise-grade modular application for riser inspection management
"""

from nicegui import ui, app
from features.home.page import create_home_page
from features import registry
from ui import theme
from ui.login import create_login_page
from core.logger import setup_logger
from config.settings import settings
from core.job_manager import job_manager
import asyncio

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


@ui.page('/login')
def login():
    """Sign in screen. Sign out returns here."""
    create_login_page()


def register_feature_routes():
    """
    One route per built feature, from features/registry.py.

    Previously each tool needed a hand-written @ui.page block here as well as a
    card on the home page, with nothing keeping the two in agreement.
    """
    for feature in registry.built():
        ui.page(feature.route)(feature.build)
        logger.info(f"Registered {feature.route} -> {feature.title}")


def main():
    """Main entry point"""
    logger.info("Starting Merton Plus Application")
    logger.info(f"Version: {settings.VERSION}")
    logger.info(f"Port: {settings.PORT}")
    
    init_app()
    register_feature_routes()
    
    # Run the app
    ui.run(
        title=settings.APP_TITLE,
        host='0.0.0.0',      # containers must bind all interfaces, not loopback
        port=settings.PORT,
        reload=settings.DEBUG,
        show=settings.DEBUG,  # never try to open a browser on a server
        native=False,  # Set to True for desktop app
        favicon='data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 32 32%22><rect width=%2232%22 height=%2232%22 rx=%226%22 fill=%22%231f3a5f%22/><text x=%2216%22 y=%2221%22 font-family=%22system-ui%22 font-size=%2214%22 font-weight=%22600%22 fill=%22white%22 text-anchor=%22middle%22>M</text></svg>',
        dark=False,
        storage_secret=settings.STORAGE_SECRET,
    )


if __name__ in {"__main__", "__mp_main__"}:
    main()
