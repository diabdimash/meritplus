"""
Ask Merit what searchRisers actually returns, and whether its filters work.

Run this signed in, against a real rig. Nothing is written anywhere and no
document is filed; it reads and prints.

It exists because the analytics dashboard's whole design turns on two facts
nothing in the repository records, there being no captured response for this
endpoint in tests/fixtures:

  1. Does a riser in the search result carry its certificate expiry? If it
     does, twelve months of the expiry wall is one request per rig and the
     bucketing happens here. If it does not, it is one request per month per
     rig, which across a fleet is the same mistake that made filling four rows
     of a COS sheet read two hundred joints.

  2. Does Merit report a total beside the page? If it does, a count costs one
     request and carries no rows back.

Usage, from the repository root:

    python tools/inspect_search_risers.py            # first site in the cache
    python tools/inspect_search_risers.py "Amaralina"  # first site matching
"""

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.api_client import MeritAPIClient  # noqa: E402
from core.auth import AuthManager  # noqa: E402
from config.settings import settings  # noqa: E402


def sites():
    if not settings.SITES_FILE.exists():
        print(f'No site cache at {settings.SITES_FILE}. Sign in to the app '
              f'once so it fetches the roster, then run this again.')
        return []
    raw = json.loads(settings.SITES_FILE.read_text(encoding='utf-8'))
    return raw.get('sites', raw) if isinstance(raw, dict) else raw


def main():
    wanted = sys.argv[1].casefold() if len(sys.argv) > 1 else ''
    roster = sites()
    if not roster:
        return 1

    site = next((s for s in roster
                 if wanted in str(s.get('name', '')).casefold()), roster[0])
    print(f"Asking about: {site.get('name')}  ({site.get('id')})")
    print()

    auth = AuthManager()
    if not auth.is_authenticated():
        print('Not signed in. This reads Merit with your session, so sign in to')
        print('the app in this same process first -- or run it from a shell')
        print('where MERIT cookies are already loaded.')
        print()
        print('Simplest path: start the app, sign in, then use the app itself.')
        return 1

    api = MeritAPIClient(auth)
    site_id = str(site.get('id'))

    # --- 1. what one riser looks like ------------------------------------
    risers = api.search_risers([site_id], count=3)
    print(f'searchRisers returned {len(risers)} riser(s) with count=3')
    if not risers:
        print('Nothing came back. Wrong site, or no risers on it.')
        return 1

    first = risers[0]
    print()
    print('--- fields on one riser ---')
    for key in sorted(first):
        value = first[key]
        kind = type(value).__name__
        shown = value if isinstance(value, (str, int, float, bool)) else kind
        print(f'  {key:<28} {kind:<10} {str(shown)[:44]}')

    print()
    print('--- anything that looks like a date or a certificate ---')
    interesting = [k for k in first
                   if any(word in k.lower() for word in
                          ('cert', 'expir', 'valid', 'due', 'date', 'inspect',
                           'overdue'))]
    if interesting:
        for key in interesting:
            print(f'  {key:<28} {first[key]!r}')
        print()
        print('  -> the expiry wall can be ONE request per rig, bucketed locally')
    else:
        print('  none.')
        print('  -> the expiry wall needs one request per month per rig, so it')
        print('     should cover only the rigs somebody picks, not the fleet')

    # --- 2. does Merit report a total ------------------------------------
    print()
    print('--- does Merit report a total beside the page ---')
    api.search_risers([site_id], count=1)
    if api._last_total is not None:
        print(f'  yes: {api._last_total}. A count is one request and carries '
              f'no rows.')
    else:
        print('  no total field found. A count has to fetch the rows.')

    # --- 3. do the filters actually filter -------------------------------
    print()
    print('--- do Merit\'s own filters work ---')
    everything = api.count_risers([site_id])
    print(f'  all joints            {everything}')
    for label, kwargs in (
            ('expired', {'expired': True}),
            ('overdue', {'overdue': True}),
            ('assessment due', {'assessment_due': True}),
            ('valid', {'valid': True}),
            ('cert before +60d',
             {'cert_before': datetime.now() + timedelta(days=60)}),
            ('cert before +1y',
             {'cert_before': datetime.now() + timedelta(days=365)}),
    ):
        try:
            print(f'  {label:<22}{api.count_risers([site_id], **kwargs)}')
        except Exception as exc:
            print(f'  {label:<22}failed: {exc}')

    print()
    print('If every filter returns the same number as "all joints", Merit is')
    print('ignoring them and the operations view has to be built another way.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
