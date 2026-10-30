"""
The guided tour of the Analytics Dashboard, step by step; see ui/tour.py.

Before the first read the card is a grey outline, so the parts that only
mean anything after a read -- the strip, the fleet, a picked joint, Merit's
figures, the inventory -- carry an example drawn with the workspace's own
classes and drawing code from made-up joints. Two folded panels are opened
by their own buttons for their steps and shut again after: those buttons
only fold a panel open. "Merit's numbers" is not opened, because opening it
starts fetching from Merit.
"""

import re
from datetime import datetime, timedelta

from ui.tour import Step

AFTER_READ = 'Appears after the first Read.'
AFTER_PICK = ('Appears once a joint is picked: click one in the rack, the '
              'table, the timeline or the work list.')

INVENTORY = '[data-tour="analytics-inventory"]'

RIG = 'Northern Kestrel'

#: A card around an example, so it has the workspace's own colours.
_CARD = '<div class="ws-card" style="box-shadow:none">'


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
            inspection_type='Annual')
        out.append((stages.Placed(RIG, joint, stage), buoyant))
    return out


def _strip() -> str:
    from features.analytics import todo
    from features.analytics.workspace import strip
    owed = ((f'{todo.RENEW}|{strip.LATE}', 3),
            (f'{todo.RENEW}|{strip.SOON}', 5),
            (f'{todo.MAJOR}|{strip.LATE}', 2),
            (f'{todo.ANNUAL}|{strip.SOON}', 9),
            (todo.ASSESS, 4), (todo.FINISH, 2))
    cells = ''.join(
        f'<div class="ws-stage" style="border-top-color:'
        f'{strip._job_colour(key)}"><div class="ws-stage-count">{n}</div>'
        f'<span class="ws-stage-name"><span class="ws-dot" style="'
        f'border-color:{strip._job_colour(key)}"></span>'
        f'<div class="ws-stage-label">{strip._job_words(key)}</div></span>'
        '</div>' for key, n in owed)
    return (_CARD + '<div class="ws-strip">' + cells
            + '<div class="ws-stage quiet" style="border-top-color:'
              'var(--line)"><div class="ws-stage-count">61</div>'
              '<span class="ws-stage-name"><div class="ws-stage-label">'
              'Settled, nothing owed</div></span></div></div></div>')


def _matrix() -> str:
    from features.analytics import questions
    from ui import palette
    counts = {'Active': (88, 41, 9, 2, 1), 'Preserved': (12, 6, 0, 1, 0),
              'In Repair': (0, 2, 3, 1, 1)}
    most = 88
    head = ''.join(f'<div class="ws-matrix-col">'
                   f'{questions.condition_words(g) or g}</div>'
                   for g in range(1, 6))
    rows = ''
    for state, row in counts.items():
        rows += f'<div class="ws-matrix-row">{state}</div>'
        for grade, n in enumerate(row, start=1):
            share = 0.16 + 0.74 * (n / most) if n else 0.0
            tint = palette.condition(grade) + f'{round(share * 255):02x}'
            on = ' on' if (state, grade) == ('Active', 3) else ''
            rows += (f'<button class="ws-cell{on}{"" if n else " empty"}" '
                     f'type="button" style="background:{tint};color:'
                     f'{"var(--ink)" if share > 0.45 else "var(--muted)"}">'
                     f'{n if n else "·"}</button>')
    return (_CARD + '<div style="padding:10px 14px 14px">'
            '<div class="ws-disc-row"><span class="ws-cell-chip">'
            f'<div>Active · {questions.condition_words(3)}</div>'
            '<button class="ws-x" type="button">×</button></span></div>'
            '<div class="ws-panel"><div class="ws-panel-head">'
            '<div class="ws-panel-words">Every joint read from Merit, by '
            'state and condition</div><div class="ws-panel-hint">click the '
            'cell again to clear</div></div>'
            '<div class="ws-matrix" style="grid-template-columns: 126px '
            'repeat(5, minmax(0, 1fr));"><span></span>'
            + head + rows + '</div></div></div></div>')


def _numbers() -> str:
    from features.analytics import merit
    from features.analytics.workspace import panels
    said = {'assessments_new_draft': (14, 9), 'assessments_pending': (6, 6),
            'assessments_due': (23, None), 'inspections_draft': (31, 18),
            'inspections_pending': (4, 4), 'inspections_due': (17, None)}

    def row(key):
        ask = merit.BY_KEY[key]
        total, joints = said[key]
        beside = f'on {joints} joints' if joints else ''
        return (f'<div class="ws-bare"><button class="ws-number" '
                f'type="button"><span class="ws-number-k">{ask.words}'
                f'<span class="ws-number-u">'
                f'{panels.UNIT.get(ask.source, "joints")}</span></span>'
                f'<span class="ws-number-v">{total}<span '
                f'class="ws-number-mine">{beside}</span><span '
                f'class="ws-number-go">›</span></span></button></div>')

    groups = (('Assessments', ('assessments_new_draft', 'assessments_pending',
                               'assessments_due')),
              ('Inspections', ('inspections_draft', 'inspections_pending',
                               'inspections_due')))
    return (_CARD + '<div style="padding:0 14px 12px">'
            '<div class="ws-numbers">' + ''.join(
                f'<div><div class="ws-numbers-head"><div class="ws-eyebrow">'
                f'{group}</div></div>' + ''.join(row(k) for k in keys)
                + '</div>' for group, keys in groups)
            + '</div></div></div>')


def _fleet() -> str:
    from features.analytics.joint_icon import flange
    from features.analytics.workspace import fleet
    joints = _joints()
    now = datetime.now()
    # Without the flange's own click: an example is looked at, not used.
    shelf = ''.join(
        '<div class="ws-jt">'
        + re.sub(r'\sonclick="[^"]*"', '',
                 flange(one, False, pup=not buoyant, buoyant=buoyant))
        + '</div>' for one, buoyant in joints)
    rows = ''.join(fleet._row_html({}, one, now) for one, _b in joints[1:5])
    return (_CARD + '<div style="padding:12px 16px">'
            '<div class="ws-shelf" style="margin-bottom:14px">'
            f'<div class="ws-shelf-head"><div class="ws-shelf-rig">{RIG}'
            '</div><div class="ws-shelf-note">6 joints · 5 owe something'
            '</div></div>'
            f'<div class="ws-shelf-body">{shelf}</div></div>'
            f'<table class="ws-table"><thead><tr>{fleet._headings({})}'
            f'</tr></thead><tbody>{rows}</tbody></table></div></div>')


def _picked() -> str:
    from features.analytics import stages
    from features.analytics.joint_icon import ring
    from features.analytics.workspace.common import _badge_html
    from features.analytics.workspace.rail import _stage_words
    from ui import palette
    one, _b = _joints()[3]
    tint = stages.COLOURS[one.stage]
    lines = {'Choke Line': 4, 'Kill Line': 2, 'Mud Boost': 3,
             'Hydraulic Line 1': 2, 'Hydraulic Line 2': 1, 'Main Tube': 3}
    body = ring(150, 75, 75, 38,
                lambda part: palette.condition(lines.get(part, 3)), True,
                palette.condition(3))
    shape = (f'<svg viewBox="-12 -12 174 174" width="128" height="128">{body}'
             f'<text x="75" y="85" text-anchor="middle" font-size="30" '
             f'font-weight="700" fill="{palette.condition(3)}">3</text></svg>')
    records = ''.join(
        f'<div class="ws-rec" style="border-left-color:{colour}">'
        f'<span class="ws-rec-what"><div class="ws-rec-kind">{kind}</div>'
        f'<div class="ws-rec-who">{who}</div></span>'
        f'<span class="ws-rec-when"><div class="ws-rec-state" style="color:'
        f'{colour}">{said}</div><div class="ws-rec-date">{when}</div></span>'
        '</div>' for kind, who, said, when, colour in (
            ('Annual', 'J. Okafor', 'Pending', '21 Oct 26',
             palette.condition(3)),
            ('Annual', 'M. Lindqvist', 'Confirmed', '14 Oct 25',
             palette.condition(1))))
    return (_CARD.replace('box-shadow:none', 'box-shadow:none;width:330px')
            + '<div class="ws-picked"><div class="ws-picked-top">'
            '<div class="ws-picked-who"><div class="ws-picked-name">'
            f'<div class="ws-picked-joint">Joint {one.label}</div>'
            f'{_badge_html(one.joint.condition)}</div>'
            f'<div class="ws-picked-rig">{RIG}</div></div>'
            '<button class="ws-x big" type="button">×</button></div></div>'
            f'<div class="ws-band" style="border-left-color:{tint};'
            f'background:{tint}12"><div class="ws-band-top"><span '
            f'class="ws-dot big" style="border-color:{tint}"></span>'
            f'<div class="ws-band-word" style="color:{tint}">'
            f'{_stage_words(one)}</div></div><div class="ws-band-means">'
            f'{stages.MEANS[one.stage]}</div></div>'
            f'<div class="ws-shape" style="display:flex;justify-content:'
            f'center;padding:8px 0">{shape}</div>'
            '<div class="ws-records" style="padding-bottom:12px">'
            '<div class="ws-records-head"><div class="ws-eyebrow">Inspections'
            '</div><div class="ws-records-n">2</div></div>'
            + records + '</div></div>')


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
        title='Export: everything read, not what is showing',
        target='.ws-head-right .ws-btn.quiet',
        absent=AFTER_READ,
        body='Saves an Excel workbook of the last Read. It writes nothing to '
             'Merit.\n\n'
             'Whatever its tooltip and the note on its first sheet say, it holds '
             'every '
             'joint on every rig in the last Read. The strip, the condition '
             'chips, the month, a Merit figure, "Not fit to return" and rigs '
             'unticked since are all ignored. Narrow it in Excel if you need '
             'part of the fleet.',
        points=('Sheets: What this is, Joints, Everything to do, and Not '
                'moving when any records have stalled',
                'Everything to do counts "soon" as 60 days, whatever the page '
                'is set to'),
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
                'reset clears the strip, condition, month, Merit figure and '
                'Not fit to return. Merit\'s filters are left alone',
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
        body='Every joint on the ticked rigs, before any narrowing, counted '
             'by state and condition. The colour says how bad, the shade how '
             'many.\n\n'
             'Clicking a cell only marks it with a chip by the panel '
             'buttons. Despite the hint over the grid, it narrows nothing: the '
             'strip, the timeline and the fleet stay as they were. Use the '
             'condition chips to narrow.',
    ),
    Step(
        section='Panels',
        title='Merit\'s numbers',
        target='.ws-numbers',
        absent='Appears after a read, once "Merit\'s numbers" is opened.',
        sample=_numbers,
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
        target='.ws-picked',
        absent=AFTER_PICK,
        sample=_picked,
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
