"""
The new-report screen: what each row of the spreadsheet should be.

The report asked for most is one click away; after it, a card per kind of
row, and the built-in reports to copy.
"""

from html import escape

from nicegui import ui

from features.reports import head, rules, saved, wording
from features.reports.bits import alive
from features.reports.edits import starting
from features.reports.pagestate import PageState


#: The built-in offered first on the start screen.
QUICK_START = 'Latest remaining life per line'


def draw(state: PageState):
    spot = state.start
    if not alive(spot):
        return
    spot.clear()
    if state.view != 'start':
        return
    with spot, ui.element('section').classes('rp-card rp-start') \
            .props('aria-labelledby="start-q"'):
        ui.html('<h2 id="start-q" class="rp-start-q">What should each row '
                'of the spreadsheet be?</h2><p class="rp-start-sub">Everything '
                'else hangs off this: you can link other records to it, '
                'filter, and split rows afterwards.</p>')
        quick = next((r for r in saved.BUILT_IN
                      if r.name == QUICK_START), None)
        if quick is not None:
            # The report asked for most, one click away: nobody should
            # have to learn how a line's condition works to get it.
            card = ui.element('button').classes('rp-quick') \
                .props('type=button')
            card.on('click', lambda: head.keep_new(state, saved.copy_of(
                quick, {x.name for x in state.reports})))
            with card:
                ui.html('<span class="rp-quick-tag">Most asked</span>'
                        f'<span class="rp-quick-name">{escape(QUICK_START)}'
                        '</span><span class="rp-quick-means">Every joint, '
                        'every line, each line\'s remaining life from the '
                        'newest confirmed assessment that recorded it — '
                        'with that assessment\'s date beside it.</span>',
                        tag='span').classes('flex flex-col gap-0.5')
            ui.html('<div class="rp-label" style="margin-top:16px;">Or '
                    'start from what each row should be</div>')
        with ui.element('div').classes('rp-spines'):
            for option in rules.spine_options():
                card = ui.element('button').classes('rp-spine') \
                    .props('type=button')
                card.on('click', lambda o=option: _begin(state, o.value))
                with card:
                    ui.html(f'<span class="rp-spine-name">One row per '
                            f'{escape(option.label)}</span>'
                            f'<span class="rp-spine-means">'
                            f'{escape(option.hint)}.</span>'
                            f'<span class="rp-spine-eg">e.g. '
                            f'{escape(rules.EXAMPLES[option.value])}</span>',
                            tag='span').classes('flex flex-col gap-1 h-full')
        with ui.element('div').classes('rp-copies'):
            ui.html('<div class="rp-label">Or copy a built-in report</div>')
            with ui.element('div').classes('rp-chip-row'):
                for report in saved.BUILT_IN:
                    ui.button(report.name,
                              on_click=lambda r=report: head.keep_new(
                                  state, saved.copy_of(
                                      r, {x.name for x in state.reports}))) \
                        .props('flat no-caps dense').classes('rp-copy')


def _begin(state: PageState, spine: str):
    row = wording.ONE_ROW.get(spine, spine)
    name = saved.untaken(f'Every {row}', {r.name for r in state.reports})
    head.keep_new(state, starting(spine, name))
