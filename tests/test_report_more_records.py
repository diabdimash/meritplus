"""
The records beyond risers, assessments and inspections: wells, the library,
a riser's certificate, and bolts and inserts with their inspections.

Run through gather against a fake Merit answering in the shapes the
fixtures captured, so what is proved is that a definition reaches the right
endpoint and a row comes back with the right things on it -- including the
two places Merit is awkward: a library search row says nothing of its rig
or its joint, and a riser's certificate is on the riser, one read each.
"""
import json
import pathlib

from domain.report_fields import FIELDS
from domain.reporting import Attach, Narrow, Report, cells
from features.reports import gather, page, rules, wording

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'


def fixture(name):
    return json.loads((FIXTURES / f'{name}.json').read_text(encoding='utf-8'))


class FakeMerit:
    def __init__(self):
        self.asked = []
        self.library = fixture('search_library')['libraryDocuments']
        self.bolts = fixture('search_bolts_inserts')['boltsAndInserts']
        self.bolt_inspections = fixture('search_bolts_inspections')[
            'inspections']
        riser = fixture('get_riser')
        self.riser = riser.get('riser') or riser['data']['riser']

    def risers_on_site(self, site_id, *, every_state=False):
        self.asked.append(('risers', site_id))
        rig = {'s-1': 'Tidal Action', 's-2': 'Deepwater Aquila'}[site_id]
        return [{'id': f'{site_id}-r{n}', 'jointNumber': f'J{n}',
                 'serialNumber': f'S{n}', 'site': {'name': rig}}
                for n in (1, 2)]

    def search_operations(self, site_ids, count=500, **_):
        self.asked.append(('operations', tuple(site_ids)))
        return [{'id': 'w-1', 'wellName': 'Shenandoah 4',
                 'rig': {'id': 's-1', 'name': 'Tidal Action'},
                 'latchDate': 1767225600, 'unlatchDate': 1769904000},
                {'id': 'w-2', 'wellName': 'Shenandoah 5',
                 'rig': {'id': 's-1', 'name': 'Tidal Action'},
                 'latchDate': 1772000000, 'unlatchDate': None}]

    def get_riser_info(self, riser_id):
        self.asked.append(('riser', riser_id))
        if riser_id.endswith('r2'):
            return {'id': riser_id}          # no certificate on record
        return dict(self.riser, id=riser_id)

    def search_library(self, site_ids, document_types=None, count=2000,
                       **_):
        self.asked.append(('library', tuple(site_ids)))
        return self.library if site_ids == ['s-1'] else self.library[:1]

    def search_bolt_assets(self, site_ids, count=500):
        self.asked.append(('bolts', tuple(site_ids)))
        return self.bolts

    def search_bolt_inspections(self, site_ids, asset_type=None, count=100):
        self.asked.append(('bolt_inspections', tuple(site_ids)))
        # Point the captured inspections at the captured assets.
        return [dict(row, boltInsert=dict(row['boltInsert'],
                                          id=self.bolts[0]['id']))
                for row in self.bolt_inspections]

    def get_bolt_asset(self, asset_id):
        self.asked.append(('bolt', asset_id))
        return fixture('get_bolt_insert')['boltInsert']


def run(report, sites=('s-1',)):
    merit = FakeMerit()
    rows = gather.run(merit, report, list(sites), FIELDS)
    return cells(report, rows, FIELDS), merit


# -- wells, on the riser's rig --------------------------------------------

def test_a_riser_carries_the_wells_its_rig_drilled():
    report = page.reduced(page.linked(Report(
        name='x', spine='risers', columns=('risers.joint_number',)),
        'operations'), 'operations', 'count')
    out, _ = run(report, sites=('s-1', 's-2'))
    # Tidal Action's two joints, then Deepwater Aquila's, which drilled
    # none of Tidal Action's wells.
    assert [row['Wells'] for row in out] == [2, 2, 0, 0]
    # "How many" keeps no well to name, so the columns linking added are
    # flagged rather than left to come out blank.
    assert set(rules.column_problems(report)) == {'operations.well_name',
                                                  'operations.latched'}


def test_the_latest_well_is_named_on_each_riser():
    report = page.linked(Report(name='x', spine='risers',
                                columns=('risers.joint_number',)),
                         'operations')
    out, merit = run(report)
    assert {row['Well'] for row in out} == {'Shenandoah 5'}
    assert merit.asked.count(('operations', ('s-1',))) == 1, \
        'one read for the rig, not one per joint'


# -- a riser's certificate ------------------------------------------------

def test_a_riser_carries_its_certificate_read_off_the_riser():
    report = page.linked(Report(name='x', spine='risers',
                                columns=('risers.joint_number',
                                         'certificates.type_name')),
                         'certificates')
    out, merit = run(report)
    by_joint = {row['Joint Number']: row for row in out}
    assert by_joint['J1']['Certificate Number'] == \
        '1001-CVD-009-200845782891-26-1'
    assert by_joint['J1']['Certificate Type'] == 'Merton Riser Certificate'
    assert by_joint['J2']['Certificate Number'] is None, \
        'no certificate on record, and the joint still shows'
    assert [a for a in merit.asked if a[0] == 'riser'] == \
        [('riser', 's-1-r1'), ('riser', 's-1-r2')]


def test_a_certificate_is_one_so_first_and_every_are_not_offered():
    report = page.linked(Report(name='x', spine='risers', columns=()),
                         'certificates')
    options = {o.value: o for o in rules.reduce_options(report,
                                                        'certificates')}
    assert options['latest'].label == 'the current'
    assert not options['first'].enabled and not options['all'].enabled
    assert 'the current certificate' in wording.sentence(report)


def test_certificate_reads_are_said_before_the_run():
    report = page.linked(Report(name='x', spine='risers',
                                columns=('risers.joint_number',)),
                         'certificates')
    assert "each riser's certificate" in gather.estimate(report, FIELDS,
                                                         rigs=1)


def test_an_expired_certificate_can_be_asked_for():
    report = page.linked(Report(name='x', spine='risers',
                                columns=('risers.joint_number',)),
                         'certificates')
    report = page.required(page.with_rule(
        report, rules.on_link('certificates'), None,
        Narrow('in_date', equals=False)), 'certificates', True)
    out, _ = run(report)
    assert out == [], 'the captured certificate runs to 2027'


# -- the library ----------------------------------------------------------

def test_a_library_report_says_which_rig_each_document_is_on(monkeypatch):
    monkeypatch.setattr(gather, '_rig_names',
                        lambda: {'s-1': 'Tidal Action',
                                 's-2': 'Deepwater Aquila'})
    report = page.starting('library', 'Docs')
    out, merit = run(report, sites=('s-1', 's-2'))
    assert [a for a in merit.asked if a[0] == 'library'] == \
        [('library', ('s-1',)), ('library', ('s-2',))], 'a read per rig'
    rigs = [row['Rig'] for row in out]
    assert rigs.count('Tidal Action') == 3
    assert rigs.count('Deepwater Aquila') == 1
    assert out[0]['Document Type'] == 'Riser Disposition Report'


def test_document_type_is_merits_own_list():
    values = rules.values_for(FIELDS['library.type_name'])
    assert 'Merton Riser Certificate' in {o.value for o in values}


def test_a_document_cannot_be_tied_to_a_joint_and_says_so():
    options = rules.link_options(page.starting('library', 'Docs'))
    assert options and not any(o.enabled for o in options)
    assert 'does not say which joint' in options[0].why


# -- bolts and inserts ----------------------------------------------------

def test_a_bolt_report_carries_its_inspections():
    report = page.linked(page.starting('bolts', 'Bolts'), 'bolt_inspections')
    report = page.reduced(report, 'bolt_inspections', 'count')
    out, _ = run(report)
    first = out[0]
    assert first['Bolt or Insert'] == 'Insert'
    assert first['Next Inspection Type'] == 'Major'
    assert first['Inspections'] == 2
    assert out[1]['Inspections'] == 0


def test_a_bolts_detail_is_read_only_for_a_detail_column():
    report = page.starting('bolts', 'Bolts')
    _, merit = run(report)
    assert not [a for a in merit.asked if a[0] == 'bolt']
    from dataclasses import replace
    report = replace(report, columns=report.columns + ('bolts.material',
                                                       'bolts.riser_serial'))
    out, merit = run(report)
    assert out[0]['Material'] == '4340'
    assert out[0]['Fitted To Riser'] == '4806464-1'
    assert out[0]['State'] == 'Active', 'the search row survives the merge'
    assert len([a for a in merit.asked if a[0] == 'bolt']) == 2


def test_bolt_inspections_can_be_the_rows():
    out, _ = run(page.starting('bolt_inspections', 'Bolt inspections'))
    assert [row['Inspection Type'] for row in out] == ['Major', 'Major']
    assert out[0]['Inspection Status'] == 'Confirmed'


def test_every_new_report_runs_as_it_stands():
    for spine in ('library', 'bolts', 'bolt_inspections'):
        report = page.starting(spine, 'n')
        assert not rules.run_blockers(report, 1), spine
        assert not rules.split_options(report), spine


def test_the_new_row_words_are_pluralised_as_a_person_would():
    assert wording.plural('bolt or insert') == 'bolts or inserts'
    assert wording.plural('bolt or insert inspection') == \
        'bolt or insert inspections'
    assert wording.counted(1, 'bolt or insert') == '1 bolt or insert'
    report = page.reduced(page.linked(page.starting('bolts', 'b'),
                                      'bolt_inspections'),
                          'bolt_inspections', 'count')
    assert wording.sentence(report) == \
        'One row per bolt or insert, with how many inspections.'


# -- fields only a record's detail has ------------------------------------

def test_a_riser_s_dimensions_and_service_days_come_from_its_detail():
    from dataclasses import replace
    report = page.starting('risers', 'x')
    report = replace(report, columns=('risers.joint_number', 'risers.length',
                                      'risers.wet_days',
                                      'risers.wall_thickness'))
    out, merit = run(report)
    assert out[0]['Length'] == 25 and out[0]['Wet Days'] == 97
    assert out[0]['Wall Thickness'] == 0.9375
    assert len([a for a in merit.asked if a[0] == 'riser']) == 2, \
        'one read a joint, only because a detail column was chosen'


def test_an_inspection_s_grades_come_from_its_detail():
    class Inspected(FakeMerit):
        def inspection_rows(self, site_ids, count=2000, **_):
            return [{'id': 'i-1', 'dateCreated': 1786053600,
                     'createdBy': 'D', 'confirmedBy': 'J',
                     'status': {'id': 3, 'name': 'CONFIRMED'},
                     'type': {'id': 1, 'name': 'Major'},
                     'riser': {'id': 's-1-r1', 'jointNumber': 'J1'}}]

        def get_inspection_detail(self, mark):
            self.asked.append(('inspection', mark))
            return fixture('get_inspection_full')

    from dataclasses import replace
    report = replace(page.starting('inspections', 'x'), columns=(
        'risers.joint_number', 'inspections.confirmed_by',
        'inspections.worst_grade', 'inspections.worst_parts',
        'inspections.box_worst_grade', 'inspections.pin_worst_grade',
        'inspections.parts_moderate_or_worse'))
    merit = Inspected()
    rows = gather.run(merit, report, ['s-1'], FIELDS)
    out = cells(report, rows, FIELDS)
    assert out[0]['Confirmed By'] == 'J'
    assert out[0]['Worst Grade, Whole Joint'] == 4
    assert out[0]['Where The Worst Grade Is'] == 'Box end › Choke Line'
    assert out[0]['Box End Worst Grade'] == 4
    assert out[0]['Pin End Worst Grade'] == 3, 'each end has its own'
    assert out[0]['Parts Graded 3 Or Worse, Whole Joint'] == 4
    assert out[0]['Joint Number'] == 'J1', 'the search row survives the merge'


def test_every_field_says_what_it_is():
    """The builder shows it on hover; a field without one is a guess."""
    from domain.report_fields import DAY
    quiet = [key for key, one in FIELDS.items()
             if not one.about and one not in DAY]
    assert quiet == []
