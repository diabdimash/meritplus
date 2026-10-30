"""
The guided tour of the NDT File Loader, step by step; see ui/tour.py.

Most of the page only exists once a campaign folder has been dropped, so
those steps carry an example drawn by the page's own row, chip and dialog
code from a made-up campaign of three joints: what the card shows is what a
drop will show.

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

_HOOKS = re.compile(r'\sdata-[\w-]+(?:="[^"]*")?(?=[\s>])')


def _example(draw):
    """
    An example, with the attributes the page's scripts look for taken off.

    The page finds its rows and buttons by their data-ndt-* attributes, and
    a made-up row in the tour card must not be one of them.
    """
    @wraps(draw)
    def drawn() -> str:
        return _HOOKS.sub('', draw())
    return drawn


def _names():
    """The made-up drop: three joints, one short a kill line, one a choke
    export, with a repeat scan, two weld scans and the odd stray file."""
    from features.ndt import gather
    out = []
    for joint in ('014', '015', '016'):
        for what in gather.OWED:
            if joint == '015' and what == 'KL':
                continue
            out.append(f'{_TOP}AMS-DAQ-{joint}-{what}.scn')
            if not (joint == '016' and what == 'CK'):
                out.append(f'{_TOP}AMS-DAQ-{joint}-{what}.csv')
    return out + [f'{_TOP}AMS-DAQ-014-MW-S2.scn',
                  f'{_TOP}AMS-DAQ-014-GW-BOX.scn',
                  f'{_TOP}AMS-DAQ-014-GW-PIN.scn',
                  f'{_TOP}AMS-DAQ-CAL1-MW.scn',
                  f'{_TOP}AMS-DAQ-TEST-MW.scn',
                  f'{_TOP}scan log.txt',
                  f'{_TOP}AMS Girth Weld Report.xlsx']


def _campaign():
    """The made-up drop read, and its joints placed on a made-up rig."""
    from features.ndt import gather, match
    found = gather.gather(_names())
    placed = [match.Match(joint=j, how='by number', riser=match.Riser(
        id=f'tour-{j.id[-3:]}', number=j.id[-3:],
        serial=f'1105360-{j.id[-3:]}', rig='Deepwater Aquila'))
        for j in found.joints]
    return found, placed


@_example
def _setup() -> str:
    from features.ndt import layout, markup, report
    names = _names() + [f'Aquila NDT/Old scans/AMS-DAQ-{n}-MW.scn'
                        for n in ('009', '010')]
    plan = layout.Plan(skip={'Aquila NDT/Old scans'})
    shapes = ''.join(
        f'<button type="button" class="ndt-shape">{markup.escape(shape)}'
        f'<span>{layout.matching(names, shape)}</span></button>'
        for shape, _times in layout.shapes(names))
    return ('<div class="ndt-sub">How joints are labelled</div>'
            '<input class="ndt-pattern" type="text" placeholder="AMS-###">'
            '<p class="ndt-found">Found in these files:</p>'
            f'<div class="ndt-shapes">{shapes}</div>'
            '<div class="ndt-sub-row" style="margin-top:12px">'
            '<span class="ndt-sub">Folders to ignore</span>'
            '<span class="ndt-sub-note">1 folder ignored</span></div>'
            '<div class="ndt-treebox"><ul class="ndt-tree">'
            + ''.join(report._branch(kid, plan, 0)
                      for kid in layout.tree(names).children)
            + '</ul></div>')


def _fig(number, label, note='', tone='') -> str:
    return (f'<div class="ndt-fig {tone}"><div class="ndt-fig-n">{number}'
            f'</div><div class="ndt-fig-l">{label}</div>'
            f'<div class="ndt-fig-note">{note}</div></div>')


@_example
def _figures() -> str:
    from features.ndt import gather, grid, report
    found, placed = _campaign()
    tally = report.counts(placed, found)
    figs = [_fig(f'{tally["complete"]} of {tally["joints"]}',
                 'joints complete', f'{tally["unfinished"]} unfinished',
                 'owed')]
    for what in gather.OWED:
        owed = tally[f'{what}_owed']
        figs.append(_fig(owed or tally[what],
                         f'{grid.HEADS[what]} owed' if owed
                         else grid.HEADS[what],
                         'scan or export' if owed else 'all in',
                         'owed' if owed else ''))
    figs.append(_fig(tally['welds'], 'girth welds',
                     f'on {tally["welded"]} joint'))
    _ok, out = found.accounted
    return (f'<div class="ndt-figures">{"".join(figs)}</div>'
            f'<div class="ndt-acct">{out} of {found.seen} files accounted '
            'for. Every one is against a joint, in the calibration list, or '
            'set aside.</div>')


@_example
def _table() -> str:
    from features.ndt import grid
    _found, placed = _campaign()
    # Narrower than the answer column, so drawn smaller to keep all six
    # columns in the card.
    return ('<div style="zoom:.8"><div class="ndt-grid">'
            + grid.heading('joint', False) + grid.rows(placed)
            + '</div></div>' + grid.LEGEND)


@_example
def _asides() -> str:
    from features.ndt import edits, report
    found, _placed = _campaign()
    sizes = {a.filename: 0 if a.filename.endswith('.txt') else 48_300_000
             for a in found.review}
    tabs = ''.join(
        f'<button class="ndt-tab{" on" if on else ""}" type="button">'
        f'{label}<span>{n}</span></button>'
        for label, n, on in (('Calibration runs', len(found.calibrations),
                              False),
                             ('Set aside', len(found.review), True)))
    rows = ''.join(report._aside_row(a, edits.Edits(), at, sizes)
                   for at, a in enumerate(found.review))
    return (f'<div class="ndt-tabs" style="padding-top:0">{tabs}</div>'
            '<div class="ndt-aside-body">'
            f'<div class="ndt-aside-list">{rows}</div></div>')


@_example
def _fix() -> str:
    from features.ndt import correcting, pieces
    found, _placed = _campaign()
    item = next(a for a in found.review if 'TEST' in a.filename)
    joints = {j.id: j.id for j in found.joints}
    return ('<div class="ndt-dlg" style="min-width:0">'
            f'<div class="ndt-dlg-file">{item.shown}</div>'
            f'<p class="ndt-dlg-said">{item.folder}</p>'
            f'<p class="ndt-dlg-said">{item.why}</p>'
            '<div class="ndt-dlg-block"><div class="ndt-sub">Which joint is '
            'it</div>' + pieces.picks(joints, 'AMS-DAQ-015', 'joint',
                                      rows=True) + '</div>'
            '<div class="ndt-dlg-block"><div class="ndt-sub">Which line is '
            'it</div>' + pieces.picks(correcting.type_choices(), 'KL',
                                      'line', word=True) + '</div>'
            '<div class="ndt-dlg-acts">'
            '<button type="button" class="ndt-top-btn">Leave it out</button>'
            '<button type="button" class="ndt-top-btn go">Read it anyway'
            '</button></div></div>')


@_example
def _filing() -> str:
    from features.ndt import filing, pagestate, tofile
    _found, placed = _campaign()
    when = datetime(2026, 2, 3)
    going = {
        '014': (filing.Candidate('tour-a', filing.MAJOR, 'confirmed', when),
                '11 files', filing.Outcome('014', 'tour-a', steps=[
                    filing.Step('saved', True)])),
        '015': (filing.Candidate('tour-b', filing.MAJOR, 'confirmed', when,
                                 already=5, already_here=5),
                '3 to send', None),
        '016': (filing.Candidate('tour-c', filing.ADHOC, 'draft', when),
                '7 files', None),
    }
    state = pagestate.Page.of(detail={'tour-a': {}, 'tour-b': {}})
    rows = [
        '<div class="ndt-file-row head"><label class="ndt-file-tick">'
        '<input type="checkbox"><span class="ndt-file-id">Joint</span>'
        '</label><span class="ndt-file-n">Files</span>'
        '<span class="ndt-file-owed">Owed</span>'
        '<span class="ndt-file-where head">Inspection</span>'
        '<span class="ndt-file-said"></span></div>']
    for one in placed:
        number = one.riser.number
        where, files, done = going[number]
        rows.append(
            f'<div class="ndt-file-row{" done" if done else ""}">'
            '<label class="ndt-file-tick"><input type="checkbox"'
            f'{"" if done else " checked"}{" disabled" if done else ""}>'
            f'<span class="ndt-dot {"done" if one.joint.complete else "part"}">'
            f'</span><span class="ndt-file-id">{number}</span></label>'
            f'<span class="ndt-file-n">{files}</span>'
            f'<span class="ndt-file-owed">{tofile._owed(one.joint)}</span>'
            + tofile._where(state, where, one.joint.id)
            + tofile._said(done) + '</div>')
    rows.append(
        '<div class="ndt-file-row"><label class="ndt-file-tick">'
        '<input type="checkbox" disabled><span class="ndt-dot part"></span>'
        '<span class="ndt-file-id">AMS-DAQ-091</span></label>'
        '<span class="ndt-file-n">4 files</span>'
        '<span class="ndt-file-owed">3 lines owed</span>'
        + tofile._where(state, None, 'AMS-DAQ-091', on_rig=False)
        + tofile._said(None) + '</div>')
    return f'<div class="ndt-aside-list">{"".join(rows)}</div>'


@_example
def _confirm() -> str:
    return ('<div class="ndt-doing flat"><span class="ndt-doing-said">'
            '2 inspections submitted, waiting to be confirmed.</span>'
            '<span class="ndt-doing-acts">'
            '<button type="button" class="ndt-top-btn">Confirm as me</button>'
            '<button type="button" class="ndt-top-btn go">Confirm as someone '
            'else</button></span></div>')


@_example
def _remove() -> str:
    from features.ndt import removal
    jobs = [{'joint': '014', 'names': ['AMS-DAQ-014-MW.scn',
                                       'AMS-DAQ-014-MW.csv',
                                       'AMS-DAQ-014-BR.scn']},
            {'joint': '016', 'names': ['AMS-DAQ-016-KL.scn']}]
    files = sum(len(one['names']) for one in jobs)
    return ('<div class="ndt-dlg" style="min-width:0">'
            '<div class="ndt-dlg-title">Remove NDT files from Merit</div>'
            f'<p class="ndt-dlg-said">{removal.remove_words(jobs, files, False)}'
            f'</p><p class="ndt-dlg-said">{removal.remove_aim(0)}</p>'
            + removal.remove_list(jobs)
            + '<div class="ndt-dlg-acts">'
            '<button type="button" class="ndt-top-btn apart">Show everything '
            'in NDT</button>'
            '<button type="button" class="ndt-top-btn">Cancel</button>'
            f'<button type="button" class="ndt-top-btn go">Remove {files} '
            'files</button></div></div>')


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
        target='[data-ndt-fold="setup"]',
        absent='Appears in the rail once files are read.',
        sample=_setup,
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
        sample=_figures,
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
        sample=_table,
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
        target='[data-ndt-fold="aside"]',
        absent='Appears once files are read, when any of them did not count '
               'towards a joint.',
        sample=_asides,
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
        sample=_filing,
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
        target='[data-ndt-send]',
        absent=AFTER_DROP,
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
        target='[data-ndt-confirmme]',
        absent='Appears once something filed or removed here is waiting to '
               'be confirmed.',
        sample=_confirm,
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
