"""
API Client for Merit system
Handles all API interactions with proper error handling and retries
"""

import requests
import time
from typing import Dict, List, Optional, Any
from core.logger import logger
from core.auth import AuthManager
from config.settings import settings


class MeritAPIClient:
    """Client for interacting with Merit API"""
    
    def __init__(self, auth_manager: AuthManager):
        self.auth = auth_manager
        self.base_url = settings.BASE_URL
    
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
    
    def search_risers(self, site_ids: List[str], count: int = 500) -> List[Dict]:
        """
        Every riser on the given sites.

        The COS sheet is keyed by serial number or by joint number and Merit is
        the only place that pairs the two, so the whole roster is fetched once
        and matched locally rather than searched once per row.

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
                        "certBefore": None,
                        "inspectionBefore": None,
                        "siteids": list(site_ids),
                        "assessmentDue": False,
                        "overdue": False,
                        "valid": False,
                        "expired": False,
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
            risers = data.get('data', {}).get('risers', []) if data.get('success') else []
            logger.info(f"Found {len(risers)} risers on {len(site_ids)} site(s)")
            return risers

        except Exception as e:
            logger.error(f"Error searching risers: {e}")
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