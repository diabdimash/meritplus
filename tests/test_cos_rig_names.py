"""
Turning Merit's site names into the rig names a certificate uses.

A rig has several sites -- offshore, onshore, onshore somewhere else -- and
Merit spells them inconsistently. The picker has to offer one entry per rig, and
whatever it offers has to be findable again when the fill searches sites by it,
so both halves are checked here against the shapes Merit actually holds.
"""

import pytest

from features.cos import page

#: Every shape in the real 52 site roster, one of each.
ROSTER = [
    {'id': '1', 'name': 'Deepwater Aquila', 'account': 'Transocean'},
    {'id': '2', 'name': 'Deepwater Corcovado - Offshore', 'account': 'Transocean'},
    {'id': '3', 'name': 'Deepwater Corcovado - Onshore Brazil (Uninspected)',
     'account': 'Transocean'},
    {'id': '4', 'name': 'Deepwater Luanda (DSL) - Onshore', 'account': 'Transocean'},
    {'id': '5', 'name': 'Discoverer India (DID)- Offshore', 'account': 'Transocean'},
    {'id': '6', 'name': 'Transocean  Enabler - Offshore', 'account': 'Transocean'},
    {'id': '7', 'name': 'Transocean Enabler - Onshore', 'account': 'Transocean'},
    {'id': '8', 'name': 'Tidal Action', 'account': 'Hanwha'},
    {'id': '9', 'name': 'Test Facility ', 'account': 'Merton Riser Team'},
]


@pytest.fixture(autouse=True)
def roster(monkeypatch):
    from core import sites
    monkeypatch.setattr(sites, 'roster', lambda: list(ROSTER))


def test_a_rig_appears_once_however_many_sites_it_has():
    """Corcovado has an offshore site and two onshore ones. It is one rig."""
    names = page._rig_names_in_merit()
    assert names.count('Deepwater Corcovado') == 1


def test_the_location_suffix_comes_off():
    assert 'Deepwater Corcovado' in page._rig_names_in_merit()
    assert not any(' - ' in name for name in page._rig_names_in_merit())


def test_a_bracketed_code_comes_off_even_without_a_space_before_the_dash():
    """Merit writes "Discoverer India (DID)- Offshore", with no space."""
    names = page._rig_names_in_merit()
    assert 'Discoverer India' in names
    assert 'Deepwater Luanda' in names


def test_merits_two_spellings_of_one_rig_collapse_to_one():
    """The roster holds both "Transocean Enabler" and "Transocean  Enabler"."""
    names = page._rig_names_in_merit()
    assert names.count('Transocean Enabler') == 1


def test_a_rig_with_no_suffix_at_all_survives_untouched():
    assert 'Deepwater Aquila' in page._rig_names_in_merit()
    assert 'Tidal Action' in page._rig_names_in_merit()


def test_trailing_space_in_merits_own_name_is_not_a_different_rig():
    assert 'Test Facility' in page._rig_names_in_merit()


# -- and every one of them can be found again ------------------------------

def test_every_rig_offered_resolves_to_a_site():
    """
    The whole point of the list. A rig that can be picked and then cannot be
    found is a fill that reports the joint missing from a site it is on.
    """
    for name in page._rig_names_in_merit():
        assert page._site_for(name), name


def test_the_spelling_with_one_space_finds_the_site_spelled_with_two():
    assert page._site_for('Transocean Enabler')


def test_a_rig_that_is_not_in_merit_resolves_to_nothing():
    assert page._site_for('Rig That Does Not Exist') == ''
    assert page._site_for('') == ''


# -- customers -------------------------------------------------------------

def test_customers_are_merits_own_accounts_without_repeats():
    assert page._customer_names_in_merit() == [
        'Hanwha', 'Merton Riser Team', 'Transocean']


def test_a_picker_offers_what_has_a_code_and_what_merit_knows():
    """
    Offering only coded names hides the gap: a rig in Merit and not in the
    dictionary is simply not there, and nothing says why.
    """
    offered = page._known_and_merit({'Rig With A Code': 'RWC'},
                                    ['Deepwater Aquila'])
    assert offered == ['Deepwater Aquila', 'Rig With A Code']


# -- the shipped defaults --------------------------------------------------

def test_every_shipped_rig_prints_the_short_name():
    """
    Two of them are filed under the customer in Merit and named plainly on a
    certificate: the site is "Constellation Amaralina Star", the certificate
    says "Amaralina Star".
    """
    from features.cos import codes
    codes.reload()
    printed = {name: codes.rig_label(name) for name in codes.rigs()}
    codes.reload()

    assert printed['Constellation Amaralina Star'] == 'Amaralina Star'
    assert printed['Constellation Brava Star'] == 'Brava Star'
    assert printed['Deepwater Aquila'] == 'Deepwater Aquila'


@pytest.mark.skipif(
    not (__import__('config.settings', fromlist=['settings']).settings.BASE_DIR
         / 'config' / 'sites.json').exists(),
    reason='no cached Merit roster to check the defaults against')
def test_every_shipped_rig_matches_a_site_in_the_cached_roster():
    """
    The property that makes a default useful. Keyed on the short name, two of
    these matched nothing, so a fill reported every joint missing from a rig it
    was on.
    """
    import json
    from config.settings import settings
    from core import sites
    from features.cos import codes

    roster = json.loads((settings.BASE_DIR / 'config' / 'sites.json').read_text())
    original = sites.roster
    sites.roster = lambda: roster
    try:
        codes.reload()
        for name in codes.rigs():
            assert page._site_for(name), name
    finally:
        sites.roster = original
        codes.reload()
