"""
The spreadsheet: the columns as the header row of the file, each tagged
with the record it comes from and dragged to where it should sit.

Before a run a ghost of the file's shape; after one, the real rows, a tab
per sheet. The column chooser, each header's menu, and the moves the
browser sends when a header is dragged or stepped with the arrow keys.
"""

import json
from dataclasses import replace
from html import escape
from typing import Dict, List, Optional

from nicegui import ui

from domain.report_fields import FIELDS, SOURCE_TITLES
from domain.reporting import NUMBER, Report
from features.reports import changes, condition, look, rules, running
from features.reports.bits import alive, attrs, option_item
from features.reports.edits import add_columns, moved, place_of_column, placed
from features.reports.pagestate import PageState, current_result, is_locked
from features.reports.preview import (ghost, merged_keys, rows_html, spans,
                                      workbook_sheets)
from features.reports.rules import Option


#: Column dragging. Native drag and drop, sent to the server as one move;
#: the grip also takes the arrow keys, for anybody not using a mouse.
DRAG_JS = """<script>
(function () {
  if (window.rpDrag) return;
  window.rpDrag = true;
  var held = null;
  function clear() {
    document.querySelectorAll('.rp-drop-before, .rp-drop-after')
      .forEach(function (x) {
        x.classList.remove('rp-drop-before', 'rp-drop-after');
      });
  }
  function side(th, e) {
    var r = th.getBoundingClientRect();
    return e.clientX > r.left + r.width / 2;
  }
  document.addEventListener('dragstart', function (e) {
    var th = e.target.closest && e.target.closest('[data-rp-col]');
    if (!th) return;
    held = th.getAttribute('data-rp-col');
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', held);
    th.classList.add('rp-dragging');
  });
  document.addEventListener('dragend', function () {
    document.querySelectorAll('.rp-dragging')
      .forEach(function (x) { x.classList.remove('rp-dragging'); });
    clear();
    held = null;
  });
  document.addEventListener('dragover', function (e) {
    var th = e.target.closest && e.target.closest('[data-rp-col]');
    if (!th || !held) return;
    e.preventDefault();
    clear();
    th.classList.add(side(th, e) ? 'rp-drop-after' : 'rp-drop-before');
  });
  document.addEventListener('drop', function (e) {
    var th = e.target.closest && e.target.closest('[data-rp-col]');
    if (!th || !held) return;
    e.preventDefault();
    var to = th.getAttribute('data-rp-col');
    if (to !== held) {
      emitEvent('rp_move', {key: held, to: to, after: side(th, e)});
    }
    clear();
  });
  document.addEventListener('keydown', function (e) {
    var grip = e.target.closest && e.target.closest('[data-rp-grip]');
    if (!grip || (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight')) return;
    e.preventDefault();
    emitEvent('rp_step', {key: grip.getAttribute('data-rp-grip'),
                          step: e.key === 'ArrowLeft' ? -1 : 1});
  });
})();
</script>"""


def draw(state: PageState):
    spot = state.sheet
    if not alive(spot):
        return
    spot.clear()
    report = state.chosen
    if report is None or state.view != 'edit':
        return
    made = current_result(state)
    problems = rules.column_problems(report)
    with spot, ui.element('section').classes('rp-card') \
            .props('aria-labelledby="sheet-h" data-tour=rp-sheet'):
        with ui.element('div').classes('rp-card-head'):
            many = len(report.columns)
            ui.html(f'<div class="flex items-baseline gap-2"><h2 id='
                    f'"sheet-h" class="rp-h">Spreadsheet</h2><span class='
                    f'"rp-note">{many} column{"" if many == 1 else "s"}'
                    + (f' · <span class="rp-bad-text">{len(problems)} '
                       f'cannot be filled</span>' if problems else '')
                    + ('' if is_locked(state) else
                       ' · drag a header to move it')
                    + '</span></div>')
            sources = []
            for key in report.columns:
                found = FIELDS.get(key)
                if found and found.source not in sources:
                    sources.append(found.source)
            ui.html('<ul class="rp-legend" aria-label="Where each column '
                    'comes from">' + ''.join(
                        f'<li><span class="rp-dot" style="background:'
                        f'{look.SOURCE_COLOURS.get(s, "#5f6b7a")}"></span>'
                        f'{escape(SOURCE_TITLES.get(s, s))}</li>'
                        for s in sources) + '</ul>')

        if made is not None and made['rows']:
            _sheet_tabs(state, made)
        if made is not None and made['rows'] and state.tab == 'Summary':
            _summary(made)
        else:
            _table(state, report, made, problems)

        with ui.element('div').classes('rp-sheet-foot'):
            if made is None or not made['rows']:
                ui.html('<span>The shape of the file. Run it to see the real '
                        'rows.</span>')
            else:
                ui.html(f'<span>{escape(preview_said(state, made))}</span>')
            state.sheets_line = ui.html(sheets_line(state))


def preview_said(state: PageState, made: Dict) -> str:
    """How much of the tab in hand the page shows, and that the file has all."""
    shown_now = len(_tab_rows(state, made))
    total = made['per_rig'].get(state.tab, made['rows']) \
        if state.tab in made['per_rig'] else made['rows']
    if shown_now < total:
        return (f'Showing the first {shown_now:,} of {total:,} rows — the '
                f'download has them all.')
    return f'All {total:,} rows shown, as in the file.'


def sheets_line(state: PageState) -> str:
    """The sheets the next run's file will have, which follow the rigs."""
    report = state.chosen
    has_rig = any(FIELDS.get(k) is not None and FIELDS[k].title == 'Rig'
                  for k in report.columns)
    tabs = workbook_sheets(running.chosen_rigs(state), has_rig, report.name)
    return f'<span>Sheets: {escape(", ".join(tabs))}</span>'


def _sheet_tabs(state: PageState, made: Dict):
    tabs = ['Summary'] + list(made['per_rig'])
    if len(made['per_rig']) > 1:
        tabs.append('All Rigs')
    if state.tab not in tabs:
        state.tab = tabs[1] if len(tabs) > 1 else 'Summary'
    with ui.element('div').classes('rp-tabs').props('role=tablist'):
        for tab in tabs:
            on = tab == state.tab
            button = ui.element('button').classes(f'rp-tab{" on" if on else ""}') \
                .props(f'type=button role=tab aria-selected={str(on).lower()}')
            button.on('click', lambda t=tab: _pick_tab(state, t))
            with button:
                ui.html(escape(tab or 'Report'), tag='span')


def _pick_tab(state: PageState, tab: str):
    state.tab = tab
    draw(state)


def _tab_rows(state: PageState, made: Dict) -> List[Dict]:
    """
    The rows kept to show for the tab in hand: of them all, or of one rig.

    Rows with no rig are a tab of their own, "Unknown rig" as in the
    workbook. Their tab was '' -- which is also what "every row" is -- and
    showed every row of the report under it.
    """
    tab = state.tab
    if tab in ('', 'All Rigs', 'Summary') or not made.get('rig_title') \
            or len(made['per_rig']) < 2:
        return made['first']
    return made.get('by_rig', {}).get(tab, [])


def _summary(made: Dict):
    with ui.element('div').classes('rp-summary'):
        body = ''.join(f'<tr><td>{escape(rig or "No rig")}</td>'
                       f'<td>{n:,}</td></tr>'
                       for rig, n in made['per_rig'].items())
        ui.html(f'<table><thead><tr><th>Rig</th><th>Rows</th></tr></thead>'
                f'<tbody>{body}</tbody></table>')


def _table(state: PageState, report: Report, made: Optional[Dict],
           problems: Dict[str, str]):
    locked = is_locked(state)
    with ui.element('div').classes('rp-sheet-wrap'):
        with ui.element('table').classes('rp-sheet'):
            # After a run, a column that spreads is a heading over the
            # columns it became, with theirs in a second row beneath.
            spread = {key: labels for key, labels in
                      ((made or {}).get('spread') or {}).items()
                      if key in report.columns and labels
                      and labels != [FIELDS[key].title]}
            tall = 'rowspan=2' if spread else ''
            with ui.element('thead'):
                with ui.element('tr'):
                    for key in report.columns:
                        _header(state, report, key, problems.get(key, ''),
                                locked, wide=len(spread.get(key, ())),
                                tall=tall if key not in spread else '')
                    with ui.element('th').classes('rp-th-add') \
                            .props(f'scope=col {tall}'):
                        _column_chooser(state, report, locked)
                if spread:
                    ui.html(''.join(
                        f'<th scope="col" class="rp-th-spread">'
                        f'{escape(label)}</th>'
                        for key in report.columns
                        for label in spread.get(key, ())), tag='tr')
            if made is not None and made['rows'] and report.columns:
                # The rows kept to show, as one piece of HTML: a cell
                # element each would be thousands of them.
                ui.html(rows_html(made, _tab_rows(state, made)),
                        tag='tbody')
                return
            with ui.element('tbody'):
                if not report.columns:
                    with ui.element('tr'):
                        with ui.element('td').classes('gap'):
                            ui.html('No columns yet. Add one to start.',
                                    tag='span')
                        ui.element('td').classes('end')
                else:
                    _ghost_rows(report)


def _header(state: PageState, report: Report, key: str, problem: str,
            locked: bool, wide: int = 0, tall: str = ''):
    found = FIELDS.get(key)
    title = found.title if found else key
    source = found.source if found else ''
    colour = look.SOURCE_COLOURS.get(source, '#5f6b7a')
    th = ui.element('th').classes(f'rp-col{" bad" if problem else ""}') \
        .props('scope=col'
               + ('' if locked else ' draggable=true')
               + (f' colspan={wide}' if wide > 1 else '')
               + (f' {tall}' if tall else ''))
    attrs(th, data_rp_col=key)
    if found is not None and found.about:
        # The browser's own hover text: nothing in the way of dragging.
        attrs(th, title=found.about)
    with th, ui.element('div').classes('rp-th'):
        if not locked:
            ui.html(f'<span class="rp-grip" tabindex="0" role="button" '
                    f'data-rp-grip="{escape(key)}" aria-label="Move '
                    f'{escape(title)}: drag, or use the left and right arrow '
                    f'keys" title="Drag to move">'
                    f'<span class="material-icons">drag_indicator</span>'
                    f'</span>', tag='span')
        ui.html(f'<span class="rp-th-title">{escape(title)}</span>'
                f'<span class="rp-th-from"><span class="rp-dot" '
                f'style="background:{colour}"></span>'
                f'{escape(SOURCE_TITLES.get(source, "Unknown"))}'
                + (' · <span class="rp-th-slow">slower</span>'
                   if found and found.costly else '')
                + '</span>'
                + (f'<span class="rp-th-bad">{escape(problem)}</span>'
                   if problem else ''), tag='span').classes('rp-th-text')
        if locked:
            return
        options = ui.button(icon='more_vert') \
            .props('flat round dense size=xs').classes('rp-th-menu')
        attrs(options, aria_label=f'Column options: {title}')
        with options:
            with ui.menu().classes('rp-menu'):
                place = place_of_column(report, key)
                filterable = place is not None and any(
                    c.field.key == key and c.option.enabled
                    for c in rules.condition_fields(report, place))
                option_item(
                    Option('filter', 'Filter on this column',
                           enabled=filterable,
                           why=('Read from the detail, after the rows are '
                                'chosen, so it cannot choose them.'
                                if found and found.costly
                                else 'Not something a condition can be on.')),
                    False, lambda _: _condition_on(state, key))
                option_item(Option('remove', 'Remove column'), False,
                            lambda _: changes.change(state, replace(
                                 report, columns=tuple(
                                     k for k in report.columns
                                     if k != key))))


def dropped(state: PageState, args):
    """A header dragged onto another: put it before or after that one."""
    report = state.chosen
    if report is None or is_locked(state) or not isinstance(args, dict):
        return
    changes.change(state, replace(report, columns=placed(
        report.columns, str(args.get('key')), str(args.get('to')),
        bool(args.get('after')))))


def stepped(state: PageState, args):
    """A header's grip moved with an arrow key."""
    report = state.chosen
    if report is None or is_locked(state) or not isinstance(args, dict):
        return
    key = str(args.get('key'))
    if key not in report.columns:
        return
    changes.change(state, replace(report, columns=moved(
        report.columns, key, -1 if args.get('step') == -1 else 1)))
    # The header row is redrawn by the move, so the grip is a new element
    # and keyboard focus has to be handed to it again. The key goes in as a
    # JSON string: it came from the browser.
    ui.run_javascript(
        'setTimeout(function () { var k = ' + json.dumps(key) + '; '
        'document.querySelectorAll("[data-rp-grip]").forEach(function (g) '
        '{ if (g.getAttribute("data-rp-grip") === k) g.focus(); }); }, 80)')


def _condition_on(state: PageState, key: str):
    """The condition editor, opened on a new condition on this column."""
    report = state.chosen
    place = place_of_column(report, key)
    if place is None:
        return
    path = next((c.path for c in rules.condition_fields(report, place)
                 if c.field.key == key), None)
    if path:
        condition.edit(state, place, starting_on=path)


def _column_chooser(state: PageState, report: Report, locked: bool):
    button = ui.button('Add column', icon='add') \
        .props('flat no-caps dense aria-haspopup=menu').classes('rp-add')
    if locked:
        button.disable()
        return
    with button, ui.menu().classes('rp-menu rp-pick') \
            .props('max-height=480px'):
        with ui.element('div').classes('rp-pick-find'):
            find = ui.input(placeholder='Find a column') \
                .props('outlined dense clearable autofocus hide-bottom-space '
                       'aria-label="Find a column"').classes('w-full')
        listing = ui.element('div')

    def add_all(options):
        changes.change(state, replace(report, columns=add_columns(
            report.columns, [o.value for o in options])))

    def heading(classes: str, text: str, colour: str, options):
        # "Add all" takes every field under the heading that can be filled
        # now, a block of readings with them. Counts and "everything
        # recorded" stay single picks: a count beside the fields it counts,
        # or every part's every reading beside them, is not what "all"
        # means.
        wanted_all = [o for o in options if o.enabled
                      and o.value not in report.columns
                      and not FIELDS[o.value].counts
                      and FIELDS[o.value].group != 'Everything recorded']
        with ui.element('div').classes(classes):
            if colour:
                ui.html(f'<span class="rp-dot" style="background:{colour}">'
                        f'</span>', tag='span')
            ui.html(escape(text), tag='span')
            if len(wanted_all) > 1:
                ui.button(f'Add all {len(wanted_all)}',
                          on_click=lambda w=wanted_all: add_all(w)) \
                    .props('flat dense no-caps size=sm') \
                    .classes('rp-pick-all')

    def draw(wanted: str = ''):
        listing.clear()
        wanted = (wanted or '').strip().casefold()
        with listing:
            for group in rules.column_groups(report):
                colour = look.SOURCE_COLOURS.get(group.source, '#5f6b7a')
                fields = [o for o in group.fields
                          if not wanted or wanted in o.label.casefold()
                          or wanted in FIELDS[o.value].group.casefold()]
                if not fields:
                    continue
                if not group.enabled:
                    heading('rp-pick-group', group.title, colour, ())
                    ui.html(f'<div class="rp-menu-note">{escape(group.why)}'
                            f'</div>')
                    continue
                heading('rp-pick-group', group.title, colour, fields)
                # Within a source, the fields fall under the headings the
                # record itself has -- an inspection part's thread, seal and
                # wall readings, a day's sea and rig -- in the order they
                # first come.
                under: Dict[str, list] = {}
                for option in fields:
                    under.setdefault(FIELDS[option.value].group, []) \
                        .append(option)
                for sub, options in under.items():
                    if sub and len(under) > 1:
                        heading('rp-pick-sub', sub, '', options)
                    for option in options:
                        draw_item(option)

    def draw_item(option):
        taken = option.value in report.columns
        item = ui.menu_item(
            on_click=lambda o=option: changes.change(state, replace(
                report, columns=report.columns + (o.value,)))) \
            .classes('rp-pick-item')
        if taken or not option.enabled:
            item.props('disable')
        with item, ui.element('div').classes('rp-opt-row'):
            ui.html(escape(option.label), tag='span')
            if taken:
                ui.icon('check').classes('rp-tick')
            elif FIELDS[option.value].costly:
                ui.html('<span class="rp-slow">slower</span>',
                        tag='span')
            elif not option.enabled:
                ui.icon('block').classes('rp-tick') \
                    .tooltip(option.why)
        about = FIELDS[option.value].about
        if about:
            with item:
                ui.tooltip(about).props(
                    'max-width=320px anchor="center left" '
                    'self="center right" :offset="[8, 0]"')

    find.on_value_change(lambda e: draw(e.value))
    draw()


def _ghost_rows(report: Report):
    """Before a run: the shape of the file, with nothing read yet."""
    rows = ghost(report)
    merge = set(merged_keys(report))
    span = spans(rows)
    for at, row in enumerate(rows):
        with ui.element('tr'):
            gap_said = False
            for key in report.columns:
                found = FIELDS.get(key)
                title = found.title if found else key
                if key in merge and span[at] == 0:
                    continue
                value = row['cells'].get(key)
                props = f'rowspan={span[at]}' \
                    if key in merge and span[at] > 1 else ''
                if row['gap'] and value is None and not gap_said:
                    with ui.element('td').classes('gap').props(props):
                        ui.html(escape(row['gap']), tag='span')
                    gap_said = True
                    continue
                number = found is not None and found.kind == NUMBER
                with ui.element('td').classes('ghost').props(props):
                    if value == '':
                        ui.html(f'<span class="rp-bar'
                                f'{" short" if number else ""}" style="width:'
                                f'{_bar_width(title)}px"></span>', tag='span')
                    elif value:
                        ui.html(escape(value), tag='span')
            ui.element('td').classes('end')


def _bar_width(title: str) -> int:
    return max(24, min(90, len(title) * 5))
