"""
COS Uploader - Upload certificates to Merit system
"""

import requests
import os
import uuid
import time
from datetime import datetime
from core.logger import logger
from features.cos import naming


class COSUploader:
    """Upload certificates to Merit system"""
    
    def __init__(self):
        self.session = requests.Session()
        self.base_url = "https://merit.mertonriser.com"
        self.cookies = {}
    
    def login(self, username: str, password: str) -> bool:
        """Login to Merit system"""
        try:
            logger.info("Logging into Merit system...")
            
            # Get login page first
            self.session.get(f"{self.base_url}/login.html")
            
            login_data = {
                'email': username,
                'latestTermsAndConditionVersion': 1,
                'password': password
            }
            
            headers = {
                'Content-Type': 'application/json',
                'Accept': 'application/json, text/plain, */*',
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'X-Requested-With': 'XMLHttpRequest'
            }
            
            response = self.session.post(
                f"{self.base_url}/login",
                json=login_data,
                headers=headers
            )
            
            if response.status_code == 200:
                self.cookies = dict(self.session.cookies)
                logger.info("Login successful")
                return True
            
            logger.error(f"Login failed: {response.status_code}")
            return False
            
        except Exception as e:
            logger.error(f"Login error: {e}")
            return False
    
    def find_riser_by_serial(self, site_id: str, serial_number: str) -> dict:
        """Find riser by serial number"""
        try:
            logger.info(f"Searching for riser with serial: {serial_number}")
            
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
                "User-Agent": "Mozilla/5.0",
                "X-Requested-With": "XMLHttpRequest",
            }
            
            response = requests.post(
                f"{self.base_url}/searchRisers",
                json=payload,
                headers=headers,
                cookies=self.cookies
            )
            
            if response.status_code == 200:
                data = response.json()
                
                if data.get('success') and 'data' in data:
                    risers = data['data'].get('risers', [])
                    
                    for riser in risers:
                        riser_serial = str(riser.get('serialNumber', '')).strip()

                        # Compared with the punctuation stripped from both. A
                        # serial taken from a filename has already lost its
                        # dashes -- the certificate number carries
                        # 1105360700176192 where Merit carries
                        # 11053607-001-76192 -- so a literal match finds
                        # nothing and the certificate is reported as having no
                        # riser.
                        if naming.same_serial(riser_serial, serial_number):
                            return {
                                'id': riser['id'],
                                'serialNumber': riser_serial,
                                'jointNumber': str(riser.get('jointNumber', '')).strip()
                            }
            
            logger.warning(f"Riser not found for serial: {serial_number}")
            return None
            
        except Exception as e:
            logger.error(f"Error finding riser: {e}")
            return None
    
    def upload_file(self, file_path: str) -> str:
        """Upload file to server"""
        try:
            logger.info(f"Uploading file: {file_path}")
            
            filename = os.path.basename(file_path)
            
            with open(file_path, 'rb') as file:
                files = {'file': (filename, file, 'application/pdf')}
                
                headers = {
                    'User-Agent': 'Mozilla/5.0',
                    'Accept': '*/*',
                    'X-Requested-With': 'XMLHttpRequest'
                }
                
                response = self.session.post(
                    f"{self.base_url}/libraryFiles",
                    files=files,
                    headers=headers
                )
            
            if response.status_code == 201:
                result = response.json()
                
                if 'data' in result and 'GeneratedFilename' in result['data']:
                    generated_filename = result['data']['GeneratedFilename']
                    logger.info(f"File uploaded: {generated_filename}")
                    return generated_filename
            
            logger.error(f"Upload failed: {response.status_code}")
            return None
            
        except Exception as e:
            logger.error(f"Upload error: {e}")
            return None
    
    def create_certificate(
        self,
        riser_id: str,
        site_id: str,
        file_path: str,
        certificate_number: str,
        issue_date: datetime,
        expiry_date: datetime,
        issued_by: str = "Drew Freeman"
    ) -> bool:
        """Create certificate in Merit system"""
        try:
            # Upload file first
            generated_filename = self.upload_file(file_path)
            if not generated_filename:
                return False
            
            time.sleep(1)
            
            file_size = os.path.getsize(file_path)
            original_filename = os.path.basename(file_path)
            document_id = str(uuid.uuid4())
            
            issue_timestamp = int(issue_date.timestamp())
            expiry_timestamp = int(expiry_date.timestamp())
            
            payload = {
                "data": {
                    "librarydocument": {
                        "action": "create",
                        "id": document_id,
                        "certificateIssueDate": issue_timestamp,
                        "certificateExpirationDate": expiry_timestamp,
                        "certificateIssuedBy": issued_by,
                        "certificateNumber": certificate_number,
                        "certificateTitle": "",
                        "attachmentType": "1",
                        "generatedFilename": generated_filename,
                        "originalFilename": original_filename,
                        "isCurrentCertificate": True,
                        "revision": 1,
                        "sizeInBytes": file_size,
                        "riserLibraryDocuments": [{
                            "riserid": riser_id,
                            "librarydocumentid": document_id,
                            "iscurrentcertificate": True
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
                "User-Agent": "Mozilla/5.0",
                "X-Requested-With": "XMLHttpRequest"
            }
            
            response = requests.post(
                f"{self.base_url}/saveLibraryDocument",
                json=payload,
                headers=headers,
                cookies=self.cookies
            )
            
            if response.status_code == 200:
                result = response.json()
                
                if result.get('success'):
                    logger.info(f"Certificate created: {certificate_number}")
                    return True
            
            logger.error(f"Certificate creation failed: {response.status_code}")
            return False
            
        except Exception as e:
            logger.error(f"Certificate creation error: {e}")
            return False