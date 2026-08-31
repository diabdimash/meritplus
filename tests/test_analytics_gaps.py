"""
What paperwork is missing.

A count of how many documents exist answers nothing. The question is which
joint has none, and it needs both halves -- the riser rows and the library --
which Merit's own dashboard never puts together.

The join is by name, and that is the thing these tests are mostly about. A
library row carries no riser id, no serial and no joint number, so a document
is tied to a joint by the joint being named in it. Matching too eagerly files a
joint as covered when nothing covers it, which is the failure nobody would ever
notice.
"""

from datetime import datetime, timedelta

import pytest

from features.analytics import documents, gaps
from features.analytics.documents import Document
from features.analytics.gaps import CERTIFICATE, DATA_BOOK
from features.analytics.questions import Joint, RigStanding

NOW = datetime(2026, 8, 24)
ACTIVE, SCRAPPED = 3, 4

#: Merit's document type codes, from the catalogue.
CERT_TYPE, BOOK_TYPE = 1, 2


def joint(number='LGS-045', serial='11053607-001-76192', state=ACTIVE):
    return Joint(riser_id=number, joint_number=number, serial=serial,
                 account='Transocean', rig='Deepwater Aquila',
                 condition=3, state=state,
                 expires=NOW + timedelta(days=200),
                 next_inspection=NOW + timedelta(days=200),
                 inspection_type='Annual')


def rig(joints, name='Deepwater Aquila'):
    return RigStanding('s-1', name, 'Transocean', list(joints))


def paper(title='', filename='', type_code=CERT_TYPE, number='',
          expires_days=200, issued_days_ago=10):
    return Document(
        document_id=f'd-{title}{filename}', title=title, filename=filename,
        type_code=type_code, rig='Deepwater Aquila', number=number,
        issued=NOW - timedelta(days=issued_days_ago),
        created=NOW - timedelta(days=issued_days_ago),
        expires=(None if expires_days is None
                 else NOW + timedelta(days=expires_days)))


@pytest.fixture(autouse=True)
def _types_are_what_the_catalogue_says(monkeypatch):
    """
    The grouping is read from Merit's catalogue. Pinned here so these tests are
    about the matching rather than about the catalogue shipping today.
    """
    monkeypatch.setattr(
        Document, 'type_name',
        property(lambda self: {CERT_TYPE: 'Certificate',
                               BOOK_TYPE: 'Riser Data Book'}.get(
            self.type_code, 'Something Else')))


# -- tying a document to a joint -------------------------------------------

def test_a_serial_in_the_filename_names_the_joint():
    assert gaps.names(paper(filename='11053607-001-76192 cert.pdf'), joint())


def test_a_serial_with_its_punctuation_stripped_still_names_the_joint():
    """
    Merit holds 11053607-001-76192 and a certificate number carries
    1105360700176192, because the formula that built it stripped the dashes.
    """
    assert gaps.names(paper(number='1105360700176192'), joint())


def test_a_joint_number_in_the_title_names_the_joint():
    assert gaps.names(paper(title='LGS-045 annual certificate'), joint())


def test_a_document_naming_neither_names_nothing():
    assert not gaps.names(paper(filename='scan_final_v2.pdf'), joint())


def test_a_different_joint_is_not_a_match():
    assert not gaps.names(paper(filename='LGS-046 cert.pdf'), joint())


def test_a_short_all_digit_joint_number_is_not_matched_on_its_own():
    """
    A joint called "90" would otherwise match the 90 in a date, a revision or
    a size, and be reported as covered by a document about something else. A
    wrong match here files a joint as covered when nothing covers it, which is
    the failure nobody would ever notice.
    """
    ninety = joint(number='90', serial='11053607-001-76200')
    assert not gaps.names(paper(filename='inspection 1990 rev 2.pdf'), ninety)


def test_a_short_joint_number_still_matches_on_its_serial():
    """It is the joint number that is unsafe, not the joint."""
    ninety = joint(number='90', serial='11053607-001-76200')
    assert gaps.names(paper(filename='11053607-001-76200.pdf'), ninety)


def test_a_joint_number_inside_a_longer_one_is_not_a_match():
    assert not gaps.names(paper(filename='LGS-0450 cert.pdf'), joint())


def test_a_joint_with_no_serial_is_not_matched_by_a_document_naming_none():
    """Empty must not match empty, or every blank document covers every joint."""
    blank = joint(number='LGS-045', serial='')
    assert not gaps.names(paper(filename='cert.pdf'), blank)


# -- what is missing -------------------------------------------------------

def test_a_joint_nothing_names_is_missing_both():
    found = gaps.against([rig([joint()])], [paper(filename='unrelated.pdf')])
    assert len(found) == 1
    assert found[0].missing == (CERTIFICATE, DATA_BOOK)


def test_a_joint_with_both_on_file_is_not_listed():
    """A row saying nothing is missing is not a row."""
    papers = [paper(filename='LGS-045 cert.pdf', type_code=CERT_TYPE),
              paper(filename='LGS-045 data book.pdf', type_code=BOOK_TYPE)]
    assert gaps.against([rig([joint()])], papers) == []


def test_only_the_missing_half_is_reported():
    papers = [paper(filename='LGS-045 cert.pdf', type_code=CERT_TYPE)]
    found = gaps.against([rig([joint()])], papers)
    assert found[0].missing == (DATA_BOOK,)
    assert found[0].found[CERTIFICATE] is papers[0]


def test_a_certificate_does_not_stand_in_for_a_data_book():
    """Both name the joint; they are different kinds and counted apart."""
    papers = [paper(filename='LGS-045 cert.pdf', type_code=CERT_TYPE)]
    assert gaps.counts([rig([joint()])], papers) == {CERTIFICATE: 0,
                                                     DATA_BOOK: 1}


def test_a_scrapped_joint_is_not_a_gap():
    """
    Merit's own rule and the one the rest of the page uses. Listing it would
    bury the joints that are gaps.
    """
    assert gaps.against([rig([joint(state=SCRAPPED)])], []) == []


def test_the_worst_joints_come_first():
    both = joint('AAA-001', serial='s1')
    one = joint('BBB-002', serial='s2')
    papers = [paper(filename='BBB-002 cert.pdf', type_code=CERT_TYPE)]
    found = gaps.against([rig([one, both])], papers)
    assert [x.label for x in found] == ['AAA-001', 'BBB-002']


def test_the_denominator_is_the_counted_fleet():
    rigs = [rig([joint('a', serial='s1'), joint('b', serial='s2'),
                 joint('c', serial='s3', state=SCRAPPED)])]
    assert gaps.counted_joints(rigs) == 2


# -- the same fact from the other end --------------------------------------

def test_a_document_naming_no_joint_is_reported_too():
    """
    Without this, every carelessly named upload reads as a missing certificate
    and somebody goes looking for a document that has been there all along.
    """
    orphan = paper(filename='scan_final_v2.pdf', type_code=CERT_TYPE)
    assert gaps.unattributed([rig([joint()])], [orphan]) == [orphan]


def test_a_document_that_names_a_joint_is_not_an_orphan():
    named = paper(filename='LGS-045 cert.pdf', type_code=CERT_TYPE)
    assert gaps.unattributed([rig([joint()])], [named]) == []


def test_a_disposition_is_not_counted_as_a_missing_kind_of_orphan():
    """Only the kinds a joint is expected to have are reconciled."""
    other = paper(filename='disposition.xlsx', type_code=99)
    assert gaps.unattributed([rig([joint()])], [other]) == []


# -- the document, not the riser row ---------------------------------------

def test_a_certificate_on_file_that_has_run_out_is_flagged():
    """
    Merit can hold a riser in certificate while the only certificate filed
    against it expired last year, and that is the one an auditor asks to see.
    """
    lapsed = paper(filename='LGS-045 cert.pdf', expires_days=-30)
    found = gaps.expiring([rig([joint()])], [lapsed], NOW)
    assert [one.label for one in found] == ['LGS-045']


def test_a_certificate_still_in_date_is_not_flagged():
    good = paper(filename='LGS-045 cert.pdf', expires_days=90)
    assert gaps.expiring([rig([joint()])], [good], NOW) == []


def test_a_certificate_with_no_expiry_is_said_differently_from_a_lapsed_one():
    """
    It has not been shown to have lapsed; it has not been shown to be in date,
    which is the question. Calling it expired would invent a date nobody wrote.
    """
    undated = paper(filename='LGS-045 cert.pdf', expires_days=None)
    found = gaps.expiring([rig([joint()])], [undated], NOW)
    assert [one.says for one in found] == ['no expiry recorded']

    lapsed = paper(filename='LGS-045 cert.pdf', expires_days=-30)
    assert gaps.expiring([rig([joint()])], [lapsed], NOW)[0].says \
        == 'expired 25 Jul 26'


def test_a_joint_with_no_certificate_at_all_is_not_double_reported():
    """It is a gap, not a lapsed certificate. One row, one problem."""
    assert gaps.expiring([rig([joint()])], [], NOW) == []


def test_the_newest_certificate_is_the_one_judged():
    """An old lapsed one beside a current one is not a problem."""
    papers = [paper(filename='LGS-045 cert.pdf', expires_days=-300,
                    issued_days_ago=400),
              paper(filename='LGS-045 cert rev2.pdf', expires_days=90,
                    issued_days_ago=10)]
    assert gaps.expiring([rig([joint()])], papers, NOW) == []


# -- nothing read ----------------------------------------------------------

def test_no_rigs_is_no_gaps_rather_than_every_document_orphaned():
    assert gaps.against([], [paper()]) == []
    assert gaps.counted_joints([]) == 0
