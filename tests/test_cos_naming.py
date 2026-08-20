"""
Certificate numbers, checked against numbers that already exist.

The three examples here are not invented. They are the names of documents in
cos_templates, produced by the spreadsheet this replaces, so a change that
breaks the format fails here rather than on a certificate sent to a customer.
"""

import pytest

from features.cos import naming

#: Real certificate numbers, from filenames in cos_templates.
REAL = {
    '1003-AMS-AMS087-2009148510613-26-2': ('1003', 'AMS', 'AMS087',
                                           '2009148510613', '26', '2'),
    '1001-CVD-118-200867245866-25-1': ('1001', 'CVD', '118',
                                       '200867245866', '25', '1'),
    '1003-BVS-BVS105-1076607800256082-26-1': ('1003', 'BVS', 'BVS105',
                                              '1076607800256082', '26', '1'),
}


@pytest.mark.parametrize('text, parts', REAL.items())
def test_a_real_certificate_number_takes_apart_correctly(text, parts):
    parsed = naming.parse(text)
    assert parsed is not None
    assert (parsed.customer, parsed.rig, parsed.joint,
            parsed.serial, parsed.year, parsed.revision) == parts


@pytest.mark.parametrize('text, parts', REAL.items())
def test_and_goes_back_together_unchanged(text, parts):
    customer, rig, joint, serial, year, revision = parts
    assert naming.build(customer, rig, joint, serial,
                        year=int(year), revision=int(revision)) == text


@pytest.mark.parametrize('name', [
    'COS Letter_1003-AMS-AMS087-2009148510613-26-2.pdf',
    'COS Letter_1003-AMS-AMS087-2009148510613-26-2.docx',
    '1003-AMS-AMS087-2009148510613-26-2',
    r'C:\exports\COS Letter_1003-AMS-AMS087-2009148510613-26-2.pdf',
    '/exports/COS Letter_1003-AMS-AMS087-2009148510613-26-2.pdf',
])
def test_the_number_is_read_from_a_filename_however_it_arrives(name):
    assert naming.serial_from_filename(name) == '2009148510613'


@pytest.mark.parametrize('name', [
    'scan001.pdf', 'COS Letter_.pdf', '', None,
    'Amaralina Star certificates.zip',
    '1003-AMS-AMS087-26-1',           # a segment short
])
def test_a_name_that_is_not_a_certificate_number_yields_nothing(name):
    """Uploading against the wrong riser is silent and permanent."""
    assert naming.parse(name) is None
    assert naming.serial_from_filename(name) == ''


# -- the SUBSTITUTE the spreadsheet did ------------------------------------

def test_dashes_come_out_of_the_joint_and_the_serial():
    """The formula was SUBSTITUTE(E79,"-","") for exactly this reason."""
    assert naming.build('1001', 'DAQ', 'DAQ-087', '11053607-001-76192',
                        year=2026, revision=1) == \
        '1001-DAQ-DAQ087-1105360700176192-26-1'


def test_a_number_keeps_six_segments_however_punctuated_the_inputs_were():
    built = naming.build('1001', 'DAQ', 'A-1-2', '3-4-5', year=2026)
    assert built.count('-') == 5
    assert naming.parse(built) is not None


def test_surrounding_space_does_not_change_the_number():
    assert naming.build('1001', 'DAQ', ' 087 ', ' 11053607 001 ', year=2026) == \
        naming.build('1001', 'DAQ', '087', '11053607001', year=2026)


# -- matching a serial across the two spellings ----------------------------

def test_merits_serial_matches_the_one_inside_a_certificate_number():
    """Merit holds 11053607-001-76192; the certificate says 1105360700176192."""
    assert naming.same_serial('11053607-001-76192', '1105360700176192')
    assert naming.same_serial('1105360700176192', '11053607-001-76192')


def test_different_serials_do_not_match():
    assert not naming.same_serial('11053607-001-76192', '11053607-001-76193')


def test_nothing_matches_nothing():
    """Two joints with no serial are not the same joint."""
    assert not naming.same_serial('', '')
    assert not naming.same_serial(None, None)


# -- the year and revision -------------------------------------------------

def test_the_year_is_the_year_of_issue_not_of_the_inspection():
    assert naming.build('1001', 'DAQ', '1', '2', year=2026).endswith('-26-1')
    assert naming.build('1001', 'DAQ', '1', '2', year=2025).endswith('-25-1')


def test_a_reissue_carries_the_next_revision():
    assert naming.build('1001', 'DAQ', '1', '2', year=2026, revision=2) \
        .endswith('-26-2')


def test_a_two_digit_year_is_always_two_digits():
    assert naming.build('1001', 'DAQ', '1', '2', year=2005).endswith('-05-1')
