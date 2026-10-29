"""
Merit's catalogues: what its numeric codes mean.

Before these arrived, six codes on an assessment and eleven on a riser were
carried as bare integers because guessing at meanings is what put defects in
the model twice. The catalogue endpoint names all of them.
"""

import json
import pathlib

import pytest

from domain import Assessment, Inspection, Riser, catalog

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'


def load(name):
    return json.loads((FIXTURES / name).read_text())


# --- lookup ---------------------------------------------------------------

def test_codes_resolve_to_names():
    assert catalog.riser_status_name(4) == 'SIGNIFICANT'
    assert catalog.riser_state_name(3) == 'Active'
    assert catalog.assessment_status_name(3) == 'CONFIRMED'
    assert catalog.inspection_type_name(1) == 'MAJOR'
    assert catalog.anomaly_name(4) == 'Fail'
    assert catalog.zone_name(1) == 'A'


def test_reference_objects_resolve_too():
    """Merit wraps some codes as {"id": N}."""
    assert catalog.name_of('RiserMaterial', {'id': 1}) == 'Carbon Steel X80'
    assert catalog.name_of('Manufacturers', {'id': 7}) == 'NOV/Shaffer'


def test_unknown_codes_return_blank_rather_than_guessing():
    """
    A blank surfaces that catalogs.json needs refreshing. A wrong label would
    not, and would end up printed on a certificate.
    """
    assert catalog.name_of('RiserStatuses', 99) == ''
    assert catalog.name_of('NoSuchCatalog', 1) == ''
    assert catalog.riser_status_name(None) == ''
    assert catalog.name_of('RiserMaterial', {'id': None}) == ''


# --- condition 0 is not a mild condition ----------------------------------

def test_condition_zero_means_unreachable_not_undamaged():
    """
    Merit's wording for 0 is "Access Not Permitted". It is the lowest number and
    the absence of a result -- not the mildest grade -- so nothing may rank it
    as better than a 1.
    """
    assert catalog.condition_name(0).endswith('Access Not Permitted')
    assert catalog.is_access_not_permitted(0) is True
    assert catalog.is_access_not_permitted(1) is False


def test_condition_summary_strips_the_number_and_detail():
    assert catalog.condition_summary(3) == 'Moderate damage or deterioration'
    assert catalog.condition_summary(1) == 'No Damage or deterioration'


def test_ungraded_and_unreachable_are_distinguishable():
    """Both read grade 0; only one of them was actually assessed."""
    from domain import SubComponent
    ungraded = SubComponent.from_merit('c', 'k', {})
    unreachable = SubComponent.from_merit('c', 'k', {'condition': {'id': '0'}})

    assert ungraded.grade == unreachable.grade == 0
    assert ungraded.was_graded is False
    assert unreachable.was_graded is True
    assert ungraded.access_not_permitted is False
    assert unreachable.access_not_permitted is True


# --- wired into the model -------------------------------------------------

def test_riser_codes_become_names():
    riser = Riser.from_merit(load('get_riser.json')['riser'])
    assert riser.status == 'SIGNIFICANT'
    assert riser.material == 'Carbon Steel X80'
    assert riser.manufacturer == 'NOV/Shaffer'
    assert riser.model == 'FT-H'
    assert riser.exterior_coating == 'Paint'
    assert riser.interior_coating == 'Base Metal'


def test_a_riser_status_is_severity_not_lifecycle():
    """
    `status` on a riser is NONE..SEVERE; `riserState` on an assessment is
    Preserved/Active/Scrapped. Two different questions, easily conflated.
    """
    assert catalog.riser_status_name(4) == 'SIGNIFICANT'
    assert catalog.riser_state_name(4) == 'Scrapped'


def test_assessment_codes_become_names():
    a = Assessment.from_merit(load('get_assessment.json'))
    assert a.status_name == 'CONFIRMED'
    assert a.riser_state_name == 'Active'
    assert a.present_riser_status_name == 'SIGNIFICANT'
    assert a.aux_lines_status_name == 'SIGNIFICANT'
    assert a.next_inspection_type_name == 'MAJOR'
    assert a.zone_assessed_against_name == 'A'


def test_anomalies_use_their_own_scale():
    """Anomalies run 1-4 (None..Fail), not the condition scale 0-5."""
    a = Assessment.from_merit(load('get_assessment.json'))
    assert a.worst_anomaly.part == 'Mud Boost'
    assert a.worst_anomaly.severity == 'Fail'
    assert a.worst_anomaly.has_failed is True


def test_a_reviewed_assessment_is_not_a_rejected_one():
    """
    Rejection reason 0 is literally named NOTREJECTED, and this assessment's
    status is CONFIRMED -- so a rejectedBy id means somebody reviewed it.
    """
    a = Assessment.from_merit(load('get_assessment.json'))
    assert a.rejected_by != ''
    assert a.is_rejected is False
    assert catalog.rejection_reason_name(0) == 'NOTREJECTED'


def test_a_genuinely_rejected_assessment():
    a = Assessment.from_merit({'id': 'x', 'status': 4})
    assert a.status_name == 'REJECTED'
    assert a.is_rejected is True


def test_a_cos_letter_is_filed_as_a_merton_riser_certificate():
    """getRiser's attachment carries documentType 1."""
    assert catalog.document_type_name(1) == 'Merton Riser Certificate'


def test_model_and_manufacturer_agree_across_both_risers():
    """
    ManufacturerModels carries a ParentID pointing at Manufacturers, and the two
    real risers are consistent with it: FT-H under NOV/Shaffer, MR6H-SE under
    GE-Vetco Gray.
    """
    ft_h = Riser.from_merit(load('get_riser.json')['riser'])
    assert (ft_h.model, ft_h.manufacturer) == ('FT-H', 'NOV/Shaffer')

    mr6h = Riser.from_merit(load('get_riser_mr6h.json')['riser'])
    assert (mr6h.model, mr6h.manufacturer) == ('MR6H-SE', 'GE-Vetco Gray')


def test_not_every_certificate_is_a_merton_one():
    """
    One riser carries documentType 1 (Merton Riser Certificate) with a Merton
    certificate number; the other carries documentType 3 (Riser OEM
    Certificate), issued by HMH, with no certificate number at all. Anything
    reasoning about certificates has to tell them apart.
    """
    merton = load('get_riser.json')['riser']['attachment']
    oem = load('get_riser_mr6h.json')['riser']['attachment']

    assert catalog.document_type_name(merton['documentType']) == 'Merton Riser Certificate'
    assert merton['certificateNumber'].startswith('1001-CVD-')

    assert catalog.document_type_name(oem['documentType']) == 'Riser OEM Certificate'
    assert oem['certificateIssuedBy'] == 'HMH'
    assert oem['certificateNumber'] is None


# --- a grade in words -------------------------------------------------------

@pytest.mark.parametrize('grade, words', [
    (0, 'Access not permitted'), (1, 'No damage'), (2, 'Slight'),
    (3, 'Moderate'), (4, 'Significant'), (5, 'Severe'),
    ('0', 'Access not permitted'), ('3', 'Moderate'),
    (None, ''), ('', ''), (9, ''),
])
def test_a_grade_is_said_in_words(grade, words):
    assert catalog.condition_words(grade) == words


def test_grade_nought_is_not_unknown():
    """
    The record page read the riser status catalogue for a part's grade, so a
    part nobody could reach was shown as "Unknown" -- and the fallback that
    would have said "Access not permitted" never ran, because "Unknown" is not
    blank.
    """
    assert catalog.condition_words(0) != 'Unknown'
    assert catalog.riser_status_words(0) == 'Unknown'


@pytest.mark.parametrize('code', [1, 2, 3, 4, 5])
def test_a_riser_status_and_a_grade_are_said_the_same_way(code):
    """
    Two catalogues that name the same severities. Checked against both, so
    a refreshed catalogs.json that moved one would fail here rather than
    describe a riser at 3 differently from a part at 3.
    """
    assert catalog.riser_status_words(code) == catalog.condition_words(code)
    said = catalog.riser_status_name(code).title()
    assert catalog.riser_status_words(code) == (
        'No damage' if said == 'None' else said)


def test_the_record_page_says_access_not_permitted_for_a_grade_nought_part():
    from ui import inspection_form
    held = Inspection.from_merit({'id': 'i', 'components': {'mainTube': {
        'name': 'Main-Tube', 'subComponents': {
            'zndt': {'name': 'NDT', 'condition': {'id': '0'}},
            'kill': {'name': 'Kill Line', 'condition': {'id': '1'}},
            'choke': {'name': 'Choke Line'}}}}})
    words = {part.name: inspection_form.part_words(part)
             for part in held.sub_components}
    assert words == {'NDT': 'Access not permitted', 'Kill Line': 'No damage',
                     'Choke Line': ''}


def test_the_dashboard_and_the_record_page_use_the_domain_s_words():
    from features.analytics import questions
    from ui import inspection_form
    assert questions.condition_words is catalog.riser_status_words
    assert inspection_form.condition_words is catalog.condition_words
