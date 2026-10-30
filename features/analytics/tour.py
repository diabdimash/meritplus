"""
The guided tour of the Analytics Dashboard, step by step; see ui/tour.py.

Before the first read the card is a grey outline, so the parts that only
mean anything after a read -- the strip, the inventory, Merit's figures, the
fleet, a picked joint -- carry an example drawn from made-up joints with the
workspace's own markup code, or its markup written out where the workspace
builds the part from elements. Each is drawn in the card itself, in the grey
place its real part takes after a read. Two folded panels are opened by
their own buttons for their steps and shut again after: those buttons only
fold a panel open. "Merit's numbers" is not opened, because opening it
starts fetching from Merit.
"""

import html
import re
from datetime import datetime, timedelta

from ui.tour import Step

AFTER_READ = 'Appears after the first Read.'
AFTER_PICK = ('Appears once a joint is picked: click one in the rack, the '
              'table, the timeline or the work list.')

INVENTORY = '[data-tour="analytics-inventory"]'

#: Where each part stands in the card, read or not. The strip's grey copy is
#: held in a block of its own (frame._skeleton); the rest are the card's own.
JOBS_AT = '[data-tour="analytics-jobs"]'
DISCS_AT = '.ws-discs'
FLEET_AT = '.ws-fleet'
RAIL_AT = '.ws-rail-inner'

RIG = 'Northern Kestrel'

#: What the page's own scripts and the tour answer to. An example drawn among
#: the card's parts must not: a flange or a part of the large drawing would
#: pick a joint, a `data-riser` row or `data-sort` heading is caught by the
#: workspace's delegated click, and a panel button's `data-tour` is what the
#: tour itself presses to open that panel.
_HOOKS = re.compile(
    r'\s(?:onclick="[^"]*"|data-(?:riser|sort|field|name)="[^"]*"'
    r'|data-tour="analytics-(?:inventory|numbers|key|timing)")')


def _quiet(markup: str) -> str:
    """The workspace's markup without its hooks, and out of the tab order."""
    markup = _HOOKS.sub('', markup)
    return (markup.replace('<button ', '<button tabindex="-1" ')
            .replace('<input ', '<input tabindex="-1" '))


def _bare(markup: str) -> str:
    """What `common._html` puts on the page: the markup in a `ws-bare` div."""
    return f'<div class="ws-bare">{markup}</div>'


def _joints():
    """Six made-up joints on one rig, each at a different stage."""
    from features.analytics import questions, stages
    now = datetime.now()
    rows = (
        (3, 'NKE-003', 2, 120, stages.SETTLED, True),
        (7, 'NKE-007', 3, -24, stages.INSPECTION_DUE, True),
        (11, 'NKE-011', 5, 210, stages.INSPECTION_DUE, True),
        (14, 'NKE-014', 4, 38, stages.INSPECTING, True),
        (18, 'NKE-018', 2, 300, stages.CERTIFICATE_DUE, False),
        (22, 'NKE-022', 1, 95, stages.ASSESSMENT_DUE, True),
    )
    out = []
    for n, number, grade, due, stage, buoyant in rows:
        joint = questions.Joint(
            riser_id=f'tour-{n}', joint_number=number,
            serial=f'RJ-50210-{n:03d}', rig=RIG, condition=grade, state=3,
            expires=now + timedelta(days=due + 200),
            next_inspection=now + timedelta(days=due),
            inspection_type='Annual',
            last_annual=now - timedelta(days=330 - due),
            last_major=now - timedelta(days=1400 - due))
        out.append((stages.Placed(RIG, joint, stage), buoyant))
    return out


# -- the strip -----------------------------------------------------------

def _segment(key: str, count: int, quiet: bool = False) -> str:
    """One segment, as `strip._segment` builds it."""
    from features.analytics.workspace import strip
    tint = strip._job_colour(key)
    words = 'Settled, nothing owed' if quiet else strip._job_words(key)
    return (f'<div class="ws-stage{" quiet" if quiet else ""}" '
            f'style="border-top-color: '
            f'{tint if not quiet else "var(--line)"};">'
            f'<div class="ws-stage-count">{count}</div>'
            '<span class="ws-stage-name">'
            + ('' if quiet else _bare(f'<span class="ws-dot" '
                                      f'style="border-color:{tint}"></span>'))
            + f'<div class="ws-stage-label">{html.escape(words)}</div>'
            '</span></div>')


def _strip() -> str:
    """The strip as a read draws it, in place of its grey copy."""
    from features.analytics import todo
    from features.analytics.workspace import strip
    owed = ((f'{todo.RENEW}|{strip.LATE}', 3),
            (f'{todo.RENEW}|{strip.SOON}', 5),
            (f'{todo.MAJOR}|{strip.LATE}', 2),
            (f'{todo.ANNUAL}|{strip.SOON}', 9),
            (todo.ASSESS, 4), (todo.FINISH, 2))
    return _quiet('<div class="ws-strip" data-tour="analytics-strip">'
                  + ''.join(_segment(key, n) for key, n in owed)
                  + _segment(strip.NOTHING, 61, quiet=True)
                  + '</div>')


# -- the folded panels ---------------------------------------------------

def _disc_row(opened: str, chip: str = '') -> str:
    """The row of panel buttons, `opened` showing as open."""
    from features.analytics.workspace import panels
    return ('<div class="ws-disc-row">'
            + _bare(panels._disc_html('ws_inventory', 'Inventory by condition',
                                      opened == 'inventory'))
            + _bare(panels._disc_html('ws_numbers', "Merit's numbers",
                                      opened == 'numbers'))
            + _bare(panels._disc_html('ws_key', 'What the joints show', False))
            + chip + '</div>')


def _matrix() -> str:
    """The inventory open, one cell clicked, as `panels._matrix` draws it."""
    from features.analytics import questions
    from features.analytics.workspace import panels
    counts = {'Active': (88, 41, 9, 2, 1), 'Preserved': (12, 6, 0, 1, 0),
              'In Repair': (0, 2, 3, 1, 1)}
    picked = ('Active', 4)
    most = max(n for row in counts.values() for n in row)
    head = ''.join(f'<div class="ws-matrix-col">'
                   f'{questions.condition_words(g) or g}</div>'
                   for g in range(1, 6))
    rows = ''
    for state, row in counts.items():
        rows += f'<div class="ws-matrix-row">{state}</div>'
        rows += ''.join(
            _bare(panels._cell_html(grade, n, most,
                                    (state, grade) == picked))
            for grade, n in enumerate(row, start=1))
    chip = ('<span class="ws-cell-chip">'
            f'<div>{picked[0]} · '
            f'{questions.condition_words(picked[1]) or picked[1]}</div>'
            + _bare('<button class="ws-x" type="button" '
                    'aria-label="Clear">×</button>') + '</span>')
    return _quiet(
        _disc_row('inventory', chip)
        + '<div class="ws-panel"><div class="ws-panel-head">'
        '<div class="ws-panel-words">Every joint read from Merit, by state '
        'and condition</div><div class="ws-panel-hint">click the cell again '
        'to clear</div></div>'
        '<div class="ws-matrix" style="grid-template-columns: 126px '
        'repeat(5, minmax(0, 1fr));"><span></span>'
        + head + rows + '</div></div>')


def _numbers() -> str:
    """Merit's numbers open, as `panels._numbers` draws them."""
    from features.analytics import merit
    from features.analytics.workspace import panels
    said = {'assessments_new_draft': (14, 9), 'assessments_pending': (6, 6),
            'assessments_due': (23, None), 'inspections_draft': (31, 18),
            'inspections_pending': (4, 4), 'inspections_due': (17, None)}

    def row(key):
        ask = merit.BY_KEY[key]
        total, joints = said[key]
        unit = panels.UNIT.get(ask.source, 'joints')
        beside = f'on {joints} joints' if joints and unit != 'joints' else ''
        return _bare(panels._number_html(ask.words, unit, str(total), beside,
                                         True))

    groups = (('Assessments', ('assessments_new_draft', 'assessments_pending',
                               'assessments_due')),
              ('Inspections', ('inspections_draft', 'inspections_pending',
                               'inspections_due')))
    return _quiet(
        _disc_row('numbers')
        + '<div class="ws-numbers">' + ''.join(
            f'<div><div class="ws-numbers-head"><div class="ws-eyebrow">'
            f'{group}</div></div>' + ''.join(row(k) for k in keys) + '</div>'
            for group, keys in groups)
        + '</div>')


# -- the fleet -----------------------------------------------------------

def _fleet() -> str:
    """The fleet as a rack, its default view, as `fleet._fleet` draws it."""
    from features.analytics import stages
    from features.analytics.joint_icon import flange
    from features.analytics.workspace import common, fleet
    joints = _joints()
    shown = [one for one, _b in joints]
    buoyant = {one.joint.riser_id: b for one, b in joints}
    # One job owed by each joint that owes anything, as the strip counts.
    owing = {one.joint.riser_id for one in shown if one.stage in stages.OWED}
    words = fleet._fleet_words({'ws_jobs': {'tour': owing}}, shown, shown)
    shelf = ''.join(
        '<div class="ws-jt">'
        + _bare(flange(one, False, pup=not buoyant[one.joint.riser_id],
                       buoyant=buoyant[one.joint.riser_id]))
        + '</div>' for one in fleet._ordered({}, shown, datetime.now()))
    return _quiet(
        '<div class="ws-fleet-head">'
        + _bare('<h2 class="ws-h2">The fleet as a rack</h2>')
        + f'<div class="ws-fleet-count">{html.escape(words)}</div></div>'
        '<div class="ws-fleet-body"><div class="ws-shelf">'
        f'<div class="ws-shelf-head"><div class="ws-shelf-rig">{RIG}</div>'
        f'<div class="ws-shelf-note">{len(shown)} joints · '
        f'{common._owed(shown)} owe something</div></div>'
        f'<div class="ws-shelf-body">{shelf}</div></div></div>')


# -- a picked joint ------------------------------------------------------

def _picked() -> str:
    """The rail with a joint picked, as `rail._picked_joint` draws it."""
    from domain.assessment import Anomaly, Assessment
    from features.analytics import stages
    from features.analytics.joint_icon import big_svg
    from features.analytics.riser_facts import date
    from features.analytics.workspace import common, rail
    from ui import palette
    one, _b = _joints()[3]
    joint = one.joint
    rid = joint.riser_id
    # What picking it fetches from Merit -- the length, the buoyancy and the
    # newest assessment's grade per line -- made up, so the drawing has lines.
    state = {
        'proto_shapes': {rid: {'length': 75, 'buoyancy': 1}},
        'proto_assess': {rid: Assessment(id='tour-a', riser_id=rid, anomalies=[
            Anomaly('Choke Line', 3, 4), Anomaly('Kill Line', 2, 2),
            Anomaly('Mud Boost', 3, 2), Anomaly('Hydraulic Line 1', 2, 1),
            Anomaly('Hydraulic Line 2', 1, 1), Anomaly('Main Tube', 4, 3)])}}
    tint = stages.COLOURS.get(one.stage, palette.FAINT)
    badge = common._badge_html(joint.condition).replace(' ws-sm', '')
    facts = ''.join(f'<div><div class="ws-eyebrow">{label}</div>'
                    f'<div class="ws-picked-fact">{html.escape(value)}</div>'
                    '</div>' for label, value in rail._facts(state, joint))
    sheet = ''.join(
        f'<div class="ws-sheet-row"><div class="ws-sheet-k">{label}</div>'
        '<span class="ws-sheet-vs">'
        + (f'<div class="ws-sheet-note">{html.escape(note)}</div>'
           if note else '')
        + f'<div class="ws-sheet-v">{html.escape(str(value))}</div></span>'
        '</div>' for label, value, note in (
            ('Serial', joint.serial or '-', ''),
            ('Certificate', date(joint.expires), ''),
            ('Next due', date(joint.next_inspection), joint.due_words or ''),
            ('Last major', date(joint.last_major), ''),
            ('Last annual', date(joint.last_annual), '')))
    now = datetime.now()

    def record(kind, who, said, when):
        colour = (palette.CONDITION[5] if said == 'REJECTED'
                  else palette.condition(3)
                  if said in ('PENDING', 'DRAFT', 'NEW')
                  else palette.condition(1))
        return (f'<div class="ws-rec" style="border-left-color: {colour};">'
                f'<span class="ws-rec-what"><div class="ws-rec-kind">{kind}'
                f'</div><div class="ws-rec-who">{who}</div></span>'
                f'<span class="ws-rec-when"><div class="ws-rec-state" '
                f'style="color: {colour};">{said.title()}</div>'
                f'<div class="ws-rec-date">{date(when)}</div></span></div>')

    def records(title, rows):
        return ('<div class="ws-records"><div class="ws-records-head">'
                f'<div class="ws-eyebrow">{title}</div>'
                f'<div class="ws-records-n">{len(rows)}</div></div>'
                + ''.join(record(*r) for r in rows) + '</div>')

    switch = ''.join(
        f'<div style="padding: 4px 13px; cursor: pointer; '
        f'font-size: 0.72rem; font-weight: {620 if on else 500}; '
        f'background: {palette.ACCENT if on else "transparent"}; '
        f'color: {"#fff" if on else "var(--text-muted)"};">'
        f'<div>{label}</div></div>'
        for label, on in (('Worst', True), ('Box', False), ('Pin', False),
                          ('Life', False)))
    unfit = ('' if joint.fit_to_return else
             f'<div class="ws-band-unfit">'
             f'{html.escape(joint.why_unfit or "Not fit to return to service")}'
             '</div>')
    return _quiet(
        '<div class="ws-picked"><div class="ws-picked-top">'
        '<div class="ws-picked-who"><div class="ws-picked-name">'
        f'<div class="ws-picked-joint">Joint {html.escape(one.label)}</div>'
        f'{_bare(badge)}</div><div class="ws-picked-rig">{RIG}</div></div>'
        + _bare('<button class="ws-x big" type="button" '
                'aria-label="Clear selection">×</button>')
        + f'</div><div class="ws-picked-facts">{facts}</div></div>'
        f'<div class="ws-band" style="border-left-color: {tint}; '
        f'background: {tint}12;"><div class="ws-band-top">'
        + _bare(f'<span class="ws-dot big" style="border-color:{tint}">'
                '</span>')
        + f'<div class="ws-band-word" style="color: {tint};">'
        f'{html.escape(rail._stage_words(one))}</div></div>'
        f'<div class="ws-band-means">{stages.MEANS.get(one.stage, "")}</div>'
        f'{unfit}</div>'
        '<div class="ws-shape"><div class="w-full" style="display: flex; '
        'justify-content: center; padding: 10px 0 0;">'
        f'<div>{big_svg(state, one)}</div></div>'
        '<div class="nicegui-row row items-center gap-0 no-wrap" '
        'style="margin: 4px auto 2px; border: 1px solid var(--border); '
        'border-radius: 8px; overflow: hidden; width: fit-content;">'
        f'{switch}</div></div>'
        f'<div class="ws-sheet">{sheet}</div>'
        + records('Inspections', (
            ('Annual', 'J. Okafor', 'PENDING', now - timedelta(days=9)),
            ('Annual', 'M. Lindqvist', 'CONFIRMED', now - timedelta(days=372))))
        + records('Assessments', (
            ('Assessment', 'R. Haugen', 'CONFIRMED',
             now - timedelta(days=360)),)))


STEPS = (
    Step(
        title='What needs doing, and how the fleet stands',
        body='Every joint on the rigs you pick, read from Merit in one pass '
             'and placed by what it is waiting on: an inspection, an '
             'assessment, a certificate, or nothing. The strip, the filters, '
             'the timeline and the fleet narrow one another without asking '
             'Merit again.\n\n'
             'This page only reads. Nothing here writes to Merit.',
        points=('Pick the rigs and press Read',
                'See what is owed on the strip, and narrow it down',
                'Look at the fleet as a rack or a table, and pick a joint '
                'for its record',
                'Export a workbook'),
    ),
    Step(
        section='Read',
        title='Pick the rigs and read',
        target='.ws-head-right',
        body='Rigs opens a searchable list of every rig, with Select all and '
             'Clear at its foot. Read asks Merit for every joint, inspection '
             'and assessment on the rigs picked; a thin line runs along the '
             'top of the card while it waits.',
        points=('Unticking a rig already read takes it off the card at once; '
                'a newly ticked rig needs another Read',
                '"Some of this read is missing" means Merit counted more than '
                'it handed over, so every count is too low. Read again before '
                'working from it'),
    ),
    Step(
        section='Read',
        title='Export what is showing',
        target='.ws-head-right .ws-btn.quiet',
        absent=AFTER_READ,
        body='Saves an Excel workbook of the joints the card is showing: '
             'whatever the strip, the condition chips, an inventory cell, the '
             'month, a Merit figure or "Not fit to return" leave, on the rigs '
             'still ticked. Reset first for the whole fleet. It writes '
             'nothing to Merit.',
        points=('The first sheet says what it was narrowed by, the "soon" '
                'horizon and the as-at date, which the other sheets use too',
                'Sheets: What this is, Joints, Everything to do, and Not '
                'moving when any records have stalled'),
    ),
    Step(
        section='Read',
        title='Merit\'s filters',
        target='.ws-merit',
        show='.ws-link-row',
        hide='.ws-link-row',
        absent=AFTER_READ,
        body='The filters Merit\'s own dashboard sends, opened here from '
             '"Merit filters" by the read summary. They change only Merit\'s '
             'six figures, which are asked for again as soon as one moves. '
             'The strip, the rack, the table and the timeline are not '
             'narrowed by them.',
        points=('Condition 0 is "Access not permitted": the part was not '
                'reached, which is not a good grade',
                'Riser state: Merit counts everything bar Scrapped and Not '
                'in Program',
                'Empty dates mean no limit. Current assessments is off, as '
                'Merit sends it',
                'Whatever is moved off Merit\'s defaults is listed by the '
                'button, with "reset" beside it'),
    ),
    Step(
        section='What is owed',
        title='The jobs owed',
        target='[data-tour="analytics-strip"]',
        absent=AFTER_READ,
        sample=_strip,
        sample_at=JOBS_AT,
        body='One segment per kind of job, with how many joints owe it: '
             'certificates expired or expiring, inspections due (past the '
             'date) or soon (within the horizon), assessments due, unfinished '
             'records. Click a segment to keep only those joints everywhere '
             'on the card; click it again to show them all.',
        points=('A joint owing two jobs is counted under both, so the '
                'segments add up to more than the fleet',
                'A joint not fit to return is owed an inspection now, '
                'whatever its date says'),
    ),
    Step(
        section='Narrow',
        title='Narrow what is showing',
        target='.ws-filters',
        body='The chips 1 (no damage) to 5 (severe) keep only joints at that '
             'overall condition, each counting them. "Soon is within" sets '
             'how far ahead counts as due soon, 60 days to begin with: type a '
             'number and press Enter.',
        points=('Not fit to return: only joints that cannot go back to '
                'service',
                'reset clears the strip, condition, inventory cell, month, '
                'Merit figure and Not fit to return. Merit\'s filters are left '
                'alone',
                'By joint number or By urgency; Rack or Table, and in the '
                'table Split by rig'),
    ),
    Step(
        section='Panels',
        title='Inventory by condition',
        target='.ws-matrix',
        show=INVENTORY,
        hide=INVENTORY,
        absent=AFTER_READ,
        sample=_matrix,
        sample_at=DISCS_AT,
        body='Every joint on the ticked rigs, before any narrowing, counted '
             'by state and condition. The colour says how bad, the shade how '
             'many.\n\n'
             'Click a cell to keep only those joints everywhere on the card, '
             'such as every active joint at condition 4. A chip by the panel '
             'buttons names it; click the cell again, or the chip\'s \u00d7, '
             'to clear it.',
    ),
    Step(
        section='Panels',
        title='Merit\'s numbers',
        target='.ws-numbers',
        absent='Appears after a read, once "Merit\'s numbers" is opened.',
        sample=_numbers,
        sample_at=DISCS_AT,
        body='Merit\'s own six dashboard figures, as a customer sees them in '
             'Merit. They can differ from the strip, which is this page\'s '
             'own reckoning. Opening the panel starts reading the joints '
             'behind each figure from Merit.\n\n'
             'Click a figure to show its joints in the table, with a chip '
             'above the fleet naming it; click again, or the chip\'s ×, for '
             'the whole fleet.',
        points=('Draft and pending figures count records; the line beside '
                'them says how many joints those sit on',
                'A figure not fetched yet says "opening…" on the first '
                'click; click it again to see its joints',
                'A figure of 0 cannot be opened',
                'If the rigs or Merit\'s filters have changed since, a line '
                'says these are the last read\'s figures'),
    ),
    Step(
        section='Timeline',
        title='When each joint next needs something',
        target='.ws-when',
        body='A lane per rig and a column per month, eighteen months ahead, '
             'after an "overdue" column. Each pip is a joint in the month its '
             'next inspection falls due, coloured by stage, with its '
             'condition on it. Click a month heading to keep only that month, '
             'again to clear; click a pip to pick the joint.',
        points=('A crowded month shows +N; click it to open the month out',
                'Fleet as at: drag the slider or use the jumps, a year back to '
                'two ahead, and every joint is placed again as it will stand '
                'then. It asks Merit for nothing'),
    ),
    Step(
        section='The fleet',
        title='The fleet, as a rack or a table',
        target='.ws-shelf, .ws-table',
        absent=AFTER_READ,
        sample=_fleet,
        sample_at=FLEET_AT,
        body='The rack has a shelf per rig, each joint drawn as its flange '
             'seen down the bore; the table has a line per joint, sorted by '
             'any heading (a third click puts it back). Click either to pick '
             'the joint.',
        points=('Ring colour: the stage the joint is at',
                'Number in the middle: its overall condition, ? where none '
                'is known',
                'Blue collar: buoyancy. Bare means a pup joint',
                'Dashed red ring: not fit to return to service',
                '"What the joints show", above the timeline, opens the full '
                'key'),
    ),
    Step(
        section='The rail',
        title='The fleet, as filtered',
        target='.ws-summary',
        body='With no joint picked, the rail adds up whatever the filters '
             'leave: how many owe work, how many are overdue or due soon, how '
             'many are at a condition or worse (click the numeral to step '
             'it), and how many are not fit to return.',
        points=('What needs doing: the next jobs by joint, most overdue '
                'first. Click one to pick that joint; "and N more" opens them '
                'all in the table',),
    ),
    Step(
        section='The rail',
        title='One joint in full',
        target='.ws-rail-inner:has(.ws-picked)',
        absent=AFTER_PICK,
        sample=_picked,
        sample_at=RAIL_AT,
        body='The rail turns into the picked joint: its condition, rig and '
             'stage in words, its facts, the flange drawn large, and every '
             'inspection and assessment on it, newest first. The × brings '
             'the summary back.',
        points=('Worst, Box, Pin or Life under the drawing changes what each '
                'line\'s number is. Click a line to open the record behind '
                'it',
                'Click an inspection or assessment to open it; "Compare with '
                'previous" puts the earlier inspection beside it',
                'Length and buoyancy are read from Merit when the joint is '
                'picked; a grey bar means still on its way'),
    ),
    Step(
        title='That\'s the page',
        body='Pick the rigs and press Read to start.',
    ),
)
