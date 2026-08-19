"""
Signing in to Merit, as a piece of UI.

Every page carried its own copy of this: a header status label, login and logout
buttons, a dialog, and an async handler -- around 200 lines each, three times,
drifting apart as they were edited. disposition.py had accumulated three login
handlers, two of which were unreachable.

The app has no accounts of its own. A person signs in with their Merit
credentials and the resulting cookies authorise everything after; this module
owns that exchange and the state it produces, so a page only has to say where
the controls go and what to do once someone is in.
"""

import asyncio
from typing import Callable, Optional

from nicegui import ui

from core import session
from core.logger import logger


class AuthPanel:
    """
    Header sign-in controls plus the login dialog, for one page.

    Usage, inside the page's header::

        auth = AuthPanel(on_login=lambda: refresh_my_widgets())
        with ui.header():
            ...
            auth.render()

    `on_login` runs after a successful sign-in, while the request context is
    still available, so it may build session-scoped objects and read the site
    roster. Anything a page needs to happen at login belongs there rather than
    in a copy of the login handler.
    """

    def __init__(self, on_login: Optional[Callable[[], None]] = None,
                 on_logout: Optional[Callable[[], None]] = None):
        self._on_login = on_login
        self._on_logout = on_logout
        self._status: Optional[ui.label] = None
        self._login_btn: Optional[ui.button] = None
        self._logout_btn: Optional[ui.button] = None

    # -- state ------------------------------------------------------------

    @property
    def is_authenticated(self) -> bool:
        return session.get_auth().is_authenticated()

    # -- rendering --------------------------------------------------------

    def render(self):
        """Draw the status label and the login/logout buttons."""
        with ui.row().classes('items-center gap-2 px-3 py-1 rounded').style(
            'background: rgba(255,255,255,0.25);'
        ):
            ui.icon('account_circle').classes('text-xl').style('color: white;')
            self._status = ui.label('Not logged in') \
                .classes('text-body2 text-weight-bold').style('color: white;')

            self._login_btn = ui.button('Login', icon='login', on_click=self.open_dialog) \
                .props('flat dense size=sm').style('color: white;')

            self._logout_btn = ui.button('Logout', icon='logout', on_click=self.log_out) \
                .props('flat dense size=sm').style('color: white;')

            # Reflect an existing session: a page can be opened in a second tab
            # of a browser that is already signed in.
            self._reflect(self.is_authenticated)

    def open_dialog(self):
        """Open the login dialog."""
        with ui.dialog() as dialog, ui.card().classes('p-6').style('min-width: 400px;'):
            with ui.column().classes('w-full gap-4'):
                with ui.row().classes('items-center gap-2'):
                    ui.icon('login').classes('text-primary text-2xl')
                    ui.label('Login').classes('text-h5 text-weight-bold')

                ui.separator()

                # Only the address is remembered, per browser -- never the password.
                email = ui.input(
                    label='Email',
                    placeholder='your@email.com',
                    value=session.remembered_email() or '',
                ).props('outlined dense').classes('w-full')

                password = ui.input(
                    label='Password', password=True, password_toggle_button=True
                ).props('outlined dense').classes('w-full')

                remember = ui.checkbox('Remember my email', value=True).props('dense')
                message = ui.label().classes('text-caption text-center')

                def submit():
                    if not email.value or not password.value:
                        self._say(message, '⚠️ Please enter email and password', 'warning')
                        return
                    self._say(message, 'Logging in...', 'info')
                    asyncio.create_task(
                        self._log_in(email.value, password.value, remember.value,
                                     message, dialog)
                    )

                password.on('keydown.enter', submit)

                with ui.row().classes('w-full justify-end gap-2'):
                    ui.button('Cancel', on_click=dialog.close).props('flat')
                    ui.button('Login', icon='login', on_click=submit).props('color=primary')

        dialog.open()

    # -- actions ----------------------------------------------------------

    async def _log_in(self, email: str, password: str, remember: bool, message, dialog):
        # Bind the concrete AuthManager before crossing onto a worker thread,
        # where the request context does not exist.
        auth = session.get_auth()
        ok = await asyncio.get_event_loop().run_in_executor(
            None, lambda: auth.login(email, password, remember)
        )

        if not ok:
            self._say(message, '⚠️ Invalid email or password', 'negative')
            return

        if remember:
            session.remember_email(email)

        self._reflect(True, email)
        logger.info(f"User logged in: {email}")
        dialog.close()

        if self._on_login:
            # Runs in the request context: may build session-scoped objects and
            # read the site roster, which is only readable once signed in.
            self._on_login()

    def log_out(self):
        """End this browser's session. Other browsers are unaffected."""
        session.end_current()
        self._reflect(False)
        if self._on_logout:
            self._on_logout()

    # -- internals --------------------------------------------------------

    def _reflect(self, signed_in: bool, email: Optional[str] = None):
        """Point the controls at the current state."""
        if self._status is not None:
            if signed_in:
                who = email or session.get_auth().get_user_email() or ''
                self._status.text = who.split('@')[0] if who else 'Signed in'
            else:
                self._status.text = 'Not logged in'
        if self._login_btn is not None:
            self._login_btn.visible = not signed_in
        if self._logout_btn is not None:
            self._logout_btn.visible = signed_in

    @staticmethod
    def _say(label, text: str, tone: str):
        label.text = text
        label.classes(replace=f'text-caption text-{tone} text-center')
