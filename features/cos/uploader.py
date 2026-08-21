"""
COS Uploader - Upload certificates to Merit system
"""

import requests
import os
import uuid
import time
from datetime import datetime
from core.logger import logger
from typing import Optional

from features.cos import naming


#: How many risers a site search asks for. A site with more than this needs
#: paging rather than a bigger number, so it is named and warned about.
ROSTER_LIMIT = 500


class COSUploader:
    """Upload certificates to Merit system"""
    
    def __init__(self):
        self.session = requests.Session()
        self.base_url = "https://merit.mertonriser.com"
        #: One site's risers, fetched once. Filing fifty certificates used to
        #: fetch the whole roster fifty times, once per serial looked up.
        self._roster = {}
    
    def find_riser_by_serial(self, site_id: str, serial_number: str) -> dict:
        """
        The riser on this site carrying this serial, or None.

        The site's roster is fetched once and kept. Looking each serial up with
        its own search meant filing a run of fifty certificates fetched the same
        three hundred risers fifty times, and the run took as long as the
        fetching rather than as long as the uploading.
        """
        risers = self._site_risers(site_id)
        for riser in risers:
            if naming.same_serial(str(riser.get('serialNumber') or '').strip(),
                                  serial_number):
                return {
                    'id': riser['id'],
                    'serialNumber': str(riser.get('serialNumber') or '').strip(),
                    'jointNumber': str(riser.get('jointNumber') or '').strip(),
                }
        logger.warning(f"Riser not found for serial: {serial_number}")
        return None

    def _site_risers(self, site_id: str) -> list:
        """Every riser on a site, fetched once per uploader."""
        if site_id in self._roster:
            return self._roster[site_id]
        self._roster[site_id] = self._fetch_site_risers(site_id)
        return self._roster[site_id]

    def _fetch_site_risers(self, site_id: str) -> list:
        try:
            logger.info(f"Reading the risers on site {site_id}")
            
            payload = {
                "data": {
                    "term": "",
                    "count": ROSTER_LIMIT,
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
            
            response = self.session.post(
                f"{self.base_url}/searchRisers",
                json=payload,
                headers=headers
            )
            
            if response.status_code != 200:
                logger.error(f"Could not read site {site_id}: {response.status_code}")
                return []

            data = response.json()
            if not (data.get('success') and 'data' in data):
                return []
            risers = data['data'].get('risers', [])

            # Said out loud rather than truncated in silence. A site holding
            # more joints than were asked for would otherwise report the ones
            # past the limit as not being on it.
            if len(risers) >= ROSTER_LIMIT:
                logger.warning(
                    f"Site {site_id} returned {len(risers)} risers, the most "
                    f"that were asked for. A joint past that limit will be "
                    f"reported as not on this site.")
            return risers

        except Exception as e:
            logger.error(f"Error reading site risers: {e}")
            return []
    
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
        issued_by: str = "",
        is_current: bool = True,
        revision: Optional[int] = None,
    ) -> bool:
        """
        File one certificate against a riser in Merit.

        `certificate_number` is what Merit records as the document number,
        which is not always the certificate's own number: a joint filed by its
        serial is found by the serial, and the caller decides which to write.

        `revision` is given rather than read back out of that number, because
        the number may no longer be one this can parse. `is_current` marks this
        as the certificate in force, which is what supersedes the last one.

        `issued_by` defaults to nobody rather than to a name. It defaulted to a
        colleague's, which meant a run made by anyone who left the field blank
        was recorded in the customer's system as issued by them.
        """
        try:
            # Upload file first
            generated_filename = self.upload_file(file_path)
            if not generated_filename:
                return False
            
            time.sleep(1)
            
            file_size = os.path.getsize(file_path)
            original_filename = os.path.basename(file_path)
            document_id = str(uuid.uuid4())

            # Pinned at 1, a certificate numbered ...-26-2 was filed as
            # revision 1 and Merit disagreed with the document about which
            # issue it was. Read from the number only when the caller has not
            # said, since the number written may not be the certificate's own.
            if revision is None:
                parsed = naming.parse(certificate_number)
                revision = int(parsed.revision) if parsed else 1
            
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
                        "isCurrentCertificate": bool(is_current),
                        "revision": int(revision),
                        "sizeInBytes": file_size,
                        "riserLibraryDocuments": [{
                            "riserid": riser_id,
                            "librarydocumentid": document_id,
                            "iscurrentcertificate": bool(is_current)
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
            
            response = self.session.post(
                f"{self.base_url}/saveLibraryDocument",
                json=payload,
                headers=headers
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