"""
The reports list redraws when the reports change.

Regression test for a page that appeared to freeze. The list was redrawn only
while a job was QUEUED or RUNNING, so the instant one finished the polling
condition went false and the completed report, its figures and its download
button were never drawn. The report had generated correctly; the only way to see
it was to reload the page.
"""

import pytest

from core.job_manager import Job, JobStatus, job_manager
from features.disposition import page

OWNER = 'session-under-test'


@pytest.fixture
def job():
    started = Job(id='job-under-test', name='Test Report', owner=OWNER,
                  kind=page.KIND, status=JobStatus.RUNNING)
    job_manager.jobs[started.id] = started
    yield started
    job_manager.jobs.pop(started.id, None)


@pytest.fixture
def results():
    return {'body': None, 'owner': OWNER, 'signature': None}


def test_finishing_a_job_changes_what_the_list_must_show(job, results):
    while_running = page._signature(page._jobs(results))

    job.status = JobStatus.COMPLETED
    job.result = 'Amaralina_Star_HMH_Disposition.xlsx'
    job.record('Inspections', 128)

    assert page._signature(page._jobs(results)) != while_running


def test_progress_within_a_running_job_changes_it_too(job, results):
    job.progress.update(10, 100, 'Fetching inspection 10 of 100')
    early = page._signature(page._jobs(results))
    job.progress.update(60, 100, 'Fetching inspection 60 of 100')
    assert page._signature(page._jobs(results)) != early


def test_the_list_is_redrawn_when_a_job_finishes(job, results, monkeypatch):
    drawn = []
    monkeypatch.setattr(page, '_render_results', lambda r: drawn.append(r))

    results['signature'] = page._signature(page._jobs(results))
    job.status = JobStatus.COMPLETED
    page._refresh(results)

    assert len(drawn) == 1


def test_an_unchanged_list_is_left_alone(job, results, monkeypatch):
    drawn = []
    monkeypatch.setattr(page, '_render_results', lambda r: drawn.append(r))

    results['signature'] = page._signature(page._jobs(results))
    page._refresh(results)
    page._refresh(results)

    assert drawn == []


def test_another_session_sees_none_of_it(job):
    """Jobs are listed per owner; a signature for someone else stays empty."""
    assert page._signature(page._jobs({'owner': 'someone-else'})) == ()


def test_a_job_from_another_page_is_not_in_this_list(results):
    """
    Certificates are not reports. Listed here, the run's result -- a list of
    what was filed -- was asked for a filename and the page stopped loading.
    """
    other = Job(id='job-from-elsewhere', name='5 certificates', owner=OWNER,
                kind='cos', status=JobStatus.COMPLETED)
    other.result = [('COS Letter_x.pdf', True, 'Filed in Merit')]
    job_manager.jobs[other.id] = other
    try:
        assert page._jobs(results) == []
    finally:
        job_manager.jobs.pop(other.id, None)


# -- the tour --------------------------------------------------------------

def test_the_tour_lights_what_the_page_draws(monkeypatch):
    """Every step said to be on the page from the start is drawn by it."""
    from types import SimpleNamespace

    from core import session
    from features.disposition import tour
    from page_tree import drawn_page
    from tour_check import missing

    def create():
        # Bound already, so drawing the page builds no client for Merit.
        monkeypatch.setattr(session, 'current', lambda: SimpleNamespace(
            id='a-browser', auth=None,
            disposition_module=object(), hmh_module=object()))
        page.create_disposition_page()

    made = drawn_page(monkeypatch, page, create)
    assert missing(made, tour.STEPS) == []


def test_the_tours_examples_build():
    """The examples are counted by the report's own statistics."""
    from features.disposition import tour
    samples = {s.title: s.sample_html() for s in tour.STEPS if s.sample}
    assert samples and all(samples.values())
    finished = samples['What went into it']
    assert 'Worst grade per joint' in finished
    assert 'class="stat-bar"' in finished
    assert 'Rigs' in finished and 'Sites' not in finished
    assert 'Filtered out' in finished


def test_the_tours_example_is_one_list_drawn_in_the_reports_list():
    """
    Both report steps draw the same list where the reports go; only the
    newest finished report opens out, and no entry is named as a report for
    the tour, so "Your reports" lights the whole list.
    """
    from features.disposition import tour
    steps = [s for s in tour.STEPS if s.sample]
    assert {s.title for s in steps} == {'Your reports', 'What went into it'}
    assert {s.sample_at for s in steps} == {'[data-tour="disp-report-list"]'}
    shown = steps[0].sample_html()
    assert all(s.sample_html() == shown for s in steps)
    assert shown.count('class="stat-grid"') == 1
    assert 'data-tour' not in shown
    assert 'Fetched 40/120' in shown and 'class="q-linear-progress' in shown
    assert shown.count('>Download<') == 2
