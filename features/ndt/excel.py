"""
The joints out to a workbook, and a campaign described by one coming back.

Both are built or opened in a worker: openpyxl over a few thousand rows is
seconds, and on the event loop those seconds are every browser standing still.
"""

import asyncio
from datetime import datetime

from nicegui import ui

from core.logger import logger
from features.ndt import answer, grid, markup, naming, rail, sheet, tomerit
from features.ndt.pagestate import Page


async def to_excel(state: Page):
    """
    Every identified joint, its files and their paths, as a workbook.

    One row per file. Two hundred and twenty-five joints is not a thing to
    work through in a browser, and "which file went where" is the question
    somebody takes away from this page and answers to somebody else.

    The rows are taken on the event loop, where the table lives, and the
    workbook is built in a worker: openpyxl over a few thousand files is
    seconds, and on the loop those seconds are every browser on the server
    standing still. A coroutine, so NiceGUI keeps it in the page's slot and
    the download reaches this browser after the wait.
    """
    # An empty table exports too, and that is the point of it: the workbook
    # with nothing in it is the template for filling one in by hand. A button
    # that only works once you already have the answer is no use to somebody
    # who is trying to describe a campaign they cannot drop.
    shown = answer.shown_joints(state)
    rows = grid.file_rows(shown)
    joints = grid.joint_rows(shown)
    rigs = sorted({r['rig'] for r in joints if r['rig']})
    when = datetime.now().strftime('%Y-%m-%d_%H%M')
    try:
        blob = await asyncio.to_thread(
            sheet.write, rows, campaign=', '.join(rigs), joints=joints)
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f'Could not write the workbook: {exc}')
        tomerit.say(state, f'Could not write the workbook: {exc}', bad=True)
        return
    if rows:
        ui.download(blob, f'ndt-joints-{when}.xlsx')
        tomerit.say(state, f'{len(rows)} file{"" if len(rows) == 1 else "s"} '
                           f'exported across {len(joints)} joint'
                           f'{"" if len(joints) == 1 else "s"}.')
        return
    ui.download(blob, 'ndt-template.xlsx')
    tomerit.say(state, 'Template exported. Put one path per row in the Path column '
                       'of the Files sheet, leave the rest blank, and bring it back '
                       'through "From a spreadsheet".')


async def from_excel(state: Page, said):
    """
    A campaign described by a workbook rather than by a folder.

    The alternative to dropping the folder: the module only ever reads names,
    so a list of names is a complete description of a campaign as far as the
    reading, sorting and counting go. The paths go through exactly the path a
    drop takes, so nothing downstream knows or cares which it was.

    It arrives base64 over the socket rather than through the upload route. A
    list of names is a few hundred kilobytes, and that route is for scans on
    their way to Merit and should go on taking only those.

    Opened in a worker, as the export is written in one: openpyxl loading a
    workbook is the same seconds either way round.
    """
    if not isinstance(said, dict):
        return
    import base64
    raw = str(said.get('data') or '')
    if not raw:
        return
    try:
        blob = base64.b64decode(raw.split(',', 1)[-1])
    except Exception as exc:                                  # noqa: BLE001
        tomerit.say(state, f'That file could not be read: {exc}', bad=True)
        return
    got = await asyncio.to_thread(sheet.read, blob)
    if not got.ok:
        tomerit.say(state, got.trouble, bad=True)
        return
    state.work.from_sheet = True
    rail.take(state, got.files)
    fixed = _sheet_corrections(state, got)
    told = (f'{got.count} path{"" if got.count == 1 else "s"} read from '
            f'{markup.escape(str(said.get("name") or "the workbook"))}.')
    if fixed:
        told += (f' {fixed} disagreed with the filename and were taken as '
                 f'corrections.')
    if got.blank:
        told += (f' {got.blank} row{"" if got.blank == 1 else "s"} had no '
                 'path and were skipped.')
    if got.odd_lines:
        told += (' Not understood as lines: '
                 + ', '.join(got.odd_lines[:3]) + '.')
    tomerit.say(state, told + ' These can be sorted and corrected, but filing to '
                              'Merit needs the folder dropped: a workbook holds the '
                              'names and not the files.')


def _sheet_corrections(state: Page, got) -> int:
    """
    Take the joint and line columns as corrections, where they disagree.

    Only where they disagree. A workbook exported and brought straight back
    carries the parser's own answer in those columns, and recording that as a
    correction would fill the corrections list with two hundred decisions
    nobody made. So each is read against what the path itself says, and only
    the differences are kept.

    This is the bulk version of the put-it-right dialog, which is the whole
    reason those two columns are read at all while the rest are not: which
    joint and which line a file belongs to is a person's judgement, and doing
    two hundred of them in a spreadsheet beats two hundred dialogs. What
    stays unread is Merit's answers and this page's arithmetic, because a
    number typed over those would be a fact invented in Excel.
    """
    fixes = state.work.edits
    plan = state.work.plan
    made = 0
    for path, told in (got.said or {}).items():
        was = naming.read(path, joint_depth=plan.joint_depth,
                          shape=plan.joint_shape or None)
        want_joint = str(told.get('joint') or '')
        if want_joint and want_joint != (was.joint or ''):
            fixes.joint[path] = want_joint
            made += 1
        line = sheet.as_line(told.get('line'))
        if line is None:
            continue
        what, where = line
        if what and what != (was.what or ''):
            fixes.what[path] = what
            made += 1
        if where and where != (was.where or ''):
            fixes.where[path] = where
            made += 1
    if made:
        answer.rematch(state)
    return made
