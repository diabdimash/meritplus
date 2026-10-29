"""
Taking NDT files back off Merit, named before anything is taken.

Two scopes, offered separately: what this session filed, which is the undo,
and everything in the NDT section, which is a clear-out.
"""

import asyncio

from nicegui import ui

from core.logger import logger
from features.ndt import answer, confirming, markup, tofile, tomerit
from features.ndt.pagestate import Page


def ask_remove(state: Page, wide: bool = False):
    """
    What a removal would take off, named, before anything is taken.

    Two scopes and the screen makes somebody choose: what this session filed,
    which is the undo, or everything in the NDT section whoever put it there,
    which is a clear-out. They are offered separately because they are
    different things, and the narrow one is offered first.

    A removal cannot be undone by pressing something else, so nothing here
    happens on opening: it lists, and waits.
    """
    if state.work.busy:
        return
    jobs = tofile.to_remove(state, mine_only=not wide)
    state.work.removing = jobs
    state.work.remove_wide = wide
    files = sum(len(one['names']) for one in jobs)
    ticked = len(state.work.ticked or set())

    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html(
            '<div class="ndt-dlg-title">Remove NDT files from Merit</div>'
            + f'<p class="ndt-dlg-said">{remove_words(jobs, files, wide)}</p>'
            + f'<p class="ndt-dlg-said">{remove_aim(ticked)}</p>'
            + remove_list(jobs)
            + '<div class="ndt-dlg-acts">'
            + ('<button type="button" class="ndt-top-btn apart" '
               'data-ndt-widen>Show everything in NDT</button>'
               if not wide else
               '<button type="button" class="ndt-top-btn apart" '
               'data-ndt-narrow>Only what this session filed</button>')
            + '<button type="button" class="ndt-top-btn" data-ndt-noapprove>'
            'Cancel</button>'
            + (f'<button type="button" class="ndt-top-btn go" '
               f'data-ndt-doremove>Remove {files} file'
               f'{"" if files == 1 else "s"}</button>' if jobs else '')
            + '</div>')
    state.approve_dialog = dialog
    dialog.open()


def remove_words(jobs, files: int, wide: bool) -> str:
    """
    What this is about to do, in a sentence, before it does it.

    Two ways of having nothing to remove, and they mean opposite things: an
    empty narrow scope says this session has not filed anything here yet, and
    an empty wide one says the inspections are bare. Saying "nothing to
    remove" for both would leave somebody thinking the wide scope had already
    been checked.
    """
    if not jobs and not wide:
        return ('Nothing to remove: no inspection these joints are on has '
                'NDT files this session put there. Files somebody else put '
                'there are left alone unless you ask for them below.')
    if not jobs:
        return ('Nothing to remove: no inspection these joints are on has '
                'anything in its NDT section.')
    many = '' if files == 1 else 's'
    those = '' if len(jobs) == 1 else 's'
    # The scope belongs in the same sentence as the number. It used to sit in
    # a line of its own underneath, where it read as a heading for the list
    # rather than as a warning about the 264, and somebody had to ask whether
    # the wide scope really meant everybody's files.
    scope = ('<b class="ndt-said-bad">everything in their NDT section, '
             'including files this session did not put there and files '
             'somebody uploaded years ago</b>' if wide else
             'the files this session filed, and nothing else')
    return (f'This takes <b>{"all " if wide else ""}{files} file{many}</b> '
            f'off <b>{len(jobs)} inspection{those}</b> &mdash; {scope}. '
            'Each inspection is then saved and submitted again, so a second '
            'person has to confirm it: they come back to the confirming '
            'buttons on this panel when the removal is done. It cannot be '
            'undone from here.')


def remove_aim(ticked: int) -> str:
    """
    Which joints this is pointed at, said before the list rather than left to
    be worked out from it.

    Somebody opening this with nothing ticked is looking at the whole
    campaign, and eighteen joints and one joint look much the same at a
    glance when the list scrolls.
    """
    if ticked:
        return (f'Pointed at the <b>{ticked} joint'
                f'{"" if ticked == 1 else "s"} you have ticked</b>. Untick '
                'to cover fewer, tick more to cover more.')
    return ('Nothing is ticked, so this covers <b>every joint here</b>. '
            'Tick the joints you mean and open this again to aim it.')


def remove_list(jobs) -> str:
    """Every file that would go, under the joint it would go from."""
    if not jobs:
        return ''
    out = []
    for one in jobs:
        out.append(
            '<div class="ndt-where-row">'
            f'<span class="ndt-where-head"><b>{markup.escape(one["joint"])}</b>'
            f' - {len(one["names"])} file'
            f'{"" if len(one["names"]) == 1 else "s"}</span>'
            '<ul class="ndt-where-files">'
            + ''.join(f'<li>{markup.escape(n)}</li>' for n in one['names'])
            + '</ul></div>')
    return '<div class="ndt-where-list gone">' + ''.join(out) + '</div>'


def do_remove(state: Page):
    """Take them off, having said exactly which."""
    jobs = state.work.removing or []
    if not jobs or state.work.busy:
        return
    confirming.shut_approver(state)
    state.work.busy = 'removing'
    state.work.result = ''
    answer.draw(state)

    async def go():
        try:
            got = await tofile.remove_from(state, jobs)
        except Exception as exc:                              # noqa: BLE001
            logger.error(f'Removing failed: {exc}')
            state.work.busy = ''
            tomerit.say(state, f'Could not remove: {exc}', bad=True)
            return
        state.work.busy = ''
        state.work.removing = []
        bad = [d for d in got if not d.ok]
        gone = sum(len(job['names'])
                   for job, done in zip(jobs, got) if done.ok)
        said = (f'{gone} file(s) taken off {len(got) - len(bad)} '
                'inspection(s). They are submitted again and want '
                'confirming.')
        if bad:
            first = bad[0].failed_at
            said += (f' {len(bad)} did not go: '
                     + (first.said if first else 'no reason given'))
        tomerit.say(state, said, bad=bool(bad))
        # Same reason as a filing: what was on those inspections is not what
        # is on them now, so the rows are told to look again.
        tomerit.read_them(state)

    asyncio.create_task(go())


def reopen_remove(state: Page, wide: bool):
    """Show the other scope, in place of this one."""
    confirming.shut_approver(state)
    ask_remove(state, wide=wide)
