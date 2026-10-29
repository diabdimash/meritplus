"""
Confirming what was filed: as the person signed in, or as somebody else.

The second person's credentials are typed into this page, used once and
dropped; nothing here keeps them.
"""

import asyncio

from nicegui import ui

from core.logger import logger
from features.ndt import filing, markup, tofile, tomerit
from features.ndt.pagestate import Page


def confirm_as_me(state: Page):
    """
    Confirm under the sign-in already in use.

    The second-person rule is about the record. When the approver is the
    person already here, saying so plainly is better than sending them to
    Merit to do the same thing by hand.
    """
    ids = tofile.awaiting(state)
    if not ids or state.work.busy:
        return
    state.work.busy = 'confirm'
    state.work.result = ''
    tomerit.draw_filing(state)

    async def go():
        try:
            got = await tofile.confirm_here(state, ids)
            confirmed(state, got, '')
        except Exception as exc:                              # noqa: BLE001
            logger.error(f'Confirming failed: {exc}')
            confirmed(state, [], f'Could not confirm: {exc}')

    asyncio.create_task(go())


def confirmed(state: Page, got, wrong: str):
    """Say what came of it, in words, where the button was."""
    state.work.busy = ''
    if wrong:
        state.work.result, state.work.result_bad = wrong, True
        tomerit.draw_filing(state)
        return
    bad = [f'{s}' for _i, ok, s in got if not ok]
    good = len(got) - len(bad)
    state.work.result_bad = bool(bad)
    state.work.result = (
        f'{good} inspection{"" if good == 1 else "s"} confirmed.'
        + (f' {len(bad)} refused: ' + '; '.join(bad[:2]) if bad else ''))
    if good:
        # Confirmed inspections are no longer waiting, so the buttons go.
        for done in (state.work.filed or {}).values():
            if done.ok and not any(s.what == 'confirmed' for s in done.steps):
                done.steps.append(filing.Step('confirmed', True))
    tomerit.draw_filing(state)


def ask_approver(state: Page):
    """
    The second person's sign-in, in the same hand as the rest of the page.

    Their own credentials, typed by them, used once to make one session and
    dropped. Nothing here keeps them: they are read off the fields at the
    moment of asking and handed straight to the call that signs in, and the
    password field is emptied whatever the answer was.
    """
    waiting = tofile.awaiting(state)
    if not waiting:
        return
    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html(
            '<div class="ndt-dlg-title">Confirm as someone else</div>'
            f'<p class="ndt-dlg-said">{len(waiting)} inspection'
            f'{"" if len(waiting) == 1 else "s"} are submitted and waiting. '
            'Confirming has to be done by somebody other than the person who '
            'filed the scans, which is what makes the record worth anything.'
            '</p>'
            '<div class="ndt-dlg-block">'
            '<div class="ndt-sub">Who is confirming</div>'
            '<input class="ndt-dlg-find" type="email" data-ndt-who '
            'autocomplete="off" placeholder="Merit email" '
            'aria-label="Merit email">'
            '<input class="ndt-dlg-find" type="password" data-ndt-secret '
            'autocomplete="new-password" placeholder="Password" '
            'aria-label="Password">'
            '</div>'
            '<p class="ndt-dlg-said ndt-said-quiet">Used once to sign in. Not '
            'stored, not written down, and not kept after this.</p>')
        told = ui.html('')
        state.approve_told = told
        state.approve_dialog = dialog
        ui.html('<div class="ndt-dlg-acts">'
                '<button type="button" class="ndt-top-btn" data-ndt-noapprove>'
                'Cancel</button>'
                '<button type="button" class="ndt-top-btn go" '
                'data-ndt-doapprove>Confirm them</button></div>')
    dialog.open()


def do_approve(state: Page, said):
    """
    Sign in as the approver and confirm, then forget the credentials.

    They arrive in this one message and are not put on the page state, not
    logged and not held after the call. The browser clears the field it read
    them from as it sends.
    """
    if not isinstance(said, dict):
        return
    told = state.approve_told

    def say(words: str, bad: bool = True):
        if told is not None:
            told.content = (f'<p class="ndt-dlg-said'
                            f'{" ndt-said-bad" if bad else ""}">'
                            f'{markup.escape(words)}</p>')

    say('Signing in and confirming...', bad=False)

    async def go():
        got, wrong = await tofile.confirm(state, str(said.get('who') or ''),
                                          str(said.get('secret') or ''))
        if wrong:
            say(wrong)
            return
        dialog = state.approve_dialog
        if dialog is not None:
            dialog.close()
        confirmed(state, got, '')

    asyncio.create_task(go())


def shut_approver(state: Page):
    dialog = state.approve_dialog
    if dialog is not None:
        dialog.close()
