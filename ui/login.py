"""
Signing in, as a screen rather than a dialog.

The app has no accounts of its own: a person signs in with their Merit
credentials and the cookies Merit returns authorise everything after. That is
worth showing plainly on a page of its own, rather than in a dialog floating
over a tool that cannot be used yet.

Only the address is remembered, per browser. Passwords are never stored.
"""

import asyncio
from typing import Optional

from nicegui import ui

from core import session, sites
from core.logger import logger, who
from ui import theme


def create_login_page(redirect_to: str = '/'):
    """The sign in screen."""
    theme.apply()

    # This screen has no sidebar and fills the viewport, so it opts out of the
    # content column the tool pages sit in; its own padding would otherwise
    # push a full height panel into a scrollbar.
    ui.query('.nicegui-content').style(
        'padding: 0; max-width: none; width: 100%; gap: 0;')

    if session.get_auth().is_authenticated():
        ui.navigate.to(redirect_to)
        return

    with ui.element('div').classes(
        'w-full min-h-screen flex items-center justify-center'
    ).style('background: var(--surface-sunken);'):

        with ui.column().classes('gap-6 items-center').style('width: 380px;'):

            with ui.row().classes('items-center gap-2 no-wrap'):
                theme.logo(28)
                ui.label('Merit +').classes('text-lg') \
                    .style('font-weight: 650; letter-spacing: 0.01em;')

            with ui.element('div').classes('panel w-full'):
                with ui.element('div').style('padding: 26px 26px 22px;'):
                    with ui.column().classes('w-full gap-4'):

                        ui.label('Sign in with your Merit account') \
                            .style('font-size: 0.86rem; color: var(--text-muted);')

                        email = ui.input(
                            label='Email',
                            value=session.remembered_email() or '',
                        ).props('outlined dense autofocus').classes('w-full')

                        password = ui.input(
                            label='Password', password=True,
                            password_toggle_button=True,
                        ).props('outlined dense').classes('w-full')

                        remember = ui.checkbox('Remember my email', value=True) \
                            .props('dense').style('font-size: 0.82rem;')

                        message = ui.element('div').classes('status status-neutral')

                        submit = ui.button('Sign in').props('unelevated no-caps') \
                            .classes('w-full')

                        async def attempt():
                            """
                            Awaited by NiceGUI as the event handler, not spawned
                            as a task: a detached task loses the client context,
                            and ui.navigate.to() then has nowhere to send the
                            command -- the sign in succeeds and the page simply
                            sits there.
                            """
                            if not email.value or not password.value:
                                _say(message, 'Enter your email and password', 'caution')
                                return
                            submit.disable()
                            _say(message, 'Signing in', 'neutral')
                            await _sign_in(email.value, password.value,
                                           remember.value, message, submit,
                                           redirect_to)

                        submit.on('click', attempt)
                        password.on('keydown.enter', attempt)
                        email.on('keydown.enter', attempt)



async def _sign_in(email: str, password: str, remember: bool,
                   message, submit, redirect_to: str):
    # Bind the concrete AuthManager before crossing onto a worker thread.
    auth = session.get_auth()
    ok = await asyncio.get_event_loop().run_in_executor(
        None, lambda: auth.login(email, password, remember))

    if not ok:
        submit.enable()
        _say(message, 'That email and password were not accepted', 'critical')
        return

    # A new session id now that it is worth something: the one held until
    # this moment was handed out before anybody had signed in.
    session.rotate(auth)

    if remember:
        session.remember_email(email)
    # Not the address itself: the log is a file anybody looking into a
    # problem reads, not a register of who signed in.
    logger.info(f"User signed in: {who(email)}")

    # Warm the roster while the request context still exists, so the first tool
    # opened already has its sites.
    await asyncio.get_event_loop().run_in_executor(None, lambda: sites.refresh(auth))

    ui.navigate.to(redirect_to)


def _say(container, text: str, tone: str):
    icons = {'neutral': '', 'caution': 'error_outline', 'critical': 'cancel'}
    container.clear()
    container.classes(replace=f'status status-{tone}')
    with container:
        if icons.get(tone):
            ui.icon(icons[tone]).classes('text-base')
        ui.label(text)
