"""
The site roster: which sites this user may generate reports for.

Sites come from Merit and are cached on disk so the dropdowns populate without
a round trip. The roster names real customers and rigs, so it is only ever
returned to a signed-in browser.

This lived as three byte-identical copies of load_sites() and three near-identical
copies of fetch_and_save_sites(), one per page module. Duplicating a cache is
untidy; duplicating the check that hides the client list is a hazard, because
fixing it in one page leaves the other two exposed.
"""

import json
from typing import Dict, List, Optional

from nicegui import run

from config.settings import settings
from core import session
from core.logger import logger
from domain import Site


def roster() -> List[Dict]:
    """
    The cached sites, or empty if this browser is not signed in.

    The gate lives here rather than at each call site, so a new caller cannot
    reintroduce the leak by forgetting to check.

    In a worker thread there is no request context to consult. Callers there
    have already verified authentication (they had to, to hold an AuthManager),
    so the cache is returned rather than an empty list.
    """
    try:
        if not session.current().auth.is_authenticated():
            return []
    except session.NoRequestContext:
        pass

    return _read_cache()


def sites() -> List[Site]:
    """The roster as Site values rather than response dictionaries."""
    return [Site.from_merit(s) for s in roster()]


def options() -> Dict[str, str]:
    """Roster as select options: site id -> label."""
    return {site.id: site.label for site in sites()}


def refresh(auth) -> List[Dict]:
    """
    Fetch the roster from Merit and update the cache.

    Takes the AuthManager explicitly because this is called from worker threads,
    where the session cannot be resolved. Falls back to the cache on any failure
    so a refresh never leaves the caller with nothing.
    """
    try:
        if not auth.is_authenticated():
            logger.warning("Cannot fetch sites - not authenticated")
            return _read_cache()

        from core.api_client import MeritAPIClient
        sites = MeritAPIClient(auth).get_sites()

        if not sites:
            logger.warning("No sites fetched, using cached data")
            return _read_cache()

        _write_cache(sites)
        logger.info(f"Saved {len(sites)} sites to {settings.SITES_FILE}")
        return sites

    except Exception as e:
        logger.error(f"Error fetching sites: {e}")
        return _read_cache()


async def refresh_into(select, auth) -> List[Dict]:
    """
    Refresh from Merit and repopulate a select element in place.

    The fetch runs in a worker and only the select is touched on the event
    loop. Called straight from a click handler, `refresh` held the loop for
    as long as Merit took: thirty seconds a try, three tries and the sleeps
    between them is the best part of a minute and a half, and a loop held
    past thirty seconds drops every browser on the server, not only the one
    that clicked.

    The auth is resolved by the caller, on the loop, because a worker has no
    request to resolve it from.
    """
    found = await run.io_bound(refresh, auth)
    if found and select is not None:
        select.options = {s.id: s.label for s in (Site.from_merit(x) for x in found)}
        select.update()
        logger.info(f"Updated site dropdown with {len(found)} sites")
    return found


def _read_cache() -> List[Dict]:
    try:
        if settings.SITES_FILE.exists():
            with open(settings.SITES_FILE, 'r') as f:
                return json.load(f)
    except Exception as e:
        logger.error(f"Error loading sites: {e}")
    return []


def _write_cache(sites: List[Dict]):
    try:
        with open(settings.SITES_FILE, 'w') as f:
            json.dump(sites, f, indent=2)
    except Exception as e:
        logger.error(f"Error writing site cache: {e}")
