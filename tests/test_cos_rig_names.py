"""
Rigs are sites.

A code is attached to a Merit site, exactly as Merit names it, because the site
is what holds the joints and what a certificate is filed against. This replaced
deriving one "rig name" per site by cutting the location off, which read well
and was wrong: in the real roster fourteen rigs have two or three sites, their
derived names collided, and the fill searched whichever of them came first
without ever saying which.

One rig being several sites is not a problem to solve. They share a code and a
printed name and hold different joints, so they are separate entries that agree
about everything except which joints they have.
"""

import pytest

from features.cos import codes, merit_names

#: Every shape in the real 52 site roster, including the collisions.
ROSTER = [
    {'id': '1', 'name': 'Deepwater Aquila', 'account': 'Transocean'},
    {'id': '2', 'name': 'Deepwater Corcovado - Offshore', 'account': 'Transocean'},
    {'id': '3', 'name': 'Deepwater Corcovado - Onshore Ex Paros',
     'account': 'Transocean'},
    {'id': '4', 'name': 'Deepwater Luanda (DSL) - Onshore', 'account': 'Transocean'},
    {'id': '5', 'name': 'Discoverer India (DID)- Offshore', 'account': 'Transocean'},
    {'id': '6', 'name': 'Noble Voyager Offshore', 'account': 'Noble'},
    {'id': '7', 'name': 'Noble HOU01, Mobile - Voyager', 'account': 'Noble'},
    {'id': '8', 'name': 'Constellation Amaralina Star', 'account': 'Constellation'},
]


@pytest.fixture(autouse=True)
def roster(monkeypatch):
    from core import sites
    monkeypatch.setattr(sites, 'roster', lambda: list(ROSTER))


# -- what the picker offers ------------------------------------------------

def test_every_site_is_offered_exactly_as_merit_names_it():
    offered = merit_names._merit_sites()
    assert 'Deepwater Corcovado - Offshore' in offered
    assert 'Deepwater Corcovado - Onshore Ex Paros' in offered
    assert 'Deepwater Luanda (DSL) - Onshore' in offered


def test_two_sites_of_one_rig_stay_two_entries():
    """
    They hold different joints. Collapsing them to "Deepwater Corcovado" left
    one name standing for two sets of joints and no way to say which was meant.
    """
    corcovado = [name for name in merit_names._merit_sites() if 'Corcovado' in name]
    assert len(corcovado) == 2


def test_nothing_is_offered_that_merit_does_not_hold():
    assert len(merit_names._merit_sites()) == len(ROSTER)


# -- and every one of them resolves ----------------------------------------

def test_every_site_offered_resolves_to_itself():
    for name in merit_names._merit_sites():
        assert merit_names._site_for(name), name


def test_each_site_of_one_rig_resolves_to_its_own_id():
    """The point of keying on the site rather than on the rig."""
    offshore = merit_names._site_for('Deepwater Corcovado - Offshore')
    onshore = merit_names._site_for('Deepwater Corcovado - Onshore Ex Paros')
    assert offshore and onshore and offshore != onshore


def test_a_rig_name_that_is_not_a_site_resolves_to_nothing():
    """
    "Deepwater Corcovado" is a rig and not a site. It used to match the first
    of three by prefix, which is a wrong answer that looks like a right one.
    """
    assert merit_names._site_for('Deepwater Corcovado') == ''
    assert merit_names._site_for('Rig That Does Not Exist') == ''
    assert merit_names._site_for('') == ''


def test_spacing_and_case_are_still_out_of_the_comparison():
    assert merit_names._site_for('  deepwater   aquila  ')


# -- two sites printing the same name --------------------------------------

def test_two_sites_can_carry_one_code_and_one_printed_name(tmp_path, monkeypatch):
    """
    Voyager is offshore and in the Houston yard. Both certificates say
    "Voyager"; each site holds its own joints, and picking one picks those.
    """
    monkeypatch.setattr(codes, 'CODES_FILE', tmp_path / 'codes.json')
    codes.use({}, {
        'Noble Voyager Offshore': {'code': 'NVY', 'name': 'Voyager'},
        'Noble HOU01, Mobile - Voyager': {'code': 'NVY', 'name': 'Voyager'},
    })
    try:
        assert codes.rig_label('Noble Voyager Offshore') == 'Voyager'
        assert codes.rig_label('Noble HOU01, Mobile - Voyager') == 'Voyager'
        assert codes.rig_code('Noble Voyager Offshore') == 'NVY'
        assert (merit_names._site_for('Noble Voyager Offshore')
                != merit_names._site_for('Noble HOU01, Mobile - Voyager'))
    finally:
        codes.reload()


# -- codes Merit publishes in its own names --------------------------------

def test_a_bracketed_code_is_read_with_the_site_it_belongs_to():
    """
    "Deepwater Luanda (DSL) - Onshore" gives the site whole, the code DSL, and
    "Deepwater Luanda" as what a certificate prints.
    """
    entry = merit_names._rigs_in_merit()['Deepwater Luanda (DSL) - Onshore']
    assert entry.code == 'DSL'
    assert entry.label == 'Deepwater Luanda'


def test_a_code_is_read_even_without_a_space_before_the_dash():
    entry = merit_names._rigs_in_merit()['Discoverer India (DID)- Offshore']
    assert entry.code == 'DID'
    assert entry.label == 'Discoverer India'


def test_sites_that_publish_no_code_are_not_invented_one():
    assert 'Deepwater Aquila' not in merit_names._rigs_in_merit()


# -- customers -------------------------------------------------------------

def test_customers_are_merits_own_accounts_without_repeats():
    assert merit_names._customer_names_in_merit() == [
        'Constellation', 'Noble', 'Transocean']


def test_a_picker_offers_what_has_a_code_and_what_merit_knows():
    offered = merit_names._known_and_merit({'Rig With A Code': 'RWC'},
                                    ['Deepwater Aquila'])
    assert offered == ['Deepwater Aquila', 'Rig With A Code']


# -- the shipped defaults --------------------------------------------------

def test_every_shipped_default_is_keyed_on_a_site_and_prints_a_rig():
    """
    Keyed on a rig rather than a site, these built a certificate number and
    then found no joints, which is the worst of both.
    """
    rigs = codes.DEFAULTS['rigs']
    assert 'Deepwater Corcovado - Offshore' in rigs
    assert 'Deepwater Corcovado' not in rigs

    corcovado = [value for name, value in rigs.items() if 'Corcovado' in name]
    assert len(corcovado) == 3
    assert all(entry['code'] == 'CVD' for entry in corcovado)
    assert all(entry['name'] == 'Deepwater Corcovado' for entry in corcovado)
