"""
The site picker: chips for what is chosen, a box to add another, a list.

Born on the NDT File Loader, where it replaced a select: a select puts what
is chosen behind a control that has to be opened to be read, and the sites a
job covers are the first thing somebody checks. It is here because other
pages were asked for the same picker, and features must not import each
other. Every page that picks rigs -- NDT, Bolts, Gap, Reports -- draws this
one; there is no second copy of the markup, the rules or the browser code.

The split is the whole point. The box and the list are drawn once and never
redrawn: redrawing the box to open the list destroyed the input somebody had
just clicked into, so the list opened, the focus went, and typing did
nothing. Only the chips come from the server; opening, filtering and ticking
are the browser's business, and it tells the server after. A number learned
after the list was drawn is put into it in place (`show_counts`) rather than
by drawing the list again, for the same reason.

The class names are the NDT page's, kept when the picker was lifted out of
it (`ndt-rig*`). The browser code answers only its own attributes
(`data-sp-*`) and events (`sp_pick`, `sp_unpick`), so it never takes a
click meant for a page's own handlers.
"""

import html
import json
from typing import Callable, Dict, List, Optional

from nicegui import ui

CSS = """
/* Hidden means hidden, for the picker's own parts: any author display rule
   outranks the browser's own [hidden]. */
.ndt-rig-opt[hidden], .ndt-rig-none[hidden], .ndt-rig-list[hidden] {
  display: none !important;
}
.ndt-rigs { position: relative; min-width: 0; }
/* The chips sit in the wrapper ui.html draws, and a flex item will not go
   narrower than its widest chip unless told: a long rig name then ran out
   past the card instead of ending in an ellipsis. */
.ndt-rigs > .ndt-chips { min-width: 0; }
.ndt-rigs > .ndt-chips > div {
  display: flex; flex-wrap: wrap; gap: 6px; flex: 1 1 auto;
  min-width: 0; max-width: 100%;
}
.ndt-rig {
  display: inline-flex; align-items: center; gap: 7px; max-width: 100%;
  min-width: 0; box-sizing: border-box;
  padding: 4px 8px 4px 10px; border-radius: 6px;
  background: var(--accent-soft); border: 1px solid #c7d5e5;
  font-size: .78rem; color: var(--accent);
}
.ndt-rig span {
  min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ndt-rig button {
  flex: 0 0 auto; border: 0; background: none; padding: 0; color: var(--accent);
  font-size: .9rem; line-height: 1; cursor: pointer; font-family: inherit;
}
.ndt-rig-empty { font-size: .78rem; color: var(--text-faint); }
.ndt-rig-none {
  padding: 16px 11px; font-size: .78rem; color: var(--text-faint);
}
.ndt-rig-in {
  width: 100%; box-sizing: border-box; height: 32px; margin-top: 10px;
  padding: 0 11px; border: 1px solid var(--border-strong); border-radius: 6px;
  background: var(--surface); font-family: inherit; font-size: .79rem;
  color: var(--text); outline: none;
}
.ndt-rig-in:focus { border-color: var(--accent); }
/* The list sits in the card rather than floating over it. A site is chosen
   once and checked against for the rest of the session, so it is worth the
   room; a dropdown that covers the card is for a choice somebody makes and
   forgets. */
.ndt-rig-list {
  margin-top: 8px; border: 1px solid var(--border); border-radius: 6px;
  overflow: hidden;
}
.ndt-rig-scroll { max-height: 210px; overflow-y: auto; }
.ndt-rig-opt {
  display: flex; align-items: center; gap: 9px; width: 100%;
  text-align: left; font: inherit; font-size: .79rem; padding: 7px 11px;
  border: 0; background: none; cursor: pointer; color: var(--text);
}
.ndt-rig-opt:hover { background: var(--surface-sunken); }
.ndt-rig-opt.on { background: var(--accent-soft); }
.ndt-rig-opt > span:nth-child(2) {
  min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ndt-rig-n {
  margin-left: auto; flex: none; font-size: .71rem; color: var(--text-faint);
  font-variant-numeric: tabular-nums;
}
.ndt-tick {
  display: inline-flex; align-items: center; justify-content: center;
  width: 15px; height: 15px; flex: none; border-radius: 3px;
  font-size: .6rem; color: #fff; border: 1px solid #cfd4da;
  background: var(--surface);
}
/* Ticked: on the row it sits in, or on the box itself, so the same box
   serves a list of sites and a list of rows. */
.ndt-rig-opt.on .ndt-tick, .ndt-tick.on {
  border-color: var(--accent); background: var(--accent);
}
/* Drawn rather than written, so ticking a row in the browser needs only a
   class and never has to put a character into the box. */
.ndt-rig-opt.on .ndt-tick::after, .ndt-tick.on::after {
  content: ''; width: 4px; height: 7px; margin-top: -2px;
  border: solid #fff; border-width: 0 2px 2px 0; transform: rotate(45deg);
}
.ndt-rig-foot {
  display: flex; align-items: center; justify-content: space-between;
  gap: 10px; padding: 7px 11px; border-top: 1px solid var(--border);
  background: var(--surface-sunken);
}
.ndt-rig-foot span { font-size: .72rem; color: var(--text-muted); }
.ndt-rig-foot button {
  border: 0; background: none; padding: 0; font-family: inherit;
  font-size: .74rem; color: var(--accent); cursor: pointer;
}
.ndt-chips { display: flex; gap: 6px; flex-wrap: wrap; }
"""

JS = """<script>
(function () {
  if (window.spWired) { return; }
  window.spWired = true;

  function count(picker) {
    var said = picker.querySelector('[data-sp-count]');
    if (!said) { return; }
    var on = picker.querySelectorAll('.ndt-rig-opt.on').length;
    var all = picker.querySelectorAll('.ndt-rig-opt').length;
    var noun = picker.dataset.spNoun || 'rig';
    said.textContent = on + ' chosen of ' + all + ' ' + noun
                       + (all === 1 ? '' : 's');
  }
  window.spCount = function () {
    document.querySelectorAll('[data-sp-picker]').forEach(count);
  };

  document.addEventListener('click', function (e) {
    var t = e.target;
    if (!t.closest) { return; }
    var opt = t.closest('[data-sp-opt]');
    if (opt) {
      /* Ticked here, at once. The server is about to send new chips, but
         the row somebody clicked should answer now, and the list must not be
         rebuilt or the box they typed in would go with it. */
      var now = opt.classList.toggle('on');
      var box = opt.closest('[data-sp-picker]');
      count(box);
      /* Which picker, as well as which site. A page can carry two of these
         -- one per mode -- and every handler bound to a name is called, so
         a bare site id had each picker answering the other's clicks. */
      emitEvent(now ? 'sp_pick' : 'sp_unpick',
                {picker: box.dataset.spPicker, site: opt.dataset.spOpt});
      return;
    }
    var off = t.closest('[data-sp-unpick]');
    if (off) {
      var picker = off.closest('[data-sp-picker]');
      var row = picker && picker.querySelector(
        '.ndt-rig-opt[data-sp-opt="' + off.dataset.spUnpick.replace(/"/g, '\\\\"') + '"]');
      if (row) { row.classList.remove('on'); count(picker); }
      emitEvent('sp_unpick',
                {picker: picker.dataset.spPicker,
                 site: off.dataset.spUnpick});
      return;
    }
    /* A button that opens the list: the compact picker's own, and the
       "+N more" that stands for the chips not shown. */
    var open = t.closest('[data-sp-open]');
    if (open) {
      var owner = open.closest('[data-sp-picker]');
      var shown = owner.querySelector('.ndt-rig-list');
      if (shown) {
        shown.hidden = open.classList.contains('ndt-rig-more')
          ? false : !shown.hidden;
        var find = owner.querySelector('[data-sp-filter]');
        if (!shown.hidden && find) { find.focus(); }
      }
      return;
    }
    var shut = t.closest('[data-sp-shut]');
    if (shut) {
      var list = shut.closest('[data-sp-picker]').querySelector('.ndt-rig-list');
      if (list) { list.hidden = true; }
      return;
    }
    /* A click outside the picker shuts its list. */
    document.querySelectorAll('[data-sp-picker]').forEach(function (p) {
      if (!p.contains(t)) {
        var l = p.querySelector('.ndt-rig-list');
        if (l) { l.hidden = true; }
      }
    });
  });

  document.addEventListener('focusin', function (e) {
    var box = e.target.closest && e.target.closest('[data-sp-filter]');
    if (!box) { return; }
    var list = box.closest('[data-sp-picker]').querySelector('.ndt-rig-list');
    if (list) { list.hidden = false; }
  });

  document.addEventListener('input', function (e) {
    var box = e.target.closest && e.target.closest('[data-sp-filter]');
    if (!box) { return; }
    var picker = box.closest('[data-sp-picker]');
    var list = picker.querySelector('.ndt-rig-list');
    if (list) { list.hidden = false; }
    var want = box.value.trim().toLowerCase();
    var shown = 0;
    picker.querySelectorAll('.ndt-rig-opt').forEach(function (opt) {
      var ok = !want || (opt.dataset.name || '').indexOf(want) >= 0;
      opt.hidden = !ok;
      if (ok) { shown += 1; }
    });
    var none = picker.querySelector('.ndt-rig-none');
    if (none) { none.hidden = shown > 0; }
  });
})();
</script>"""


class Picker:
    """
    One site picker on one page.

    `roster` is id to name; `chosen` the ids picked so far, in order;
    `counts` an optional id to number, said beside the name where known,
    followed by `unit` (' joints') when there is one. `noun` is what one of
    the roster is called in the picker's own words: "No rig matches that",
    "2 chosen of 52 rigs". `on_change` is told the new chosen list after
    every pick or unpick, and is expected to keep it.
    """

    #: Every picker made in this process, so each gets a name of its own.
    _made = 0

    def __init__(self, roster: Dict[str, str], chosen: List[str],
                 on_change: Callable[[List[str]], None],
                 counts: Optional[Dict[str, int]] = None,
                 add_label: str = 'Add a rig',
                 empty_words: str = 'No rig chosen. Nothing can be found.',
                 most: Optional[int] = None, compact: bool = False,
                 noun: str = 'rig', unit: str = ''):
        Picker._made += 1
        #: This picker's name, sent with every pick.
        #:
        #: A page can carry two of these -- the Bolts page has one per mode
        #: -- and NiceGUI calls every handler bound to an event name. Sent a
        #: bare site id, each picker answered the other's clicks: choosing a
        #: site in one mode silently rewrote the other mode's sites, cleared
        #: what it had read, and could start a read of its own.
        self.name = f'sp{Picker._made}'
        self.roster = dict(roster)
        self.chosen = [c for c in chosen if c in self.roster]
        self.on_change = on_change
        self.counts = dict(counts or {})
        self.add_label = add_label
        self.empty_words = empty_words
        #: At most this many chips, then "+N more", so a bar that holds the
        #: picker on one line keeps its size however many are chosen.
        self.most = most
        #: A button that opens the list, with the box to type in inside it,
        #: rather than the box itself standing in the page.
        self.compact = compact
        self.noun = noun
        self.unit = unit
        self.chips = None

    def draw(self):
        """The chips, the box and the list. Call once, inside a container."""
        with ui.element('div').classes('ndt-rigs') \
                .props(f'data-sp-picker={self.name} '
                       f'data-sp-noun={self.noun}'):
            self.chips = ui.element('div').classes('ndt-chips')
            self._draw_chips()
            ui.html(self._list_html())
        ui.on('sp_pick', lambda e: self._told(getattr(e, 'args', None), True))
        ui.on('sp_unpick',
              lambda e: self._told(getattr(e, 'args', None), False))

    def _told(self, said, on: bool):
        """A pick, if it was this picker that was clicked."""
        if not isinstance(said, dict) or said.get('picker') != self.name:
            return
        self._picked(said.get('site'), on)

    def show_counts(self, counts: Dict[str, int]):
        """
        Numbers learned after the list was drawn, put into it in place.

        The list is not drawn again for them: that would take the caret out
        of the box somebody may be typing in, which is the one thing this
        picker exists not to do.
        """
        self.counts.update({k: v for k, v in counts.items() if v})
        if not self.counts:
            return
        said = {rid: self._count_words(rid) for rid in self.counts
                if rid in self.roster}
        try:
            ui.run_javascript(
                '(function (said, name) {'
                '  var box = document.querySelector('
                '    "[data-sp-picker=" + JSON.stringify(name) + "]");'
                '  if (!box) { return; }'
                '  box.querySelectorAll(".ndt-rig-opt").forEach(function (opt) {'
                '    var n = opt.querySelector(".ndt-rig-n");'
                '    if (n && Object.prototype.hasOwnProperty.call('
                '        said, opt.dataset.spOpt)) {'
                '      n.textContent = said[opt.dataset.spOpt];'
                '    }'
                '  });'
                '})(' + json.dumps(said) + ', ' + json.dumps(self.name) + ');')
        except Exception:                                     # noqa: BLE001
            pass                    # no page to write into: nothing to show

    def _count_words(self, rid: str) -> str:
        n = self.counts.get(rid)
        return f'{n:,}{self.unit}' if n else ''

    def set(self, chosen: List[str]):
        """Change what is chosen from the server side; redraws the chips."""
        self.chosen = [c for c in chosen if c in self.roster]
        self._draw_chips()

    def _picked(self, ident, on: bool):
        ident = str(ident or '')
        if ident not in self.roster:
            return
        if on and ident not in self.chosen:
            self.chosen.append(ident)
        elif not on and ident in self.chosen:
            self.chosen.remove(ident)
        else:
            return
        self._draw_chips()
        self.on_change(list(self.chosen))

    def _draw_chips(self):
        spot = self.chips
        if spot is None:
            return
        try:
            spot.client
        except RuntimeError:
            return
        spot.clear()
        with spot:
            ui.html(self.chips_html())

    def chips_html(self) -> str:
        if not self.chosen:
            return (f'<span class="ndt-rig-empty">'
                    f'{html.escape(self.empty_words)}</span>')
        shown = self.chosen if self.most is None else self.chosen[:self.most]
        chips = ''.join(
            f'<span class="ndt-rig" title="'
            f'{html.escape(self.roster.get(one, one))}"><span>'
            f'{html.escape(self.roster.get(one, one))}</span>'
            f'<button type="button" aria-label="Remove '
            f'{html.escape(self.roster.get(one, one))}" '
            f'data-sp-unpick="{html.escape(one)}">&times;</button></span>'
            for one in shown)
        rest = len(self.chosen) - len(shown)
        if rest:
            chips += (f'<button type="button" class="ndt-rig-more" '
                      f'data-sp-open>+{rest} more</button>')
        return chips

    def _list_html(self) -> str:
        chosen = set(self.chosen)
        options = ''.join(
            f'<button type="button" class="ndt-rig-opt'
            f'{" on" if rid in chosen else ""}" data-sp-opt="{html.escape(rid)}" '
            f'data-name="{html.escape(str(name).lower())}">'
            f'<span class="ndt-tick"></span>'
            f'<span>{html.escape(str(name))}</span>'
            f'<span class="ndt-rig-n">{html.escape(self._count_words(rid))}'
            f'</span></button>'
            for rid, name in self.roster.items())
        n = len(self.roster)
        noun = html.escape(self.noun)
        plural = '' if n == 1 else 's'
        box = (f'<input class="ndt-rig-in" type="text" '
               f'placeholder="{html.escape(self.add_label)}" '
               f'aria-label="{html.escape(self.add_label)}" data-sp-filter>')
        if self.compact:
            opener = (f'<button type="button" class="ndt-rig-add" '
                      f'data-sp-open><span aria-hidden="true">+</span>'
                      f'{html.escape(self.add_label)}</button>')
            box = box.replace(
                html.escape(self.add_label), 'Find by name', 2)
            return (
                f'{opener}<div class="ndt-rig-list" hidden>'
                f'<div class="ndt-rig-search">{box}</div>'
                f'<div class="ndt-rig-scroll">'
                f'{options}<div class="ndt-rig-none" hidden>No {noun} matches '
                f'that.</div></div><div class="ndt-rig-foot">'
                f'<span data-sp-count>{len(chosen)} chosen of {n} {noun}'
                f'{plural}</span>'
                f'<button type="button" data-sp-shut>Done</button>'
                f'</div></div>')
        return (
            f'{box}'
            f'<div class="ndt-rig-list" hidden><div class="ndt-rig-scroll">'
            f'{options}<div class="ndt-rig-none" hidden>No {noun} matches '
            f'that.</div></div><div class="ndt-rig-foot">'
            f'<span data-sp-count>{len(chosen)} chosen of {n} {noun}'
            f'{plural}</span>'
            f'<button type="button" data-sp-shut>Done</button>'
            f'</div></div>')
