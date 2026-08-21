"""
Working out which joint a data book belongs to, whatever it is called.

Reading a filename with a pattern only ever worked for names that already
looked the way this app expected, which is the one case that did not need any
help. Everything else -- Scan_0042.pdf, "Voyager riser rev C FINAL(2).pdf" --
came back as unidentified and had to be typed in by hand.

Merit knows every riser on the chosen site. So the question is turned around:
not what shape is this filename, but which of these known joints does the file
mention, in its name or on its first pages.
"""

import pytest

from features.databook import identify
from features.databook.identify import Joint, Match

RISERS = [
    {'id': 'r-1', 'serialNumber': '11053607-001-76192', 'jointNumber': 'A-1'},
    {'id': 'r-2', 'serialNumber': '20091483-10450', 'jointNumber': 'LGS-045'},
    {'id': 'r-3', 'serialNumber': '90000000-999-11111', 'jointNumber': 'B-12'},
]
JOINTS = identify.joints_from(RISERS)


def name(filename, **kw):
    return identify.identify(filename, JOINTS, **kw)


# -- reading the name ------------------------------------------------------

@pytest.mark.parametrize('filename', [
    'SN-11053607-001-76192 Data Book.pdf',
    '11053607-001-76192.pdf',
    '11053607001 76192 databook.pdf',
    'Databook_11053607-001-76192_RevC.pdf',
    'copy of 11053607-001-76192 (2).pdf',
    'RISER DATA BOOK 11053607 001 76192.PDF',
])
def test_a_known_serial_is_recognised_however_it_is_written(filename):
    """Not a pattern the name has to fit. A value the file happens to carry."""
    found = name(filename)
    assert found.state == 'matched'
    assert found.joint.riser_id == 'r-1'
    assert found.where == 'the filename'


def test_a_joint_number_works_as_well_as_a_serial():
    found = name('Voyager LGS-045 rev C.pdf')
    assert found.joint.riser_id == 'r-2'
    assert found.identifier == 'LGS-045'


def test_the_answer_says_what_it_matched_and_where():
    """Three hundred of these get filed. Each one has to be checkable."""
    assert name('SN-11053607-001-76192.pdf').why == \
        '11053607-001-76192 in the filename'


def test_a_name_with_nothing_known_in_it_is_unidentified():
    found = name('Scan_0042.pdf', read_inside=False)
    assert found.state == 'unidentified'
    assert 'no joint on this site is named' in found.why


def test_a_serial_from_another_site_is_not_a_match():
    assert name('SN-77777777-777-77777.pdf', read_inside=False).state \
        == 'unidentified'


def test_nothing_matches_when_the_site_has_no_risers():
    assert identify.identify('11053607-001-76192.pdf', []).state == 'unidentified'


# -- not being clever ------------------------------------------------------

def test_a_short_joint_number_has_to_stand_as_its_own_word():
    """
    "A-1" squashes to "A1", which appears inside "DATA1". Looked for anywhere,
    every file on the site would match the same joint.
    """
    assert name('RISER DATA1 BOOK.pdf', read_inside=False).state == 'unidentified'


def test_but_it_still_matches_when_it_is_a_word():
    found = name('Riser A-1 data book.pdf')
    assert found.joint.riser_id == 'r-1'


def test_the_longer_of_two_overlapping_serials_wins():
    """
    A file naming 11053607-001-76192 also contains 11053607-001. The longer is
    the more specific joint, not whichever was checked first.
    """
    joints = identify.joints_from([
        {'id': 'short', 'serialNumber': '11053607-001', 'jointNumber': ''},
        {'id': 'long', 'serialNumber': '11053607-001-76192', 'jointNumber': ''},
    ])
    found = identify.identify('SN-11053607-001-76192.pdf', joints)
    assert found.joint.riser_id == 'long'


def test_a_file_naming_two_joints_is_refused_rather_than_assigned():
    """Filed against the wrong riser is silent and permanent."""
    found = name('11053607-001-76192 and 20091483-10450 combined.pdf')
    assert found.state == 'ambiguous'
    assert 'more than one joint' in found.why


def test_an_ambiguous_file_names_the_joints_it_could_be():
    found = name('11053607-001-76192 and 20091483-10450.pdf')
    assert 'A-1' in found.why and 'LGS-045' in found.why


def test_one_joint_named_twice_is_not_ambiguous():
    """Its serial and its joint number are both in the name. Still one joint."""
    found = name('11053607-001-76192 A-1 data book.pdf')
    assert found.state == 'matched'
    assert found.joint.riser_id == 'r-1'


# -- reading inside --------------------------------------------------------

def pdf_with(tmp_path, pages):
    """A PDF carrying the given text, one string per page."""
    reportlab = pytest.importorskip('reportlab.pdfgen.canvas')
    path = tmp_path / 'book.pdf'
    canvas = reportlab.Canvas(str(path))
    for text in pages:
        canvas.drawString(72, 720, text)
        canvas.showPage()
    canvas.save()
    return path


def test_a_file_named_nothing_useful_is_identified_from_its_pages(tmp_path):
    """The whole point: Scan_0042.pdf is identifiable without being renamed."""
    book = pdf_with(tmp_path, ['Riser Data Book',
                               'Serial Number: 11053607-001-76192'])
    found = identify.identify('Scan_0042.pdf', JOINTS, path=book)
    assert found.state == 'matched'
    assert found.joint.riser_id == 'r-1'
    assert found.where == 'page 2'


def test_the_page_it_was_found_on_is_reported(tmp_path):
    book = pdf_with(tmp_path, ['cover', 'contents', 'LGS-045'])
    found = identify.identify('Scan.pdf', JOINTS, path=book)
    assert found.why.endswith('in page 3')


def test_the_filename_is_believed_before_the_pages(tmp_path):
    """It costs nothing and is usually right."""
    book = pdf_with(tmp_path, ['20091483-10450'])
    found = identify.identify('11053607-001-76192.pdf', JOINTS, path=book)
    assert found.joint.riser_id == 'r-1'
    assert found.where == 'the filename'


def test_reading_inside_can_be_turned_off(tmp_path):
    book = pdf_with(tmp_path, ['11053607-001-76192'])
    assert identify.identify('Scan.pdf', JOINTS, path=book,
                             read_inside=False).state == 'unidentified'


def test_only_the_first_pages_are_read(tmp_path):
    """
    A data book runs to hundreds of pages. Reading all of them to find out
    whose it is would make a run of fifty files take minutes for nothing.
    """
    pages = ['nothing here'] * (identify.PAGES_TO_READ + 3)
    pages[-1] = '11053607-001-76192'
    book = pdf_with(tmp_path, pages)
    assert identify.identify('Scan.pdf', JOINTS, path=book).state \
        == 'unidentified'


def test_a_file_that_cannot_be_read_is_unidentified_not_an_error(tmp_path):
    broken = tmp_path / 'broken.pdf'
    broken.write_bytes(b'not a pdf at all')
    assert identify.identify('broken.pdf', JOINTS, path=broken).state \
        == 'unidentified'


def test_a_path_that_is_not_there_is_unidentified_not_an_error(tmp_path):
    assert identify.identify('gone.pdf', JOINTS,
                             path=tmp_path / 'gone.pdf').state == 'unidentified'


# -- two files for one joint ----------------------------------------------

def test_two_files_claiming_one_joint_are_reported():
    """
    Not necessarily wrong -- a revision, a second volume -- but filing both
    without anybody being told which is which is.
    """
    matches = {
        'first.pdf': name('11053607-001-76192.pdf'),
        'second.pdf': name('11053607-001-76192 rev B.pdf'),
        'other.pdf': name('LGS-045.pdf'),
    }
    clashes = identify.duplicates(matches)
    assert list(clashes) == ['r-1']
    assert sorted(clashes['r-1']) == ['first.pdf', 'second.pdf']


def test_files_for_different_joints_are_not_duplicates():
    matches = {'a.pdf': name('11053607-001-76192.pdf'),
               'b.pdf': name('LGS-045.pdf')}
    assert identify.duplicates(matches) == {}


def test_unidentified_files_are_not_duplicates_of_each_other():
    matches = {'a.pdf': name('Scan1.pdf', read_inside=False),
               'b.pdf': name('Scan2.pdf', read_inside=False)}
    assert identify.duplicates(matches) == {}


# -- the shape of a joint --------------------------------------------------

def test_a_riser_with_no_id_is_not_offered_as_an_answer():
    assert identify.joints_from([{'serialNumber': '111'}]) == []


def test_a_joint_is_labelled_by_its_joint_number():
    assert Joint('r', '11053607', 'A-1').label == 'A-1'


def test_a_joint_with_no_number_is_labelled_by_its_serial():
    assert Joint('r', '11053607', '').label == '11053607'
