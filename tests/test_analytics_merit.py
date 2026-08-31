"""
Merit's own numbers, asked for rather than worked out.

The dashboard re-derived "assessment due" and "inspection due" from the riser
rows and never agreed with Merit. It could not: agreement would mean
reimplementing somebody else's rules exactly and keeping them exact. Merit
computes all six figures behind six filtered searches, so they are asked for.

The test that matters is the first one. Merit's own dashboard payloads were
captured and are compared field by field against what this sends, because a
figure that disagrees with Merit almost always disagrees because the question
was different, and every earlier attempt to find that by reading the numbers
failed. Comparing the questions finds it in one line.
"""

import json
from datetime import datetime
from pathlib import Path

import pytest

from features.analytics import merit
from features.analytics.merit import ASKS, BY_KEY, Ask, Filters

FIXTURES = Path(__file__).parent / 'fixtures'
SITE = '7fe0acc0-d999-11ef-9c44-0242ac120003'

#: The moments in the captured payloads, which differ by the seconds between
#: somebody clicking one tile and the next.
DUE_NOW = datetime.fromtimestamp(1787601761)
OVERDUE_NOW = datetime.fromtimestamp(1787601871)


def payloads():
    return json.loads(
        (FIXTURES / 'merit_dashboard_payloads.json').read_text(encoding='utf-8'))


class FakeApi:
    """
    Records what would have been sent, and answers with rows.

    Wraps the real client's payload building rather than reimplementing it:
    the point of these tests is what goes on the wire.
    """

    def __init__(self, rows=(), total=None):
        self.sent = []
        self._rows = list(rows)
        self._total = total

    @property
    def last_total(self):
        return self._total

    def _record(self, endpoint, payload):
        self.sent.append((endpoint, payload))
        return list(self._rows)

    def search_risers(self, site_ids, count=2000, **kw):
        from core.api_client import _stamp
        state = kw.get('state') or ['3', '1', '2', '0']
        now = kw.get('now') or datetime.now()
        return self._record('searchRisers', {'data': {
            'term': '', 'count': count, 'page': 1,
            'sortDir': 'desc', 'sortCol': 'jointnumber',
            'filters': {
                'status': [], 'state': [str(one) for one in state],
                'certBefore': _stamp(kw.get('cert_before')),
                'inspectionBefore': _stamp(kw.get('inspection_before')),
                'siteids': list(site_ids),
                'assessmentDue': bool(kw.get('assessment_due')),
                'overdue': bool(kw.get('overdue')),
                'valid': bool(kw.get('valid')),
                'expired': bool(kw.get('expired')),
                'now': int(now.timestamp()),
            }}})

    def search_assessments(self, site_ids, count=2000, **filters):
        return self._record('searchAssessments', {'data': {
            'term': '', 'count': count, 'page': 1,
            'sortDir': 'desc', 'sortCol': 'status',
            'filters': {**filters, 'siteids': list(site_ids)}}})

    def inspection_rows(self, site_ids, count=2000, **filters):
        return self._record('searchInspections', {'data': {
            'term': '', 'count': count, 'page': 1,
            'sortDir': 'desc', 'sortCol': 'date',
            'filters': {**filters, 'siteids': list(site_ids)}}})


def sent_for(key, filters=None, rows=(), total=None):
    api = FakeApi(rows, total)
    tally = merit.ask_merit(api, BY_KEY[key], [SITE],
                            filters or Filters(rows=100))
    return api.sent[0], tally


# -- the question is the same one Merit asks itself ------------------------

@pytest.mark.parametrize('key', [ask.key for ask in ASKS])
def test_every_figure_asks_merit_what_merit_asks_itself(key):
    """
    Field for field against Merit's captured payload.

    sortCol and sortDir decide the order of the rows and not the count, so
    they are not compared; everything that narrows the search is.
    """
    captured = payloads()[key]
    when = OVERDUE_NOW if key == 'inspections_due' else DUE_NOW
    (endpoint, payload), _ = sent_for(key, Filters(rows=100, now=when))

    assert endpoint == captured['endpoint']
    assert payload['data']['count'] == captured['data']['count']
    assert payload['data']['filters'] == captured['data']['filters']


def test_overdue_is_asked_with_the_date_merit_asks_it_with():
    """
    Merit sets inspectionBefore to the same moment as now. Left null the
    filter came back unfiltered, which is why it read as one Merit ignores --
    it was being asked wrongly, not ignored.
    """
    (_, payload), _ = sent_for('inspections_due',
                                Filters(rows=100, now=OVERDUE_NOW))
    block = payload['data']['filters']
    assert block['inspectionBefore'] == block['now'] == 1787601871


def test_assessments_due_leaves_the_inspection_date_alone():
    """The other riser ask sends it null, and sending it would narrow it."""
    (_, payload), _ = sent_for('assessments_due', Filters(rows=100, now=DUE_NOW))
    assert payload['data']['filters']['inspectionBefore'] is None
    assert payload['data']['filters']['assessmentDue'] is True
    assert payload['data']['filters']['overdue'] is False


def test_new_and_draft_are_one_ask_because_merit_asks_them_together():
    (_, payload), _ = sent_for('assessments_new_draft')
    assert payload['data']['filters']['status'] == [0, 1]


def test_the_new_state_merit_does_not_publish_is_still_asked_for():
    """
    Merit's catalogue holds statuses 1..4 and its dashboard asks for 0 as
    well. Trusting the catalogue would drop every new assessment.
    """
    assert merit.NEW == 0
    assert merit.NEW in BY_KEY['assessments_new_draft'].statuses


# -- and the real client puts it on the wire -------------------------------

class Caught:
    """One captured request, with Merit's shape of answer."""

    def __init__(self, holds):
        self.holds = holds
        self.sent = None
        self.status_code = 200

    def __call__(self, method, url, **kw):
        self.sent = (url.rsplit('/', 1)[-1], kw.get('json'))
        return self

    def json(self):
        # searchRisers wraps its rows in "data" beside a success flag; the
        # record searches put theirs at the top. Both shapes are answered
        # here so the client's own unwrapping is exercised.
        if self.holds == 'risers':
            return {'success': True, 'data': {self.holds: [], 'total': 0}}
        return {self.holds: [], 'total': 0}


def real_client(monkeypatch, holds):
    from core.api_client import MeritAPIClient
    api = MeritAPIClient.__new__(MeritAPIClient)
    api.base_url = 'https://merit.mertonriser.com'
    api._last_total = None
    caught = Caught(holds)
    monkeypatch.setattr(api, '_make_request', caught)
    return api, caught


@pytest.mark.parametrize('key', [ask.key for ask in ASKS])
def test_the_real_client_sends_merits_payload(monkeypatch, key):
    """
    The same comparison, through the client that actually builds the request.

    Without this the fake above only proves the right arguments were chosen,
    and the payload Merit sees is built somewhere else entirely.
    """
    captured = payloads()[key]
    holds = {'searchRisers': 'risers', 'searchAssessments': 'assessments',
             'searchInspections': 'inspections'}[captured['endpoint']]
    api, caught = real_client(monkeypatch, holds)
    when = OVERDUE_NOW if key == 'inspections_due' else DUE_NOW

    merit.ask_merit(api, BY_KEY[key], [SITE], Filters(rows=100, now=when))

    endpoint, payload = caught.sent
    assert endpoint == captured['endpoint']
    assert payload['data']['count'] == 100
    assert payload['data']['filters'] == captured['data']['filters']


# -- what the controls do --------------------------------------------------

def test_narrowing_the_states_narrows_every_ask():
    only_active = Filters(rows=100, states=(3,), now=DUE_NOW)
    (_, risers), _ = sent_for('assessments_due', only_active)
    (_, records), _ = sent_for('assessments_new_draft', only_active)
    assert risers['data']['filters']['state'] == ['3']
    assert records['data']['filters']['riserState'] == [3]


def test_a_condition_filter_reaches_the_assessment_search():
    (_, payload), _ = sent_for('assessments_new_draft',
                                Filters(rows=100, conditions=(4, 5)))
    assert payload['data']['filters']['riserCondition'] == [4, 5]


def test_an_inspection_type_filter_reaches_the_inspection_search():
    (_, payload), _ = sent_for('inspections_draft',
                                Filters(rows=100, inspection_types=(1, 2)))
    assert payload['data']['filters']['type'] == [1, 2]


def test_submitted_after_is_sent_as_a_stamp():
    when = datetime(2026, 1, 31)
    (_, payload), _ = sent_for('inspections_draft',
                                Filters(rows=100, submitted_after=when))
    assert payload['data']['filters']['submittedAfter'] == int(when.timestamp())


def test_untouched_controls_ask_exactly_what_merit_asks():
    assert merit.narrowed(Filters()) == []


def test_a_moved_control_is_said_in_words():
    """
    A number that disagrees with Merit because somebody set a filter is fine.
    One that disagrees for no visible reason is what started all this.
    """
    said = merit.narrowed(Filters(states=(3,), conditions=(5,),
                                  current_assessments=True))
    assert any('Active' in one for one in said)
    assert any('current assessments' in one for one in said)


# -- the figure ------------------------------------------------------------

def test_merits_total_is_the_figure_not_the_rows_returned():
    """
    Merit sends a page of rows beside a total. Counting the rows would report
    a page as the whole thing.
    """
    _, tally = sent_for('assessments_due', rows=[{}] * 100, total=137)
    assert tally.total == 137
    assert tally.partial is True


def test_the_rows_are_the_figure_when_merit_sends_no_total():
    _, tally = sent_for('assessments_due', rows=[{}, {}], total=None)
    assert tally.total == 2
    assert tally.partial is False


def test_a_failed_ask_is_unknown_and_never_nought():
    """
    Nought reads as good news. "No assessments are due" is the most expensive
    wrong answer this page can give.
    """
    class Broken(FakeApi):
        def search_risers(self, *a, **kw):
            raise RuntimeError('Merit said no')

    tally = merit.ask_merit(Broken(), BY_KEY['assessments_due'], [SITE])
    assert tally.total is None
    assert tally.known is False
    assert tally.says == '-'
    assert 'Merit said no' in tally.trouble


def test_no_rigs_chosen_is_nought_rather_than_a_request():
    api = FakeApi()
    tally = merit.ask_merit(api, BY_KEY['assessments_due'], [])
    assert tally.total == 0
    assert api.sent == []


# -- what it adds up to ----------------------------------------------------

def tallies(**figures):
    return {key: merit.Tally(key, key, value) for key, value in figures.items()}


def test_unfinished_is_every_record_somebody_has_started():
    found = tallies(assessments_new_draft=3, assessments_pending=1,
                    inspections_draft=5, inspections_pending=2)
    assert merit.unfinished(found) == 11


def test_a_sum_missing_one_of_its_terms_is_unknown_not_smaller():
    found = tallies(assessments_new_draft=3, assessments_pending=1,
                    inspections_draft=5)
    found['inspections_pending'] = merit.Tally('inspections_pending', 'x', None)
    assert merit.unfinished(found) is None


def test_due_is_both_halves_together():
    assert merit.due(tallies(assessments_due=3, inspections_due=5)) == 8


def test_due_is_unknown_if_either_half_failed():
    found = tallies(assessments_due=3)
    found['inspections_due'] = merit.Tally('inspections_due', 'x', None)
    assert merit.due(found) is None


# -- what it costs ---------------------------------------------------------

def test_the_whole_set_is_six_requests_however_many_rigs():
    """
    Merit's searches take a list of site ids, so the cost is per figure and
    not per rig. Reading the workflow rig by rig is what made a fleet
    expensive to look at.
    """
    assert merit.requests_for() == 6
    assert merit.requests_for(['assessments_due']) == 1


def test_every_ask_says_what_it_means():
    """The tiles are read by somebody who did not write the rules."""
    for ask in ASKS:
        assert ask.means
        assert ask.words
