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
from core import housekeeping

# Setup logging
logger = setup_logger()


def init_app():
    """Initialize the NiceGUI application"""
    # Styling belongs to ui/theme.py, which every page applies through
    # app_shell. What used to be here was a block of CSS for classes nothing
    # has used since that existed -- and, added at global scope, it stopped
    # NiceGUI 3 starting at all:
    #
    #   RuntimeError: ui.add_head_html ... has been called inside the global
    #   scope while using ui.page
    #
    # Sweeping jobs, sessions and old files is registered here and started on
    # the event loop. It cannot start here: init_app runs before ui.run, so
    # there is no loop yet, which is why the previous attempt at this sat
    # commented out while three things accumulated with nothing removing them.
    app.on_startup(housekeeping.start)


@app.get('/healthz')
def healthz():
    """
    Is this process able to serve.

    A host restarts a container that stops answering, and it needs somewhere to
    ask that is not a page: every page redirects a signed out visitor, so a
    health check against one reads a redirect and cannot tell a working app
    from a broken one.
    """
    return {'status': 'ok', 'version': settings.VERSION}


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
        favicon=theme.FAVICON,
        dark=False,
        storage_secret=settings.STORAGE_SECRET,
    )


if __name__ in {"__main__", "__mp_main__"}:
    main()
