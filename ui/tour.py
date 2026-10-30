"""
A guided tour of a page: one part lit at a time, with a card saying what it is.

A page lists its steps once, in its own `tour.py`, and hands them to
``app_shell(..., tour=STEPS)``. The shell puts a "Take the tour" button by the
page title and the tour runs in the browser from there: nothing goes back to
the server while somebody steps through it, except what a step's `show`
click asks for -- opening a window, switching a mode -- which the page would
do for the same click from a person.

A step names the part it explains with a CSS selector. Where that part is
behind a window or another mode, `show` names what to click to bring it up
and `hide` what puts the page back, so the step lights the real thing. Where
it only exists once something has been read -- results, a table -- the card
stands in the middle with `absent` saying what brings it up, and `sample`
can show what it looks like.

The light follows its part every frame rather than being placed once: the
page scrolls smoothly under it and content moves as it loads, and a light
placed at the start of either is left pointing at where the part was.

The tour opens by itself the first time a browser visits a page, once. That
is remembered in the browser's own storage, and where storage is refused the
tour simply waits for its button rather than opening on every visit.

The words of a step go on the page as text, never as markup. A `sample` is
markup, written in a page's own tour.py from its own drawing code or
classes, with made-up data and nothing typed by a person in it.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Callable, Optional, Sequence, Tuple, Union

from nicegui import ui


@dataclass(frozen=True)
class Step:
    """One stop on a tour."""

    #: What it is called, as the card's heading.
    title: str
    #: What it is for and how to use it. A blank line starts a new paragraph.
    body: str
    #: The part of the page lit for it, as a CSS selector. None for a card in
    #: the middle with nothing lit, as an opening or closing word is.
    target: Optional[str] = None
    #: Short lines listed under the body: the details worth one line each.
    points: Tuple[str, ...] = field(default_factory=tuple)
    #: Said instead of lighting anything when `target` is not on screen yet,
    #: e.g. "Appears once the inspections have been read." A step with one is
    #: not looked for by the tests, since an empty page has not got it.
    absent: str = ''
    #: Said when `target` is drawn but not showing: under another choice,
    #: another tab or another mode, e.g. 'Shown while "Generate" is chosen.'
    #: Unlike `absent`, the tests still look for it on the page as it opens.
    elsewhere: str = ''
    #: Clicked when the step opens and `target` is not showing, to bring it
    #: up: the button that opens a window, the card of another mode. Only
    #: ever something that opens or switches -- never a button that reads,
    #: runs, saves, files or deletes.
    show: str = ''
    #: Clicked when the tour leaves the step, if `show` was clicked for it,
    #: to put the page back: the window's close button, the mode it was in.
    #: Steps in a row with the same `show` share one click and one `hide`.
    hide: str = ''
    #: Markup for an example of the part, shown in the card when the part is
    #: not on the page: rows as the page draws them, with made-up data. May
    #: be a function, called when the page is drawn, so a tour can use its
    #: page's own drawing code without importing the page as it loads.
    sample: Union[str, Callable[[], str]] = ''
    #: Where on the page the part appears once it exists, as a CSS selector:
    #: the sample is drawn there, at the page's own width and among its own
    #: panels, lit as the real part would be, and taken away after. Without
    #: one the sample is shown in the card.
    sample_at: str = ''
    #: 'inside' draws the sample in place of what `sample_at` holds now (an
    #: empty state, a placeholder); 'after' draws it just below `sample_at`.
    sample_how: str = 'inside'
    #: A word or two over the heading, naming the part of the page this is in.
    section: str = ''

    def sample_html(self) -> str:
        return self.sample() if callable(self.sample) else self.sample


def _key(path: str) -> str:
    """The page's name for its storage key and element ids: `/gap` -> `gap`."""
    return re.sub(r'[^a-z0-9]+', '-', (path or 'home').lower()).strip('-') \
        or 'home'


def as_json(steps: Sequence[Step]) -> str:
    """
    The steps as JSON safe inside a <script> element.

    `<` is written as its escape so no step text can close the element.
    """
    said = [{'title': s.title, 'body': s.body, 'target': s.target or '',
             'points': list(s.points), 'absent': s.absent,
             'elsewhere': s.elsewhere, 'show': s.show, 'hide': s.hide,
             'sample': s.sample_html(), 'sample_at': s.sample_at,
             'sample_how': s.sample_how, 'section': s.section}
            for s in steps]
    return json.dumps(said, ensure_ascii=False).replace('<', '\\u003c')


def offer(steps: Sequence[Step], path: str, colour: str = ''):
    """
    The button, the steps and the engine, for the page being drawn.

    Called by app_shell inside the heading row; a page does not call it.
    """
    key = _key(path)
    ui.add_head_html(f'<style>{CSS}</style>')
    ui.add_body_html(
        f'<script type="application/json" id="merit-tour-{key}" '
        f'data-colour="{_colour(colour)}">{as_json(steps)}</script>'
        + JS
        + f'<script>window.meritTour && meritTour.offer("{key}");</script>')
    ui.html(
        f'<button type="button" class="tour-start" data-tour-start="{key}" '
        f'aria-label="Take a tour of this page">'
        f'<span class="tour-start-dot" aria-hidden="true"></span>'
        f'Take the tour</button>')


def _colour(colour: str) -> str:
    """A #rrggbb colour, or the app's own accent."""
    return colour if re.fullmatch(r'#[0-9a-fA-F]{6}', colour or '') \
        else '#1f3a5f'


CSS = """
.page-head { display: flex; align-items: flex-start; gap: 16px; }
.page-head > .page-head-words { flex: 1 1 auto; min-width: 0; }
.tour-start {
  flex: none; display: inline-flex; align-items: center; gap: 8px;
  white-space: nowrap; height: 32px; padding: 0 14px; margin-top: 2px;
  border-radius: 999px; border: 1px solid var(--border-strong);
  background: var(--surface); font-family: inherit; font-size: .78rem;
  font-weight: 550; color: var(--text-muted); cursor: pointer;
  transition: border-color .15s, color .15s;
}
.tour-start:hover { border-color: var(--accent); color: var(--accent); }
.tour-start-dot {
  width: 8px; height: 8px; border-radius: 50%; background: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.tour-root { position: fixed; inset: 0; z-index: 9000; }
/* No transition: the script moves it every frame, so it is where its part
   is now, not easing towards where the part was. */
.tour-spot {
  position: fixed; border-radius: 10px; pointer-events: none;
  box-shadow: 0 0 0 9999px rgba(14, 22, 34, .58);
}
.tour-spot::after {
  content: ''; position: absolute; inset: -4px; border-radius: 13px;
  border: 2px solid var(--tour-colour);
  animation: tour-ring 1.8s ease-out infinite;
}
.tour-spot.none::after { display: none; }
@keyframes tour-ring {
  0% { opacity: .9; transform: scale(1); }
  100% { opacity: 0; transform: scale(1.04); }
}
.tour-card {
  position: fixed; width: 368px; max-width: calc(100vw - 32px);
  max-height: calc(100vh - 32px); overflow-y: auto;
  box-sizing: border-box; border-radius: 12px;
  background: var(--surface); color: var(--text);
  box-shadow: 0 18px 48px rgba(14, 22, 34, .28),
              0 2px 6px rgba(14, 22, 34, .12);
  transition: opacity .18s ease; font-family: inherit;
}
.tour-card.wide { width: 560px; }
.tour-card.moving { opacity: 0; }
.tour-bar { height: 4px; background: var(--surface-sunken); }
.tour-bar > div {
  height: 100%; background: var(--tour-colour); transition: width .3s ease;
}
.tour-inner { padding: 16px 18px 14px; }
.tour-top { display: flex; align-items: center; gap: 8px; }
.tour-count {
  font-size: .68rem; font-weight: 650; letter-spacing: .06em;
  text-transform: uppercase; color: var(--tour-colour);
}
.tour-section {
  font-size: .68rem; letter-spacing: .04em; text-transform: uppercase;
  color: var(--text-faint);
}
.tour-section::before { content: '\\00b7'; margin-right: 8px; }
.tour-x {
  margin-left: auto; width: 26px; height: 26px; border: 0; border-radius: 6px;
  background: none; color: var(--text-faint); font-size: 1.1rem;
  line-height: 1; cursor: pointer;
}
.tour-x:hover { background: var(--surface-sunken); color: var(--text); }
.tour-title {
  margin: 8px 0 6px; font-size: 1.02rem; font-weight: 650;
  line-height: 1.3; letter-spacing: -.005em;
}
.tour-body p {
  margin: 0 0 8px; font-size: .83rem; line-height: 1.55;
  color: var(--text-muted);
}
.tour-points { margin: 4px 0 8px; padding: 0; list-style: none; }
.tour-points li {
  position: relative; padding: 3px 0 3px 18px; font-size: .8rem;
  line-height: 1.45; color: var(--text);
}
.tour-points li::before {
  content: ''; position: absolute; left: 3px; top: 10px; width: 6px;
  height: 6px; border-radius: 2px; background: var(--tour-colour);
  opacity: .75;
}
.tour-absent {
  display: flex; gap: 8px; align-items: flex-start; margin: 6px 0 8px;
  padding: 8px 10px; border-radius: 8px; background: var(--surface-sunken);
  font-size: .76rem; line-height: 1.45; color: var(--text-muted);
}
.tour-absent::before {
  content: 'i'; flex: none; width: 16px; height: 16px; border-radius: 50%;
  background: var(--text-faint); color: #fff; font-size: .66rem;
  font-weight: 700; font-style: italic; text-align: center;
  line-height: 16px; margin-top: 1px;
}
/* An example of a part that needs a read first, drawn with the page's own
   classes. Looked at, not used: nothing in it can be clicked. */
.tour-sample {
  margin: 8px 0 10px; border: 1px solid var(--border); border-radius: 8px;
  overflow: hidden; background: var(--surface-sunken);
}
.tour-sample-tag {
  padding: 5px 10px; font-size: .64rem; font-weight: 650;
  letter-spacing: .06em; text-transform: uppercase; color: var(--text-faint);
  border-bottom: 1px solid var(--border); background: var(--surface);
}
.tour-sample-body {
  position: relative; padding: 10px; pointer-events: none;
  user-select: none; max-height: min(540px, 52vh); overflow: hidden;
  zoom: .85;
}
/* Taller than the room for it: faded out at the foot, so the cut reads as
   "and so on" rather than as something broken. */
.tour-sample-body.clipped::after {
  content: ''; position: absolute; left: 0; right: 0; bottom: 0;
  height: 48px; background: linear-gradient(transparent,
                                            var(--surface-sunken));
}
/* A sample drawn in the page itself, where the real part will be. */
.tour-example { position: relative; pointer-events: none; user-select: none; }
.tour-example::before {
  /* On the top edge, not inside: inside, it sat on a panel's own buttons. */
  content: 'Example'; position: absolute; top: -9px; right: 14px; z-index: 2;
  padding: 2px 8px; border-radius: 999px; font-size: .62rem;
  font-weight: 700; letter-spacing: .06em; text-transform: uppercase;
  color: #fff; background: var(--tour-colour, #1f3a5f);
}
.tour-foot {
  display: flex; align-items: center; gap: 8px; margin-top: 10px;
}
.tour-dots { display: flex; gap: 4px; flex-wrap: wrap; margin-right: auto; }
.tour-dots button {
  width: 7px; height: 7px; padding: 0; border: 0; border-radius: 50%;
  background: var(--border-strong); cursor: pointer;
  transition: width .2s ease, background .2s ease;
}
.tour-dots button.on { width: 18px; border-radius: 4px;
                       background: var(--tour-colour); }
.tour-dots button.done { background: var(--tour-colour); opacity: .4; }
.tour-btn {
  height: 30px; padding: 0 13px; border-radius: 7px; cursor: pointer;
  font-family: inherit; font-size: .78rem; font-weight: 600;
  border: 1px solid var(--border-strong); background: var(--surface);
  color: var(--text-muted);
}
.tour-btn:hover { color: var(--text); }
.tour-btn.go {
  border-color: var(--tour-colour); background: var(--tour-colour);
  color: #fff;
}
.tour-btn.go:hover { filter: brightness(1.12); }
.tour-btn[hidden] { display: none; }
.tour-keys { margin-top: 8px; font-size: .68rem; color: var(--text-faint); }
"""

JS = """<script>
(function () {
  if (window.meritTour) { return; }
  var T = window.meritTour = {};
  var steps = [], at = 0, key = '', root = null, spot = null, card = null;
  var lit = null, frame = 0, opened = [], shown = null, turn = 0;
  var example = null, example_ = false;
  var now = null, from = null, since = 0, settled = false, placedFor = '';
  var PAD = 8, GAP = 14, GLIDE = 260;

  function seen(k) {
    try { return localStorage.getItem('merit-tour:' + k) === 'seen'; }
    catch (e) { return true; }
  }
  function remember(k) {
    try { localStorage.setItem('merit-tour:' + k, 'seen'); } catch (e) {}
  }
  function make(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) { e.className = cls; }
    if (text) { e.textContent = text; }
    return e;
  }
  /* The first match that is actually drawn: a page keeps hidden copies of
     some parts, and lighting one of those would light nothing. */
  function find(selector) {
    if (!selector) { return null; }
    var all;
    try { all = document.querySelectorAll(selector); }
    catch (e) { return null; }
    for (var i = 0; i < all.length; i++) {
      if (root && root.contains(all[i])) { continue; }
      /* Inside a shut fold, other than its own heading, is hidden whatever
         size the browser reports for it. */
      var shut = all[i].closest('details:not([open])');
      if (shut && !all[i].closest('summary')) { continue; }
      var r = all[i].getBoundingClientRect();
      if (r.width > 0 && r.height > 0 &&
          getComputedStyle(all[i]).visibility !== 'hidden') { return all[i]; }
    }
    return null;
  }
  /* Clicked after the click that moved the tour has finished: pressed from
     inside Next's own click, the page's "a click landed outside me" rules
     saw that same click next and shut what had just been opened. */
  function press(selector) {
    if (!selector) { return false; }
    var el = find(selector);
    if (!el) { try { el = document.querySelector(selector); } catch (e) {} }
    if (!el) { return false; }
    setTimeout(function () { el.click(); }, 0);
    return true;
  }

  T.offer = function (k) {
    if (seen(k)) { return; }
    setTimeout(function () { if (!root) { T.start(k); } }, 1200);
  };

  T.start = function (k) {
    var data = document.getElementById('merit-tour-' + k);
    if (!data) { return; }
    try { steps = JSON.parse(data.textContent); } catch (e) { return; }
    if (!steps.length) { return; }
    if (root) { close(); }
    key = k; at = 0; now = null; from = null;
    root = make('div', 'tour-root');
    root.style.setProperty('--tour-colour', data.dataset.colour || '#1f3a5f');
    root.setAttribute('role', 'dialog');
    root.setAttribute('aria-modal', 'true');
    spot = make('div', 'tour-spot');
    card = make('div', 'tour-card moving');
    root.appendChild(spot);
    root.appendChild(card);
    document.body.appendChild(root);
    document.addEventListener('keydown', keys, true);
    frame = requestAnimationFrame(follow);
    show();
  };

  function close() {
    if (!root) { return; }
    remember(key);
    turn += 1;
    takeExample();
    unshow();
    refold();
    cancelAnimationFrame(frame);
    document.removeEventListener('keydown', keys, true);
    root.remove();
    root = spot = card = lit = null;
  }
  T.close = close;

  function go(n) {
    if (n < 0) { return; }
    if (n >= steps.length) { close(); return; }
    at = n;
    show();
  }

  function keys(e) {
    if (!root) { return; }
    var k = e.key;
    if (k === 'Escape') { close(); }
    else if (k === 'ArrowRight' || k === 'Enter') { go(at + 1); }
    else if (k === 'ArrowLeft') { go(at - 1); }
    else { return; }
    /* Kept from the page: Escape would also shut a window the tour opened,
       and Enter would press whatever the window has focused. */
    e.preventDefault();
    e.stopPropagation();
  }

  /* A part inside a fold that is shut: opened for its step, and shut again
     when the tour moves on, so the page is left the way it was found. */
  function unfold(selector) {
    var first;
    try { first = document.querySelector(selector); } catch (e) { return null; }
    var shut = first && first.closest('details:not([open])');
    while (shut) {
      shut.open = true;
      opened.push(shut);
      shut = shut.parentElement &&
             shut.parentElement.closest('details:not([open])');
    }
    return find(selector);
  }
  function refold() {
    opened.forEach(function (d) { d.open = false; });
    opened = [];
  }
  /* What a step's `show` opened, put back -- only if the tour opened it. */
  function unshow() {
    if (shown) { press(shown.hide); shown = null; }
  }

  function show() {
    var step = steps[at], mine = ++turn;
    takeExample();
    refold();
    if (shown && shown.show !== step.show) { unshow(); }
    card.classList.add('moving');
    lit = find(step.target) || unfold(step.target);
    if (lit || !step.target) { ready(step); return; }
    if (step.show && !shown && press(step.show)) {
      shown = {show: step.show, hide: step.hide};
    }
    if (!shown) { ready(step); return; }
    /* The window or the mode is drawn by the server: wait for it. */
    var asked = Date.now();
    (function wait() {
      if (mine !== turn || !root) { return; }
      lit = find(step.target) || unfold(step.target);
      /* A step drawing an example is ready once the place for it shows:
         its part never will, until the example is drawn. */
      var place_ = step.sample && step.sample_at && find(step.sample_at);
      if (lit || place_ || Date.now() - asked > 2500) { ready(step); return; }
      setTimeout(wait, 80);
    })();
  }

  /* The sample drawn where the real part will be, in place of the empty
     state that is there now, and taken out again when the tour moves on. */
  function putExample(step) {
    var at_ = find(step.sample_at);
    if (!at_) { return null; }
    /* Only where the area is still empty. If it holds any real part a step
       drawn there lights -- results from a read somebody has made -- the
       made-up example is never put over them; the card says what to do. */
    var real = steps.some(function (s) {
      if (s.sample_at !== step.sample_at || !s.target) { return false; }
      var hit = find(s.target);
      return hit && at_.contains(hit);
    });
    if (real) { return null; }
    var el = make('div', 'tour-example');
    el.setAttribute('aria-hidden', 'true');
    el.style.setProperty('--tour-colour',
                         root.style.getPropertyValue('--tour-colour'));
    el.innerHTML = step.sample;
    var hidden = [];
    if (step.sample_how === 'after') {
      at_.after(el);
    } else {
      Array.prototype.forEach.call(at_.children, function (child) {
        hidden.push([child, child.style.display]);
        child.style.display = 'none';
      });
      at_.appendChild(el);
    }
    example = {el: el, hidden: hidden};
    return el;
  }
  function takeExample() {
    if (!example) { return; }
    example.el.remove();
    example.hidden.forEach(function (h) { h[0].style.display = h[1]; });
    example = null;
  }

  /* Scrolled to where the card fits beside it. Centred, a part with room
     for the card neither above nor below had the card laid over it; the
     part goes as high as it needs to for the card to sit underneath. */
  function bring(el) {
    el.scrollIntoView({block: 'nearest', inline: 'nearest'});
    var vh = window.innerHeight, r = el.getBoundingClientRect();
    var h = r.height + 2 * PAD, room = h + GAP + card.offsetHeight;
    var top = room <= vh - 32 ? Math.max(16, (vh - room) / 2) : 16;
    window.scrollBy({top: r.top - PAD - top, behavior: 'smooth'});
  }

  function ready(step) {
    example_ = false;
    if (!lit && step.target && step.sample && step.sample_at) {
      var el = putExample(step), part = null;
      /* The step's own part, where the example holds it -- the tick in a
         header, the button in a bar -- or else the whole example. */
      if (el) {
        try { part = el.querySelector(step.target); } catch (e) {}
        lit = part && part.getBoundingClientRect().height > 0 ? part : el;
        example_ = true;
      }
    }
    draw(step);
    if (lit) { bring(lit); }
    from = now;
    since = performance.now();
    settled = false;
    placedFor = '';
  }

  function draw(step) {
    card.textContent = '';
    var bar = make('div', 'tour-bar'), fill = make('div');
    fill.style.width = ((at + 1) / steps.length * 100) + '%';
    bar.appendChild(fill);
    card.appendChild(bar);
    var inner = make('div', 'tour-inner');
    var top = make('div', 'tour-top');
    top.appendChild(make('span', 'tour-count',
                         'Step ' + (at + 1) + ' of ' + steps.length));
    if (step.section) {
      top.appendChild(make('span', 'tour-section', step.section));
    }
    var x = make('button', 'tour-x', '\\u00d7');
    x.type = 'button';
    x.setAttribute('aria-label', 'End the tour');
    x.onclick = close;
    top.appendChild(x);
    inner.appendChild(top);
    inner.appendChild(make('h3', 'tour-title', step.title));
    var body = make('div', 'tour-body');
    String(step.body || '').split(/\\n\\s*\\n/).forEach(function (para) {
      if (para.trim()) { body.appendChild(make('p', '', para.trim())); }
    });
    inner.appendChild(body);
    if (step.points && step.points.length) {
      var list = make('ul', 'tour-points');
      step.points.forEach(function (p) { list.appendChild(make('li', '', p)); });
      inner.appendChild(list);
    }
    var example = step.target && !lit && step.sample;
    card.classList.toggle('wide', !!example);
    if (example) {
      var box = make('div', 'tour-sample');
      box.appendChild(make('div', 'tour-sample-tag', 'Example'));
      var shows = make('div', 'tour-sample-body');
      shows.setAttribute('aria-hidden', 'true');
      shows.innerHTML = step.sample;
      box.appendChild(shows);
      inner.appendChild(box);
      setTimeout(function () {
        shows.classList.toggle('clipped',
                               shows.scrollHeight > shows.clientHeight + 2);
      }, 0);
    }
    if (step.target && !lit && (step.absent || step.elsewhere)) {
      inner.appendChild(make('div', 'tour-absent',
                             step.absent || step.elsewhere));
    } else if (example_) {
      inner.appendChild(make('div', 'tour-absent',
        'What is lit is an example, with made-up data. ' +
        (step.absent || step.elsewhere || '')));
    }
    var foot = make('div', 'tour-foot');
    var dots = make('div', 'tour-dots');
    steps.forEach(function (_s, n) {
      var d = make('button', n === at ? 'on' : (n < at ? 'done' : ''));
      d.type = 'button';
      d.setAttribute('aria-label', 'Step ' + (n + 1));
      d.onclick = function () { go(n); };
      dots.appendChild(d);
    });
    foot.appendChild(dots);
    var back = make('button', 'tour-btn', 'Back');
    back.type = 'button';
    back.hidden = at === 0;
    back.onclick = function () { go(at - 1); };
    var next = make('button', 'tour-btn go',
                    at === steps.length - 1 ? 'Done' : 'Next');
    next.type = 'button';
    next.onclick = function () { go(at + 1); };
    foot.appendChild(back);
    foot.appendChild(next);
    inner.appendChild(foot);
    if (at === 0) {
      inner.appendChild(make('div', 'tour-keys',
        'Arrow keys to move, Esc to leave. The button by the page title ' +
        'brings this back.'));
    }
    card.appendChild(inner);
    setTimeout(function () { if (next.isConnected) { next.focus(); } }, 0);
  }

  /* Where the light should be this frame: round the part, as it is now. */
  function wanted() {
    var vw = window.innerWidth, vh = window.innerHeight;
    if (lit && !lit.isConnected) { lit = find(steps[at].target); }
    if (!lit) { return {l: vw / 2, t: vh / 2, w: 0, h: 0, none: true}; }
    var r = lit.getBoundingClientRect();
    var l = Math.max(4, r.left - PAD), t = Math.max(4, r.top - PAD);
    var rr = Math.min(vw - 4, r.right + PAD);
    var b = Math.min(vh - 4, r.bottom + PAD);
    return {l: l, t: t, w: Math.max(0, rr - l), h: Math.max(0, b - t),
            none: false};
  }

  function follow(time) {
    if (!root) { return; }
    frame = requestAnimationFrame(follow);
    var want = wanted(), at_ = want;
    /* Glides from where it was over the first quarter second, towards
       where the part is in this frame -- so a part that is still moving
       (scrolling in, loading) is caught, not missed. */
    if (from && time - since < GLIDE) {
      var k = (time - since) / GLIDE;
      k = 1 - Math.pow(1 - k, 3);
      at_ = {l: from.l + (want.l - from.l) * k,
             t: from.t + (want.t - from.t) * k,
             w: from.w + (want.w - from.w) * k,
             h: from.h + (want.h - from.h) * k, none: want.none};
    }
    now = at_;
    spot.classList.toggle('none', want.none);
    spot.style.left = at_.l + 'px'; spot.style.top = at_.t + 'px';
    spot.style.width = at_.w + 'px'; spot.style.height = at_.h + 'px';
    var said = [Math.round(want.l), Math.round(want.t), Math.round(want.w),
                Math.round(want.h), card.offsetWidth, card.offsetHeight,
                window.innerWidth, window.innerHeight].join(',');
    if (said !== placedFor) { placedFor = said; place(want); }
    if (!settled && time - since > GLIDE) {
      settled = true;
      card.classList.remove('moving');
    }
  }

  /* One frame now, without waiting for the browser's next: for a page that
     has just moved something under the light. */
  T.frame = function () { if (root) { follow(performance.now()); } };

  function place(s) {
    var vw = window.innerWidth, vh = window.innerHeight;
    /* Its whole height, not as cut down below: deciding by the cut-down
       height would undo the cut on the next frame. */
    var cw = card.offsetWidth, ch = card.scrollHeight, left, top;
    var cap = '';
    if (s.none) {
      left = (vw - cw) / 2; top = (vh - ch) / 2;
    } else {
      var sr = s.l + s.w, sb = s.t + s.h;
      var below = vh - sb - GAP - 16, above = s.t - GAP - 16;
      /* Below if it fits, then above, then beside; then the larger of
         above and below with the card scrolling inside itself; and only
         then over the bottom of the screen. The card must never cover the
         part it explains when there is anywhere else to put it. */
      if (ch <= below) { top = sb + GAP; left = s.l; }
      else if (ch <= above) { top = s.t - GAP - ch; left = s.l; }
      else if (sr + GAP + cw <= vw) { left = sr + GAP; top = s.t; }
      else if (s.l - GAP - cw >= 0) { left = s.l - GAP - cw; top = s.t; }
      else if (Math.max(below, above) >= 220) {
        var room = Math.max(below, above);
        cap = room + 'px';
        left = s.l;
        top = below >= above ? sb + GAP : s.t - GAP - room;
        ch = room;
      }
      else { left = (vw - cw) / 2; top = vh - ch - 16; }
    }
    card.style.maxHeight = cap;
    card.style.left = Math.round(Math.min(Math.max(16, left),
                                          vw - cw - 16)) + 'px';
    card.style.top = Math.round(Math.min(Math.max(16, top),
                                         vh - ch - 16)) + 'px';
  }

  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-tour-start]');
    if (b) { T.start(b.dataset.tourStart); }
  });
})();
</script>"""
