"""
ReportRequest: the filter specification both report types share.

Testable without a Job, an API client or a Merit session -- which was the point
of extracting it. Previously these rules lived inside 197- and 112-line methods
that could only be exercised by generating a real report.
"""

from datetime import datetime

import pytest

from modules.disposition.request import ReportRequest


def make(**overrides) -> ReportRequest:
    base = dict(
        site_ids=['site-a'],
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 6, 30),
    )
    base.update(overrides)
    return ReportRequest(**base)


ROSTER = [
    {'id': 'site-a', 'name': 'Amaralina Star (AMS)'},
    {'id': 'site-b', 'name': 'Deepwater Aquila'},
    {'id': 'site-c', 'name': 'Noble Venturer'},
]


# --- validation -----------------------------------------------------------

def test_requires_at_least_one_site():
    with pytest.raises(ValueError, match="at least one site"):
        make(site_ids=[])


def test_rejects_a_backwards_date_range():
    with pytest.raises(ValueError, match="precedes"):
        make(start_date=datetime(2026, 6, 30), end_date=datetime(2026, 1, 1))


def test_requires_at_least_one_inspection_type():
    with pytest.raises(ValueError, match="at least one inspection type"):
        make(include_adhoc=False, include_annual=False, include_major=False)


def test_a_single_day_range_is_allowed():
    day = datetime(2026, 3, 1)
    assert make(start_date=day, end_date=day).start_date == day


# --- joint condition ------------------------------------------------------

def test_no_joint_filter_by_default():
    """HMH lists every joint; only CVD applies a joint threshold."""
    assert make().min_joint_condition is None
    assert make().filters_joint_condition is False


def test_joint_filter_when_a_threshold_is_given():
    r = make(min_joint_condition=4)
    assert r.filters_joint_condition is True
    assert r.min_joint_condition == 4


def test_zero_is_a_real_threshold_not_absence():
    """0 must not be confused with 'no filter' -- the bug a bare int invites."""
    r = make(min_joint_condition=0)
    assert r.filters_joint_condition is True


# --- naming ---------------------------------------------------------------

def test_site_names_are_cleaned_for_filenames():
    assert make(site_ids=['site-a']).site_names(ROSTER) == ['Amaralina_Star']


def test_unknown_sites_do_not_break_naming():
    assert make(site_ids=['nope']).site_names(ROSTER) == ['Unknown']


def test_output_stem_names_up_to_two_sites():
    r = make(site_ids=['site-a', 'site-b'])
    assert r.output_stem(ROSTER, 'HMH_Disposition') == \
        'Amaralina_Star_Deepwater_Aquila_HMH_Disposition'


def test_output_stem_counts_the_remainder():
    r = make(site_ids=['site-a', 'site-b', 'site-c'])
    assert r.output_stem(ROSTER, 'Disposition') == \
        'Amaralina_Star_Deepwater_Aquila_and_1_more_Disposition'


def test_output_stem_survives_an_empty_roster():
    assert make().output_stem([], 'Disposition').endswith('Disposition')


# --- immutability ---------------------------------------------------------

def test_request_is_frozen():
    """A queued job must not be able to alter what it was asked to produce."""
    r = make()
    with pytest.raises(Exception):
        r.min_notes_condition = 1


def test_with_returns_a_modified_copy():
    r = make(min_notes_condition=4)
    other = r.with_(min_notes_condition=2)
    assert r.min_notes_condition == 4
    assert other.min_notes_condition == 2
    assert other.site_ids == r.site_ids


# --- the Report seam ------------------------------------------------------

def test_both_report_types_satisfy_the_same_interface():
    """
    Two implementations is what makes this a real seam rather than a
    speculative one. The page picks one and calls run() on it.
    """
    from modules.disposition.module import DispositionModule
    from modules.disposition.hmh_module import HMHDispositionModule

    for cls in (DispositionModule, HMHDispositionModule):
        assert isinstance(cls.name, str) and cls.name
        assert isinstance(cls.label, str) and cls.label
        run = getattr(cls, 'run')
        params = list(run.__code__.co_varnames[:run.__code__.co_argcount])
        assert params == ['self', 'job', 'request', 'output_stem'], \
            f"{cls.__name__}.run has {params}"


def test_report_labels_are_distinct():
    from modules.disposition.module import DispositionModule
    from modules.disposition.hmh_module import HMHDispositionModule
    assert DispositionModule.label != HMHDispositionModule.label
    assert DispositionModule.name != HMHDispositionModule.name


def test_output_stems_differ_between_report_types():
    """Two report types over the same sites must not collide on a name."""
    from modules.disposition.module import DispositionModule
    from modules.disposition.hmh_module import HMHDispositionModule
    r = make(site_ids=['site-a'])
    assert r.output_stem(ROSTER, DispositionModule.label) != \
           r.output_stem(ROSTER, HMHDispositionModule.label)
