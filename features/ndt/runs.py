"""
A run of uploads, as the browser works through it.

The browser is handed every ticked joint at once and sends the files itself;
this writes each joint's record as its files land, moves the bar, and says
how the run ended.
"""

import asyncio
import json
import time

from nicegui import ui

from core.logger import logger
from features.ndt import answer, carry, filing, tofile, tomerit
from features.ndt.pagestate import Page


def send_ticked(state: Page):
    """
    Open a door for every ticked joint, and hand the browser the lot.

    All of them up front rather than one at a time. A run used to cost a
    round trip through this server between every joint before the next byte
    moved, and worse, it depended on this server reaching the browser to
    start each one: if that call did not land the queue stopped, with the bar
    showing a joint that would never begin and nothing saying so.

    A run holds paths and no bytes, so a hundred of them open at once is a
    few hundred bytes. The browser works through the plan; each joint's
    record is written here as its "done" arrives, while the next joint's
    files are already going up.
    """
    waiting = tofile.to_send(state)
    if not waiting:
        tomerit.say(state, 'Nothing is ticked that has somewhere to go.', bad=True)
        return

    plan = []
    for placed in waiting:
        run = tofile.open_run(state, placed)
        if run is None:
            continue
        # Named as the row names it: the Merit number where the joint is on
        # a rig, the gathered id where it is not. The run line said
        # NOB-VAK-DDS2-083 while the row above it said 109, and somebody
        # reading both had to work out they were the same joint.
        plan.append({'token': run.token, 'joint': tofile.shown_as(placed),
                     'paths': run.wanted})
    if not plan:
        tomerit.say(state, 'Nothing is ticked that has any files to send.', bad=True)
        return

    state.work.busy = 'send'
    state.work.result = ''
    state.work.stopping = False
    files = sum(len(one['paths']) for one in plan)
    state.work.running = {
        'at': 0,
        'said': f'Starting: {len(plan)} joint'
                f'{"" if len(plan) == 1 else "s"}, {files} files'}
    answer.draw(state)
    ui.run_javascript(f'window.ndtFileAll({json.dumps(plan)})')


def stop_run(state: Page):
    """
    Stop after the file in flight.

    The browser has already been told and breaks at the next one; this is so
    the page says what is happening rather than looking as though the button
    did nothing while the last file finishes.
    """
    if not state.work.busy:
        return
    state.work.stopping = True
    running = state.work.running or {}
    running['said'] = 'Stopping after the file that is going now...'
    state.work.running = running
    _run_bar(state)


def run_stopped(state: Page, said):
    """The browser stopped where it was told to."""
    asyncio.create_task(finish_run(state, said, stopped=True))


def run_all(state: Page, said):
    """The browser worked through the whole plan."""
    asyncio.create_task(finish_run(state, said, stopped=False))


async def finish_run(state: Page, said, stopped: bool):
    """
    The end of a run: once the files are up and the records are written.

    Two ends, and the browser only knows the first. It says "all done" the
    instant its last byte lands, and the last joint's record is still being
    written here for some seconds after -- four calls to Merit. Drawn at
    the browser's word, the panel came from an empty filed pile: it said
    "Nothing was sent", left the joint ticked, and showed the inspection
    as it was before the run. The row patch that followed was the only
    thing saying otherwise, and a patch is not a page.

    So this waits for the writes, and says so while it does.
    """
    if not isinstance(said, dict):
        said = {}
    pending = [t for t in (state.work.writing or set()) if not t.done()]
    if pending:
        running = state.work.running or {}
        running['at'] = 100
        running['said'] = (
            f'Files are up. Writing the last inspection record'
            f'{"" if len(pending) == 1 else "s"}...')
        state.work.running = running
        tomerit.draw_filing(state)
        await asyncio.gather(*pending, return_exceptions=True)

    state.work.busy = ''
    state.work.running = None
    state.work.stopping = False
    if stopped:
        joints = int(said.get('joints') or 0)
        files = int(said.get('files') or 0)
        state.work.file_note = (
            f'Stopped after {joints} joint{"" if joints == 1 else "s"} and '
            f'{files} file{"" if files == 1 else "s"}. What went up is on '
            'Merit; the joints not reached are still ticked, so sending '
            'again carries on from here.')
    else:
        state.work.file_note = run_over(state)
    answer.draw(state)
    # The inspections just written to were dropped from the read pile, being
    # no longer what we last read. Read again, so the rows say what is on
    # them now rather than what was on them before the run.
    tomerit.read_them(state)


def run_over(state: Page) -> str:
    done = state.work.filed or {}
    good = sum(1 for o in done.values() if o.ok)
    bad = len(done) - good
    if not done:
        return 'Nothing was sent.'
    said = (f'{good} joint{"" if good == 1 else "s"} filed and submitted')
    if bad:
        said += f', {bad} did not go. Each row says what stopped it.'
    else:
        said += '. They are waiting for a second person to confirm them.'
    return said


def run_on(state: Page, said):
    """
    Where the run has got to. The bar moves; the page is not rebuilt.

    Counted over the whole run rather than the joint in hand, because "four
    of eight" says nothing about a campaign of nine hundred files, and the
    question somebody watching this asks is how long it has left.
    """
    if not isinstance(said, dict) or not state.work.busy:
        return
    done, whole = int(said.get('done') or 0), int(said.get('whole') or 1)
    # Not on every file. Nine hundred files is nine hundred messages down a
    # connection already carrying the files themselves, to move a bar a
    # tenth of a percent. Four times a second is more than anybody reads,
    # and the last one always goes so the bar ends where it should.
    now = time.monotonic()
    if done < whole and now - float(state.work.bar_at or 0) < 0.25:
        return
    state.work.bar_at = now
    running = state.work.running or {}
    # By weight where the browser could weigh it. Files counted equally makes
    # a bar that sits still through a 250 MB scan and then jumps a third.
    running['at'] = int(said.get('at') if said.get('at') is not None
                        else done / max(whole, 1) * 100)
    if state.work.stopping:
        running['said'] = 'Stopping after the file that is going now...'
    else:
        rate = str(said.get('rate') or '')
        mb = said.get('mb')
        running['said'] = (
            f'{said.get("joint", "")} '
            f'(joint {said.get("jointAt", "?")} of {said.get("joints", "?")})'
            f' - {done} of {whole} files'
            + (f', {mb} MB' if mb else '')
            + (f' at {rate} MB/s' if rate else ''))
    state.work.running = running
    _run_bar(state)


def _run_bar(state: Page):
    """
    Move the bar in place rather than redrawing the page.

    A campaign is seventy gigabytes and this fires once per file. Rebuilding
    the answer column that often would make the upload the fastest thing on
    screen.
    """
    running = state.work.running or {}
    try:
        ui.run_javascript(
            'var r = document.querySelector(".ndt-run");'
            'if (r) {'
            f'  r.hidden = {"false" if running else "true"};'
            f'  r.firstElementChild.textContent = '
            f'{json.dumps(running.get("said", ""))};'
            f'  r.querySelector("i").style.width = "{running.get("at", 0)}%";'
            '}')
    except Exception:                                         # noqa: BLE001
        pass


def run_done(state: Page, said):
    """
    One joint's files are all on Merit. Write its record.

    Nothing here starts the next joint: the browser is already sending it.
    This writes the record for the one that finished, alongside.
    """
    if not isinstance(said, dict):
        return
    token = str(said.get('token') or '')
    if not token:
        return

    async def go():
        done = await tofile.write_record(state, token)
        # This row, not the list. Redrawing the filing panel sends fifty
        # three kilobytes of markup, and doing that once a joint put a
        # megabyte down the same socket the uploads are saturating: the
        # heartbeat missed and the browser called the connection lost. A row
        # is a hundred bytes.
        patch_row(state, getattr(done, 'joint_id', ''), done)

    # Kept, so the end of the run can wait for it. The browser says "all
    # done" the instant its last byte lands, which is seconds before this
    # has written the record: the panel drew itself from an empty filed
    # pile and said "Nothing was sent" over a joint that was, at that
    # moment, being filed.
    task = asyncio.create_task(go())
    writing = state.work.writing
    writing.add(task)
    task.add_done_callback(writing.discard)


def patch_row(state: Page, joint_id: str, done):
    """
    Say what happened to one joint, without redrawing anything around it.

    The whole panel is rebuilt once, when the run is over. While it is going
    the only thing that has changed is one row, and the connection is busy
    carrying the files.
    """
    if not joint_id or done is None:
        return
    if done.ok:
        said, tone = 'filed, waiting to be confirmed', 'ok'
    else:
        bad = done.failed_at
        said = (bad.said if bad else '') or (bad.what if bad else 'failed')
        tone = 'bad'
    try:
        # The row is found by walking the attribute rather than by building a
        # selector around the id: a joint id comes off somebody else's disk
        # and can hold a quote, and a selector it breaks is a patch that
        # silently does nothing.
        ui.run_javascript(
            f'var id = {json.dumps(joint_id)};'
            f'var said = {json.dumps(said)};'
            'var row = null;'
            'document.querySelectorAll("[data-ndt-frow]").forEach('
            '  function (r) { if (r.dataset.ndtFrow === id) { row = r; } });'
            'if (row) {'
            '  row.classList.add("done");'
            '  var box = row.querySelector("input");'
            '  if (box) { box.checked = false; box.disabled = true; }'
            '  var cell = row.querySelector(".ndt-file-said");'
            '  if (cell) {'
            '    cell.textContent = said;'
            '    cell.title = said;'
            f'    cell.className = "ndt-file-said {tone}";'
            '  }'
            '}')
    except Exception as exc:                                  # noqa: BLE001
        # Not fatal -- the panel is redrawn whole when the run ends -- but
        # not silent either. Swallowed, a patch that never landed looked
        # exactly like a joint that was never filed.
        logger.warning(f'Could not patch the row for {joint_id}: {exc}')


def run_failed(state: Page, said):
    """
    A file did not get there, so nothing is written for this joint.

    The browser has already moved on to the next one: a hundred joints should
    not go unfiled because one had a file somebody had moved. This records
    what stopped it, against the joint it stopped on.
    """
    if not isinstance(said, dict):
        return
    token = str(said.get('token') or '')
    run = carry.carrier.get(token)
    if run is None:
        return
    out = filing.Outcome(
        joint_id=run.joint_id, inspection_id=run.inspection_id,
        steps=[filing.Step('send the files', False,
                           str(said.get('said') or 'The upload stopped.'))])
    state.work.filed[run.joint_id] = out
    carry.carrier.close(token)
    patch_row(state, run.joint_id, out)
