"""
The joints, one row each, with a cell per tube.

The table this replaces gave every joint four rows, one per tube. That is
honest and it does not scale: two hundred and twenty-five joints is nine
hundred rows, and the question "which joints are finished" is answered by
scrolling past everything that is.

A row is a joint. A cell is a tube, and holds two badges:

    letter   which file it is: S the scan, D the data export
    number   how many of that kind arrived, so a second scan shows as S2
    colour   green when the pair is in, amber when one half of it is,
             dashed red when neither ever came

That last is the point. A gap is what somebody is looking for, so a gap has to
be visible without reading anything, and a dashed outline in a row of solid
blocks is visible from across a desk. The number carries what the old table
said in a `+1 spare` note, in the same space.

Girth welds sit in the same row as three chips, BOX MID PIN, lit where a scan
was taken. They used to be a separate table behind a toggle, so a joint's tubes
and its welds could not be seen at once, which is how somebody signs off a
joint whose weld never arrived.

Opening a joint gives the old detail in full: every tube and every weld with
the filenames written out. Kept for the one joint being looked at rather than
paid for on all two hundred.
"""

import html as html_lib
from typing import Dict, List, Optional, Set

from features.ndt import gather, naming

#: What a tube can be. Ordered worst first, because the worst of the four is
#: what the row's dot shows.
GONE, HALF, BOTH = 'gone', 'half', 'both'

#: The three places a weld is taken, along the joint rather than alphabetical.
PLACES = ('BOX', 'MID', 'PIN')

#: Which columns can be sorted, and what the heading says.
COLUMNS = (('joint', 'Joint'),)

#: The column heading for each tube. Shorter than the tube's own name, which
#: is what the joint detail uses: a heading has to fit a column that is mostly
#: two badges wide, and "Booster" over a booster reads as well as "Mud Boost".
HEADS = {'MW': 'Main tube', 'BR': 'Booster', 'CK': 'Choke', 'KL': 'Kill'}


def _esc(text) -> str:
    return html_lib.escape(str(text or ''))


def _state_of(piece: Optional[gather.Piece]) -> str:
    if piece is None or (not piece.scan and not piece.data):
        return GONE
    return BOTH if piece.complete else HALF


def _count(piece: Optional[gather.Piece], which: str) -> int:
    """
    How many files of one kind this tube has, spares included.

    The spares are counted rather than listed because the row has no space for
    a list and because "there are two scans here" is the whole of what somebody
    needs to know before opening the joint to see which.
    """
    if piece is None:
        return 0
    here = getattr(piece, 'scan' if which == 'S' else 'data')
    same = [f for f in piece.spares
            if f.lower().endswith('.csv') == (which == 'D')]
    return (1 if here else 0) + len(same)


def _badge(piece: Optional[gather.Piece], which: str, state: str) -> str:
    got = _count(piece, which)
    missing = (which == 'S' and not (piece and piece.scan)) or \
              (which == 'D' and not (piece and piece.data))
    tone = GONE if missing else state
    return (f'<span class="ndt-b {tone}">{which}'
            f'{got if got > 1 else ("" if missing else "1")}</span>')


def _tube(joint: gather.Joint, what: str, name: str) -> str:
    """One tube: the pair of badges, in one button that says what it is."""
    piece = joint.pieces.get(what)
    state = _state_of(piece)
    said = {BOTH: 'scan and export in', HALF: 'one half owed',
            GONE: 'nothing received'}[state]
    tint = '' if state == BOTH else f' {state}'
    return (f'<div><button class="ndt-pair{tint}" type="button" '
            f'data-ndt-open="{_esc(joint.id)}" '
            f'title="{_esc(name)}: {said}">'
            + _badge(piece, 'S', state) + _badge(piece, 'D', state)
            + '</button></div>')


def _welds(joint: gather.Joint) -> str:
    taken = {w.where for w in joint.welds if w.scan}
    return ('<div class="ndt-welds">' + ''.join(
        f'<span class="ndt-chip{" on" if place in taken else ""}">{place}</span>'
        for place in PLACES) + '</div>')


def _dot(joint: gather.Joint) -> str:
    """
    How the joint stands, in one mark before its name.

    The worst of its four tubes, so a row can be read at a glance and a joint
    that is one export short does not look finished.
    """
    if joint.complete:
        return 'done'
    return 'none' if not joint.done else 'part'


def _head_of(placed, joint: gather.Joint) -> str:
    if getattr(placed, 'placed', False) and placed.riser.number:
        return placed.riser.number
    return joint.id


def _hay(placed, joint: gather.Joint) -> str:
    """
    Everything a search could ask this row about, on the row itself.

    The search runs in the browser, so what it searches has to be in the page.
    Put here rather than fetched: filtering on the server redrew the table on
    every keystroke, which destroyed the box being typed into, and a round
    trip per character to hide rows already on screen is a round trip for
    nothing.
    """
    bits = [joint.id, *joint.spellings]
    if getattr(placed, 'placed', False):
        bits += [placed.riser.number, placed.riser.serial, placed.riser.rig]
    for piece in joint.pieces.values():
        bits += [piece.scan or '', piece.data or '', *piece.spares]
    for weld in joint.welds:
        bits += [weld.scan or '', weld.data or '']
    return ' '.join(str(b) for b in bits if b).lower()


def rows(matches: List, opened: Optional[Set[str]] = None) -> str:
    """Every joint as a row, with the opened ones carrying their detail."""
    opened = opened or set()
    out = []
    for placed in matches:
        joint = placed.joint
        is_open = joint.id in opened
        out.append(
            f'<div class="ndt-jrow{" open" if is_open else ""}" '
            f'data-ndt-row="{_esc(joint.id)}" '
            f'data-done="{1 if joint.complete else 0}" '
            f'data-hay="{_esc(_hay(placed, joint))}">'
            f'<div class="ndt-jname" data-ndt-open="{_esc(joint.id)}">'
            f'<span class="ndt-caret"></span>'
            f'<span class="ndt-dot {_dot(joint)}"></span>'
            f'<span class="ndt-jid">{_esc(_head_of(placed, joint))}</span>'
            f'</div>'
            + ''.join(_tube(joint, what, naming.LINES[what])
                      for what in gather.OWED)
            + _welds(joint)
            + '</div>')
        if is_open:
            out.append(detail(placed, joint))
    return ''.join(out)


def joint_rows(matches: List) -> List[Dict]:
    """
    One row per joint: how it stands, without its filenames.

    The overview the file list cannot be. A thousand rows of paths answers
    "where did this file go" and cannot answer "how many joints are short of
    something", which is the question somebody opens the workbook with.
    """
    out = []
    for placed in matches:
        joint = placed.joint
        on_rig = getattr(placed, 'placed', False)
        short = [naming.LINES[w] for w in gather.OWED
                 if not (joint.pieces.get(w) and joint.pieces[w].complete)]
        welds = sorted({w.where for w in joint.welds if w.scan and w.where})
        out.append({
            'joint': joint.id,
            'number': placed.riser.number if on_rig else '',
            'serial': placed.riser.serial if on_rig else '',
            'rig': placed.riser.rig if on_rig else '',
            'files': joint.files,
            'state': 'complete' if joint.complete else 'unfinished',
            'owed': ', '.join(short),
            'welds': ', '.join(welds),
            'spellings': ', '.join(sorted(joint.spellings)),
        })
    return out


def file_rows(matches: List) -> List[Dict]:
    """
    Every identified joint, its files, and where each was read from.

    One row per file rather than per joint. The question somebody takes away
    from this page is "which file went where", and a joint with its files
    squeezed into one cell cannot be sorted, filtered or checked by anybody.

    The same order the page draws: the joints as shown, and within a joint
    the tubes in their own order and then the welds, so the workbook and the
    screen can be read side by side.
    """
    out = []
    for placed in matches:
        joint = placed.joint
        on_rig = getattr(placed, 'placed', False)
        head = {
            'joint': joint.id,
            'number': placed.riser.number if on_rig else '',
            'rig': placed.riser.rig if on_rig else '',
        }
        for what in gather.OWED:
            piece = joint.pieces.get(what)
            if piece is None:
                continue
            line = naming.LINES[what]
            for path in ([piece.scan] if piece.scan else []) + \
                    [f for f in piece.spares
                     if not f.lower().endswith('.csv')]:
                out.append({**head, 'line': line, 'kind': 'scan',
                            'file': _leaf(path), 'path': path})
            for path in ([piece.data] if piece.data else []) + \
                    [f for f in piece.spares if f.lower().endswith('.csv')]:
                out.append({**head, 'line': line, 'kind': 'data export',
                            'file': _leaf(path), 'path': path})
        for place in PLACES:
            for weld in [w for w in joint.welds if w.where == place]:
                for path in ([weld.scan] if weld.scan else []) + weld.spares:
                    out.append({**head, 'line': f'Girth weld {place}',
                                'kind': 'scan', 'file': _leaf(path),
                                'path': path})
        for weld in [w for w in joint.welds if w.where not in PLACES]:
            for path in ([weld.scan] if weld.scan else []) + weld.spares:
                out.append({**head, 'line': 'Girth weld, place unknown',
                            'kind': 'scan', 'file': _leaf(path),
                            'path': path})
    return out


def detail(placed, joint: gather.Joint) -> str:
    """
    One joint opened: every line once, with everything filed under it.

    A line is a row, and a row is a line. Welds were keyed by where they were
    taken and by their scan number, so a joint scanned twice at the box end
    grew two rows both called "Girth weld BOX" and somebody had to read the
    filenames to work out that they were the same place. What repeats is the
    file, not the line, so the repeats go under the one row the line has.

    The four-row table that used to be the whole page, kept for the joint
    somebody is actually looking at rather than paid for on all two hundred.
    """
    lines = []
    for what in gather.OWED:
        piece = joint.pieces.get(what)
        lines.append(_detail_row(naming.LINES[what],
                                 _scans_of(piece), _datas_of(piece)))

    # Every place, in the order they run along the joint, whether or not
    # anything was taken there. A place with nothing is the thing being
    # looked for, and a table that lists only what it has cannot show it.
    for place in PLACES:
        here = [w for w in joint.welds if w.where == place]
        lines.append(_detail_row(f'Girth weld {place}',
                                 _weld_scans(here), [], weld=True))
    loose = [w for w in joint.welds if w.where not in PLACES]
    if loose:
        lines.append(_detail_row('Girth weld, place unknown',
                                 _weld_scans(loose), [], weld=True))

    typed = ''
    if len(joint.spellings) > 1:
        typed = (f'<p class="ndt-dim" style="margin:8px 0 0;font-size:.72rem">'
                 f'The files called this joint '
                 f'{_esc(", ".join(sorted(joint.spellings)))}.</p>')

    return ('<div class="ndt-jopen"><table>'
            '<thead><tr><th>Line</th><th>Scan file</th>'
            '<th>Data export</th></tr></thead><tbody>'
            + ''.join(lines) + '</tbody></table>' + typed
            + _on_merit(placed, joint) + '</div>')


def _on_merit(placed, joint: gather.Joint) -> str:
    """
    Which Merit joint this pile is filed against, and the way to say it is
    the wrong one.

    In the opened joint, because that is where somebody is looking at what
    the files say and can see the name does not fit. The only way to move a
    joint used to be on the list of joints the roster could not place, so a
    joint placed confidently and wrongly -- the filenames said 083, Merit
    meant 109 -- had nowhere to be corrected, and its files went onto the
    wrong inspection with nothing to be done.
    """
    if getattr(placed, 'placed', False) and placed.riser is not None:
        riser = placed.riser
        who = _esc(riser.number or riser.id)
        if riser.serial:
            who += f' <span class="ndt-dim">({_esc(riser.serial)})</span>'
        said = f'On Merit joint <b>{who}</b>.'
        ask = 'Not this joint? Change it'
    else:
        said = 'Not on a chosen rig, so it has nowhere to be filed.'
        ask = 'Which joint is it?'
    return (f'<div class="ndt-jfoot"><span>{said}</span>'
            f'<button type="button" class="ndt-act" '
            f'data-ndt-riser="{_esc(joint.id)}">{ask}</button></div>')


def _scans_of(piece) -> List[str]:
    """The scan and any scan that came after it, in the order they arrived."""
    if piece is None:
        return []
    return ([piece.scan] if piece.scan else []) + \
           [f for f in piece.spares if not f.lower().endswith('.csv')]


def _datas_of(piece) -> List[str]:
    """
    The data export and its repeats.

    Split from the scans by extension rather than lumped together: a second
    .csv listed under "Scan file" is a file in the wrong column, which on a
    page whose whole job is saying what is missing is worse than saying
    nothing.
    """
    if piece is None:
        return []
    return ([piece.data] if piece.data else []) + \
           [f for f in piece.spares if f.lower().endswith('.csv')]


def _weld_scans(welds: List) -> List[str]:
    """Every file taken at one place, however many welds it was split across."""
    out = []
    for weld in welds:
        if weld.scan:
            out.append(weld.scan)
        out.extend(weld.spares)
    return out


def _detail_row(label: str, scans: List[str], datas: List[str],
                weld: bool = False) -> str:
    def cell(names: List[str], absent: str) -> str:
        if not names:
            said = 'not exported' if weld and absent == 'ndt-na' else 'none'
            return f'<span class="{absent}">{said}</span>'
        # The first is the one that counts and the rest are what else turned
        # up; they are dimmed rather than labelled, because a second scan is
        # not an error and does not need explaining, only showing.
        return ''.join(
            f'<div class="ndt-file{"" if n == 0 else " ndt-dim"}">'
            f'{_esc(_leaf(name))}</div>'
            for n, name in enumerate(names))

    return (f'<tr><td>{_esc(label)}</td>'
            f'<td>{cell(scans, "ndt-none")}</td>'
            f'<td>{cell(datas, "ndt-na" if weld else "ndt-none")}</td></tr>')


def _leaf(path: str) -> str:
    return str(path or '').replace(chr(92), '/').rpartition('/')[2]


def heading(order: str, down: bool) -> str:
    """The column headings, with the sortable ones saying so."""
    def sortable(key: str, label: str) -> str:
        on = ' on ' + ('down' if down else 'up') if key == order else ''
        return (f'<div class="ndt-sort{on}" data-ndt-sort="{key}">{label}'
                f'<span class="ndt-arrow"></span></div>')

    return ('<div class="ndt-grid-head">'
            + sortable('joint', 'Joint')
            + ''.join(f'<div>{_esc(HEADS.get(w, naming.LINES[w]))}</div>'
                      for w in gather.OWED)
            + '<div>Girth welds</div>'
            + '</div>')


LEGEND = (
    '<div class="ndt-legend">'
    '<span class="ndt-key"><i style="background:#1f6b4d"></i>'
    'scan and export in</span>'
    '<span class="ndt-key"><i style="background:#8a6100"></i>'
    'one half owed</span>'
    '<span class="ndt-key"><i style="border:1px dashed #a32b23"></i>'
    'nothing received</span>'
    '<span class="ndt-key"><i style="background:#eef2f7;'
    'border:1px solid #c9d6e6"></i>weld scan in</span>'
    '</div>')
