"""
Data Book Uploader Module - Upload data books to Merit system
"""

import os
import re
import time
import uuid
import requests
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, List, Tuple
from core.logger import logger
from core.auth import AuthManager


class DataBookUploader:
    """Handles data book uploads to Merit system"""
    
    # Serial number patterns
    SERIAL_PATTERNS = [
        r'SN-(\d{8}-\d{3}-\d{5})',  # New format: SN-XXXXXXXX-XXX-XXXXX
        r'SN-(\d{8}-\d{3,4})',       # Old format: SN-XXXXXXXX-XXX or XXXX
        r'(\d{8}-\d{3}-\d{5})',      # Without SN prefix
        r'(\d{8}-\d{3,4})',          # Without SN prefix, old format
    ]
    
    def __init__(self, auth_manager: AuthManager):
        self.auth_manager = auth_manager
        self.base_url = "https://merit.mertonriser.com"
    
    def extract_serial_from_filename(self, filename: str) -> Optional[str]:
        """Extract serial number from data book filename"""
        try:
            for pattern in self.SERIAL_PATTERNS:
                match = re.search(pattern, filename)
                if match:
                    serial = match.group(1)
                    logger.debug(f"Extracted serial '{serial}' from '{filename}' using pattern '{pattern}'")
                    return serial
            
            logger.warning(f"Could not extract serial from filename: {filename}")
            return None
            
        except Exception as e:
            logger.error(f"Error extracting serial from filename: {e}")
            return None
    
    def find_riser_by_serial(self, site_id: str, serial_number: str) -> Optional[Dict]:
        """Find riser ID by serial number - tries multiple formats"""
        try:
            if not self.auth_manager.is_authenticated():
                logger.error("Not authenticated")
                return None
            
            logger.info(f"Searching for riser with serial: {serial_number} in site: {site_id}")
            
            # Generate serial variants to try
            serial_variants = [
                serial_number,
                serial_number.replace('-', ''),
            ]
            
            if '-' in serial_number:
                parts = serial_number.split('-')
                serial_variants.append(parts[0])
                serial_variants.append(parts[-1])
                serial_variants.append(''.join(parts))
            
            # Remove duplicates while preserving order
            serial_variants = list(dict.fromkeys(serial_variants))
            logger.debug(f"Trying serial variants: {serial_variants}")
            
            url = f"{self.base_url}/searchRisers"
            
            payload = {
                "data": {
                    "term": "",
                    "count": 300,
                    "page": 1,
                    "sortDir": "desc",
                    "sortCol": "jointnumber",
                    "filters": {
                        "status": [],
                        "state": ["3", "1", "2", "0"],
                        "certBefore": None,
                        "inspectionBefore": None,
                        "siteids": [site_id],
                        "assessmentDue": False,
                        "overdue": False,
                        "valid": False,
                        "expired": False,
                        "now": int(time.time())
                    }
                }
            }
            
            headers = {
                "Content-Type": "application/json",
                "Accept": "*/*",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "X-Requested-With": "XMLHttpRequest",
            }
            
            response = requests.post(
                url, 
                json=payload, 
                headers=headers, 
                cookies=self.auth_manager.cookies
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get('success') and 'data' in data:
                    risers = data['data'].get('risers', [])
                    logger.info(f"Found {len(risers)} risers in site")
                    
                    if len(risers) == 0:
                        return None
                    
                    # Try each variant
                    for variant in serial_variants:
                        for riser in risers:
                            riser_serial = str(riser.get('serialNumber', '')).strip()
                            
                            if riser_serial.lower() == variant.lower():
                                riser_info = {
                                    'id': riser['id'],
                                    'serialNumber': riser_serial,
                                    'jointNumber': str(riser.get('jointNumber', '')).strip(),
                                    'status': riser.get('status', {}).get('id', 'N/A'),
                                    'rig_name': riser.get('rig', {}).get('name', 'N/A')
                                }
                                logger.info(f"Found riser: ID={riser_info['id']}, Joint={riser_info['jointNumber']}")
                                return riser_info
                    
                    logger.warning(f"No match found for serial: {serial_number}")
                    return None
            
            logger.error(f"Search failed with status: {response.status_code}")
            return None
            
        except Exception as e:
            logger.error(f"Error searching for riser: {e}")
            return None
    
    def upload_file(self, file_path: str) -> Optional[str]:
        """Upload file to server, returns generated filename"""
        try:
            if not os.path.exists(file_path):
                logger.error(f"File not found: {file_path}")
                return None
            
            filename = os.path.basename(file_path)
            logger.info(f"Uploading file: {filename}")
            
            with open(file_path, 'rb') as file:
                files = {
                    'file': (filename, file, 'application/pdf')
                }
                
                headers = {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                    'Accept': '*/*',
                    'X-Requested-With': 'XMLHttpRequest'
                }
                
                response = requests.post(
                    f"{self.base_url}/libraryFiles",
                    files=files,
                    headers=headers,
                    cookies=self.auth_manager.cookies
                )
            
            if response.status_code == 201:
                try:
                    result = response.json()
                    
                    if 'data' in result and isinstance(result['data'], dict):
                        data = result['data']
                        if 'GeneratedFilename' in data:
                            generated_filename = data['GeneratedFilename']
                            logger.info(f"File uploaded: {generated_filename}")
                            return generated_filename
                    
                    logger.error("Could not find generated filename in response")
                    return None
                        
                except ValueError:
                    logger.error("Upload response is not JSON")
                    return None
            else:
                logger.error(f"File upload failed: {response.status_code}")
                return None
                
        except Exception as e:
            logger.error(f"File upload error: {e}")
            return None
    
    def create_data_book(
        self, 
        riser_id: str, 
        site_id: str, 
        file_path: str, 
        document_number: str,
        issued_by: str = "AFG",
        issue_date: Optional[datetime] = None
    ) -> Tuple[bool, str]:
        """
        Create data book record
        Returns (success, error_message)
        """
        try:
            # Upload file first
            generated_filename = self.upload_file(file_path)
            if not generated_filename:
                return False, "Failed to upload file"
            
            # Default issue date
            if issue_date is None:
                issue_date = datetime.now()
            
            # Wait for file to be ready
            time.sleep(0.5)
            
            file_size = os.path.getsize(file_path)
            original_filename = os.path.basename(file_path)
            document_id = str(uuid.uuid4())
            issue_timestamp = int(issue_date.timestamp())
            
            logger.info(f"Creating data book: doc_id={document_id}, riser={riser_id}")
            
            payload = {
                "data": {
                    "librarydocument": {
                        "action": "create",
                        "id": document_id,
                        "certificateIssueDate": issue_timestamp,
                        "certificateExpirationDate": None,
                        "certificateIssuedBy": issued_by,
                        "certificateNumber": document_number,
                        "certificateTitle": "",
                        "attachmentType": "4",  # Document type 4 = Data Book
                        "generatedFilename": generated_filename,
                        "originalFilename": original_filename,
                        "isCurrentCertificate": False,
                        "revision": 1,
                        "sizeInBytes": file_size,
                        "riserLibraryDocuments": [{
                            "riserid": riser_id,
                            "librarydocumentid": document_id,
                            "iscurrentcertificate": False
                        }],
                        "siteLibraryDocuments": [{
                            "siteid": site_id,
                            "librarydocumentid": document_id
                        }],
                        "accountLibraryDocuments": [],
                        "boltsAndInsertsLibraryDocuments": []
                    },
                    "newLibraryDocument": {}
                }
            }
            
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json, text/plain, */*",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "X-Requested-With": "XMLHttpRequest",
                "Referer": f"{self.base_url}/riser-details.html?riserid={riser_id}"
            }
            
            response = requests.post(
                f"{self.base_url}/saveLibraryDocument",
                json=payload,
                headers=headers,
                cookies=self.auth_manager.cookies
            )
            
            if response.status_code == 200:
                try:
                    result = response.json()
                    
                    if result.get('success'):
                        logger.info("Data book created successfully")
                        return True, ""
                    else:
                        error = result.get('message', 'Unknown error')
                        logger.error(f"Data book creation failed: {error}")
                        return False, error
                        
                except ValueError:
                    logger.error("Response is not JSON")
                    return False, "Invalid server response"
            else:
                logger.error(f"HTTP Error {response.status_code}")
                return False, f"HTTP Error {response.status_code}"
                
        except Exception as e:
            logger.error(f"Data book creation error: {e}")
            return False, str(e)
    
    def upload_databook(
        self, 
        file_path: str, 
        serial_number: str, 
        site_id: str,
        issued_by: str = "AFG"
    ) -> Tuple[bool, str, Optional[Dict]]:
        """
        Full upload workflow for a single data book
        Returns (success, error_message, riser_info)
        """
        try:
            # Find riser by serial
            riser_info = self.find_riser_by_serial(site_id, serial_number)
            
            if not riser_info:
                return False, f"Riser not found: {serial_number}", None
            
            # Use filename without extension as document number
            document_number = os.path.splitext(os.path.basename(file_path))[0]
            
            # Create data book
            success, error = self.create_data_book(
                riser_id=riser_info['id'],
                site_id=site_id,
                file_path=file_path,
                document_number=document_number,
                issued_by=issued_by
            )
            
            if success:
                return True, "", riser_info
            else:
                return False, error, riser_info
                
        except Exception as e:
            logger.error(f"Upload workflow error: {e}")
            return False, str(e), None