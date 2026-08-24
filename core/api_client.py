"""
API Client for Merit system
Handles all API interactions with proper error handling and retries
"""

import requests
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from core.logger import logger
from core.auth import AuthManager
from config.settings import settings
from domain.serials import same_serial


#: Merit's document types. The record is the same either way; the type is what
#: tells a certificate from a data book in its own screens.
ATTACHMENT_CERTIFICATE = '1'
ATTACHMENT_DATA_BOOK = '4'


def _stamp(moment: Optional[datetime]) -> Optional[int]:
    """A date as Merit takes it, or nothing. Merit accepts null for no expiry."""
    return int(moment.timestamp()) if moment else None


class MeritAPIClient:
    """Client for interacting with Merit API"""
    
    def __init__(self, auth_manager: AuthManager):
        self.auth = auth_manager
        self.base_url = settings.BASE_URL
        #: One site's risers, read once per client. See `risers_on_site`.
        self._rosters: Dict[str, List[Dict]] = {}
        #: The total Merit reported beside the last search, where it reports one.
        self._last_total: Optional[int] = None
    
    def search_inspections(self, site_ids: List[str], count: int = 300) -> Optional[Dict]:
        """
        Search for inspections across multiple sites
        
        Args:
            site_ids: List of site IDs to search
            count: Maximum number of results
        
        Returns:
            API response with inspection data or None on failure
        """
        try:
            url = f"{self.base_url}/searchInspections"
            
            payload = {
                "data": {
                    "term": "",
                    "count": count,
                    "page": 1,
                    "sortDir": "desc",
                    "sortCol": "date",
                    "filters": {
                        "status": [],
                        "type": [],
                        "submittedAfter": None,
                        "siteids": site_ids
                    }
                }
            }
            
            response = self._make_request('POST', url, json=payload)
            
            if response and response.status_code == 200:
                data = response.json()
                logger.info(f"Found {len(data.get('data', {}).get('inspections', []))} inspections")
                return data
            else:
                logger.error(f"Failed to search inspections: {response.status_code if response else 'No response'}")
                return None
                
        except Exception as e:
            logger.error(f"Error searching inspections: {str(e)}")
            return None
    
    def get_inspection_detail(self, inspection_id: str) -> Optional[Dict]:
        """
        Get detailed inspection data
        
        Args:
            inspection_id: Inspection ID
        
        Returns:
            Detailed inspection data or None on failure
        """
        try:
            url = f"{self.base_url}/getInspection?id={inspection_id}&_={int(time.time() * 1000)}"
            
            response = self._make_request('GET', url)
            
            if response and response.status_code == 200:
                return response.json()
            else:
                logger.error(f"Failed to get inspection {inspection_id}: {response.status_code if response else 'No response'}")
                return None
                
        except Exception as e:
            logger.error(f"Error getting inspection detail: {str(e)}")
            return None
    
    def get_riser_info(self, riser_id: str) -> Optional[Dict]:
        """
        Get riser information including buoyancy data
        
        Args:
            riser_id: Riser ID
        
        Returns:
            Riser information or None on failure
        """
        try:
            url = f"{self.base_url}/getRiser?riserid={riser_id}&_={int(time.time() * 1000)}"
            
            response = self._make_request('GET', url)
            
            if response and response.status_code == 200:
                data = response.json()
                if data.get('success') and data.get('data', {}).get('riser'):
                    return data['data']['riser']
            
            return None
                
        except Exception as e:
            logger.error(f"Error getting riser info: {str(e)}")
            return None
    
    def download_file(self, file_id: str, output_path: str) -> bool:
        """
        Download an inspection file
        
        Args:
            file_id: File attachment ID
            output_path: Path to save the file
        
        Returns:
            True if download successful, False otherwise
        """
        try:
            url = f"{self.base_url}/getInspectionFiles/{file_id}"
            
            response = self._make_request('GET', url, stream=True)
            
            if response and response.status_code == 200:
                with open(output_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)
                return True
            else:
                logger.error(f"Failed to download file {file_id}: {response.status_code if response else 'No response'}")
                return False
                
        except Exception as e:
            logger.error(f"Error downloading file: {str(e)}")
            return False
    
    def _make_request(self, method: str, url: str, **kwargs) -> Optional[requests.Response]:
        """
        Make HTTP request with retries and error handling
        
        Args:
            method: HTTP method (GET, POST, etc.)
            url: Request URL
            **kwargs: Additional request parameters
        
        Returns:
            Response object or None on failure
        """
        headers = kwargs.pop('headers', self.auth.get_session_headers())
        cookies = kwargs.pop('cookies', self.auth.cookies)
        timeout = kwargs.pop('timeout', settings.REQUEST_TIMEOUT)
        
        for attempt in range(settings.MAX_RETRIES):
            try:
                response = self.auth.session.request(
                    method=method,
                    url=url,
                    headers=headers,
                    cookies=cookies,
                    timeout=timeout,
                    **kwargs
                )
                
                # Success
                if response.status_code < 500:
                    return response
                
                # Server error - retry
                logger.warning(f"Server error {response.status_code}, attempt {attempt + 1}/{settings.MAX_RETRIES}")
                
            except requests.exceptions.Timeout:
                logger.warning(f"Request timeout, attempt {attempt + 1}/{settings.MAX_RETRIES}")
            except requests.exceptions.RequestException as e:
                logger.warning(f"Request error: {str(e)}, attempt {attempt + 1}/{settings.MAX_RETRIES}")
            
            # Wait before retry (exponential backoff)
            if attempt < settings.MAX_RETRIES - 1:
                time.sleep(2 ** attempt)
        
        logger.error(f"Failed after {settings.MAX_RETRIES} attempts")
        return None
    
    def search_risers(self, site_ids: List[str], count: int = 500,
                      *, expired: bool = False, overdue: bool = False,
                      assessment_due: bool = False, valid: bool = False,
                      cert_before: Optional[datetime] = None,
                      inspection_before: Optional[datetime] = None) -> List[Dict]:
        """
        Risers on the given sites, narrowed by Merit's own filters.

        The COS sheet is keyed by serial number or by joint number and Merit is
        the only place that pairs the two, so by default the whole roster is
        fetched once and matched locally rather than searched once per row.

        The filters exist because Merit already knows which joints are expired,
        overdue or due assessment, and it is the authority on all three. Asking
        it is one request and gives its answer; fetching every riser to work it
        out here would be hundreds of requests and would give mine, which could
        differ from what the customer sees in Merit itself.

        `state` asks for every lifecycle state bar scrapped, because a joint can
        hold a valid certificate while preserved or in repair.
        """
        try:
            payload = {
                "data": {
                    "term": "",
                    "count": count,
                    "page": 1,
                    "sortDir": "asc",
                    "sortCol": "jointnumber",
                    "filters": {
                        "status": [],
                        "state": ["3", "1", "2", "0"],
                        "certBefore": _stamp(cert_before),
                        "inspectionBefore": _stamp(inspection_before),
                        "siteids": list(site_ids),
                        "assessmentDue": bool(assessment_due),
                        "overdue": bool(overdue),
                        "valid": bool(valid),
                        "expired": bool(expired),
                        "now": int(time.time()),
                    }
                }
            }
            response = self._make_request(
                'POST', f"{self.base_url}/searchRisers", json=payload)

            if not response or response.status_code != 200:
                logger.error("Failed to search risers: "
                             f"{response.status_code if response else 'no response'}")
                return []

            data = response.json()
            body = data.get('data') or {}
            risers = body.get('risers', []) if data.get('success') else []

            # Merit may report a total beside the page it returned. Recorded
            # when it does, so a count can be had without carrying every row
            # back; the key is looked for rather than assumed, because no
            # captured response in tests/fixtures shows this endpoint.
            self._last_total = next(
                (body[key] for key in ('total', 'totalCount', 'recordsTotal',
                                       'count')
                 if isinstance(body.get(key), int)), None)

            logger.info(f"Found {len(risers)} risers on {len(site_ids)} site(s)")
            return risers

        except Exception as e:
            logger.error(f"Error searching risers: {e}")
            self._last_total = None
            return []

    def count_risers(self, site_ids: List[str], **filters) -> int:
        """
        How many risers match, without carrying them all back if it can be helped.

        One row is asked for first: where Merit reports a total, that is the
        answer and the rows are never fetched. Where it does not, the search is
        repeated for real and the rows counted, which costs a second request
        the first time and is still one question rather than one per joint.
        """
        self.search_risers(site_ids, count=1, **filters)
        if self._last_total is not None:
            return self._last_total
        return len(self.search_risers(site_ids, count=2000, **filters))

    # ------------------------------------------------- library documents
    #
    # A certificate and a data book are the same record to Merit, told apart by
    # their attachment type. Both were built and posted separately, in features
    # that each had their own copy of the endpoint, the envelope and the
    # headers -- so a fix to one was a fix to one.

    def upload_library_file(self, file_path) -> Optional[str]:
        """
        Put the file itself on Merit, and give back the name it stored it under.

        That name is what the document record then points at, so a document
        saved without one points at nothing.
        """
        path = Path(file_path)
        if not path.exists():
            logger.error(f"File not found: {path}")
            return None

        # Content-Type is left off deliberately. The session headers set
        # application/json, and requests has to set multipart itself so that it
        # carries the boundary; sending both uploads a file Merit cannot read.
        headers = {
            'Accept': '*/*',
            'User-Agent': self.auth.get_session_headers().get('User-Agent', ''),
            'X-Requested-With': 'XMLHttpRequest',
        }
        try:
            with open(path, 'rb') as handle:
                response = self._make_request(
                    'POST', f"{self.base_url}/libraryFiles",
                    headers=headers,
                    files={'file': (path.name, handle, 'application/pdf')})
        except OSError as exc:
            logger.error(f"Could not read {path.name}: {exc}")
            return None

        if not response or response.status_code != 201:
            logger.error("File upload failed: "
                         f"{response.status_code if response else 'no response'}")
            return None
        try:
            data = (response.json() or {}).get('data') or {}
        except ValueError:
            logger.error("Upload response is not JSON")
            return None
        name = data.get('GeneratedFilename') if isinstance(data, dict) else None
        if not name:
            logger.error("Merit accepted the file but named no stored copy")
            return None
        logger.info(f"File uploaded: {name}")
        return name

    def save_library_document(self, riser_id: str, site_id: str,
                              generated_filename: str, original_filename: str,
                              size_in_bytes: int, number: str,
                              attachment_type: str,
                              issued_by: str = '',
                              issue_date: Optional[datetime] = None,
                              expiry_date: Optional[datetime] = None,
                              is_current: bool = False,
                              revision: int = 1,
                              title: str = '') -> Tuple[bool, str]:
        """
        Record an already uploaded file against a riser and a site.

        Returns whether it went and, if it did not, what Merit said. The two
        callers reported failure differently -- one a bool, one a reason -- so
        both are given here and each keeps the half it uses.
        """
        document_id = str(uuid.uuid4())
        document = {
            "action": "create",
            "id": document_id,
            "certificateIssueDate": _stamp(issue_date or datetime.now()),
            "certificateExpirationDate": _stamp(expiry_date),
            "certificateIssuedBy": issued_by,
            "certificateNumber": number,
            "certificateTitle": title,
            "attachmentType": str(attachment_type),
            "generatedFilename": generated_filename,
            "originalFilename": original_filename,
            "isCurrentCertificate": bool(is_current),
            "revision": int(revision),
            "sizeInBytes": int(size_in_bytes),
            "riserLibraryDocuments": [{
                "riserid": riser_id,
                "librarydocumentid": document_id,
                # The same answer as the document's own. Set apart, Merit shows
                # the document as superseded while the joint still points at it
                # as the one in force.
                "iscurrentcertificate": bool(is_current),
            }],
            "siteLibraryDocuments": [{
                "siteid": site_id,
                "librarydocumentid": document_id,
            }],
            "accountLibraryDocuments": [],
            "boltsAndInsertsLibraryDocuments": [],
        }

        headers = dict(self.auth.get_session_headers())
        headers['Referer'] = f"{self.base_url}/riser-details.html?riserid={riser_id}"

        response = self._make_request(
            'POST', f"{self.base_url}/saveLibraryDocument", headers=headers,
            json={"data": {"librarydocument": document, "newLibraryDocument": {}}})

        if not response:
            return False, 'Merit did not answer'
        if response.status_code != 200:
            return False, f'Merit answered {response.status_code}'
        try:
            result = response.json() or {}
        except ValueError:
            return False, 'Merit answered with something that is not JSON'
        if result.get('success'):
            logger.info(f"Filed {number} against riser {riser_id}")
            return True, ''
        return False, str(result.get('message') or 'Merit refused it')

    def file_library_document(self, file_path, **fields) -> Tuple[bool, str]:
        """
        Upload a file and record it, which is the only order that works.

        Every caller did these two together and none of them wanted one
        without the other.
        """
        path = Path(file_path)
        generated = self.upload_library_file(path)
        if not generated:
            return False, 'The file would not upload'
        try:
            size = path.stat().st_size
        except OSError as exc:
            return False, f'Could not size {path.name}: {exc}'
        return self.save_library_document(
            generated_filename=generated, original_filename=path.name,
            size_in_bytes=size, **fields)

    def risers_on_site(self, site_id: str) -> List[Dict]:
        """
        Every riser on one site, read once and kept.

        Looking each serial up with its own search meant filing a run of fifty
        documents fetched the same roster fifty times, and the run took as long
        as the fetching rather than as long as the uploading.
        """
        if site_id not in self._rosters:
            self._rosters[site_id] = self.search_risers([site_id])
        return self._rosters[site_id]

    def find_riser_by_serial(self, site_id: str, serial_number) -> Optional[Dict]:
        """
        The riser on this site carrying this serial, or None.

        Serials are compared with their punctuation taken out of both. Merit
        holds 11053607-001-76192 and a certificate number carries
        1105360700176192, so a literal comparison finds nothing and the
        document is reported as having no joint to go against.
        """
        for riser in self.risers_on_site(site_id):
            if same_serial(str(riser.get('serialNumber') or '').strip(),
                                  serial_number):
                return {
                    'id': riser['id'],
                    'serialNumber': str(riser.get('serialNumber') or '').strip(),
                    'jointNumber': str(riser.get('jointNumber') or '').strip(),
                    'status': (riser.get('status') or {}).get('id', 'N/A'),
                    'rig_name': (riser.get('rig') or {}).get('name', 'N/A'),
                }
        logger.warning(f"No riser with serial {serial_number} on site {site_id}")
        return None

    # ----------------------------------------------- assessments and documents

    def search_assessments(self, site_ids: List[str], count: int = 2000,
                           **filters) -> List[Dict]:
        """
        Assessments on the given sites, newest handling first.

        Each row carries the riser it is about -- joint number, serial, account,
        site, its condition and its state -- plus who assessed it, who approved
        it, the workflow status and the inspection it came from. That is enough
        for the assessment half of the dashboard without a second call per row.

        What it does NOT carry is the next inspection dates. Those live on the
        assessment detail, so anything about when an inspection is next due has
        to come from somewhere else; see docs and the analytics questions module.
        """
        payload = {"data": {"term": "", "count": count, "page": 1,
                            "sortDir": "desc", "sortCol": "assesseddate",
                            "filters": {"status": [], "siteids": list(site_ids),
                                        **filters}}}
        return self._search('searchAssessments', payload, 'assessments',
                            len(site_ids))

    def search_library(self, site_ids: List[str], document_types=None,
                       count: int = 2000, **filters) -> List[Dict]:
        """
        Documents on the given sites: certificates, data books, dispositions.

        One endpoint for all of them, told apart by documentType -- see
        domain.catalog.document_type_name. `document_types` narrows it to the
        codes wanted, which is how Merit's own dashboard separates "Databooks"
        from "Dispositions" from "Valid Certificates".
        """
        chosen = ([int(one) for one in document_types]
                  if document_types is not None else [])
        payload = {"data": {"term": "", "count": count, "page": 1,
                            "sortDir": "desc", "sortCol": "createddate",
                            "filters": {"documentTypes": chosen,
                                        "siteids": list(site_ids),
                                        **filters}}}
        return self._search('searchLibrary', payload, 'libraryDocuments',
                            len(site_ids))

    def _search(self, endpoint: str, payload: Dict, holds: str,
                sites: int) -> List[Dict]:
        """
        One search, unwrapped.

        Every search endpoint answers the same shape: a list under its own name
        beside a total. Written once so a new one is a name and a key rather
        than another copy of the error handling.
        """
        try:
            response = self._make_request(
                'POST', f"{self.base_url}/{endpoint}", json=payload)
            if not response or response.status_code != 200:
                logger.error(f"{endpoint} failed: "
                             f"{response.status_code if response else 'no response'}")
                self._last_total = None
                return []

            body = response.json() or {}
            found = body.get(holds) or []
            self._last_total = (body.get('total')
                                if isinstance(body.get('total'), int) else None)
            logger.info(f"{endpoint}: {len(found)} of "
                        f"{self._last_total if self._last_total is not None else len(found)}"
                        f" on {sites} site(s)")
            return found
        except Exception as exc:
            logger.error(f"Error in {endpoint}: {exc}")
            self._last_total = None
            return []

    def get_sites(self) -> List[Dict]:
        """
        Fetch all accounts and sites from the API
        
        Returns:
            List of site dictionaries with id and name
        """
        try:
            timestamp = int(time.time() * 1000)
            url = f"{self.base_url}/getAccountsWithSites?_={timestamp}"
            
            # ⭐ FIX: Use _make_request like other methods
            response = self._make_request('GET', url)
            
            if not response or response.status_code != 200:
                logger.error(f"Failed to fetch sites: {response.status_code if response else 'No response'}")
                return []
            
            data = response.json()
            accounts = data.get('data', {}).get('accounts', [])
            
            # Flatten sites from all accounts
            sites = []
            for account in accounts:
                account_name = account.get('name', 'Unknown')
                for site in account.get('sites', []):
                    sites.append({
                        'id': site.get('id'),
                        'name': site.get('name'),
                        'account': account_name,
                        'account_id': account.get('id')
                    })
            
            logger.info(f"Fetched {len(sites)} sites from {len(accounts)} accounts")
            return sites
            
        except Exception as e:
            logger.error(f"Error fetching sites: {e}")
            return []