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


def _env_hours(name: str, default: int) -> int:
    """
    Read a retention in hours. Zero, or anything unreadable, means keep.

    Keeping is the default everywhere because deleting somebody's files is not
    something a program should start doing because it was deployed.
    """
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return max(0, int(raw.strip()))
    except ValueError:
        return default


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

    # Seconds a browser may be disconnected before NiceGUI forgets its page
    # and the browser reloads it, losing whatever was on screen. See the note
    # at ui.run in main.py for why this is not simply set very high.
    RECONNECT_TIMEOUT = float(os.environ.get('RECONNECT_TIMEOUT') or 30.0)

    # Signs NiceGUI session cookies, which is what keeps one user's Merit
    # session from being forgeable by another. A generated per-boot fallback
    # is fine for local use (it just logs everyone out on restart), but a
    # deployment must set this explicitly or sessions break on every redeploy.
    STORAGE_SECRET = os.environ.get('STORAGE_SECRET') or secrets.token_urlsafe(32)

    # Paths
    BASE_DIR = Path(__file__).resolve().parent.parent
    CONFIG_DIR = BASE_DIR / "config"

    # Where the app writes state it has to keep: the certificate number codes
    # somebody edits in the app, and the cached site roster.
    #
    # Defaults to config/, which is where it has always been and is right for a
    # checkout. It is wrong for a deployment: a container's filesystem does not
    # survive a redeploy, so codes entered through the app would silently go
    # back to the built-in defaults the next time the app was deployed.
    #
    # A deployment mounts a volume and points DATA_DIR at it. Templates do not
    # need this -- they are committed, so they ship inside the image.
    DATA_DIR = Path(os.environ.get('DATA_DIR') or (BASE_DIR / "config"))
    OUTPUTS_DIR = BASE_DIR / "outputs"
    TEMP_DIR = OUTPUTS_DIR / "temp"
    IMAGES_DIR = TEMP_DIR / "downloaded_images"
    
    # API Settings
    BASE_URL = "https://merit.mertonriser.com"
    REQUEST_TIMEOUT = 30
    MAX_RETRIES = 3
    
    # File paths
    SITES_FILE = DATA_DIR / "sites.json"
    TEMPLATE_FILE = BASE_DIR /"templates/CVD Riser Joint Disposition Auto Version DA.xlsx"
    HMH_TEMPLATE_FILE = BASE_DIR / 'templates' / 'HMHtemplate.xlsx'

    # Derived when asked rather than fixed at import, so they follow BASE_DIR
    # and OUTPUTS_DIR wherever those are pointed -- a test's tmp_path among
    # them -- instead of each caller spelling the folder out again.
    @property
    def COS_TEMPLATES_DIR(self) -> Path:
        """The certificate templates that ship with the application."""
        return self.BASE_DIR / 'cos_templates'

    @property
    def COS_OUTPUTS_DIR(self) -> Path:
        """Generated certificates, filled sheets and their zips."""
        return self.OUTPUTS_DIR / 'cos_exports'

    # Job Settings
    MAX_CONCURRENT_JOBS = 3
    JOB_CLEANUP_HOURS = _env_hours('JOB_CLEANUP_HOURS', 24)

    # How long anything written to outputs/ is kept, in hours. Zero is keep,
    # and is the default: a checkout on somebody's machine must not start
    # deleting the work already in it.
    #
    # A deployment sets both. The app generates a document, the person
    # downloads it or it is filed into Merit, and Merit is the record from then
    # on -- so nothing on the server needs to outlive the visit that made it.
    # On a host with an ephemeral filesystem the files do not survive a deploy
    # anyway, which makes keeping them a cost with nothing bought.
    #
    # OUTPUT_RETENTION_HOURS must exceed JOB_CLEANUP_HOURS when both are set,
    # or a job would still be offering a download for a file that had gone.
    TEMP_RETENTION_HOURS = _env_hours('TEMP_RETENTION_HOURS', 0)
    OUTPUT_RETENTION_HOURS = _env_hours('OUTPUT_RETENTION_HOURS', 0)

    # How long a browser's storage file in .nicegui/ is kept, in hours.
    #
    # This one defaults to sweeping rather than keeping, which the two above
    # deliberately do not, because the files are not anybody's work: NiceGUI
    # writes one per browser session and never removes it, so they accumulate
    # for the life of the checkout -- a hundred of them here after one
    # afternoon of restarts.
    #
    # Nor is being signed in among what they hold. The Merit cookies live in
    # core.session, in memory, and are dropped after SESSION_IDLE_TIMEOUT or
    # whenever the process restarts. What is left on disk is a remembered
    # email address and a remembered document type, so the cost of sweeping
    # one early is that somebody types their address again.
    #
    # Thirty days is NiceGUI's own default for the tab storage it does prune,
    # and twice the fourteen-day life of the session cookie that reaches this.
    USER_STORAGE_RETENTION_HOURS = _env_hours('USER_STORAGE_RETENTION_HOURS',
                                              30 * 24)

    # Image Settings
    IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.bmp', '.gif'}

    # Megabytes of inspection photographs held in memory to serve to the
    # browser (ui/photos.py). A full photograph is about six megabytes, so a
    # cap by count alone -- four hundred -- could hold two and a half
    # gigabytes in a container with a fraction of that.
    PHOTO_CACHE_MB = int(os.environ.get('PHOTO_CACHE_MB') or 150)

    def __init__(self):
        """Initialize settings and create directories"""
        self._create_directories()
        self._warn_on_generated_secret()
        self._warn_on_state_in_the_image()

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
        for directory in [self.OUTPUTS_DIR, self.TEMP_DIR, self.IMAGES_DIR,
                          self.DATA_DIR]:
            directory.mkdir(parents=True, exist_ok=True)

    def _warn_on_state_in_the_image(self):
        """
        State written inside the source tree does not survive a redeploy.

        Only worth saying when this is not a checkout: locally, config/ is
        exactly where it belongs.
        """
        if self.DEBUG or os.environ.get('DATA_DIR'):
            return
        if self.BASE_DIR not in self.DATA_DIR.resolve().parents and                 self.DATA_DIR.resolve() != (self.BASE_DIR / 'config').resolve():
            return
        import warnings
        warnings.warn(
            f"DATA_DIR is {self.DATA_DIR}, inside the application itself. On a "
            f"host whose filesystem is rebuilt on deploy, certificate number "
            f"codes edited in the app are lost on the next redeploy. Mount a "
            f"volume and set DATA_DIR to it.",
            RuntimeWarning,
            stacklevel=2,
        )


# Global settings instance
settings = Settings()
