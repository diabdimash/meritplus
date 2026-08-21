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
