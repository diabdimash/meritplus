"""
The guided tour of the overview page, step by step; see ui/tour.py.

What each tool is for is read from features/registry.py, the same list the
cards and the sidebar are drawn from, so the tour cannot name a tool that is
not there or miss one that is.

The sidebar is the shell's, not this page's: it is folded away on a narrow
window, so its step says so when it is not on screen.
"""

from features import registry
from ui.tour import Step

STEPS = (
    Step(
        title='Tools for riser inspection work in Merit',
        body='Each tool here does a job on Merit\'s riser records that Merit '
             'itself would make you do one record at a time: reports, '
             'certificates, data books, scan files and bulk changes.\n\n'
             'Everything is done as the Merit account you signed in with. '
             'Some tools only read; the ones that write to Merit say so and '
             'ask before anything is sent.',
        points=('Move between tools from the sidebar',
                'What each tool is for'),
    ),
    Step(
        section='Sidebar',
        title='Move between tools',
        target='.app-nav',
        absent='The sidebar is folded away on a narrow window. Widen the '
               'window to bring it back.',
        body='On every page. Overview brings you back here, and every tool '
             'that can be opened is listed under Tools. The account you are '
             'signed in as is at the foot, with Sign out.',
    ),
    Step(
        section='Tools',
        title='What each tool is for',
        body='Click a card to open its tool. Greyed cards are still being '
             'built. Each tool has its own tour from the "Take the tour" '
             'button by its title.',
        points=tuple(f'{feature.title}: {feature.description}'
                     for feature in registry.built()),
    ),
    Step(
        title='That\'s the page',
        body='Click a card to start.',
    ),
)
