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
from core import connections, housekeeping, watchdog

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
    # And ended if it ever stops answering, so the host starts a new one.
    app.on_startup(watchdog.start)

    # One log line when this process starts and one whenever a browser
    # is forgotten, because those are the two reasons a page reloads
    # itself and they were indistinguishable from the outside.
    connections.watch()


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
        # How long a browser may be gone before the server forgets it.
        #
        # NiceGUI's default is three seconds. Past it the client object is
        # deleted, the browser's next handshake is refused, and its own
        # script reloads the page -- so every page's state, which lives in
        # the closure the page function built, is gone. Three seconds is
        # nothing: a lid closed and opened, a lift, a rig's satellite link
        # blinking, one slow reply from Merit on the event loop.
        #
        # It also sets the ping cadence, at 0.8 and 0.4 of it, so this
        # cannot simply be made enormous: at sixty the server would go
        # forty-eight seconds between pings and idle proxies start cutting
        # sockets that quiet. Thirty gives ten times the tolerance while
        # still speaking every twenty-four seconds, and lengthens the
        # message history the browser rewinds through on the way back in.
        reconnect_timeout=settings.RECONNECT_TIMEOUT,
        show=settings.DEBUG,  # never try to open a browser on a server
        native=False,  # Set to True for desktop app
        favicon=theme.FAVICON,
        dark=False,
        storage_secret=settings.STORAGE_SECRET,
    )


if __name__ in {"__main__", "__mp_main__"}:
    main()
