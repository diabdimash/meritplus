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
import re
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
/* Bounded, and wrapping. A joint id can be AMS-008-9TRANSDUCER-SPEED-125-
   2SCAN-WET, and nowrap on that pushes every other column off the screen. */
.ndt-table td.ndt-joint {
  font-weight: 600; border-bottom: none;
  max-width: 260px; width: 260px; overflow-wrap: anywhere;
}
.ndt-asfiled { font-weight: 400; font-size: .72rem; color: var(--text-faint);
               overflow-wrap: anywhere; }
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

/* The folder tree. Markup with one delegated handler, and opening a folder is
   a <details> the browser handles by itself: a tree that asked the server on
   every expand would be a round trip to look at a folder. */
.ndt-tree, .ndt-tree ul { list-style: none; margin: 0; padding: 0; }
.ndt-tree ul { margin-left: 15px; border-left: 1px solid var(--border); }
.ndt-tree li { margin: 0; }
.ndt-tree summary, .ndt-row-leaf {
  display: flex; align-items: center; gap: 8px; padding: 2px 6px;
  border-radius: 4px; font-size: .78rem; cursor: default;
}
.ndt-tree summary { cursor: pointer; }
.ndt-tree summary:hover, .ndt-row-leaf:hover { background: var(--surface-sunken); }
.ndt-tree summary::-webkit-details-marker { display: none; }
.ndt-tree summary::before {
  /* A drawn triangle, not a character. The glyph escape was eaten on
     the way in and became a control code, and a font missing the
     character would have failed differently but just as visibly. */
  content: ''; width: 0; height: 0; flex: none;
  border-left: 5px solid var(--text-faint);
  border-top: 4px solid transparent;
  border-bottom: 4px solid transparent;
  transition: transform .12s ease;
}
.ndt-tree details[open] > summary::before { transform: rotate(90deg); }
.ndt-row-leaf { padding-left: 21px; }
.ndt-fname { font-weight: 500; }
.ndt-fcount {
  font-size: .7rem; color: var(--text-faint); font-variant-numeric: tabular-nums;
}
/* A folder left out, and everything under it. Struck through rather than
   hidden: a folder you cannot see is one you cannot put back. */
.ndt-off > summary > .ndt-fname, .ndt-off > summary > .ndt-fcount,
.ndt-row-leaf.ndt-off > .ndt-fname, .ndt-row-leaf.ndt-off > .ndt-fcount {
  text-decoration: line-through; opacity: .45;
}
.ndt-skip {
  font: inherit; font-size: .7rem; background: none; cursor: pointer;
  border: 1px solid var(--border); border-radius: 999px; padding: 0 8px;
  color: var(--text-muted);
}
.ndt-skip:hover { border-color: var(--text-faint); }
.ndt-skip.on { border-color: #b4232a; color: #b4232a; }
.ndt-treebox { max-height: 380px; overflow: auto; padding: 4px 0; }

/* A panel that folds. The open state is restored from the server on every
   redraw, because the page rebuilds itself whenever a correction is made and
   a section somebody opened must not close under them. */
.ndt-fold { border: 1px solid var(--border); border-radius: 8px;
            background: var(--surface); }
.ndt-fold + .ndt-fold { margin-top: 12px; }
.ndt-fold > summary {
  display: flex; align-items: baseline; gap: 10px; cursor: pointer;
  padding: 11px 16px; list-style: none; border-radius: 8px;
}
.ndt-fold > summary::-webkit-details-marker { display: none; }
.ndt-fold > summary:hover { background: var(--surface-sunken); }
.ndt-fold > summary::before {
  content: ''; width: 0; height: 0; flex: none; align-self: center;
  border-left: 5px solid var(--text-faint);
  border-top: 4px solid transparent; border-bottom: 4px solid transparent;
  transition: transform .12s ease;
}
.ndt-fold[open] > summary::before { transform: rotate(90deg); }
.ndt-fold[open] > summary { border-bottom: 1px solid var(--border);
                            border-radius: 8px 8px 0 0; }
.ndt-fold-name {
  font-size: .7rem; font-weight: 640; letter-spacing: .06em;
  text-transform: uppercase; color: var(--text);
}
/* What the section says while it is shut, so it does not have to be opened
   to be understood. */
/* The spacing lives here rather than on the summary's flex gap: both spans
   are emitted in one ui.html, which wraps them in a div of its own, so they
   are one flex item and the gap never falls between them. */
.ndt-fold-note { font-size: .76rem; color: var(--text-muted);
                 margin-left: 10px; }
.ndt-fold > summary > div { display: contents; }
.ndt-fold-body { padding: 14px 16px; }

/* A sortable heading. The arrow is drawn rather than typed, and only the
   column being sorted shows one. */
.ndt-sort { cursor: pointer; user-select: none; white-space: nowrap; }
.ndt-sort:hover { color: var(--text); }
.ndt-sort .ndt-arrow {
  display: inline-block; width: 0; height: 0; margin-left: 5px;
  border-left: 3.5px solid transparent; border-right: 3.5px solid transparent;
}
.ndt-sort.up .ndt-arrow { border-bottom: 4px solid var(--text-muted); }
.ndt-sort.down .ndt-arrow { border-top: 4px solid var(--text-muted); }
.ndt-sort.on { color: var(--text); }

/* The figures across the top. A grid rather than a flex row so they line up
   in columns when they wrap, instead of drifting. */
.ndt-figures {
  display: grid; gap: 18px 26px;
  grid-template-columns: repeat(auto-fit, minmax(112px, 1fr));
}
.ndt-fig-n { font-size: 1.5rem; font-weight: 620; line-height: 1.1; }
.ndt-fig-l { font-size: .74rem; color: var(--text-muted); }
.ndt-fig-note { font-size: .7rem; color: var(--text-faint); }
.ndt-fig.done .ndt-fig-n { color: #2f7d5f; }
.ndt-fig.owed .ndt-fig-n { color: #9c6329; }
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


#: Whether the rig has to be named beside a joint number. Set once per draw
#: rather than worked out per row: it is a fact about the whole answer, not
#: about any one joint, and asking it 240 times would be asking it 240 times.
_several_rigs = False


def joints_table(matches: List, found: gather.Gathering,
                 only_unfinished: bool, on_pick,
                 order: str = 'joint', down: bool = False) -> None:
    """
    One row per joint per tube. Four rows a joint, always.

    Written as one piece of markup with a single delegated handler rather than
    as elements carrying their own. Sixty joints is two hundred and forty rows,
    and two hundred and forty NiceGUI elements each with a click handler is how
    this page would come to take a second to draw.
    """
    global _several_rigs
    _several_rigs = len({m.riser.rig for m in matches
                         if getattr(m, 'placed', False) and m.riser.rig}) > 1

    shown = in_order([m for m in matches
                      if not only_unfinished or not m.joint.complete],
                     order, down)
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
        '<div class="ndt-scroll"><table class="ndt-table"><thead><tr>'
        + _heading('Joint', 'joint', order, down)
        + '<th>Line</th>'
        + _heading('', 'state', order, down)
        + '<th>Scan file</th><th>Data export</th>'
        + _heading('Scan', 'files', order, down)
        + '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>')


def _on_merit(placed) -> str:
    """Why a joint could not be placed, said under its name."""
    if getattr(placed, 'placed', False):
        return ''
    return f'<div class="ndt-gone">{_esc(placed.how)}</div>'


def _joint_cell(placed, joint: gather.Joint, span: int = 4) -> str:
    """
    What this joint is called, written once and spanning its four rows.

    Merit's number is the heading once there is one, and what the files called
    it goes underneath. It was the other way round, which read badly in the
    case it most needed to read well: three spellings of joint AMS-114, two of
    them mistyped, merged into one joint and headed AM-114 because that was
    the first spelling seen. The heading was the typo and the truth was the
    small grey line under it.
    """
    filed = joint.id
    if len(joint.spellings) > 1:
        filed = ', '.join(sorted(joint.spellings))

    if getattr(placed, 'placed', False):
        head = placed.riser.number or joint.id
        under = ''
        # Which rig, when the answer needs it. A joint number is only unique
        # within a rig, so with several read at once "joint AMS-026" is half
        # an answer.
        if placed.riser.rig and _several_rigs:
            under = f'<div class="ndt-asfiled">{_esc(placed.riser.rig)}</div>'
        if filed.upper() != head.upper():
            under += f'<div class="ndt-asfiled">files say {_esc(filed)}</div>'
    else:
        head = joint.id
        under = _on_merit(placed)
        if len(joint.spellings) > 1:
            under += (f'<div class="ndt-asfiled">also typed '
                      f'{_esc(filed)}</div>')

    return (f'<td class="ndt-joint" rowspan="{span}">{_esc(head)}{under}</td>')


def welds_table(matches: List, order: str = 'joint',
                down: bool = False) -> None:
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
    for placed in in_order(matches, order, down):
        welds = sorted(placed.joint.welds,
                       key=lambda w: (_PLACE_ORDER.get(w.where or '', 9),
                                      w.scan_no))
        if not welds:
            # Listed anyway, saying it has none. A joint that appears in the
            # lines table and not here reads as a joint that is not in the
            # campaign, when what is true is that nobody has welded it yet --
            # and "no girth welds" is the answer somebody came for.
            rows.append(
                f'<tr class="ndt-row ndt-first">'
                f'{_joint_cell(placed, placed.joint, span=1)}'
                f'<td class="ndt-dim" colspan="4">no girth welds</td>'
                f'<td></td></tr>')
            continue
        for at, weld in enumerate(welds):
            spot = (_joint_cell(placed, placed.joint, span=len(welds))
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
        '<div class="ndt-scroll"><table class="ndt-table"><thead><tr>'
        + _heading('Joint', 'joint', order, down)
        + '<th>Weld</th><th>Component</th><th>Scan</th>'
        + _heading('', 'state', order, down)
        + '<th>Scan file</th>'
        + '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>')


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
    # How many joints have a weld at all, which is the question somebody
    # actually has. "332 girth welds" over 225 joints does not say whether
    # that is every joint welded once or forty joints welded eight times.
    out['welded'] = sum(1 for m in matches if m.joint.welds)
    out['calibrations'] = len(found.calibrations)
    out['review'] = len(found.review)
    return out


def aside_table(items: List[gather.Aside], edits, offset: int = 0,
                sizes: Optional[Dict[str, int]] = None) -> None:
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
            f'<td class="ndt-num ndt-dim">{_esc(_size(sizes, item.filename))}'
            f'</td>'
            f'<td class="ndt-dim">{_esc(item.why)}</td>'
            f'<td>{state}</td>'
            f'<td><button class="ndt-act" type="button" '
            f'data-ndt-fix="{at + offset}">put it right</button></td>'
            f'</tr>')
    ui.html(
        '<div class="ndt-scroll"><table class="ndt-table">'
        '<thead><tr><th>File</th><th>Size</th><th>Why</th>'
        '<th></th><th></th></tr></thead>'
        '<tbody>' + ''.join(rows) + '</tbody></table></div>')


#: One delegated handler for every "put it right" button on the page. The
#: index is into the list the panel was drawn from, which is safe because a
#: click can only arrive against the markup that is currently on screen.
WIRING = """
<script>
(function () {
  if (window.__ndtFix) { return; }
  window.__ndtFix = true;
  /* A section opening or closing. `toggle` does not bubble, so this listens
     in the capture phase; without that the server never hears about it and a
     redraw shuts everything somebody had opened. */
  document.addEventListener('toggle', function (e) {
    var fold = e.target;
    if (fold && fold.dataset && fold.dataset.ndtFold) {
      emitEvent('ndt_fold', {id: fold.dataset.ndtFold, open: fold.open});
    }
  }, true);

  document.addEventListener('click', function (e) {
    var sort = e.target.closest && e.target.closest('[data-ndt-sort]');
    if (sort) { emitEvent('ndt_sort', sort.dataset.ndtSort); return; }

    var hit = e.target.closest && e.target.closest('[data-ndt-fix]');
    if (hit) { emitEvent('ndt_fix', hit.dataset.ndtFix); return; }

    var skip = e.target.closest && e.target.closest('[data-ndt-skip]');
    if (skip) {
      /* Inside a <summary>, so without this the folder opens or closes as
         well as being ignored, which is two things for one click. */
      e.preventDefault();
      e.stopPropagation();
      emitEvent('ndt_skip', skip.dataset.ndtSkip);
    }
  });
})();
</script>
"""


#: Folders at or below this depth start closed. One level open is enough to
#: see the shape of a drop; a campaign opened to its joints is nine hundred
#: rows on screen before anybody has asked for one.
OPEN_TO = 1


def tree_html(root, plan) -> None:
    """
    The folders of the drop, clickable, with what leaving one out would cost.

    Markup and one delegated handler, not a widget per folder. A campaign is
    nine hundred folders and this page has already been broken once by
    building a Quasar control for each of several hundred things.

    Opening and closing is a <details>, which the browser does by itself. A
    tree that asked the server on every expand would be a round trip to look
    inside a folder, and it would lose its open folders on every redraw.
    """
    if not root.children:
        ui.label('Everything was dropped loose, with no folders.')             .classes('ndt-dim text-sm')
        return
    ui.html('<div class="ndt-treebox"><ul class="ndt-tree">'
            + ''.join(_branch(kid, plan, 0) for kid in root.children)
            + '</ul></div>')


def _branch(node, plan, depth: int) -> str:
    off = plan.off(node)
    #: Only the folder actually clicked carries the button. One inside an
    #: ignored folder is already out, and offering to put it back on its own
    #: would be offering something that cannot happen.
    itself = node.path in plan.skip
    button = ''
    if not off or itself:
        button = (f'<button class="ndt-skip{" on" if itself else ""}" '
                  f'type="button" data-ndt-skip="{_esc(node.path)}">'
                  f'{"use it" if itself else "ignore"}</button>')
    label = (f'<span class="ndt-fname">{_esc(node.name)}</span>'
             f'<span class="ndt-fcount">{node.files}</span>{button}')

    if node.leaf:
        return (f'<li><div class="ndt-row-leaf{" ndt-off" if off else ""}">'
                f'{label}</div></li>')
    return (f'<li><details{" open" if depth < OPEN_TO else ""}'
            f'{" class=ndt-off" if off else ""}>'
            f'<summary>{label}</summary><ul>'
            + ''.join(_branch(kid, plan, depth + 1) for kid in node.children)
            + '</ul></details></li>')


def _size(sizes: Optional[Dict[str, int]], path: str) -> str:
    """
    A file size a person can read at a glance, or nothing when it is unknown.

    Nothing rather than a zero: a file whose size never arrived and a file of
    no bytes are different, and the second is the one worth chasing. An empty
    scan is a scanner that was not recording.
    """
    if not sizes or path not in sizes:
        return ''
    size = sizes[path]
    if size == 0:
        return 'empty'
    for unit, step in (('GB', 1 << 30), ('MB', 1 << 20), ('KB', 1 << 10)):
        if size >= step:
            return f'{size / step:.1f} {unit}'
    return f'{size} B'


# ---------------------------------------------------------------- sorting

#: How the joints can be ordered, and what each answer means. Ordered by a
#: joint rather than by a row: a joint owns four rows in the lines table and
#: sorting them apart would take a joint to pieces.
ORDERS = {
    'joint': 'Joint',
    'rig': 'Rig',
    'state': 'How much is done',
    'files': 'Files',
}


def _natural(text: str):
    """
    Sort AMS-9 before AMS-10.

    Joint numbers are digits inside words, and compared as text 10 comes
    before 9. Split into runs, the numbers compare as numbers.
    """
    out = []
    for run in re.findall(r'\d+|\D+', str(text or '').upper()):
        out.append((1, int(run), '') if run.isdigit() else (0, 0, run))
    return out


def _key_for(order: str):
    """One joint's place in the order somebody asked for."""
    def joint(m):
        return _natural(_head_of(m))

    def rig(m):
        return (_rig_of(m), _natural(_head_of(m)))

    def state(m):
        # Finished last when ascending, because the ones with work left are
        # what the page is for. Within a state, by joint.
        return (len(m.joint.done), _natural(_head_of(m)))

    def files(m):
        return (m.joint.files, _natural(_head_of(m)))

    return {'joint': joint, 'rig': rig, 'state': state, 'files': files}         .get(order, joint)


def _head_of(m) -> str:
    """What the joint is called on screen, which is what sorting must follow."""
    if getattr(m, 'placed', False) and m.riser.number:
        return m.riser.number
    return m.joint.id


def _rig_of(m) -> str:
    return m.riser.rig if getattr(m, 'placed', False) else ''


def in_order(matches: List, order: str, down: bool) -> List:
    """The joints in the order asked for. Stable, so equal rows keep their place."""
    return sorted(matches, key=_key_for(order), reverse=bool(down))


def _heading(label: str, key: str, order: str, down: bool) -> str:
    """One sortable column heading, saying whether it is the one in force."""
    on = ' on ' + ('down' if down else 'up') if key == order else ''
    return (f'<th class="ndt-sort{on}" data-ndt-sort="{key}">{_esc(label)}'
            f'<span class="ndt-arrow"></span></th>')
