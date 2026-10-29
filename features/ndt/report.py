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

import re
from typing import Dict, List, Optional

from nicegui import ui

from features.ndt import gather, markup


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
    # What is owed, beside what is had. The page leads with the work rather
    # than the achievement: "six main tubes owed" sends somebody to do six
    # scans, where "sixty main tubes" is a number nobody acts on.
    for what in gather.OWED:
        out[f'{what}_owed'] = out['joints'] - out[what]
    out['unfinished'] = out['joints'] - out['complete']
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

    The name carries the folder under it rather than beside it. Two files
    called SCAN001.scn are told apart by where they sat and by nothing else,
    and a column wide enough for a path is a column that leaves no room for
    the reason the file is in this list.
    """
    ui.html('<div class="ndt-aside-list">'
            + ''.join(_aside_row(item, edits, at + offset, sizes)
                      for at, item in enumerate(items))
            + '</div>')


def _aside_row(item: gather.Aside, edits, at: int,
               sizes: Optional[Dict[str, int]]) -> str:
    plain = item.filename.replace(chr(92), '/')
    fixed = edits.touched(item.filename)
    said = item.why
    if fixed:
        said = ('left out by hand' if item.filename in edits.dropped
                else 'put right')
    # What the button does next is what it says. A file already corrected
    # offers the way back, because the only thing left to do to it is undo.
    act = (f'<button type="button" class="ndt-act undo" '
           f'data-ndt-undo="{at}">Undo</button>' if fixed else
           f'<button type="button" class="ndt-act" '
           f'data-ndt-fix="{at}">Put it right</button>')
    return (f'<div class="ndt-aside-row{" done" if fixed else ""}">'
            f'<div class="ndt-aside-line">'
            f'<span class="ndt-aside-what">'
            f'<span class="ndt-aside-name" title="{markup.escape(plain)}">'
            f'{markup.escape(item.shown)}</span>'
            f'<span class="ndt-aside-where">{markup.escape(item.folder)}</span>'
            f'</span>'
            f'<span class="ndt-aside-size">{markup.escape(file_size(sizes, item.filename))}'
            f'</span>'
            f'<span class="ndt-aside-why" title="{markup.escape(said)}">{markup.escape(said)}'
            f'</span>{act}</div></div>')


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
        ui.label('Everything was dropped loose, with no folders.') \
            .classes('ndt-dim text-sm')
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
                  f'type="button" data-ndt-skip="{markup.escape(node.path)}">'
                  f'{"use it" if itself else "ignore"}</button>')
    label = (f'<span class="ndt-fname">{markup.escape(node.name)}</span>'
             f'<span class="ndt-fcount">{node.files}</span>{button}')

    if node.leaf:
        return (f'<li><div class="ndt-row-leaf{" ndt-off" if off else ""}">'
                f'{label}</div></li>')
    return (f'<li><details{" open" if depth < OPEN_TO else ""}'
            f'{" class=ndt-off" if off else ""}>'
            f'<summary>{label}</summary><ul>'
            + ''.join(_branch(kid, plan, depth + 1) for kid in node.children)
            + '</ul></details></li>')


def file_size(sizes: Optional[Dict[str, int]], path: str) -> str:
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


def natural(text: str):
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
        return natural(_head_of(m))

    def rig(m):
        return (_rig_of(m), natural(_head_of(m)))

    def state(m):
        # Finished last when ascending, because the ones with work left are
        # what the page is for. Within a state, by joint.
        return (len(m.joint.done), natural(_head_of(m)))

    def files(m):
        return (m.joint.files, natural(_head_of(m)))

    return {'joint': joint, 'rig': rig, 'state': state, 'files': files} \
        .get(order, joint)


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


def skeleton_rows(how_many: int = 6) -> str:
    """
    Rows with nothing in them, at the size the real ones will be.

    Six, because that is enough to show the shape without pretending there is
    a campaign. Every cell is drawn: what the page is waiting for is as much
    the point as what it has.
    """
    bone = '<span class="ndt-bone" style="width:70px"></span>'
    row = ('<div class="ndt-jrow">'
           '<div class="ndt-jname"><span class="ndt-caret"></span>'
           '<span class="ndt-dot"></span>' + bone + '</div>'
           + '<div><span class="ndt-pair">'
             '<span class="ndt-b">S</span><span class="ndt-b">D</span>'
             '</span></div>' * 4
           + '<div class="ndt-welds">'
             '<span class="ndt-chip">BOX</span>'
             '<span class="ndt-chip">MID</span>'
             '<span class="ndt-chip">PIN</span></div>'
             '<div class="ndt-jfiles"></div></div>')
    return row * how_many
