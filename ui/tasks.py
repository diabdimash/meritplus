"""
Starting work that outlives the click that asked for it.

One function, and it is here rather than in a feature because two of them
start work this way now: the photograph strip measures itself after it is
drawn, and the inspection form fills a gallery after the card around it is
on the page.
"""

from nicegui import background_tasks


def step_task(work):
    """
    Start work that will finish after the click that asked for it.

    NiceGUI finds the client through whichever slot is current, and a slot is
    only current inside a `with`. This does NOT carry one: the slot stack is a
    list the page build pushes to and pops from, and by the time a task like
    this runs the build has finished and emptied it. `background_tasks` over
    `asyncio.create_task` only buys a logged traceback instead of a silent
    one -- it was a mistake to write that it kept the context.

    So anything started here must enter a slot of its own before it touches
    `ui`, with `with some_element:`. Every caller does.
    """
    background_tasks.create(work)
