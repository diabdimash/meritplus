"""
Step four: the panel that files to Merit.

The one section that writes; everything above it reads. What is decided here
-- which inspection, what is on it, what can be sent -- is in tofile.py; this
draws it, asks Merit when it should, and reads what the inspections hold in
the background.
"""

import asyncio

from nicegui import ui

from features.ndt import answer, confirming, filing, markup, pieces, tofile
from features.ndt.pagestate import Page
from ui.controls import hint


def to_merit(state: Page):
    """
    The one section that writes. Everything above it reads.

    Its own panel rather than a fold, because a fold says "reference" and
    this is the last thing somebody does. Nothing in it happens without being
    asked for: no joint is filed because it looked ready.
    """
    busy = state.work.busy or ''
    with ui.element('div').classes('panel w-full').style('min-width: 0') \
            .props('data-tour=ndt-tomerit'):
        ui.html(head_html(tofile.note(state), busy))

        with ui.element('div').style('padding: 12px 16px 0'):
            _when_fields(state)
            if busy == 'inspections':
                ui.html('<div class="ndt-busy"><span class="ndt-spinner">'
                        '</span><span>Asking Merit which inspections these '
                        'can go on...</span></div>')
            elif busy == 'removing':
                # No bytes move, but three calls an inspection over seventy of
                # them is a long quiet minute, and a removal is not something
                # to leave somebody wondering about.
                ui.html('<div class="ndt-busy"><span class="ndt-spinner">'
                        '</span><span>Taking files off the inspections and '
                        'submitting them again...</span></div>')
            else:
                hint(state.work.file_note or FILE_NOTE)

        running = state.work.running or {}
        ui.html(
            f'<div class="ndt-run"{"" if running else " hidden"}>'
            '<span>' + markup.escape(running.get('said', ''))
            + '</span><span class="ndt-run-bar"><i style="width:'
            + str(running.get('at', 0)) + '%"></i></span>'
            '<button type="button" class="ndt-run-stop" data-ndt-stop>'
            'Stop</button></div>')

        # Its own element, because a run redraws this and nothing else. It
        # used to redraw the page between joints: the whole answer column,
        # figures, two hundred grid rows and every aside list, once per joint
        # while an upload was in flight. That is what put the page into
        # "waiting for reconnection" for the length of a campaign.
        state.file_body = ui.element('div').style('padding: 12px 16px 16px')
        with state.file_body:
            unread_note(state)
            _occupied_note(state)
            _filing_body(state)


#: What the panel says under its heading until Merit has been asked.
FILE_NOTE = ('Only ad hoc and major inspections take NDT files. Tick the '
             'joints to file, and send them.')


def head_html(note: str, busy: str) -> str:
    """The panel's heading: what it holds, and the three things it does."""
    off = ' disabled' if busy else ''
    return ('<div class="ndt-panel-head">'
            '<span class="ndt-panel-name">File to Merit</span>'
            f'<span class="ndt-panel-note">{markup.escape(note)}</span>'
            '<span class="ndt-panel-acts">'
            f'<button type="button" class="ndt-only" data-ndt-look-insp{off}>'
            + ('Looking...' if busy == 'inspections'
               else 'Find inspections') + '</button>'
            f'<button type="button" class="ndt-only" data-ndt-takeoff{off}>'
            'Remove NDT files</button>'
            '<button type="button" class="ndt-top-btn go" data-ndt-send '
            f'data-tour="ndt-send"{off}>'
            + ('Sending...' if busy == 'send' else 'Send ticked joints')
            + '</button>'
            '</span></div>')


def unread_note(state: Page):
    """
    How far the background reading has got, while it is still going.

    The search does not say what an inspection holds; only reading the record
    does, one at a time. So it is read without being asked for, in the
    background, and this says so rather than leaving the rows saying "not
    checked" with nothing explaining why or for how long.
    """
    left = len(tofile.still_to_read(state))
    if not left:
        return
    if state.work.reading:
        whole = len(tofile.headed_for(state))
        ui.html('<div class="ndt-busy" style="margin-bottom:12px">'
                '<span class="ndt-spinner"></span><span>Reading what is '
                f'already on these inspections... {whole - left} of {whole}'
                '</span></div>')
        return
    # "Could not be read" was wrong: this counts the ones nobody has read,
    # and a read that fails is remembered as read so the loop does not come
    # back to it for ever. The two are different, and the wrong one sent
    # somebody looking for a fault in Merit.
    ui.html('<div class="ndt-warn quiet">'
            f'{left} of the inspections these are headed for '
            f'{"has" if left == 1 else "have"} not been read yet, so what is '
            'in their NDT sections is not known. Open one to look.</div>')


def _occupied_note(state: Page):
    """
    Which of the ticked joints are headed somewhere that already holds scans.

    Before the run rather than after it. Adding to an inspection that already
    has NDT files is sometimes exactly right, a second campaign or an export
    arriving a week after its scan, and sometimes the same campaign going up
    twice. It is not blocked, because only the person filing knows which; it
    is said, because afterwards nothing says it at all.
    """
    over = tofile.already_filed(state)
    if not over or state.work.busy:
        return
    ui.html(occupied_html(over))


def occupied_html(over) -> str:
    return ('<div class="ndt-warn">'
            f'<b>{len(over)} of the ticked joints</b> are going onto an '
            'inspection whose NDT section already holds files: '
            f'{markup.escape(", ".join(over[:4]))}'
            + (' and others' if len(over) > 4 else '')
            + '. Only what is not there yet goes up: a file with the same '
            'name as one already on the inspection is left alone. That is '
            'also how a forgotten girth weld report is added on its own.'
            '</div>')


def _filing_body(state: Page):
    ui.html('<div class="ndt-aside-list">' + tofile.rows_html(state)
            + '</div>')
    _confirm_row(state)


def draw_filing(state: Page):
    """
    Redraw the filing list alone.

    Everything else on the page is unchanged by a joint going up, and
    rebuilding it all between joints is what made the socket time out.
    """
    body = state.file_body
    if not pieces.alive(body):
        # Nothing to refresh yet, or nothing to refresh into: a body that
        # was never made, or one whose page has gone. Not a reason to draw
        # the whole page either way.
        return
    tofile.forget_suggestions(state)
    body.clear()
    with body:
        _filing_body(state)


def _when_fields(state: Page):
    """
    Which inspections to look at: the recent ones, or a window somebody types.

    Two dates for a campaign filed the week it was run is work nobody should
    have to do, and a year of inspections is a list nobody can read. So the
    common answer is a button and the uncommon one is still there.
    """
    ui.html(when_html(state.work.window or 'latest', state.work.date_from,
                      state.work.date_to))


def when_html(which: str, date_from: str = '', date_to: str = '') -> str:
    return (
        '<div class="ndt-when">'
        f'<button type="button" class="ndt-shape'
        f'{" on" if which != "range" else ""}" '
        f'data-ndt-when="latest">Latest major or ad hoc</button>'
        f'<button type="button" class="ndt-shape{" on" if which == "range" else ""}" '
        f'data-ndt-when="range">Between dates</button>'
        + ('<input type="date" data-ndt-from '
           f'value="{markup.escape(date_from or "")}" '
           'aria-label="From">'
           '<input type="date" data-ndt-to '
           f'value="{markup.escape(date_to or "")}" aria-label="To">'
           if which == 'range' else '')
        + '</div>')


def _confirm_row(state: Page):
    """
    What is written and waiting to be confirmed, and the two ways to do it.

    Two, because the second-person rule is a rule about the record and not
    about who is sitting at the machine. Usually the approver signs in here;
    sometimes the approver is the person already signed in, and a tool that
    cannot say so sends them to Merit to do by hand what this could do.

    The buttons are markup in one row with the words, rather than a paragraph
    and a button that happen to be near each other. Emitted separately they
    were each wrapped in a div of their own, so the margin meant to push them
    right had nothing to push and they sat wherever they fell.
    """
    waiting = tofile.awaiting(state)
    if not waiting:
        # Nothing left to confirm is worth saying out loud when something was
        # confirmed a moment ago. Silence there reads as the buttons having
        # vanished rather than as the work being over.
        over = tofile.confirmed(state)
        if over:
            ui.html('<div class="ndt-doing flat"><span class="ndt-doing-said">'
                    f'{len(over)} inspection{"" if len(over) == 1 else "s"} '
                    'confirmed. Nothing is left waiting.</span></div>')
        result_line(state)
        return
    ui.html(confirm_html(len(waiting), state.work.busy == 'confirm'))
    result_line(state)


def confirm_html(waiting: int, busy: bool = False) -> str:
    off = ' disabled' if busy else ''
    return (
        '<div class="ndt-doing" data-tour="ndt-confirm">'
        f'<span class="ndt-doing-said">{waiting} inspection'
        f'{"" if waiting == 1 else "s"} submitted, waiting to be '
        'confirmed.</span>'
        '<span class="ndt-doing-acts">'
        f'<button type="button" class="ndt-top-btn" data-ndt-confirmme'
        f'{off}>Confirm as me</button>'
        f'<button type="button" class="ndt-top-btn go" data-ndt-approve'
        f'{off}>Confirm as someone else</button>'
        '</span></div>')


def result_line(state: Page):
    """
    What just happened, said where the thing that did it is.

    A result that appears only in a heading somewhere above is a result
    nobody sees, and "it worked" is exactly the thing somebody is standing
    there waiting to be told.
    """
    said = state.work.result or ''
    if state.work.busy == 'confirm':
        ui.html('<div class="ndt-result busy">Confirming with Merit...</div>')
        return
    if not said:
        return
    ui.html(f'<div class="ndt-result{" bad" if state.work.result_bad else ""}">'
            f'{markup.escape(said)}</div>')


def look_for_inspections(state: Page, again: bool = True,
                         quiet: bool = False):
    """
    Ask Merit what this campaign could be filed against.

    Asked without being told to, once there is a rig and a drop. The button
    was the only way to run it, so a page that had everything it needed sat
    saying no inspections until somebody found the button and pressed it,
    which reads as an answer rather than as a question nobody asked.
    """
    if state.work.busy == 'inspections':
        return
    if not again and (state.work.inspections or state.work.asked_merit):
        return
    state.work.asked_merit = True
    state.work.busy = 'inspections'
    # `quiet` when the caller is a draw already in progress. Drawing again
    # from inside a draw re-enters it, and on the first one the panel this
    # would refresh does not exist yet, so it fell back to redrawing the
    # whole page from halfway through drawing the whole page. The draw that
    # is running renders the busy state anyway, having just been told.
    if not quiet:
        draw_filing(state)

    async def go():
        try:
            await tofile.look_for_inspections(state)
        finally:
            state.work.busy = ''
        answer.draw(state)
        # Now that there are candidates, find out what is on them. Nobody
        # asked, and nobody should have to: it is part of deciding what to
        # tick, and a check that waits to be asked for is a check somebody
        # does after they have decided.
        read_them(state)

    asyncio.create_task(go())


def dates(state: Page, said):
    """The typed window, remembered without drawing anything."""
    if not isinstance(said, dict):
        return
    state.work.date_from = str(said.get('from') or '')
    state.work.date_to = str(said.get('to') or '')


#: How many inspections to read at once. Merit takes one per request and a
#: rig can be two hundred joints; a handful at a time keeps the page moving
#: without turning somebody else's API into the thing that falls over.
AT_A_TIME = 8


def say(state: Page, words: str, bad: bool = False):
    """Put a word about what just happened where it can be seen."""
    state.work.result, state.work.result_bad = words, bad
    answer.draw(state)


def read_them(state: Page, only: str = '', quiet: bool = False):
    """
    Read what is on these inspections, without being asked to.

    In the background and a handful at a time, updating the rows as each
    handful lands, so the answer arrives while somebody is still deciding
    what to tick rather than after they have decided.

    Guarded against starting twice: a draw happens for all sorts of reasons
    and every one of them would otherwise start another loop.

    Started from every draw, not only after a search. It used to run once,
    when the inspections came back, and never again -- so a joint placed on
    a rig afterwards, or an inspection picked by hand afterwards, sat at
    "not checked" until somebody clicked it. The guard makes this cheap:
    with nothing new to read it returns at once.

    Not while a run is writing. The reader would fetch an inspection the run
    is about to change and store the old shape after the run has dropped it,
    and the row would be wrong in the way it was wrong before.

    `quiet` when the caller is a draw already in progress: drawing the
    filing panel from inside the draw that is building it re-enters it. The
    draw under way renders the reading state anyway, having just been told.
    """
    if state.work.reading or state.work.busy:
        return
    ids = [only] if only else tofile.still_to_read(state)
    if not ids:
        return
    state.work.reading = True
    if not quiet:
        draw_filing(state)

    async def go():
        try:
            while True:
                batch = ([only] if only
                         else tofile.still_to_read(state)[:AT_A_TIME])
                if not batch:
                    break
                wrong = await tofile.read_some(state, batch)
                if wrong:
                    state.work.result, state.work.result_bad = wrong, True
                # After each handful, so the rows fill in as they come rather
                # than all at the end.
                draw_filing(state)
                if only:
                    break
        finally:
            state.work.reading = False
        draw_filing(state)

    asyncio.create_task(go())


def look_inside(state: Page, joint_id):
    """
    Open one joint's inspections and what each already holds.

    The record is read first if nobody has read it. Clicking the cell that
    says "not checked" and being shown "not checked" again would be a poor
    joke.
    """
    joint_id = str(joint_id or '')
    if not joint_id or state.work.busy:
        return
    picked = tofile.chosen_for(state, joint_id)
    if picked and not tofile.read_yet(state, picked):
        # Ahead of the queue: this is the one somebody is looking at.
        async def go():
            await tofile.read_some(state, [picked])
            draw_filing(state)
            _show_where(state, joint_id)

        asyncio.create_task(go())
        return
    _show_where(state, joint_id)


def _show_where(state: Page, joint_id: str):
    """
    Which inspection this joint's scans go on, and what is on each already.

    The files in an inspection's NDT section are named rather than counted.
    "Three files already" is a warning; "AMS-001-MW.scn already" says at a
    glance whether this is the same campaign going up twice or a different
    one being joined.
    """
    offered = tofile.suggest(state).get(joint_id) or []
    picked = tofile.chosen_for(state, joint_id)
    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html(
            f'<div class="ndt-dlg-title">Where do {markup.escape(joint_id)}\'s '
            'scans go?</div>'
            '<p class="ndt-dlg-said">Every major and ad hoc inspection on '
            'this joint. What is listed under one is already in its main tube '
            'NDT section; sending adds to it rather than replacing it.</p>'
            + _where_rows(state, offered, picked)
            + '<div class="ndt-dlg-acts">'
            '<button type="button" class="ndt-top-btn" data-ndt-noapprove>'
            'Close</button></div>')
    state.approve_dialog = dialog
    state.work.where_for = joint_id
    dialog.open()


def _where_rows(state: Page, offered, picked) -> str:
    if not offered:
        return ('<p class="ndt-dlg-said">No major or ad hoc inspection on '
                'this joint. Only those two kinds take NDT files.</p>')
    out = []
    for one in offered:
        when = one.when.strftime('%d %b %Y') if one.when else 'undated'
        body = tofile.detail_of(state, one.id)
        if body is None:
            held = ('<span class="ndt-where-note">not read yet</span>')
        else:
            names = filing.names_here(body)
            held = ('<ul class="ndt-where-files">'
                    + ''.join(f'<li>{markup.escape(n)}</li>' for n in names)
                    + '</ul>') if names else (
                '<span class="ndt-where-note empty">NDT section is '
                'empty</span>')
        out.append(
            f'<button type="button" class="ndt-where-row'
            f'{" on" if one.id == picked else ""}" '
            f'data-ndt-pickinsp="{markup.escape(one.id)}">'
            f'<span class="ndt-where-head">'
            f'<b>{markup.escape(one.kind_name)}</b> · {when}'
            f' · {markup.escape(one.status.title() or "unknown")}</span>'
            + held + '</button>')
    return '<div class="ndt-where-list">' + ''.join(out) + '</div>'


def pick_inspection(state: Page, inspection_id):
    """Send this joint's scans to the inspection somebody just chose."""
    joint_id = state.work.where_for
    ident = str(inspection_id or '')
    if not joint_id or not ident:
        return
    state.work.pick[joint_id] = ident
    confirming.shut_approver(state)
    if not tofile.read_yet(state, ident):
        read_them(state, only=ident)
        return
    draw_filing(state)


def when_chosen(state: Page, which):
    """
    The window changed, so what was found against the old one is stale.

    Cleared rather than left: a list found over four months, still on screen
    under a heading that now says every inspection, is a screen that lies.
    """
    state.work.window = str(which or 'latest')
    state.work.inspections = []
    state.work.asked_merit = False
    answer.draw(state)
    if state.work.window != 'range':
        look_for_inspections(state)


def tick(state: Page, said):
    """A joint ticked or unticked. Remembered without drawing anything."""
    if not isinstance(said, dict):
        return
    joint_id = str(said.get('id') or '')
    if not joint_id:
        return
    ticked = state.work.ticked
    if said.get('on'):
        ticked.add(joint_id)
    else:
        ticked.discard(joint_id)


def tick_all(state: Page, on: bool):
    """
    Every joint that could go, or none of them, from the box in the heading.

    Two hundred and twenty-five tick boxes is not a thing to ask somebody to
    click. Only the ones with somewhere to go are ticked: ticking a joint
    that cannot be sent would be a count that means nothing.
    """
    state.work.ticked = set(tofile.tickable(state)) if on else set()
    draw_filing(state)
