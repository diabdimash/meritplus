"""
Application Settings and Configuration
"""

import os
from pathlib import Path


class Settings:
    """Application settings"""
    
    # Application
    APP_TITLE = "Merit +"
    VERSION = "1.0.0"
    PORT = 8080
    DEBUG = True
    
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
    CREDENTIALS_FILE = CONFIG_DIR / "credentials.json"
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
    
    def _create_directories(self):
        """Create necessary directories if they don't exist"""
        for directory in [self.OUTPUTS_DIR, self.TEMP_DIR, self.IMAGES_DIR]:
            directory.mkdir(parents=True, exist_ok=True)


# Global settings instance
settings = Settings()
