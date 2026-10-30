"""
The guided tour of the overview page, step by step; see ui/tour.py.

The tools it names are read from features/registry.py, the same list the
cards and the sidebar are drawn from, so the tour cannot name a tool that is
not there or miss one that is.

The sidebar is the shell's, not this page's: it is folded away on a narrow
window, so its steps say so when it is not on screen.
"""

from features import registry
from ui.tour import Step

NO_SIDEBAR = ('The sidebar is folded away on a narrow window. Widen the '
              'window to bring it back.')

STEPS = (
    Step(
        title='Every tool, in one place',
        body='This is where the app starts after you sign in. Each tool for '
             'riser inspection reporting and certification has a card here. '
             'The tools work on Merit\'s records, as the account you signed '
             'in with.',
        points=('The sidebar, to move between tools from any page',
                'The cards, one per tool',
                'Who you are signed in as, and signing out'),
    ),
    Step(
        section='Sidebar',
        title='Move between tools',
        target='.app-nav',
        absent=NO_SIDEBAR,
        body='The same on every page. Overview brings you back here; under '
             'Tools is every tool that can be opened, each in its own colour.',
        points=('The page you are on is lit, in that tool\'s colour',
                'Only tools that are built are listed here. Ones still to '
                'come are only on the cards'),
    ),
    Step(
        section='Tools',
        title='The cards',
        target='.tool-grid',
        body='One card per tool, in the same order every time. A wider window '
             'fits more cards to a row rather than stretching them.',
    ),
    Step(
        section='Tools',
        title='A tool you can open',
        target='[data-tour="home-tool"]',
        body='Click anywhere on the card to open the tool.',
        points=('The coloured square is the tool\'s icon and colour, which '
                'its sidebar entry and its page carry too',
                'Its name, and a line on what it does',
                '"Open" with an arrow at the foot means it is ready to use'),
    ),
    Step(
        section='Tools',
        title='A tool still to come',
        target='[data-tour="home-later"]',
        absent='Every tool on the list can be opened now.',
        body='Greyed out, and clicking it does nothing. The foot says how far '
             'along it is.',
        points=('In development: being built now',
                'Planned: on the list, further off'),
    ),
    Step(
        section='Tools',
        title='What each tool does',
        body='The tools that can be opened today, as their cards describe '
             'them. Each page has its own tour, from the "Take the tour" '
             'button by its title.',
        points=tuple(f'{feature.title}: {feature.description}'
                     for feature in registry.built()),
    ),
    Step(
        section='Sidebar',
        title='Who is signed in',
        target='.app-profile',
        absent=NO_SIDEBAR,
        body='At the foot of the sidebar: the Merit account this browser is '
             'signed in with. Everything the tools read from or file in Merit '
             'is done as this account.',
        points=('Sign out ends the session here and goes back to the sign-in '
                'page',),
    ),
    Step(
        title='That\'s the page',
        body='Click a card to start. The "Take the tour" button by the page '
             'title brings this back whenever you want it.',
    ),
)
