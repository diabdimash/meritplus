"""
What one open Report Builder page holds, and the questions every part of
it asks of that: whether the report in hand is a template, and whether the
last run's answer is this report's.
"""

from typing import Dict, Optional

from domain.reporting import Report
from features.reports import saved


KIND = 'report'


def report_of(state: Dict, payload: Dict) -> Optional[Report]:
    """
    The report a run was of, by which report it is rather than its name:
    renamed while it ran, it is still that report's run. A run from before
    reports had ids is found by its name.
    """
    wanted = payload.get('id', '')
    found = next((r for r in state['reports']
                  if wanted and saved.identity(r) == wanted), None)
    if found is None and not wanted:
        found = next((r for r in state['reports']
                      if r.name == payload.get('report', '')), None)
    return found


def is_locked(state: Dict) -> bool:
    report = state['chosen']
    return report is not None and saved.is_built_in(report.name)


def is_mine(state: Dict) -> bool:
    """Whether what the last run left -- rows, a failure -- is this report's."""
    report = state['chosen']
    return report is not None and state['made_for'] == saved.identity(report)


def current_result(state: Dict) -> Optional[Dict]:
    """
    The last run's rows, if they answer the report as it stands: of this
    report, and of this definition of it -- an edit since means they are
    the answer to something else.
    """
    if not is_mine(state) or state['made'] is None \
            or state['made_as'] != saved.definition(state['chosen']):
        return None
    return state['made']
