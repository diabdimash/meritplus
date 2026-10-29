"""
The saved reports file: one for everybody on a deployment.

What matters about it is what it does when something goes wrong -- a file
that will not read, an entry that is not a report, two people choosing the
same name -- because every one of those used to cost somebody else's
reports without a word.
"""
import json

import pytest

from domain.reporting import Expand, Narrow, Report
from domain.report_fields import LINE_ORDER
from features.reports import saved


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(saved.settings, 'DATA_DIR', tmp_path)
    return tmp_path / 'reports.json'


def a_report(name, *columns):
    return Report(name, 'risers', columns or ('risers.joint_number',))


def own_names():
    return [r.name for r in saved.own(saved.mine())]


def in_file(path):
    return [b['name'] for b in json.loads(path.read_text())['reports']]


# -- a file that will not read ---------------------------------------------

def test_a_half_written_file_stops_a_save_rather_than_losing_the_others(
        data):
    saved.keep(a_report('Alice monthly'))
    saved.keep(a_report('Bob overdue'))
    text = data.read_text()
    data.write_text(text[:len(text) // 2])

    with pytest.raises(saved.Unreadable):
        saved.keep(a_report('Carol new'))
    with pytest.raises(saved.Unreadable):
        saved.drop('Alice monthly')
    assert data.read_text() == text[:len(text) // 2], 'left as it was'
    # The page still opens, on the templates.
    assert saved.mine() == list(saved.BUILT_IN)


def test_the_file_before_each_save_is_kept_beside_it(data):
    saved.keep(a_report('First'))
    saved.keep(a_report('Second'))
    backup = data.with_name('reports.json.bak')
    assert in_file(backup) == ['First']
    assert in_file(data) == ['First', 'Second']
    assert not list(data.parent.glob('*.tmp')), 'no temporary file left'


def test_a_file_that_is_not_a_list_of_reports_is_unreadable_too(data):
    data.write_text('{"reports": "not a list"}')
    with pytest.raises(saved.Unreadable):
        saved.keep(a_report('Mine'))


def test_one_entry_that_is_not_a_report_does_not_stop_saving(data):
    data.write_text(json.dumps({'reports': [
        {'name': 'Good', 'spine': 'risers',
         'columns': ['risers.joint_number']}, 'oops', 7]}))
    assert own_names() == ['Good']
    saved.keep(a_report('New'))
    saved.drop('Good')
    assert own_names() == ['New']


# -- names, checked against the file ----------------------------------------

def test_a_new_name_is_checked_against_the_file_not_a_stale_list(data):
    saved.keep(a_report('Mine'), new=True)
    page_list = saved.mine()                 # one page opens
    saved.keep(a_report('Theirs', 'risers.serial_number'), new=True)
    mine = next(r for r in page_list if r.name == 'Mine')
    with pytest.raises(saved.NameTaken):     # and renames onto it
        saved.keep(Report('Theirs', mine.spine, mine.columns, id=mine.id),
                   replacing='Mine')
    with pytest.raises(saved.NameTaken):     # or makes a new one called it
        saved.keep(a_report('Theirs'), new=True)
    theirs = next(r for r in saved.mine() if r.name == 'Theirs')
    assert theirs.columns == ('risers.serial_number',), 'theirs untouched'


def test_a_new_report_takes_the_first_name_free_in_the_file(data):
    saved.keep(a_report('Every riser'), new=True)
    made = saved.keep_new(a_report('Every riser'))
    assert made.name == 'Every riser 2'
    assert own_names() == ['Every riser', 'Every riser 2']


def test_a_rename_keeps_the_report_and_its_place(data):
    first = saved.keep(a_report('One'), new=True)
    saved.keep(a_report('Two'), new=True)
    renamed = saved.keep(Report('Uno', first.spine, first.columns,
                                id=first.id), replacing='One')
    assert renamed.id == first.id
    assert own_names() == ['Uno', 'Two']


def test_saving_a_report_again_replaces_it_rather_than_adding_one(data):
    made = saved.keep(a_report('Monthly'), new=True)
    again = saved.keep(Report('Monthly', 'risers',
                              ('risers.joint_number', 'risers.length'),
                              id=made.id))
    assert own_names() == ['Monthly']
    assert again.id == made.id


@pytest.mark.parametrize('name', ['Line\nbreak', 'Tab\there', 'Bell\x07',
                                  ' padded ', '   '])
def test_a_name_with_a_control_character_or_padding_is_refused(data, name):
    assert saved.name_problem(name)
    with pytest.raises(ValueError):
        saved.keep(a_report(name))


def test_a_name_with_a_backslash_is_a_name_like_any_other(data):
    assert saved.name_problem('Rigs \\N and C:\\') == ''


# -- a stored name the same as a template's ---------------------------------

def test_a_saved_built_in_name_is_renamed_in_the_file_and_can_go(data):
    built_in = saved.BUILT_IN[2]
    data.write_text(json.dumps({'reports': [saved._as_dict(built_in)]}))
    shown = own_names()
    assert shown == [f'{built_in.name} (copy)']
    assert in_file(data) == shown, 'the name on screen is the one in the file'

    copy = saved.own(saved.mine())[0]
    edited = saved.keep(Report(copy.name, copy.spine,
                               copy.columns + ('risers.account',),
                               links=copy.links, id=copy.id),
                        replacing=copy.name)
    assert own_names() == [copy.name], 'an edit is not another copy'
    saved.drop(edited.name, edited.id)
    assert own_names() == []


def test_two_saved_with_one_name_are_told_apart(data):
    data.write_text(json.dumps({'reports': [
        {'name': 'Monthly', 'spine': 'risers', 'columns': []},
        {'name': 'Monthly', 'spine': 'assessments', 'columns': []}]}))
    assert own_names() == ['Monthly', 'Monthly (copy)']
    second = saved.own(saved.mine())[1]
    saved.drop(second.name, second.id)
    assert own_names() == ['Monthly']


# -- the format mark ---------------------------------------------------------

LINES_WITH_A_LIFE = Report(
    'Lines with a life', 'risers', ('risers.joint_number', 'lines.part'),
    expand=Expand(over='anomalies', order=LINE_ORDER, order_on='part',
                  where=(Narrow('remaining_life', present=True),)))


def test_a_condition_chosen_on_a_split_survives_saving(data):
    """
    "Split into lines, only lines where Remaining life is not blank" is
    exactly what the old builder added unasked, and was stripped on reading
    as if it were that.
    """
    saved.keep(LINES_WITH_A_LIFE)
    back = next(r for r in saved.mine() if r.name == LINES_WITH_A_LIFE.name)
    assert back.expand.where == (Narrow('remaining_life', present=True),)
    assert json.loads(data.read_text())['reports'][0]['format'] == \
        saved.FORMAT


def test_the_same_condition_from_before_the_mark_is_still_taken_out(data):
    body = saved._as_dict(LINES_WITH_A_LIFE)
    del body['format']
    data.write_text(json.dumps({'reports': [body]}))
    back = next(r for r in saved.mine() if r.name == LINES_WITH_A_LIFE.name)
    assert back.expand.where == ()


# -- what a report is, whatever it is called --------------------------------

def test_a_definition_ignores_the_name_and_sees_any_change():
    report = a_report('One', 'risers.joint_number')
    assert saved.definition(report) == \
        saved.definition(Report('Two', 'risers', report.columns, id='x'))
    assert saved.definition(report) != saved.definition(
        a_report('One', 'risers.joint_number', 'risers.length'))


def test_a_copy_is_a_new_report_not_the_one_it_came_from():
    original = Report('Mine', 'risers', ('risers.joint_number',), id='abc')
    assert saved.copy_of(original, {'Mine'}).id == ''
