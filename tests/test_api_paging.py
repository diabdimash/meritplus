"""
Paging: every row Merit says there is, or a reading that admits it is short.

The client asked for one large page and took whatever came back. Merit pages
-- its own dashboard asks a hundred at a time -- so anything past that page
was missing and nothing said so. A short read makes the page quieter rather
than louder: every figure derived from it comes out too low and reads as good
news.
"""
import json
from types import SimpleNamespace

import pytest

from core.api_client import PAGE_CAP, MeritAPIClient, Reading


class FakeResponse:
    status_code = 200

    def __init__(self, body):
        self._body = body

    def json(self):
        return self._body


def client(pages, holds='assessments', total=None, envelope=None):
    """
    A client answering one endpoint out of `pages`, page by page.

    `pages` is a list of row-lists, one per page asked for.
    """
    api = MeritAPIClient(SimpleNamespace())
    asked = []

    def request(method, url, json=None, **kw):
        data = (json or {}).get('data') or {}
        page = int(data.get('page') or 1)
        asked.append({'page': page, 'count': data.get('count'),
                      'filters': data.get('filters')})
        rows = pages[page - 1] if page - 1 < len(pages) else []
        body = {holds: rows}
        if total is not None:
            body['total'] = total
        return FakeResponse(envelope(body) if envelope else body)

    api._make_request = request
    api.asked = asked
    return api


def rows(start, many):
    return [{'id': f'r{n}'} for n in range(start, start + many)]


def test_it_walks_to_merit_s_own_total():
    api = client([rows(0, 500), rows(500, 500), rows(1000, 270)], total=1270)
    reading = api._pages('searchAssessments', {'data': {}}, 'assessments',
                         1, 500)
    assert len(reading) == 1270
    assert reading.complete
    assert reading.trouble == ''
    assert [one['page'] for one in api.asked] == [1, 2, 3]


def test_one_page_is_enough_when_that_is_all_there_is():
    api = client([rows(0, 12)], total=12)
    reading = api._pages('searchAssessments', {'data': {}}, 'assessments',
                         1, 500)
    assert reading.complete and len(reading) == 12
    assert [one['page'] for one in api.asked] == [1], 'asked for a page twice'


def test_no_total_is_not_the_same_as_complete():
    """
    Merit not saying leaves nothing to check against. Calling that complete
    is the assumption this whole change exists to remove.
    """
    api = client([rows(0, 500)], total=None)
    reading = api._pages('searchAssessments', {'data': {}}, 'assessments',
                         1, 500)
    assert not reading.complete
    assert 'no total' in reading.trouble
    assert reading.short_by == 0, 'unknowable, not nought'


def test_a_server_ignoring_page_is_caught_rather_than_looped_on():
    """
    Merit answering page 2 with page 1 would otherwise never reach the total
    and would keep asking until the cap -- sixty requests against somebody's
    API for one read.
    """
    same = rows(0, 100)
    api = client([same, same, same, same], total=400)
    reading = api._pages('searchAssessments', {'data': {}}, 'assessments',
                         1, 100)
    assert not reading.complete
    assert 'no way past it' in reading.trouble
    assert 'arrived twice' in reading.trouble, 'both reasons, not one'
    # Two pages to learn the second says nothing new, then one attempt at
    # the whole set in a single page, which a repeating server also fails.
    assert len(api.asked) == 3, [one['page'] for one in api.asked]
    assert len(reading) == 100


def test_rows_arriving_twice_are_repaired_by_asking_for_one_whole_page():
    """
    A row that arrives twice means a row that never arrives at all: the page
    boundary moved, which is what happens when the sort column has ties.
    searchInspections sorts by dateCreated, records made in one batch share
    it, and a real fleet lost 420 of 8,637 rows that way. A single page has
    no boundary to move.
    """
    overlapping = [rows(0, 100), rows(80, 100), rows(160, 100)]
    whole = rows(0, 300)
    api = client(overlapping + [whole], total=300)

    # The fourth answer is the one asked for as a single page of 300.
    def request(method, url, json=None, **kw):
        data = (json or {}).get('data') or {}
        page, count = int(data.get('page') or 1), int(data.get('count') or 0)
        api.asked.append({'page': page, 'count': count, 'filters': None})
        if count >= 300:
            return FakeResponse({'assessments': whole, 'total': 300})
        return FakeResponse({'assessments': overlapping[min(page - 1, 2)],
                             'total': 300})

    api._make_request = request
    reading = api._pages('searchAssessments', {'data': {}}, 'assessments',
                         1, 100)
    assert reading.complete, reading.trouble
    assert len(reading) == 300
    assert api.asked[-1]['count'] == 300, 'it never asked for the whole set'


def test_a_set_too_big_for_one_page_is_reported_rather_than_fetched():
    from core.api_client import ONE_PAGE
    same = rows(0, 100)
    api = client([same, same], total=ONE_PAGE + 1)
    reading = api._pages('searchAssessments', {'data': {}}, 'assessments',
                         1, 100)
    assert not reading.complete
    assert max(one['count'] for one in api.asked) == 100


def test_a_total_merit_will_not_serve_stops_at_the_cap():
    api = client([rows(n * 10, 10) for n in range(PAGE_CAP + 5)], total=10_000)
    reading = api._pages('searchAssessments', {'data': {}}, 'assessments',
                         1, 10)
    assert not reading.complete
    assert str(PAGE_CAP) in reading.trouble
    # The pages, then one last try for the whole set at once.
    assert len(api.asked) == PAGE_CAP + 1
    assert api.asked[-1]['count'] == 10_000


def test_an_early_empty_page_is_not_reported_as_the_page_limit():
    """
    Six calls came back and the banner said "stopped at 60 pages". Every way
    of ending short fell into one message, so the report described something
    that had not happened and the real reason went unsaid.
    """
    # Paging stops early, and the whole-set retry finds the rest -- so the
    # gap was the paging, which is the case worth repairing.
    every = rows(0, 400)

    api = client([rows(0, 100), []], total=400)

    def request(method, url, json=None, **kw):
        data = (json or {}).get('data') or {}
        page, count = int(data.get('page') or 1), int(data.get('count') or 0)
        api.asked.append({'page': page, 'count': count, 'filters': None})
        if count >= 400:
            return FakeResponse({'assessments': every, 'total': 400})
        return FakeResponse({'assessments': rows(0, 100) if page == 1 else [],
                             'total': 400})

    api._make_request = request
    reading = api._pages('searchAssessments', {'data': {}}, 'assessments',
                         1, 100)
    assert reading.complete, reading.trouble
    assert len(reading) == 400
    assert str(PAGE_CAP) not in (reading.trouble or '')


def test_an_endpoint_that_counts_more_than_it_serves_is_not_a_hole():
    """
    searchLibrary said 147 and handed over 105, with no duplicates and no cap
    reached. Asked page by page and again as one whole page, the same rows
    come back -- so there is no further way to ask and nothing to read again
    for. That is the shape of the endpoint, not a gap in the read, and an
    alarm that fires on every read stops being read.
    """
    api = client([rows(0, 105), []], holds='libraryDocuments', total=147)
    reading = api._pages('searchLibrary', {'data': {}}, 'libraryDocuments',
                         1, 500)
    assert not reading.complete, 'a cap that never moves looks just like this'
    assert reading.served_all
    assert 'counts 147 and serves 105' in reading.trouble
    assert 'every one it will give' in reading.trouble
    assert len(reading) == 105


def test_the_two_kinds_of_short_read_are_reported_apart():
    """
    One is a hole worth reading again for; the other is how the endpoint
    behaves. Put in one list they would be shown with one voice.
    """
    api = client([rows(0, 105), []], holds='libraryDocuments', total=147)
    api.search_library(['s-1'], count=500)
    assert api.underserved and not api.shortfalls

    repeating = rows(0, 40)
    other = client([repeating, repeating, repeating], total=400)
    other.search_assessments(['s-1'], count=40)
    assert other.shortfalls and not other.underserved


def test_an_empty_page_ends_it():
    api = client([rows(0, 30), []], total=999)
    reading = api._pages('searchAssessments', {'data': {}}, 'assessments',
                         1, 30)
    assert not reading.complete and len(reading) == 30


def test_the_page_asked_for_is_the_page_sent():
    api = client([rows(0, 5), rows(5, 5), rows(10, 1)], total=11)
    api._pages('searchAssessments',
               {'data': {'filters': {'siteids': ['a', 'b']}}},
               'assessments', 2, 5)
    assert [one['count'] for one in api.asked] == [5, 5, 5]
    for one in api.asked:
        assert one['filters'] == {'siteids': ['a', 'b']}, 'filters were lost'


def test_the_original_payload_is_not_written_through():
    """A caller's dict is theirs. Paging used to be able to leave page 3 in it."""
    api = client([rows(0, 5), rows(5, 2)], total=7)
    payload = {'data': {'page': 1, 'count': 5, 'filters': {}}}
    api._pages('searchAssessments', payload, 'assessments', 1, 5)
    assert payload['data']['page'] == 1


def test_the_wrapped_envelope_pages_the_same_way():
    """searchInspections wraps its list in "data" beside a success flag."""
    api = client([rows(0, 4), rows(4, 3)], holds='inspections', total=7,
                 envelope=lambda body: {'success': True, 'data': body})
    reading = api._pages('searchInspections', {'data': {}}, 'inspections',
                         1, 4)
    assert reading.complete and len(reading) == 7


@pytest.mark.parametrize('spelling', ['total', 'totalCount', 'recordsTotal'])
def test_merit_s_total_is_found_however_it_is_spelled(spelling):
    """
    No captured fixture shows searchRisers, so each spelling is looked for
    rather than one being assumed.
    """
    api = MeritAPIClient(SimpleNamespace())
    api._make_request = lambda *a, **kw: FakeResponse(
        {'risers': rows(0, 3), spelling: 3})
    reading = api._pages('searchRisers', {'data': {}}, 'risers', 1, 500)
    assert reading.total == 3 and reading.complete


def test_a_reading_counts_what_it_is_short_by():
    assert Reading(rows(0, 40), 100, False).short_by == 60
    assert Reading(rows(0, 100), 100, True).short_by == 0


def test_the_real_searches_all_page():
    """
    Every list endpoint, not just the one that was easy. A read is only as
    complete as its least complete part.
    """
    for method, holds in (('search_assessments', 'assessments'),
                          ('inspection_rows', 'inspections'),
                          ('search_library', 'libraryDocuments'),
                          ('search_risers', 'risers')):
        api = client([rows(0, 3), rows(3, 2)], holds=holds, total=5)
        got = getattr(api, method)(['s-1'], count=3)
        assert len(got) == 5, f'{method} still takes one page'
        assert [one['page'] for one in api.asked] == [1, 2], method


def test_a_short_read_outlives_the_call_that_made_it():
    """
    A list of rows cannot say whether it is the whole answer. Returning one
    is what let a page of a fleet be counted as the fleet, so what was missed
    is kept on the client where the page can ask about it afterwards.
    """
    api = client([rows(0, 100)], total=900)
    got = api.search_assessments(['s-1'], count=100)
    assert len(got) == 100
    assert api.underserved or api.shortfalls, 'it was dropped on the floor'
    assert not api.last_reading.complete
    assert api.last_reading.short_by == 800


def test_a_complete_read_says_nothing():
    api = client([rows(0, 40)], total=40)
    api.search_assessments(['s-1'], count=40)
    assert api.shortfalls == []
    assert api.last_reading.complete


def test_the_same_shortfall_is_not_said_twice():
    api = client([rows(0, 10)], total=99)
    api.search_assessments(['s-1'], count=10)
    api.search_assessments(['s-1'], count=10)
    assert len(api.underserved) + len(api.shortfalls) == 1
