"""
Translating Merit's responses into the model.

Merit is inconsistent in ways the features used to each guess at separately.
These pin the translations so the guessing happens once. Terms follow CONTEXT.md.
"""

from domain import Condition, Inspection, InspectionType, Riser, Site, SubComponent


# --- serial number casing -------------------------------------------------

def test_serial_number_is_read_whichever_way_merit_spells_it():
    """
    features/disposition/hmh.py reads both 'serialNumber' and 'serialnumber'
    because nobody could be sure which Merit sends. Settled here instead.
    """
    assert Riser.from_merit({'id': '1', 'serialNumber': '20091485-10632'}).serial_number \
        == '20091485-10632'
    assert Riser.from_merit({'id': '1', 'serialnumber': '20091485-10632'}).serial_number \
        == '20091485-10632'


def test_riser_fields_are_stripped():
    riser = Riser.from_merit({'id': '1', 'jointNumber': '  AMS-106 ', 'serialNumber': ' X '})
    assert riser.joint_number == 'AMS-106'
    assert riser.serial_number == 'X'


def test_missing_riser_is_none():
    """
    Absent and empty both mean 'no riser'.

    Distinguishing them would be over-precise -- and an empty Riser is the
    dangerous option, because it would put a blank joint number onto a
    certificate rather than failing visibly.
    """
    assert Riser.from_merit(None) is None
    assert Riser.from_merit({}) is None


# --- condition ------------------------------------------------------------

def test_grade_is_read_from_either_condition_field():
    """Merit sends generalCondition or condition depending on the inspection."""
    assert SubComponent.from_merit('c', 's', {'generalCondition': {'id': 4}}).grade == 4
    assert SubComponent.from_merit('c', 's', {'condition': {'id': 4}}).grade == 4


def test_general_condition_wins_when_both_are_present():
    sub = SubComponent.from_merit('c', 's', {
        'generalCondition': {'id': 5}, 'condition': {'id': 2},
    })
    assert sub.grade == 5


def test_absent_condition_grades_zero_but_is_distinguishable():
    sub = SubComponent.from_merit('c', 's', {})
    assert sub.condition is None
    assert sub.grade == 0


def test_a_zero_grade_is_a_real_condition():
    """0 must not be confused with 'not recorded'."""
    sub = SubComponent.from_merit('c', 's', {'condition': {'id': 0}})
    assert sub.condition == Condition(grade=0)
    assert sub.grade == 0


def test_unparsable_grade_is_treated_as_absent():
    assert Condition.from_merit({'id': 'not a number'}) is None
    assert Condition.from_merit({}) is None
    assert Condition.from_merit(None) is None


# --- photographs ----------------------------------------------------------

def test_photographs_are_the_image_attachments():
    sub = SubComponent.from_merit('c', 's', {'attachments': [
        {'originalFilename': 'P6119372.JPG'},
        {'originalFilename': 'report.pdf'},
        {'originalFilename': 'scan.png'},
    ]})
    assert len(sub.attachments) == 3
    assert [a['originalFilename'] for a in sub.photographs] == ['P6119372.JPG', 'scan.png']


# --- inspection -----------------------------------------------------------

DETAIL = {
    'data': {'inspection': {
        'id': 'insp-1',
        'riser': {'id': 'r1', 'jointNumber': 'AMS-106', 'serialNumber': '2009-1'},
        'type': {'name': 'Annual Inspection'},
        'status': {'name': 'confirmed'},
        'components': {
            'Main Tube': {'subComponents': {
                'Upper': {'generalCondition': {'id': 4}},
                'Lower': {'condition': {'id': 2}},
            }},
            'Flange': {'subComponents': {'Face': {'generalCondition': {'id': 5}}}},
        },
    }}
}


def test_detail_response_is_unwrapped():
    """Callers should not need to know about data.inspection nesting."""
    inspection = Inspection.from_merit(DETAIL)
    assert inspection.id == 'insp-1'
    assert inspection.riser.joint_number == 'AMS-106'


def test_sub_components_are_flattened_across_components():
    inspection = Inspection.from_merit(DETAIL)
    assert len(inspection.sub_components) == 3
    assert {s.component for s in inspection.sub_components} == {'Main Tube', 'Flange'}


def test_sub_components_can_be_filtered_by_threshold():
    inspection = Inspection.from_merit(DETAIL)
    assert len(inspection.sub_components_at_least(4)) == 2
    assert len(inspection.sub_components_at_least(6)) == 0


def test_status_is_normalised():
    assert Inspection.from_merit(DETAIL).is_confirmed is True
    assert Inspection.from_merit({'id': 'x', 'status': {'name': 'draft'}}).is_confirmed is False


def test_inspection_types_are_recognised():
    assert InspectionType.of('Annual Inspection') == InspectionType.ANNUAL
    assert InspectionType.of('Major 5-Year') == InspectionType.MAJOR
    assert InspectionType.of('Ad Hoc') == InspectionType.AD_HOC


def test_unknown_inspection_type_falls_back_to_ad_hoc():
    """Matches the existing behaviour it replaces."""
    assert InspectionType.of('Something New') == InspectionType.AD_HOC
    assert InspectionType.of('') == InspectionType.AD_HOC


def test_a_search_result_parses_without_the_data_wrapper():
    inspection = Inspection.from_merit({'id': 'i2', 'type': {'name': 'Major'}})
    assert inspection.id == 'i2'
    assert inspection.type == InspectionType.MAJOR


# --- site -----------------------------------------------------------------

def test_site_label_includes_the_account():
    site = Site.from_merit({'id': 'x', 'name': 'Deepwater Luanda (DSL) - Onshore',
                            'account': 'Transocean'})
    assert site.label == 'Deepwater Luanda (DSL) - Onshore (Transocean)'


def test_site_label_omits_an_empty_account():
    assert Site.from_merit({'id': 'x', 'name': 'Rig'}).label == 'Rig'


def test_site_short_name_is_filename_safe():
    site = Site.from_merit({'id': 'x', 'name': 'Amaralina Star (AMS)'})
    assert site.short_name == 'Amaralina_Star'
