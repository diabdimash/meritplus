"""
Application Settings and Configuration

Values are read from the environment so the same image can run locally and on
a host. Local development uses a .env file (gitignored); the host supplies real
environment variables.
"""

import os
import secrets
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / '.env')
except ImportError:  # dotenv is optional; real env vars still work without it
    pass


def _env_bool(name: str, default: bool) -> bool:
    """Read a boolean env var. Accepts true/1/yes/on in any case."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ('1', 'true', 'yes', 'on')


class Settings:
    """Application settings"""

    # Application
    APP_TITLE = "Merit +"
    #: Where a riser lives in Merit's own interface, for linking a joint in a
    #: table straight to its record. Confirmed against a real riser rather than
    #: inferred from the API paths: those are endpoints, this is the page a
    #: person opens, and the two do not follow the same shape.
    MERIT_RISER_URL = ("https://merit.mertonriser.com/riser-details.html"
                       "?riserid={id}")
    VERSION = "1.0.0"
    # Hosts (Railway among them) inject PORT and expect the app to bind to it.
    PORT = int(os.environ.get('PORT', 8091))
    # Default off: reload must never be on in a deployed container. Local
    # development opts in via DEBUG=true in .env.
    DEBUG = _env_bool('DEBUG', False)

    # Signs NiceGUI session cookies, which is what keeps one user's Merit
    # session from being forgeable by another. A generated per-boot fallback
    # is fine for local use (it just logs everyone out on restart), but a
    # deployment must set this explicitly or sessions break on every redeploy.
    STORAGE_SECRET = os.environ.get('STORAGE_SECRET') or secrets.token_urlsafe(32)

    # Paths
    BASE_DIR = Path(__file__).resolve().parent.parent
    CONFIG_DIR = BASE_DIR / "config"
    OUTPUTS_DIR = BASE_DIR / "outputs"
    TEMP_DIR = OUTPUTS_DIR / "temp"
    IMAGES_DIR = TEMP_DIR / "downloaded_images"
    
    # API Settings
    BASE_URL = "https://merit.mertonriser.com"
    REQUEST_TIMEOUT = 30
    MAX_RETRIES = 3
    
    # File paths
    SITES_FILE = CONFIG_DIR / "sites.json"
    TEMPLATE_FILE = BASE_DIR /"templates/CVD Riser Joint Disposition Auto Version DA.xlsx"
    HMH_TEMPLATE_FILE = BASE_DIR / 'templates' / 'HMHtemplate.xlsx'

    COS_TEMPLATES_DIR = BASE_DIR / 'cos_templates'
    COS_OUTPUTS_DIR = OUTPUTS_DIR / 'cos_exports'

    # Job Settings
    MAX_CONCURRENT_JOBS = 3
    JOB_CLEANUP_HOURS = 24
    POLL_INTERVAL = 1.0  # seconds
    
    # Disposition Module Defaults
    DEFAULT_CONDITION_FILTER = 4
    DEFAULT_RISER_CONDITION_FILTER = 4
    DEFAULT_TARGET_YEAR = 2025
    
    # Image Settings
    IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.bmp', '.gif'}
    IMAGE_DISPLAY_WIDTH = 100
    IMAGE_DISPLAY_HEIGHT = 100
    
    def __init__(self):
        """Initialize settings and create directories"""
        self._create_directories()
        self._warn_on_generated_secret()

    def _warn_on_generated_secret(self):
        """A generated secret is fine locally but wrong for a deployment."""
        if not os.environ.get('STORAGE_SECRET'):
            import warnings
            warnings.warn(
                "STORAGE_SECRET is not set; a random one was generated for this "
                "process. Sessions will be invalidated on every restart and "
                "cannot be shared across instances. Set STORAGE_SECRET in the "
                "environment before deploying.",
                RuntimeWarning,
                stacklevel=2,
            )

    def _create_directories(self):
        """Create necessary directories if they don't exist"""
        for directory in [self.OUTPUTS_DIR, self.TEMP_DIR, self.IMAGES_DIR]:
            directory.mkdir(parents=True, exist_ok=True)


# Global settings instance
settings = Settings()
