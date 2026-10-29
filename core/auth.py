"""
Authentication module for Merit system
Handles login, session management, and credential storage
"""

import json
import time
import requests
from typing import Optional, Dict, List
from pathlib import Path
from core.logger import logger, who
from config.settings import settings


class AuthManager:
    """Manages authentication and session for Merit API"""
    
    def __init__(self):
        self.session = requests.Session()
        self.cookies: Dict[str, str] = {}
        self._is_authenticated = False
        self._user_email: Optional[str] = None
        self.base_url = settings.BASE_URL
        self._sites_cache: List[Dict] = []
    
    def is_authenticated(self) -> bool:
        """Check if user is authenticated"""
        return self._is_authenticated
    
    def is_logged_in(self) -> bool:
        """Alias for is_authenticated"""
        return self._is_authenticated
    
    def get_cookies(self) -> Dict[str, str]:
        """Get session cookies for API requests"""
        return self.cookies.copy()
    
    def get_user_email(self) -> Optional[str]:
        """Get logged in user email"""
        return self._user_email

    def login(self, email: str, password: str, remember: bool = False) -> bool:
        """
        Login to the Merit system using JSON payload
        
        Args:
            email: User email
            password: User password
            remember: Whether to save credentials
        
        Returns:
            True if login successful, False otherwise
        """
        try:
            logger.info(f"Attempting login for user: {who(email)}")
            
            # Get login page first (to establish session)
            login_page = self.session.get(
                f"{self.base_url}/login.html",
                timeout=settings.REQUEST_TIMEOUT
            )
            
            if login_page.status_code != 200:
                logger.error(f"Cannot access login page: {login_page.status_code}")
                return False
            
            # Prepare JSON login data
            login_data = {
                'email': email,
                'latestTermsAndConditionVersion': 1,
                'password': password
            }
            
            headers = {
                'Content-Type': 'application/json',
                'Accept': 'application/json, text/plain, */*',
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Referer': f'{self.base_url}/login.html',
                'X-Requested-With': 'XMLHttpRequest'
            }
            
            # Perform login
            response = self.session.post(
                f"{self.base_url}/login",
                json=login_data,
                headers=headers,
                timeout=settings.REQUEST_TIMEOUT
            )
            
            if response.status_code != 200:
                logger.error(f"Login failed with status: {response.status_code}")
                return False

            # Store cookies for API requests
            self.cookies = dict(self.session.cookies)

            said = self._reply_says(response)
            if said is None:
                # Merit said neither yes nor no. This used to be taken as yes,
                # so a reply nobody had looked at -- a maintenance page, a
                # proxy's, a changed login form -- signed a person in with a
                # session that could do nothing, or that was not theirs to
                # have. Requiring an explicit success flag instead would lock
                # everyone out the day Merit's real reply turns out not to
                # carry one. So it is asked: one cheap call that only a
                # signed-in session can make, with the cookies just set.
                said = self._session_works()
                logger.info("Login reply was unclear; the session "
                            + ("works" if said else "does not work")
                            + " when tried")

            if not said:
                self.cookies = {}
                return False

            logger.info("Login successful")
            self._is_authenticated = True
            self._user_email = email
            # Nothing is persisted here. The caller decides whether to
            # remember the address for its own browser
            # (core.session.remember_email); passwords are never written to
            # disk.
            return True
                
        except requests.exceptions.Timeout:
            logger.error("Login request timed out")
            return False
        except requests.exceptions.RequestException as e:
            logger.error(f"Login request error: {str(e)}")
            return False
        except Exception as e:
            logger.error(f"Unexpected login error: {str(e)}")
            return False

    #: Words a failed sign in is explained with, when Merit explains it in a
    #: message rather than a flag.
    _REFUSALS = ('invalid', 'incorrect', 'wrong', 'not match', 'denied',
                 'unauthori', 'locked', 'disabled', 'failed')

    @classmethod
    def _reply_says(cls, response) -> Optional[bool]:
        """
        What Merit's answer to the login post says: True, False, or None.

        None is a reply that says neither, and is the one case decided by
        trying the session (`_session_works`) rather than by reading.

        A flag is believed either way. Without one, an error, a failure status
        or a message that reads as a refusal is a no, and a page that still
        holds the login form is a no. Anything else is not taken as a yes.
        """
        try:
            result = response.json()
        except ValueError:
            # Not JSON. The login form coming back is a refusal; any other
            # page is somebody else's answer, not Merit saying yes.
            return False if 'login' in (response.text or '').lower() else None

        if not isinstance(result, dict):
            return None
        if result.get('success') is True or result.get('status') == 'success':
            return True
        if result.get('success') is False or result.get('error'):
            return False
        if str(result.get('status', '')).lower() in ('fail', 'failure', 'failed',
                                                     'error', 'denied'):
            return False
        message = str(result.get('message') or result.get('msg') or '').lower()
        if any(word in message for word in cls._REFUSALS):
            return False
        return None

    def _session_works(self) -> bool:
        """
        Whether the session the login just set can do what a signed-in one can.

        The cheapest such call Merit has: the site search, asking for one. It
        answers success only to a session it recognises, which is what was
        not known.
        """
        try:
            response = self.session.post(
                f"{self.base_url}/searchSites",
                json={"data": {"term": "", "count": 1, "page": 1,
                               "sortDir": "asc", "sortCol": "name",
                               "filters": {"status": [], "state": ["1", "2", "3"],
                                           "now": int(time.time())}}},
                headers=self.get_session_headers(),
                timeout=settings.REQUEST_TIMEOUT)
            if response.status_code != 200:
                return False
            data = response.json()
            return isinstance(data, dict) and data.get('success') is True
        except Exception as exc:
            logger.warning(f"Could not confirm the login session: {exc}")
            return False

    def logout(self):
        """Clear session and authentication state"""
        self.session.close()
        self.session = requests.Session()
        self.cookies = {}
        self._is_authenticated = False
        self._user_email = None
        self._sites_cache = []
        logger.info("Logged out successfully")
    
    def get_session_headers(self) -> Dict[str, str]:
        """Get headers for API requests"""
        return {
            "Content-Type": "application/json",
            "Accept": "*/*",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "X-Requested-With": "XMLHttpRequest",
        }
    
    def get_sites(self, force_refresh: bool = False) -> List[Dict]:
        """
        Fetch all available sites from the API
        
        Args:
            force_refresh: If True, bypass cache and fetch fresh data
        
        Returns:
            List of site dictionaries with 'id' and 'name' keys
        """
        if self._sites_cache and not force_refresh:
            return self._sites_cache
        
        if not self._is_authenticated:
            logger.warning("Cannot fetch sites - not authenticated")
            return []
        
        try:
            logger.info("Fetching sites from API...")
            
            payload = {
                "data": {
                    "term": "",
                    "count": 500,
                    "page": 1,
                    "sortDir": "asc",
                    "sortCol": "name",
                    "filters": {
                        "status": [],
                        "state": ["1", "2", "3"],
                        "now": int(time.time())
                    }
                }
            }
            
            response = requests.post(
                f"{self.base_url}/searchSites",
                json=payload,
                headers=self.get_session_headers(),
                cookies=self.cookies,
                timeout=settings.REQUEST_TIMEOUT
            )
            
            if response.status_code == 200:
                data = response.json()
                
                if data.get('success') and 'data' in data:
                    sites_data = data['data'].get('sites', [])
                    
                    self._sites_cache = [
                        {
                            'id': site['id'],
                            'name': site.get('name', 'Unknown Site'),
                            'rig_count': site.get('riserCount', 0)
                        }
                        for site in sites_data
                    ]
                    
                    logger.info(f"Loaded {len(self._sites_cache)} sites")
                    return self._sites_cache
            
            logger.error(f"Failed to fetch sites: {response.status_code}")
            return []
            
        except Exception as e:
            logger.error(f"Error fetching sites: {e}")
            return []
    
    def search_sites(self, search_term: str = "") -> List[Dict]:
        """
        Search sites by name
        
        Args:
            search_term: Text to search for in site names
        
        Returns:
            Filtered list of sites matching the search term
        """
        sites = self.get_sites()
        
        if not search_term:
            return sites
        
        search_lower = search_term.lower()
        return [s for s in sites if search_lower in s['name'].lower()]

# No module-level instance: an AuthManager holds one person's Merit cookies, so
# a shared one means a shared login. Instances are created per browser session
# in core/session.py -- use session.get_auth().