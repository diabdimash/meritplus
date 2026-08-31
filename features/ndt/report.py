"""
What the pile turned out to be, file by file, and the means to correct it.

Sixty joints and eight hundred files is past the size where a list of joints
tells anybody anything. The two questions that remain are "which files landed
on this joint" and "which ones did not land where I expected", and both are
answered per file or not at all.

So the joints are a table of one row per joint per tube -- four rows a joint,
always four, with the missing ones written out as missing. A gap in a column is
the thing being looked for, and a table that only lists what it has cannot show
a gap. Welds are a table of their own underneath, because how many a joint has
is not fixed and mixing a variable-length list into a fixed one hides both.

Every row can be corrected. The correction goes into an Edits, the pile is read
again from the filenames, and the counts change; nothing is edited in place, so
anything done here can be undone and nothing is lost by doing it wrong.
"""

import html as html_lib
from typing import Dict, List, Optional

from nicegui import ui

from features.ndt import gather, naming

CSS = """
<style>
.ndt-table { width: 100%; border-collapse: collapse; font-size: .8rem; }
.ndt-table th {
  text-align: left; font-weight: 600; font-size: .68rem; letter-spacing: .05em;
  text-transform: uppercase; color: var(--text-muted);
  padding: 7px 10px; border-bottom: 1px solid var(--border); white-space: nowrap;
}
.ndt-table td {
  padding: 5px 10px; border-bottom: 1px solid var(--border-soft, #f0f2f4);
  vertical-align: baseline;
}
/* The joint's own cell, written once per joint rather than on every row, so
   the eye groups the four tubes without a border doing it. */
.ndt-table td.ndt-joint {
  font-weight: 600; white-space: nowrap; border-bottom: none;
}
.ndt-table tr.ndt-first td { border-top: 1px solid var(--border); }
.ndt-file { font-family: ui-monospace, "Cascadia Mono", Consolas, monospace;
            font-size: .74rem; word-break: break-all; }
.ndt-gone { color: #b4232a; font-weight: 600; }
.ndt-ok   { color: #2f7d5f; }
.ndt-dim  { color: var(--text-faint); }
.ndt-num  { text-align: right; font-variant-numeric: tabular-nums; }
.ndt-scroll { max-height: 620px; overflow: auto; }
.ndt-pill {
  display: inline-block; padding: 1px 7px; border-radius: 999px;
  font-size: .68rem; border: 1px solid var(--border);
}
.ndt-pill.on { background: #2f7d5f; border-color: #2f7d5f; color: #fff; }
.ndt-pill.off { background: #b4232a; border-color: #b4232a; color: #fff; }
.ndt-pill.part { background: #9c6329; border-color: #9c6329; color: #fff; }
.ndt-act { font-size: .72rem; color: var(--accent, #2c5f8a); cursor: pointer;
           text-decoration: underline; }
</style>
"""


def _esc(text) -> str:
    return html_lib.escape(str(text or ''))


def _cell(filename: Optional[str]) -> str:
    """
    One file, by its name, with its path where the pointer goes.

    The name because a column of PROJECT/DAY2/RHI-DODI-53731/MW.scn is a
    column of one repeated prefix; the path on hover because when a campaign
    is laid out one folder per joint, the name alone is MW.scn sixty times.
    """
    if not filename:
        return '<span class="ndt-gone">missing</span>'
    plain = filename.replace(chr(92), '/')
    leaf = plain.rpartition('/')[2]
    return (f'<span class="ndt-file" title="{_esc(plain)}">'
            f'{_esc(leaf)}</span>')


def joints_table(matches: List, found: gather.Gathering,
                 only_unfinished: bool, on_pick) -> None:
    """
    One row per joint per tube. Four rows a joint, always.

    Written as one piece of markup with a single delegated handler rather than
    as elements carrying their own. Sixty joints is two hundred and forty rows,
    and two hundred and forty NiceGUI elements each with a click handler is how
    this page would come to take a second to draw.
    """
    shown = [m for m in matches
             if not only_unfinished or not m.joint.complete]
    if not shown:
        ui.label('Nothing to show. Every joint reported here is complete.') \
            .classes('ndt-dim text-sm')
        return

    rows = []
    for placed in shown:
        joint = placed.joint
        for at, what in enumerate(gather.OWED):
            piece = joint.pieces.get(what)
            first = ' ndt-first' if at == 0 else ''
            spot = _joint_cell(placed, joint) if at == 0 else ''
            state = ('<span class="ndt-pill on">have</span>' if piece
                     and piece.complete else
                     '<span class="ndt-pill off">no</span>')
            spare = (f'<span class="ndt-dim"> +{len(piece.spares)} spare</span>'
                     if piece and piece.spares else '')
            rows.append(
                f'<tr class="ndt-row{first}">'
                f'{spot}'
                f'<td>{_esc(naming.LINES[what])}</td>'
                f'<td>{state}</td>'
                f'<td>{_cell(piece.scan if piece else None)}</td>'
                f'<td>{_cell(piece.data if piece else None)}</td>'
                f'<td class="ndt-num ndt-dim">{piece.scan_no if piece else ""}'
                f'{spare}</td>'
                f'</tr>')

    ui.html(
        '<div class="ndt-scroll"><table class="ndt-table">'
        '<thead><tr>'
        '<th>Joint</th><th>Line</th><th></th>'
        '<th>Scan file</th><th>Data export</th><th>Scan</th>'
        '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>')


def _on_merit(placed) -> str:
    """Which joint on the rig this is, or why it could not be said."""
    if getattr(placed, 'placed', False):
        return f'<div class="ndt-dim">joint {_esc(placed.riser.number)}</div>'
    return f'<div class="ndt-gone">{_esc(placed.how)}</div>'


def _joint_cell(placed, joint: gather.Joint) -> str:
    """The joint's identity, written once and spanning its four rows."""
    typed = ('<div class="ndt-dim">typed '
             + _esc(', '.join(sorted(joint.spellings))) + '</div>'
             if len(joint.spellings) > 1 else '')
    return (f'<td class="ndt-joint" rowspan="4">{_esc(joint.id)}'
            f'{_on_merit(placed)}{typed}</td>')


def welds_table(matches: List) -> None:
    """
    The girth welds, on their own and grouped by joint.

    Apart from the lines because their number is not fixed: a joint may have
    one weld or six, and how many it ought to have is not knowable from a
    filename. Mixed into the table above they would either stretch every joint
    to the length of the worst one or be truncated, and both hide something.

    Grouped by joint because ungrouped it was a list of six hundred filenames
    in filename order, which is the same information the folder already had.
    The joint is written once and spans its welds, so the question "what has
    this joint got" is answered by looking at one block.
    """
    rows = []
    for placed in matches:
        welds = sorted(placed.joint.welds,
                       key=lambda w: (_PLACE_ORDER.get(w.where or '', 9),
                                      w.scan_no))
        if not welds:
            continue
        for at, weld in enumerate(welds):
            spot = (f'<td class="ndt-joint" rowspan="{len(welds)}">'
                    f'{_esc(placed.joint.id)}{_on_merit(placed)}</td>'
                    if at == 0 else '')
            state = ('<span class="ndt-pill on">have</span>' if weld.complete
                     else '<span class="ndt-pill off">no scan</span>')
            first = ' ndt-first' if at == 0 else ''
            rows.append(
                f'<tr class="ndt-row{first}">'
                f'{spot}'
                f'<td>{_esc(weld.part)}</td>'
                f'<td class="ndt-dim">{_esc(weld.component or "unplaced")}</td>'
                f'<td class="ndt-num ndt-dim">{_esc(weld.scan_no)}</td>'
                f'<td>{state}</td>'
                f'<td>{_cell(weld.scan)}</td>'
                f'</tr>')
    if not rows:
        ui.label('No girth welds in this campaign.').classes('ndt-dim text-sm')
        return
    ui.html(
        '<div class="ndt-scroll"><table class="ndt-table">'
        '<thead><tr><th>Joint</th><th>Weld</th><th>Component</th>'
        '<th>Scan</th><th></th><th>Scan file</th>'
        '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>')


#: Along the joint, box to pin, rather than alphabetically.
_PLACE_ORDER = {'BOX': 0, 'MID': 1, 'PIN': 2}


def counts(matches: List, found: gather.Gathering) -> Dict[str, int]:
    """
    The numbers worth putting at the top, counted once here.

    Per tube rather than per joint, because "eleven kill lines outstanding"
    sends somebody to do eleven scans, while "two joints unfinished" sends
    them to find out what is unfinished about them.
    """
    out = {'joints': len(matches), 'complete': 0, 'files': 0}
    for what in gather.OWED:
        out[what] = 0
    for placed in matches:
        joint = placed.joint
        out['files'] += joint.files
        if joint.complete:
            out['complete'] += 1
        for what in gather.OWED:
            piece = joint.pieces.get(what)
            if piece and piece.complete:
                out[what] += 1
    out['welds'] = sum(len(m.joint.welds) for m in matches)
    out['calibrations'] = len(found.calibrations)
    out['review'] = len(found.review)
    return out


def aside_table(items: List[gather.Aside], edits, offset: int = 0) -> None:
    """
    The files that count towards nothing, as markup with one handler.

    This was a row of NiceGUI elements per file, each carrying two selects of
    every joint in the campaign. At sixty joints and seventy-eight set-aside
    files that is a hundred and fifty widgets and five thousand options in one
    update: the renderer stalls, the socket times out, NiceGUI reloads the page
    to recover, and the campaign somebody just dropped is gone. It appeared and
    then disappeared, which is exactly what it looked like.

    So the list is markup, which costs one element however long it is, and the
    controls for correcting a file live in a single dialog that is opened for
    one file at a time. Two selects exist on this page instead of a hundred and
    fifty.
    """
    rows = []
    for at, item in enumerate(items):
        plain = item.filename.replace(chr(92), '/')
        state = ''
        if edits.touched(item.filename):
            state = ('<span class="ndt-pill on">put right</span>'
                     if item.filename not in edits.dropped else
                     '<span class="ndt-pill">left out</span>')
        rows.append(
            f'<tr>'
            f'<td><span class="ndt-file" title="{_esc(plain)}">'
            f'{_esc(item.shown)}</span>'
            + (f'<div class="ndt-dim">{_esc(item.folder)}</div>'
               if item.folder else '')
            + f'</td>'
            f'<td class="ndt-dim">{_esc(item.why)}</td>'
            f'<td>{state}</td>'
            f'<td><button class="ndt-act" type="button" '
            f'data-ndt-fix="{at + offset}">put it right</button></td>'
            f'</tr>')
    ui.html(
        '<div class="ndt-scroll"><table class="ndt-table">'
        '<thead><tr><th>File</th><th>Why</th><th></th><th></th></tr></thead>'
        '<tbody>' + ''.join(rows) + '</tbody></table></div>')


#: One delegated handler for every "put it right" button on the page. The
#: index is into the list the panel was drawn from, which is safe because a
#: click can only arrive against the markup that is currently on screen.
WIRING = """
<script>
(function () {
  if (window.__ndtFix) { return; }
  window.__ndtFix = true;
  document.addEventListener('click', function (e) {
    var hit = e.target.closest && e.target.closest('[data-ndt-fix]');
    if (hit) { emitEvent('ndt_fix', hit.dataset.ndtFix); }
  });
})();
</script>
"""
