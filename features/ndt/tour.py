"""
The guided tour of the NDT File Loader, step by step; see ui/tour.py.

Most of the page only exists once a campaign folder has been dropped, so
those steps carry an example, drawn by the page's own markup code from a
made-up campaign of four joints, and drawn in the page itself, where the
real part will be: the answer column as a drop leaves it, in place of the
empty one, and the reading settings under "The files", where they appear.
Each step lights its own part of the example. The two forms that only ever
open in a window are shown in the card.

The drop target names a second selector after a comma. The browser lights
the first of them that is on screen, so once the target has stood down
after a drop the step lights the whole "The files" card.
"""

import re
from datetime import datetime
from functools import wraps

from ui.tour import Step

AFTER_DROP = 'Appears once a campaign folder has been dropped and read.'

#: Where the made-up campaign sits, as a crew would leave it.
_TOP = 'Aquila NDT/Nights/'
#: A folder of an older campaign, dropped with it and ignored.
_OLD = 'Aquila NDT/Old scans'

#: Where the examples are drawn: the answer column, and just after the
#: rail's "The files" card, which is where the reading settings appear.
ANSWER = '[data-tour="ndt-answer"]'
FILES = '[data-tour="ndt-files"]'

#: Every data-* attribute but the tour's own. The page's scripts find their
#: rows, boxes and folds by these -- the filter counts [data-ndt-row], a fold
#: opening reports itself by data-ndt-fold -- and a made-up row must not be
#: one of them. data-tour stays: it is what each step lights.
_HOOKS = re.compile(r'\sdata-(?!tour=)[\w-]+(?:="[^"]*")?(?=[\s>])')
#: What a keyboard could otherwise reach inside the example.
_FOCUS = re.compile(r'<(button|input|select|summary)\b')


def _example(draw):
    """An example, with the page's hooks taken off and nothing focusable."""
    @wraps(draw)
    def drawn() -> str:
        return _FOCUS.sub(r'<\1 tabindex="-1"', _HOOKS.sub('', draw()))
    return drawn


def _html(content: str) -> str:
    """What `ui.html` draws: its markup inside a div of its own."""
    return f'<div>{content}</div>'


def _hint(text: str) -> str:
    """What `ui.controls.hint` draws."""
    from features.ndt import markup
    return f'<div class="form-hint">{markup.escape(text)}</div>'


def _names():
    """The made-up drop: four joints, one short a kill line, one a choke
    export, one the rig does not have, with a repeat scan, two weld scans,
    the odd stray file and a folder of old scans."""
    from features.ndt import gather
    out = []
    for joint in ('014', '015', '016'):
        for what in gather.OWED:
            if joint == '015' and what == 'KL':
                continue
            out.append(f'{_TOP}AMS-DAQ-{joint}-{what}.scn')
            if not (joint == '016' and what == 'CK'):
                out.append(f'{_TOP}AMS-DAQ-{joint}-{what}.csv')
    return out + [f'{_TOP}AMS-DAQ-091-MW.scn',
                  f'{_TOP}AMS-DAQ-091-MW.csv',
                  f'{_TOP}AMS-DAQ-014-MW-S2.scn',
                  f'{_TOP}AMS-DAQ-014-GW-BOX.scn',
                  f'{_TOP}AMS-DAQ-014-GW-PIN.scn',
                  f'{_TOP}AMS-DAQ-CAL1-MW.scn',
                  f'{_TOP}AMS-DAQ-TEST-MW.scn',
                  f'{_TOP}scan log.txt',
                  f'{_TOP}AMS Girth Weld Report.xlsx'] + [
        f'{_OLD}/AMS-DAQ-{n}-MW.scn' for n in ('009', '010')]


def _plan():
    from features.ndt import layout
    return layout.Plan(skip={_OLD})


def _campaign():
    """
    The made-up drop read, and its joints placed on a made-up rig: three of
    them, and 091 said not to be on it the way the matching says so.
    """
    from features.ndt import gather, match
    found = gather.gather(_names(), None, _plan())
    out = []
    for j in found.joints:
        number = j.id[-3:]
        if number == '091':
            looked = ' or '.join(list(match._endings(j.id))[:3])
            out.append(match.Match(
                joint=j, how=f'no joint on this rig answers to {looked}'))
            continue
        out.append(match.Match(joint=j, how='joint number', riser=match.Riser(
            id=f'tour-{number}', number=number,
            serial=f'1105360-{number}', rig='Deepwater Aquila')))
    return found, out


def _fold(key: str, name: str, note: str, body: str, step: str = '',
          flush: bool = False) -> str:
    """What `pieces.fold` draws, open, named for the tour and nothing else."""
    from features.ndt import markup
    return (f'<details class="ndt-fold w-full" data-tour="ndt-{key}" open>'
            '<summary>'
            + (_html(f'<span class="ndt-step">{markup.escape(step)}</span>')
               if step else '')
            + _html(f'<span class="ndt-fold-name">{markup.escape(name)}'
                    '</span>')
            + _html(f'<span class="ndt-fold-note">{markup.escape(note)}'
                    '</span>')
            + '</summary>'
            f'<div class="ndt-fold-body{" flush" if flush else ""}">{body}'
            '</div></details>')


def _select(label: str) -> str:
    """A shut Quasar select, outlined and dense, as `ui.select` draws one."""
    from features.ndt import markup
    return ('<label class="q-field row no-wrap items-start q-field--outlined '
            'q-select q-field--auto-height q-select--without-input '
            'q-select--without-chips q-select--single q-field--float '
            'q-field--dense" style="min-width: 168px">'
            '<div class="q-field__inner relative-position col self-stretch">'
            '<div class="q-field__control relative-position row no-wrap">'
            '<div class="q-field__control-container col relative-position '
            'row no-wrap q-anchor--skip"><div class="q-field__native row '
            f'items-center"><span>{markup.escape(label)}</span></div></div>'
            '<div class="q-field__append q-field__marginal row no-wrap '
            'items-center q-anchor--skip"><i class="q-icon notranslate '
            'material-icons q-select__dropdown-icon" aria-hidden="true">'
            'arrow_drop_down</i></div></div></div></label>')


@_example
def _setup() -> str:
    """The "How to read them" fold, as `reading.draw_setup` draws it."""
    from features.ndt import layout, markup, pagestate, reading, report
    names, plan = _names(), _plan()
    found = layout.survey(layout.keep(names, plan))
    skipped = len(plan.skip)
    levels = []
    for level in found.levels:
        role = plan.roles.get(level.depth, '')
        guess = ('<div class="text-xs" style="color: #2f7d5f;">looks like '
                 'the joints</div>'
                 if found.joint_depth == level.depth and not role else '')
        levels.append(
            '<div class="form-row w-full">'
            f'<div class="form-label">Level {level.depth + 1}</div>'
            '<div class="nicegui-column gap-1 w-full min-w-0">'
            '<div style="display: flex; gap: 12px; align-items: center; '
            'flex-wrap: wrap; width: 100%;">'
            + _select(layout.ROLES.get(role, role))
            + f'<div class="text-xs ndt-dim">{level.count} folder'
              f'{"" if level.count == 1 else "s"}: '
              f'{markup.escape(level.sample)}</div>'
            + guess + '</div></div></div>')
    named = [d for d, r in plan.roles.items() if r in layout.READ_FROM]
    body = (
        _html(reading.LABELLED)
        + _html(reading.pattern_html(plan.joint_shape))
        + _html(reading.FOUND)
        + _html(reading.shapes_html(names, layout.shapes(names),
                                    plan.joint_shape))
        + _hint(reading.SHAPE_HINT)
        + '<div class="ndt-block">'
        + _html(reading.sub_row(
            'Folders to ignore',
            f'{skipped} folder{"" if skipped == 1 else "s"} ignored'))
        + _html('<div class="ndt-treebox"><ul class="ndt-tree">'
                + ''.join(report._branch(kid, plan, 0)
                          for kid in layout.tree(names).children)
                + '</ul></div>')
        + _hint(reading.IGNORE_HINT)
        + _html('<button type="button" class="ndt-shape">Use them all '
                'again</button>')
        + '</div><div class="ndt-block">'
        + _html(reading.sub_row('What the levels are', f'{len(named)} named'))
        + ''.join(levels)
        + _hint(reading.LEVELS_HINT)
        + '</div>')
    note = reading.setup_note(pagestate.Page.of(plan=plan))
    return _fold('setup', 'How to read them', note, body, step='3')


#: When the made-up inspections were raised.
_WHEN = datetime(2026, 2, 3)


def _filing(found, every) -> str:
    """
    The "File to Merit" panel after Merit was asked and 014 was filed: one
    joint filed and waiting to be confirmed, two ticked to go, one that
    cannot go anywhere.
    """
    from features.ndt import filing, pagestate, report, tofile, tomerit
    reports = [a.filename for a in found.weld_reports]
    rows = sorted(every, key=lambda m: report.natural(tofile.shown_as(m)))
    by = {m.joint.id[-3:]: m for m in every}

    def plan(number, held=()):
        return filing.to_file(by[number].joint, f'tour-{number}', reports,
                              list(held))

    # 014 went up and was read again since, so all of it is on there; 015
    # was filed once before, by name three of its files are there already.
    on_014 = [n for _p, n in plan('014').files]
    on_015 = [n for _p, n in plan('015').files][:3] + ['AMS-DAQ-015-CK.wld',
                                                       'old log.txt']
    going = {
        '014': (filing.Candidate('tour-014', filing.MAJOR, 'confirmed', _WHEN,
                                 already=len(on_014),
                                 already_here=len(on_014)),
                plan('014', on_014),
                filing.Outcome('014', 'tour-014',
                               steps=[filing.Step('saved', True)])),
        '015': (filing.Candidate('tour-015', filing.MAJOR, 'confirmed', _WHEN,
                                 already=5, already_here=5),
                plan('015', on_015), None),
        '016': (filing.Candidate('tour-016', filing.ADHOC, 'draft', _WHEN),
                None, None),
    }
    ticked = {'015', '016'}
    read = pagestate.Page.of(detail={c.id: {} for c, _p, _d in
                                     going.values()})
    lines = [tofile.head_row(True, True)]
    for one in rows:
        number = one.joint.id[-3:]
        where, ready, done = going.get(number, (None, None, None))
        lines.append(tofile.file_row(
            one, number in ticked, done, where is None,
            tofile.files_cell(one.joint, ready),
            tofile._where(read, where, one.joint.id, one.placed)))
    found_note = (f'{len(going)} inspections found. {len(going)} of '
                  f'{len(every)} joints have somewhere to go.')
    return (
        '<div class="panel w-full" style="min-width: 0" '
        'data-tour="ndt-tomerit">'
        + _html(tomerit.head_html(f'1 of {len(every)} filed', ''))
        + '<div style="padding: 12px 16px 0">'
        + _html(tomerit.when_html('latest')) + _hint(found_note) + '</div>'
        # The run line is left out: hidden until a run, and the run writes
        # into the first one it finds.
        + '<div style="padding: 12px 16px 16px">'
        + _html(tomerit.occupied_html([by['015'].joint.id]))
        + _html(f'<div class="ndt-aside-list">{"".join(lines)}</div>')
        + _html(tomerit.confirm_html(1))
        + '</div></div>')


@_example
def _answer() -> str:
    """
    The answer column as the made-up drop leaves it: the figures, the joints
    (014 opened), the girth weld report, what did not count (on its "Set
    aside" tab) and the filing panel, each drawn as `answer.draw` draws it.
    """
    from features.ndt import answer, asides, edits, report, table, welds
    found, every = _campaign()
    names = _names()
    tally = report.counts(every, found)

    figures = (
        '<div class="panel w-full" style="overflow: hidden" '
        'data-tour="ndt-figures"><div class="ndt-figures">'
        + ''.join(_html(one) for one in answer.figures(tally)) + '</div>'
        + _html(answer.accounted(found, len(names))) + '</div>')

    ordered = report.in_order(every, 'joint', False)
    joints = (
        '<div class="panel w-full" style="min-width: 0" '
        'data-tour="ndt-joints">'
        + _html(table.head_html(len(every), len(every), '', False))
        + '<div style="min-width: 0">'
        + _html(table.grid_html(ordered, 'joint', False, {'AMS-DAQ-014'}))
        + '</div></div>')

    reports = found.weld_reports
    welded = sum(1 for m in every if m.joint.welds)
    weld = (
        '<div class="panel w-full" style="min-width: 0">'
        + _html(welds.head_html(reports, welded, len(every)))
        + '<div style="padding: 12px 16px 16px">'
        + _html(welds.rows_html(reports)) + '</div></div>')

    lost = [m for m in every if not m.placed]
    piles = {'lost': lost, 'cal': found.calibrations, 'aside': found.review}
    sizes = {a.filename: 0 if a.filename.endswith('.txt') else 48_300_000
             for a in found.review}
    tabs = ''.join(_html(asides.tab_html(key, label, len(piles[key]),
                                         key == 'aside'))
                   for key, label in asides.TABS if piles[key])
    rows = ''.join(report._aside_row(a, edits.Edits(), at + len(piles['cal']),
                                     sizes)
                   for at, a in enumerate(found.review))
    aside = _fold(
        'aside', 'Did not count',
        asides.aside_note(sum(len(v) for v in piles.values()), 0),
        f'<div class="ndt-tabs">{tabs}</div>'
        '<div class="ndt-aside-body">' + _html(asides.said_html('aside'))
        + _html(f'<div class="ndt-aside-list">{rows}</div>') + '</div>',
        flush=True)

    # The column's own layout, kept so the panels stand apart as they do on
    # the page: the example is one item of the real column, not five.
    return ('<div class="ndt-answer">' + figures + joints + weld + aside
            + _filing(found, every) + '</div>')


@_example
def _fix() -> str:
    """The "put it right" window, as `correcting.show_fix` draws it."""
    from features.ndt import correcting, markup, pieces
    found, _every = _campaign()
    item = next(a for a in found.review if 'TEST' in a.filename)
    joints = {j.id: j.id for j in found.joints}
    # Drawn in the card, so the window's own least width is let go.
    return ('<div class="ndt-dlg" style="min-width:0"><div>'
            f'<div class="ndt-dlg-file">{markup.escape(item.shown)}</div>'
            f'<p class="ndt-dlg-said">{markup.escape(item.folder)}</p>'
            f'<p class="ndt-dlg-said">{markup.escape(item.why)}</p>'
            '<div class="ndt-dlg-block"><div class="ndt-sub">Which joint is '
            'it</div>' + pieces.picks(joints, 'AMS-DAQ-015', 'joint',
                                      rows=True) + '</div>'
            '<div class="ndt-dlg-block"><div class="ndt-sub">Which line is '
            'it</div>' + pieces.picks(correcting.type_choices(), 'KL',
                                      'line', word=True) + '</div>'
            '<div class="ndt-dlg-acts">'
            '<button type="button" class="ndt-top-btn">Leave it out</button>'
            '<button type="button" class="ndt-top-btn go">Read it anyway'
            '</button></div></div></div>')


@_example
def _remove() -> str:
    """The removal window over what this session filed: 014's files."""
    from features.ndt import filing, removal
    found, every = _campaign()
    j014 = next(m.joint for m in every if m.joint.id.endswith('014'))
    jobs = [{'joint': '014', 'names': [n for _p, n in filing.to_file(
        j014, '', [a.filename for a in found.weld_reports]).files]}]
    files = sum(len(one['names']) for one in jobs)
    # Drawn in the card, so the window's own least width is let go.
    return ('<div class="ndt-dlg" style="min-width:0"><div>'
            '<div class="ndt-dlg-title">Remove NDT files from Merit</div>'
            f'<p class="ndt-dlg-said">{removal.remove_words(jobs, files, False)}'
            f'</p><p class="ndt-dlg-said">{removal.remove_aim(2)}</p>'
            + removal.remove_list(jobs)
            + '<div class="ndt-dlg-acts">'
            '<button type="button" class="ndt-top-btn apart">Show everything '
            'in NDT</button>'
            '<button type="button" class="ndt-top-btn">Cancel</button>'
            f'<button type="button" class="ndt-top-btn go">Remove {files} '
            'files</button></div></div></div>')


STEPS = (
    Step(
        title='Sort an NDT campaign onto its joints',
        body='Reads the names of a campaign\'s scan files, sorts each onto '
             'the riser joint and tube it belongs to, shows which joints are '
             'finished, and files the scans onto those joints\' inspections '
             'in Merit.\n\n'
             'Reading, sorting, correcting and exporting never write to '
             'Merit. Only Send, Remove and Confirm do, each when you press '
             'it.',
        points=('Choose the rigs the campaign was run on',
                'Drop the campaign folder',
                'Check the joints, and put right anything read wrongly',
                'Tick the joints, send them to Merit, and confirm'),
    ),
    Step(
        section='Which rigs',
        title='Choose the rigs',
        target='[data-tour="ndt-rigs"]',
        body='Type to find a rig and click it; the × on its chip takes it '
             'off. Every joint Merit holds on these rigs is read, in every '
             'state, and the filenames are matched against them.',
        points=('Without a rig the files are still read and counted, but '
                'nothing is matched to Merit and nothing can be filed',),
    ),
    Step(
        section='The files',
        title='Drop the campaign folder',
        target='.ndt-drop, [data-tour="ndt-files"]',
        body='Drag the whole folder here, subfolders and all, or use "Choose '
             'a folder". Only the names and sizes are read; nothing is '
             'uploaded until you send.',
        points=('Several drops add up, and a file already read is not '
                'counted twice',
                'Check the file count and size against the folder: a '
                'half-copied campaign shows up here first',
                '"From a spreadsheet" reads a workbook from this page, or the '
                'empty "Excel template", one path per row. A workbook holds '
                'names, not files: it can be checked and corrected, but '
                'filing to Merit needs the folder dropped',
                'The browser holds the dropped files until the tab closes. '
                'After a reload, drop the folder again before sending',
                '"Start again" forgets the files and every correction'),
    ),
    Step(
        section='Reading the names',
        title='Name files so they read',
        body='The filename is read, not the folder. Name each scan '
             'CLIENT-RIG-JOINT-LINE, like AMS-DAQ-014-MW.scn (.scn or '
             '.wld), and its data export the same with .csv. A tube only '
             'counts once both are in.',
        points=('Lines: MW main tube, BR booster (Mud Boost in Merit), CK '
                'choke, KL kill',
                'Girth welds: GW and where, like AMS-DAQ-014-GW-BOX.scn, with '
                'BOX, MID or PIN',
                'A repeat scan adds S2, S3 and so on',
                'CAL marks a calibration run, TEST or ELEM a practice scan. '
                'Both are kept and never counted',
                'Put "Girth Weld Report" in the report\'s name, so it is '
                'found and filed on every welded joint'),
    ),
    Step(
        section='How to read them',
        title='When names are read wrongly',
        target='[data-tour="ndt-setup"]',
        absent='Appears in the rail once files are read.',
        sample=_setup,
        sample_at=FILES,
        sample_how='after',
        body='Every setting here has a working default, and what is set is '
             'written on its heading. Change them only when the joints come '
             'out wrong.',
        points=('Label pattern: type one like AMS-### (# digits, * letters '
                'or digits) and press Enter, or click one found in the drop. '
                'Only that label is then looked for, and files without it are '
                'set aside',
                'Folders to ignore: "ignore" leaves out everything under that '
                'folder. The number is how many files that is',
                'What the levels are: say which folder level is the joint or '
                'the scan type, for names that do not say'),
    ),
    Step(
        section='The joints',
        title='What is owed',
        target='[data-tour="ndt-figures"]',
        absent=AFTER_DROP,
        sample=_answer,
        sample_at=ANSWER,
        body='The campaign\'s counts, leading with the work left: how many '
             'joints are complete, and how many still owe each tube.',
        points=('Girth welds are counted but never owed: how many a joint '
                'needs cannot be told from names',
                'The line underneath checks that every file came out '
                'somewhere. If it says files went missing, do not trust the '
                'counts'),
    ),
    Step(
        section='The joints',
        title='Every joint, tube by tube',
        target='[data-tour="ndt-joints"]',
        absent=AFTER_DROP,
        sample=_answer,
        sample_at=ANSWER,
        body='One row per joint, one cell per tube. S is the scan and D the '
             'data export; S2 means two scans arrived. Green is both in, '
             'amber one half owed, dashed red nothing received. BOX, MID and '
             'PIN light where a girth weld was scanned.',
        points=('Click a joint to open it: every tube and weld with its '
                'filenames, repeats dimmed under the one that counts',
                'With a rig chosen a joint shows its Merit number, and files '
                'spelling it two ways become one row',
                'Find a joint by number, serial or any part of a filename. '
                '"Only unfinished" hides the complete ones',
                '"To Excel" writes what the table shows: one sheet of files, '
                'one of joints and what each owes'),
    ),
    Step(
        section='Corrections',
        title='What did not count',
        target='[data-tour="ndt-aside"]',
        absent='Appears once files are read, when any of them did not count '
               'towards a joint.',
        sample=_answer,
        sample_at=ANSWER,
        body='Every file that counted towards nothing is kept here with the '
             'reason, under a tab for each kind.',
        points=('Not on this rig: joints no chosen rig has, or a number '
                'several Merit joints share. "Which joint is it?" places one; '
                '"Not a joint" sets its files aside',
                'Calibration runs: kept, never counted',
                'Set aside: files nothing could read, each saying why. '
                '"empty" is a file of no bytes'),
    ),
    Step(
        section='Corrections',
        title='Put it right',
        target='[data-ndt-fix]',
        absent='Appears beside each file under Set aside and Calibration '
               'runs.',
        sample=_fix,
        body='Choose which joint and which line the file is, then "Read it '
             'anyway"; or "Leave it out". With nothing chosen, "Read it '
             'anyway" reads it as its name says, for a file set aside over a '
             'word like TEST.',
        points=('A joint matched to the wrong Merit joint: click its number '
                'in the table and choose the right one. "Clear" goes back to '
                'matching by name',
                'Corrections never change the files. "Undo" on one, or "Undo '
                'all", puts the counts back',
                'Under the table, the girth weld report slot: "Not it" takes '
                'a file off, "Choose a file" picks one'),
    ),
    Step(
        section='File to Merit',
        title='Where each joint goes',
        target='[data-tour="ndt-tomerit"]',
        absent=AFTER_DROP,
        sample=_answer,
        sample_at=ANSWER,
        body='The only part of the page that writes to Merit. Each joint is '
             'offered its latest major inspection, or its latest ad hoc when '
             'it has no major: only those two kinds take NDT files. Click the '
             'inspection to see what each one holds and choose another.',
        points=('"NDT empty", "not checked", or how many files its NDT '
                'section already holds',
                '"3 to send": the inspection already holds the rest by name, '
                'and they are left alone',
                '"no major or ad hoc inspection" and "not on a chosen rig" '
                'cannot be sent',
                '"Between dates" looks within two dates instead; press "Find '
                'inspections" once both are set',
                'Unfinished joints can be filed; what they owe is on the row'),
    ),
    Step(
        section='File to Merit',
        title='Tick and send',
        target='[data-tour="ndt-send"]',
        absent=AFTER_DROP,
        sample=_answer,
        sample_at=ANSWER,
        body='Tick the joints (the box in the heading ticks every one that '
             'can go) and press "Send ticked joints". For each joint its '
             'files are uploaded, then the inspection is saved with them in '
             'the main tube\'s NDT section and submitted for confirming.',
        points=('An inspection is saved only once all of that joint\'s files '
                'got there',
                'The girth weld report goes on every joint sent that has a '
                'girth weld',
                'A warning names joints going onto inspections that already '
                'hold NDT files',
                '"Stop" stops after the current file. What went up stays on '
                'Merit, and the joints not reached stay ticked to send again',
                'Each row then says "filed, waiting to be confirmed" or '
                'Merit\'s reason for refusing'),
    ),
    Step(
        section='File to Merit',
        title='Confirm what was filed',
        target='[data-tour="ndt-confirm"]',
        absent='Appears once something filed or removed here is waiting to '
               'be confirmed.',
        sample=_answer,
        sample_at=ANSWER,
        body='Filed inspections wait for a second person to confirm them. '
             '"Confirm as me" confirms under your own sign-in, for when you '
             'are the approver. "Confirm as someone else" asks for the '
             'approver\'s Merit email and password.',
        points=('"Confirm as someone else" refuses the account that filed '
                'the scans: the approver has to be another person',
                'The approver\'s sign-in is used once and not stored'),
    ),
    Step(
        section='File to Merit',
        title='Remove NDT files',
        target='[data-ndt-takeoff]',
        absent=AFTER_DROP,
        sample=_remove,
        body='Takes NDT files back off the inspections. It lists every file '
             'it would remove first, and does nothing until you press '
             '"Remove".',
        points=('At first only what this session filed. "Show everything in '
                'NDT" widens it to every file there, whoever put it there',
                'Aimed at the ticked joints, or every joint when none is '
                'ticked',
                'Each inspection is submitted again and needs confirming '
                'again',
                'The files are deleted from Merit. It cannot be undone'),
    ),
    Step(
        title='That\'s the page',
        body='Choose a rig and drop the campaign folder to start. Files and '
             'corrections are kept for this browser session.',
    ),
)
