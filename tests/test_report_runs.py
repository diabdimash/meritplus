"""
A run of a report, from the page's side: what it keeps, what it shows, and
whose it is.

The builder stays open while a run goes, so the report can be renamed or
changed before the run ends -- and the answer has to go to the report it
answers, or say it answers nothing on screen. What a run keeps is the file
on disk and a preview, not every row and the workbook in memory for a day.
"""
import uuid
from dataclasses import replace

import pytest
from nicegui import ui
from nicegui.client import Client
from nicegui.page import page as a_page

from core import sites
from core.job_manager import JobStatus, job_manager
from domain import reporting
from domain.model import Riser
from domain.reporting import Report
from features.reports import (changes, gather, head, page, pagestate, running,
                              saved, sheet, sheet_view, status)
from features.reports.pagestate import PageState
from ui import sitepicker


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(saved.settings, 'DATA_DIR', tmp_path)
    monkeypatch.setattr(running.settings, 'OUTPUTS_DIR', tmp_path / 'outputs')
    return tmp_path


def a_state():
    """The page's state, as create_reports_page makes it, with nothing drawn."""
    return PageState(reports=saved.mine(),
                     owner=f'test-{uuid.uuid4().hex}')


MONTHLY = Report('Monthly', 'risers', ('risers.site_name',
                                       'risers.joint_number'))


def started(state):
    """What _run leaves behind, without a thread or Merit."""
    report = state.chosen
    job = job_manager.create_job(report.name, owner=state.owner,
                                 kind=page.KIND)
    job.payload.update({'report': report.name, 'sites': ['s1'],
                        'id': saved.identity(report),
                        'definition': saved.definition(report)})
    job.status = JobStatus.RUNNING
    state.job = job.id
    state.made_for = saved.identity(report)
    return job


def finished(job):
    job.status = JobStatus.COMPLETED
    job.result = {'name': 'f.xlsx', 'path': '', 'rows': 1,
                  'heads': ['Rig', 'Joint Number'], 'merge': [],
                  'spread': {}, 'first': [], 'by_rig': {}, 'per_rig': {},
                  'rig_title': '', 'rigs': [], 'reads': 1, 'gaps': {},
                  'at': None}


def opened_on(state, name):
    state.chosen = next(r for r in state.reports if r.name == name)
    return state.chosen


# -- a run, and the report changing under it --------------------------------

def test_a_report_edited_while_it_ran_is_not_shown_the_old_answer(data):
    saved.keep_new(MONTHLY)
    state = a_state()
    report = opened_on(state, 'Monthly')
    job = started(state)
    changes.change(state, replace(report, columns=report.columns
                                + ('risers.serial_number',)))
    finished(job)
    running.tick(state)
    assert pagestate.current_result(state) is None
    assert state.stale, 'says it changed while it ran'


def test_a_report_renamed_while_it_ran_keeps_its_answer(data):
    saved.keep_new(MONTHLY)
    state = a_state()
    opened_on(state, 'Monthly')
    job = started(state)
    state.renaming = True
    head._rename(state, 'Monthly v2')
    finished(job)
    running.tick(state)
    assert state.chosen.name == 'Monthly v2'
    assert pagestate.current_result(state) is job.result

    again = a_state()
    again.owner = state.owner
    running.restore(again)
    assert again.chosen.name == 'Monthly v2'
    assert pagestate.current_result(again) is job.result, 'and after a reload'


def test_a_rename_after_a_run_keeps_the_result_and_an_edit_does_not(data):
    saved.keep_new(MONTHLY)
    state = a_state()
    opened_on(state, 'Monthly')
    job = started(state)
    finished(job)
    running.tick(state)
    state.renaming = True
    head._rename(state, 'Renamed')
    assert pagestate.current_result(state) is job.result
    changes.change(state, replace(state.chosen, columns=('risers.length',)))
    assert pagestate.current_result(state) is None
    assert not state.stale, 'an edit after the run is just an edit'


# -- names, checked against the file ----------------------------------------

def test_a_duplicate_gets_a_name_free_in_the_file_not_just_on_this_page(
        data):
    saved.keep_new(MONTHLY)
    state = a_state()                         # this page reads the list
    saved.keep_new(Report('Monthly (copy)', 'risers', ()))  # somebody else
    head.duplicate(state, opened_on(state, 'Monthly'))
    names = [r.name for r in saved.own(saved.mine())]
    assert names == ['Monthly', 'Monthly (copy)', 'Monthly (copy) 2']
    assert state.chosen.name == 'Monthly (copy) 2'
    assert [r.name for r in saved.own(state.reports)] == names


def test_a_change_refreshes_the_list_from_the_file(data):
    saved.keep_new(MONTHLY)
    state = a_state()
    report = opened_on(state, 'Monthly')
    saved.keep_new(Report('Theirs', 'risers', ()))
    changes.change(state, replace(report, columns=('risers.length',)))
    assert 'Theirs' in [r.name for r in state.reports]


# -- what a run keeps -----------------------------------------------------------

REPORT = Report('Joints', 'risers', ('risers.site_name',
                                     'risers.joint_number'))


def joints(*rigs):
    return [Riser(id=f'r{at}', joint_number=f'J{at}', site_name=rig)
            for at, rig in enumerate(rigs)]


def test_a_run_keeps_the_file_on_disk_and_a_preview_not_every_row(data):
    rows = reporting.build(REPORT, joints(*['A'] * 700, *['B'] * 50))
    made = page.answered(REPORT, rows, ['A', 'B'], 'job-1')
    assert 'blob' not in made
    assert (data / 'outputs' / 'report-job-1.xlsx').is_file()
    assert made['rows'] == 750
    assert len(made['first']) == page.PREVIEW
    assert len(made['by_rig']['A']) == page.PREVIEW_PER_RIG
    assert len(made['by_rig']['B']) == 50
    assert not status._file_gone(made)
    (data / 'outputs' / 'report-job-1.xlsx').unlink()
    assert status._file_gone(made), 'swept: the page says so'


def test_the_page_draws_at_most_the_preview_and_says_there_are_more(data):
    rows = reporting.build(REPORT, joints(*['A'] * 700))
    made = page.answered(REPORT, rows, ['A'], 'job-2')
    state = PageState(tab='A')
    assert page.rows_html(made, sheet_view._tab_rows(state, made)) \
        .count('<tr>') == page.PREVIEW
    assert page.preview_said(state, made) == \
        'Showing the first 500 of 700 rows — the download has them all.'


def test_rows_with_no_rig_have_a_tab_of_their_own(data):
    rows = reporting.build(REPORT, joints('A', 'A', ''))
    made = page.answered(REPORT, rows, ['A'], 'job-3')
    assert made['per_rig'] == {'A': 2, sheet.NO_RIG: 1}
    assert len(sheet_view._tab_rows(PageState(tab=sheet.NO_RIG), made)) == 1
    assert len(sheet_view._tab_rows(PageState(tab='All Rigs'), made)) == 3
    assert made['rigs'] == ['A']


def test_two_rig_columns_still_split_the_file_by_rig(data):
    """
    A riser's Rig and a well's are both "Rig"; headed apart, the first is
    still the one the sheets are split by.
    """
    report = page.linked(REPORT, 'operations')
    report = replace(report, columns=report.columns
                     + ('operations.rig_name',))
    rows = reporting.build(report, joints('A', 'B'))
    made = page.answered(report, rows, ['A', 'B'], 'job-4')
    assert made['rig_title'] == 'Rig (Riser)'
    assert made['per_rig'] == {'A': 1, 'B': 1}


def a_client():
    """A client of its own to draw in, nothing served."""
    return Client(a_page(''), request=None)


def test_choosing_a_rig_does_not_redraw_the_spreadsheet(monkeypatch):
    """
    The run bar follows the rigs, and the line naming the sheets the file
    will have; the spreadsheet does not depend on them, and redrawing every
    row of a run's preview for each chip was the slow part of the page.
    """
    monkeypatch.setattr(sites, 'options',
                        lambda: {'s1': 'Rig A', 's2': 'Rig B'})
    redrawn = []
    monkeypatch.setattr(sheet_view, 'draw',
                        lambda state: redrawn.append(state))
    state = PageState(chosen=REPORT)
    with a_client():
        state.run = ui.element('div')
        state.blockers = ui.element('div')
        state.sheets_line = ui.html(sheet_view.sheets_line(state))
        assert 'Rig A' not in state.sheets_line.content

        running.resite(state, ['s1', 's2'])

    assert state.sites == ['s1', 's2']
    assert redrawn == [], 'the spreadsheet is left as it was'
    assert 'Sheets: Summary, Rig A, Rig B, All Rigs' in \
        state.sheets_line.content, 'the line naming the sheets follows'
    assert state.run.default_slot.children, 'and the run bar is drawn again'


def test_a_misspelt_field_of_the_page_is_an_error_not_a_new_key():
    """
    The state was a dict, where `made_fro` read as nothing and wrote a key
    nobody read.
    """
    state = PageState()
    with pytest.raises(AttributeError):
        state.made_fro = 'x'
    with pytest.raises(AttributeError):
        state.made_fro


# -- the rigs a run is on ----------------------------------------------------

def test_the_page_runs_on_the_rigs_the_picker_shows(monkeypatch):
    """
    A rig picked before -- in a run picked up after a reload -- that the
    roster no longer has is on nobody's screen, so the run leaves it out.
    """
    picker = sitepicker.Picker({'s1': 'Rig A'}, ['s1', 'gone'], lambda _: 0)
    assert picker.chosen == ['s1']

    monkeypatch.setattr(sites, 'options', lambda: {'s1': 'Rig A'})
    state = PageState(sites=['s1', 'gone'])
    with a_client():
        page.lay_out(state)
    assert state.picker.chosen == ['s1']
    assert state.sites == ['s1'], 'the rigs the picker shows'


# -- reading the risers -------------------------------------------------------

class Rigs:
    """A client that can run reads at once, and says how it was asked."""

    def __init__(self):
        self.lots = []

    def spread(self, jobs):
        self.lots.append(len(jobs))
        return [job() for job in jobs]

    def risers_on_site(self, site_id, *, every_state=False):
        return [{'id': f'{site_id}-r', 'jointNumber': '1',
                 'site': {'name': site_id}}]


def test_the_risers_of_many_rigs_are_read_together_in_rig_order():
    api = Rigs()
    sites = [f's{n}' for n in range(10)]
    found = gather._risers(api, sites)
    assert [r.site_name for r in found] == sites
    assert api.lots == [gather.AT_ONCE, 10 - gather.AT_ONCE]
