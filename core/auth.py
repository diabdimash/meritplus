# """
# Authentication module for Merit system
# Handles login, session management, and credential storage
# """

# import json
# import requests
# from typing import Optional, Dict
# from pathlib import Path
# from core.logger import logger
# from config.settings import settings


# class AuthManager:
#     """Manages authentication and session for Merit API"""
    
#     def __init__(self):
#         self.session = requests.Session()
#         self.cookies: Dict[str, str] = {}
#         self._is_authenticated = False
#         self.base_url = settings.BASE_URL
#         self.credentials_file = settings.CREDENTIALS_FILE
    
#     def is_authenticated(self) -> bool:
#         """Check if user is authenticated"""
#         return self._is_authenticated 

#     def clear_saved_credentials(self):
#         """Clear saved credentials file"""
#         try:
#             creds_file = settings.DATA_DIR / 'credentials.json'  # or wherever you store them
#             if creds_file.exists():
#                 creds_file.unlink()  # Delete the file
#                 logger.info("Saved credentials cleared")
#         except Exception as e:
#             logger.error(f"Error clearing credentials: {e}")

#     def login(self, email: str, password: str, remember: bool = False) -> bool:
#         """
#         Login to the Merit system using JSON payload
        
#         Args:
#             email: User email
#             password: User password
#             remember: Whether to save credentials
        
#         Returns:
#             True if login successful, False otherwise
#         """
#         try:
#             logger.info(f"Attempting login for user: {email}")
            
#             # Get login page first (to establish session)
#             login_page = self.session.get(
#                 f"{self.base_url}/login.html",
#                 timeout=settings.REQUEST_TIMEOUT
#             )
            
#             if login_page.status_code != 200:
#                 logger.error(f"Cannot access login page: {login_page.status_code}")
#                 return False
            
#             # Prepare JSON login data
#             login_data = {
#                 'email': email,
#                 'latestTermsAndConditionVersion': 1,
#                 'password': password
#             }
            
#             headers = {
#                 'Content-Type': 'application/json',
#                 'Accept': 'application/json, text/plain, */*',
#                 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
#                 'Referer': f'{self.base_url}/login.html',
#                 'X-Requested-With': 'XMLHttpRequest'
#             }
            
#             # Perform login
#             response = self.session.post(
#                 f"{self.base_url}/login",
#                 json=login_data,
#                 headers=headers,
#                 timeout=settings.REQUEST_TIMEOUT
#             )
            
#             if response.status_code == 200:
#                 # Store cookies for API requests
#                 self.cookies = dict(self.session.cookies)
                
#                 try:
#                     result = response.json()
                    
#                     if result.get('success') or result.get('status') == 'success':
#                         logger.info("Login successful")
#                         self._is_authenticated = True
                        
#                         # Save credentials if remember is True
#                         if remember:
#                             self._save_credentials(email, password)
                        
#                         return True
#                     elif 'error' in result:
#                         logger.error(f"Login failed - API error: {result.get('error')}")
#                         return False
#                     else:
#                         # Unclear response, but we have cookies - assume success
#                         logger.info("Login appears successful (unclear JSON response)")
#                         self._is_authenticated = True
                        
#                         if remember:
#                             self._save_credentials(email, password)
                        
#                         return True
                        
#                 except ValueError:
#                     # Not JSON response - check if we're redirected away from login
#                     if 'login' not in response.text.lower():
#                         logger.info("Login successful (non-JSON response)")
#                         self._is_authenticated = True
                        
#                         if remember:
#                             self._save_credentials(email, password)
                        
#                         return True
#                     else:
#                         logger.error("Login failed - login form still present")
#                         return False
#             else:
#                 logger.error(f"Login failed with status: {response.status_code}")
#                 return False
                
#         except requests.exceptions.Timeout:
#             logger.error("Login request timed out")
#             return False
#         except requests.exceptions.RequestException as e:
#             logger.error(f"Login request error: {str(e)}")
#             return False
#         except Exception as e:
#             logger.error(f"Unexpected login error: {str(e)}")
#             return False
    
#     def logout(self):
#         """Clear session and authentication state"""
#         self.session.close()
#         self.session = requests.Session()
#         self.cookies = {}
#         self._is_authenticated = False  
#         self.clear_saved_credentials()  
#         logger.info("Logged out successfully")
    
#     def _save_credentials(self, email: str, password: str):
#         """Save credentials to file"""
#         try:
#             credentials = {
#                 'email': email,
#                 'password': password,
#                 'remember': True
#             }
            
#             with open(self.credentials_file, 'w') as f:
#                 json.dump(credentials, f, indent=4)
            
#             logger.info("Credentials saved")
#         except Exception as e:
#             logger.error(f"Failed to save credentials: {str(e)}")
    
#     def load_saved_credentials(self) -> Optional[Dict[str, str]]:
#         """Load saved credentials if they exist"""
#         try:
#             if self.credentials_file.exists():
#                 with open(self.credentials_file, 'r') as f:
#                     creds = json.load(f)
                    
#                 if creds.get('email') and creds.get('password') and creds.get('remember'):
#                     logger.info("Loaded saved credentials")
#                     return creds
#         except Exception as e:
#             logger.error(f"Failed to load credentials: {str(e)}")
        
#         return None
    
#     def clear_saved_credentials(self):
#         """Clear saved credentials"""
#         try:
#             if self.credentials_file.exists():
#                 with open(self.credentials_file, 'w') as f:
#                     json.dump({'email': '', 'password': '', 'remember': False}, f, indent=4)
#                 logger.info("Cleared saved credentials")
#         except Exception as e:
#             logger.error(f"Failed to clear credentials: {str(e)}")
    
#     def get_session_headers(self) -> Dict[str, str]:
#         """Get headers for API requests"""
#         return {
#             "Content-Type": "application/json",
#             "Accept": "*/*",
#             "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
#             "x-requested-with": "XMLHttpRequest",
#         }



"""
Authentication module for Merit system
Handles login, session management, and credential storage
"""

import json
import time
import requests
from typing import Optional, Dict, List
from pathlib import Path
from core.logger import logger
from config.settings import settings


class AuthManager:
    """Manages authentication and session for Merit API"""
    
    def __init__(self):
        self.session = requests.Session()
        self.cookies: Dict[str, str] = {}
        self._is_authenticated = False
        self._user_email: Optional[str] = None
        self.base_url = settings.BASE_URL
        self.credentials_file = settings.CREDENTIALS_FILE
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

    def clear_saved_credentials(self):
        """Clear saved credentials file"""
        try:
            if self.credentials_file.exists():
                self.credentials_file.unlink()
                logger.info("Saved credentials cleared")
        except Exception as e:
            logger.error(f"Error clearing credentials: {e}")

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
            logger.info(f"Attempting login for user: {email}")
            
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
            
            if response.status_code == 200:
                # Store cookies for API requests
                self.cookies = dict(self.session.cookies)
                
                try:
                    result = response.json()
                    
                    if result.get('success') or result.get('status') == 'success':
                        logger.info("Login successful")
                        self._is_authenticated = True
                        self._user_email = email
                        
                        if remember:
                            self._save_credentials(email, password)
                        
                        return True
                    elif 'error' in result:
                        logger.error(f"Login failed - API error: {result.get('error')}")
                        return False
                    else:
                        logger.info("Login appears successful (unclear JSON response)")
                        self._is_authenticated = True
                        self._user_email = email
                        
                        if remember:
                            self._save_credentials(email, password)
                        
                        return True
                        
                except ValueError:
                    if 'login' not in response.text.lower():
                        logger.info("Login successful (non-JSON response)")
                        self._is_authenticated = True
                        self._user_email = email
                        
                        if remember:
                            self._save_credentials(email, password)
                        
                        return True
                    else:
                        logger.error("Login failed - login form still present")
                        return False
            else:
                logger.error(f"Login failed with status: {response.status_code}")
                return False
                
        except requests.exceptions.Timeout:
            logger.error("Login request timed out")
            return False
        except requests.exceptions.RequestException as e:
            logger.error(f"Login request error: {str(e)}")
            return False
        except Exception as e:
            logger.error(f"Unexpected login error: {str(e)}")
            return False
    
    def logout(self):
        """Clear session and authentication state"""
        self.session.close()
        self.session = requests.Session()
        self.cookies = {}
        self._is_authenticated = False
        self._user_email = None
        self._sites_cache = []
        self.clear_saved_credentials()
        logger.info("Logged out successfully")
    
    def _save_credentials(self, email: str, password: str):
        """Save credentials to file"""
        try:
            credentials = {
                'email': email,
                'password': password,
                'remember': True
            }
            
            with open(self.credentials_file, 'w') as f:
                json.dump(credentials, f, indent=4)
            
            logger.info("Credentials saved")
        except Exception as e:
            logger.error(f"Failed to save credentials: {str(e)}")
    
    def load_saved_credentials(self) -> Optional[Dict[str, str]]:
        """Load saved credentials if they exist"""
        try:
            if self.credentials_file.exists():
                with open(self.credentials_file, 'r') as f:
                    creds = json.load(f)
                    
                if creds.get('email') and creds.get('password') and creds.get('remember'):
                    logger.info("Loaded saved credentials")
                    return creds
        except Exception as e:
            logger.error(f"Failed to load credentials: {str(e)}")
        
        return None
    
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