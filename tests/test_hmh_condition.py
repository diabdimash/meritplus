"""
The HMH condition column, from the worst grade on the joint.

It said "Good" for a worst of 1-2, and also for a worst of 0 -- Merit's
"access not permitted", where nothing was looked at -- and for a joint
nobody graded. A customer reading Good with an Accept mark takes it as
inspected and fine, so those two now say what they are and are not accepted.
"""
import openpyxl
import pytest

from features.disposition.hmh import HMHDispositionModule


def _joint(*grades, field='condition'):
    return {'box': {'subComponents': {
        f's{n}': {field: {'id': grade}} for n, grade in enumerate(grades)}}}


@pytest.mark.parametrize('grades, words', [
    ((1, 2), 'Good'),
    ((0, 2), 'Good'),
    ((3, 0), 'Moderate'),
    ((4,), 'Significant'),
    ((5, 1), 'Severe'),
    ((0,), 'Access not permitted'),
    (('0', 0), 'Access not permitted'),
    ((None,), 'Not graded'),
    ((), 'Not graded'),
])
def test_the_condition_is_the_worst_grade_in_words(grades, words):
    module = HMHDispositionModule.__new__(HMHDispositionModule)
    assert module._determine_overall_condition(_joint(*grades)) == words


def test_a_box_graded_0_is_read_from_its_general_condition():
    module = HMHDispositionModule.__new__(HMHDispositionModule)
    joint = _joint(0, field='generalCondition')
    assert module._determine_overall_condition(joint) == 'Access not permitted'
    assert module._determine_overall_condition({}) == 'Not graded'


@pytest.mark.parametrize('words', ['Access not permitted', 'Not graded'])
def test_an_unseen_joint_is_grey_not_green(words):
    module = HMHDispositionModule.__new__(HMHDispositionModule)
    ws = openpyxl.Workbook().active
    ws.cell(row=8, column=3).value = words
    module._format_row(ws, 8, words)
    assert ws.cell(row=8, column=3).fill.start_color.rgb.endswith('D9D9D9')
