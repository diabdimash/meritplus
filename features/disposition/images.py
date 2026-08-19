"""
Image Handler for disposition module
Handles image download, validation, and processing
"""

import os
import shutil
from pathlib import Path
from typing import List, Dict
from PIL import Image as PILImage, UnidentifiedImageError
from core.logger import logger
from core.api_client import MeritAPIClient
from config.settings import settings


class ImageHandler:
    """Handles image operations for inspections"""
    
    def __init__(self, api_client: MeritAPIClient, output_dir: Path = None):
        self.api = api_client
        self.output_dir = output_dir or settings.IMAGES_DIR
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def download_attachments(
        self,
        attachments: List[Dict],
        sub_component_name: str = ""
    ) -> List[str]:
        """
        Download image attachments
        
        Args:
            attachments: List of attachment dictionaries
            sub_component_name: Name of sub-component for logging
        
        Returns:
            List of successfully downloaded file paths
        """
        downloaded = []
        
        for attachment in attachments:
            filename = attachment.get('originalFilename', '')
            if not filename:
                continue
            
            # Check if it's an image file
            ext = os.path.splitext(filename)[1].lower()
            if ext not in settings.IMAGE_EXTENSIONS:
                continue
            
            file_id = attachment.get('id')
            if not file_id:
                continue
            
            output_path = self.output_dir / filename
            
            try:
                if self.api.download_file(file_id, str(output_path)):
                    # Validate image
                    if self.validate_image(output_path):
                        downloaded.append(filename)
                        logger.debug(f"Downloaded: {filename} for {sub_component_name}")
                    else:
                        logger.warning(f"Invalid image: {filename}")
                        if output_path.exists():
                            output_path.unlink()
                else:
                    logger.warning(f"Failed to download: {filename}")
                    
            except Exception as e:
                logger.error(f"Error downloading {filename}: {str(e)}")
        
        return downloaded
    
    def validate_image(self, image_path: Path) -> bool:
        """
        Validate that a file is a valid image
        
        Args:
            image_path: Path to image file
        
        Returns:
            True if valid, False otherwise
        """
        try:
            with PILImage.open(image_path) as img:
                img.verify()
            return True
        except (UnidentifiedImageError, IOError):
            return False
    
    def cleanup(self):
        """
        Remove this handler's download directory.

        Only ever its own: when every job shared one directory, a job finishing
        deleted the photos another job was still downloading, and that job then
        produced a report with images silently missing -- a wrong document
        rather than an error.
        """
        try:
            if self.output_dir.exists():
                shutil.rmtree(self.output_dir, ignore_errors=True)
                logger.info(f"Cleaned up {self.output_dir.name}")
        except Exception as e:
            logger.error(f"Error cleaning up images: {str(e)}")
    
    def has_image_attachments(self, sub_component: Dict) -> bool:
        """
        Check if sub-component has any image attachments
        
        Args:
            sub_component: Sub-component dictionary
        
        Returns:
            True if has images, False otherwise
        """
        attachments = sub_component.get('attachments', [])
        for att in attachments:
            filename = att.get('originalFilename', '')
            if filename:
                ext = os.path.splitext(filename)[1].lower()
                if ext in settings.IMAGE_EXTENSIONS:
                    return True
        return False
