"""
A page lists its own work.

Jobs were scoped to the owner, which is the person and not the page, so every
page listed everything that person had run anywhere in the app. The disposition
list rendered a run of certificates, asked its result -- a list of what was
filed -- for a filename, and the page stopped loading:

    TypeError: argument should be a str or an os.PathLike object where
    __fspath__ returns a str, not 'list'

Scoping by owner alone was itself the fix for a worse version of this, where
every page listed everyone's jobs. The kind narrows it the rest of the way.
"""

from pathlib import Path

from core.job_manager import JobManager, JobStatus
from features.cos import page as cos_page
from features.disposition import page as disposition_page


def manager():
    return JobManager(max_workers=1)


# -- the scoping -----------------------------------------------------------

def test_a_page_sees_its_own_jobs():
    jobs = manager()
    jobs.create_job('A report', owner='someone', kind=disposition_page.KIND)
    listed = jobs.get_jobs_for('someone', kind=disposition_page.KIND)
    assert [job.name for job in listed] == ['A report']


def test_a_page_does_not_see_another_pages_jobs():
    """The crash: certificates in the report list."""
    jobs = manager()
    jobs.create_job('5 certificates', owner='someone', kind=cos_page.KIND)
    assert jobs.get_jobs_for('someone', kind=disposition_page.KIND) == []


def test_both_pages_still_see_their_own_when_both_have_run():
    jobs = manager()
    jobs.create_job('A report', owner='someone', kind=disposition_page.KIND)
    jobs.create_job('5 certificates', owner='someone', kind=cos_page.KIND)
    assert len(jobs.get_jobs_for('someone', kind=disposition_page.KIND)) == 1
    assert len(jobs.get_jobs_for('someone', kind=cos_page.KIND)) == 1


def test_the_two_kinds_are_not_the_same_string():
    assert cos_page.KIND != disposition_page.KIND


def test_another_person_is_still_not_seen():
    """The owner scoping this is layered on top of, still doing its job."""
    jobs = manager()
    jobs.create_job('A report', owner='someone', kind=disposition_page.KIND)
    assert jobs.get_jobs_for('somebody else', kind=disposition_page.KIND) == []


def test_a_job_that_claims_no_kind_is_in_no_page_list():
    """As with the owner: a job that forgets to claim one stays out."""
    jobs = manager()
    jobs.create_job('Unclaimed', owner='someone')
    assert jobs.get_jobs_for('someone', kind=cos_page.KIND) == []
    assert jobs.get_jobs_for('someone', kind=disposition_page.KIND) == []


def test_asking_for_no_kind_still_gives_everything_that_person_has():
    """Diagnostics, and anything written before kinds existed."""
    jobs = manager()
    jobs.create_job('A report', owner='someone', kind=disposition_page.KIND)
    jobs.create_job('5 certificates', owner='someone', kind=cos_page.KIND)
    assert len(jobs.get_jobs_for('someone')) == 2


# -- and the render that fell over -----------------------------------------

def test_a_result_that_is_not_a_path_does_not_stop_the_page():
    """
    It should never reach this list now. It stopped the page loading rather
    than showing one odd row, which is the part worth not repeating.
    """
    jobs = manager()
    job = jobs.create_job('5 certificates to Merit', owner='someone',
                          kind=cos_page.KIND)
    job.status = JobStatus.COMPLETED
    job.result = [('COS Letter_x.pdf', True, 'Filed in Merit')]
    assert disposition_page._job_name(job) == '5 certificates to Merit'


def test_a_report_is_still_named_by_its_file():
    jobs = manager()
    job = jobs.create_job('HMH Disposition Report', owner='someone',
                          kind=disposition_page.KIND)
    job.status = JobStatus.COMPLETED
    job.result = str(Path('outputs') / 'reports' / 'HMH Disposition.xlsx')
    assert disposition_page._job_name(job) == 'HMH Disposition.xlsx'


def test_a_report_with_no_file_yet_is_named_by_its_job():
    jobs = manager()
    job = jobs.create_job('HMH Disposition Report', owner='someone',
                          kind=disposition_page.KIND)
    assert disposition_page._job_name(job) == 'HMH Disposition Report'


def test_an_empty_result_is_not_treated_as_a_file():
    jobs = manager()
    job = jobs.create_job('HMH Disposition Report', owner='someone',
                          kind=disposition_page.KIND)
    job.result = '   '
    assert disposition_page._job_name(job) == 'HMH Disposition Report'
