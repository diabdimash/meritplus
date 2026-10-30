"""
A guided tour of a page: one part lit at a time, with a card saying what it is.

A page lists its steps once, in its own `tour.py`, and hands them to
``app_shell(..., tour=STEPS)``. The shell puts a "Take the tour" button by the
page title and the tour runs in the browser from there: nothing goes back to
the server while somebody steps through it, so it costs the app nothing and
cannot disturb what the page is doing.

A step names the part it explains with a CSS selector. Much of a page only
exists once something has been read -- results, a table, a summary -- so a
step whose part is not on screen yet is not skipped: its card is shown in the
middle instead, with `absent` saying what brings that part up. The tour is
the same length every time it is taken, and the empty page is the one a new
person sees.

The tour opens by itself the first time a browser visits a page, once. That
is remembered in the browser's own storage, and where storage is refused the
tour simply waits for its button rather than opening on every visit.

Every word is put on the page as text, never as markup, so a step cannot
break the page whatever it says.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Optional, Sequence, Tuple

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
    #: A word or two over the heading, naming the part of the page this is in.
    section: str = ''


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
             'elsewhere': s.elsewhere, 'section': s.section} for s in steps]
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
  white-space: nowrap; height: 32px; padding: 0 14px; margin-top: 2px; border-radius: 999px;
  border: 1px solid var(--border-strong); background: var(--surface);
  font-family: inherit; font-size: .78rem; font-weight: 550;
  color: var(--text-muted); cursor: pointer;
  transition: border-color .15s, color .15s;
}
.tour-start:hover { border-color: var(--accent); color: var(--accent); }
.tour-start-dot {
  width: 8px; height: 8px; border-radius: 50%; background: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.tour-root { position: fixed; inset: 0; z-index: 9000; }
.tour-spot {
  position: fixed; border-radius: 10px; pointer-events: none;
  box-shadow: 0 0 0 9999px rgba(14, 22, 34, .58);
  transition: left .32s ease, top .32s ease, width .32s ease,
              height .32s ease;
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
  box-sizing: border-box; border-radius: 12px; overflow: hidden;
  background: var(--surface); color: var(--text);
  box-shadow: 0 18px 48px rgba(14, 22, 34, .28),
              0 2px 6px rgba(14, 22, 34, .12);
  transition: left .32s ease, top .32s ease, opacity .2s ease;
  font-family: inherit;
}
.tour-card.moving { opacity: 0; }
.tour-bar { height: 4px; background: var(--surface-sunken); }
.tour-bar > div {
  height: 100%; background: var(--tour-colour); transition: width .32s ease;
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
  var lit = null, frame = 0, opened = [];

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
    key = k; at = 0;
    root = make('div', 'tour-root');
    root.style.setProperty('--tour-colour', data.dataset.colour || '#1f3a5f');
    root.setAttribute('role', 'dialog');
    root.setAttribute('aria-modal', 'true');
    spot = make('div', 'tour-spot');
    card = make('div', 'tour-card');
    root.appendChild(spot);
    root.appendChild(card);
    document.body.appendChild(root);
    document.addEventListener('keydown', keys, true);
    window.addEventListener('resize', later);
    window.addEventListener('scroll', later, true);
    show();
  };

  function close() {
    if (!root) { return; }
    remember(key);
    refold();
    document.removeEventListener('keydown', keys, true);
    window.removeEventListener('resize', later);
    window.removeEventListener('scroll', later, true);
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
    if (e.key === 'Escape') { e.preventDefault(); close(); }
    else if (e.key === 'ArrowRight' || e.key === 'Enter') {
      e.preventDefault(); go(at + 1);
    } else if (e.key === 'ArrowLeft') { e.preventDefault(); go(at - 1); }
  }

  function later() {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(place);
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
    if (step.section) { top.appendChild(make('span', 'tour-section',
                                             step.section)); }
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
    if (step.target && !lit && (step.absent || step.elsewhere)) {
      inner.appendChild(make('div', 'tour-absent',
                             step.absent || step.elsewhere));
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

  /* A part inside a fold that is shut: opened for its step, and shut again
     when the tour moves on, so the page is left the way it was found. */
  function unfold(selector) {
    var first;
    try { first = document.querySelector(selector); } catch (e) { return null; }
    var shut = first && first.closest('details:not([open])');
    while (shut) {
      shut.open = true;
      opened.push(shut);
      shut = shut.parentElement && shut.parentElement.closest('details:not([open])');
    }
    return find(selector);
  }
  function refold() {
    opened.forEach(function (d) { d.open = false; });
    opened = [];
  }

  function show() {
    var step = steps[at];
    refold();
    lit = find(step.target) || unfold(step.target);
    card.classList.add('moving');
    draw(step);
    if (lit) {
      lit.scrollIntoView({block: 'center', inline: 'nearest',
                          behavior: 'smooth'});
      setTimeout(function () { place(); card.classList.remove('moving'); },
                 360);
    } else {
      place();
      card.classList.remove('moving');
    }
  }

  function place() {
    if (!root) { return; }
    var vw = window.innerWidth, vh = window.innerHeight, gap = 14, pad = 8;
    var cw = card.offsetWidth, ch = card.offsetHeight, left, top;
    if (!lit || !lit.isConnected) {
      spot.classList.add('none');
      spot.style.left = (vw / 2) + 'px'; spot.style.top = (vh / 2) + 'px';
      spot.style.width = '0px'; spot.style.height = '0px';
      left = (vw - cw) / 2; top = (vh - ch) / 2;
    } else {
      spot.classList.remove('none');
      var r = lit.getBoundingClientRect();
      var sl = Math.max(4, r.left - pad), st = Math.max(4, r.top - pad);
      var sr = Math.min(vw - 4, r.right + pad);
      var sb = Math.min(vh - 4, r.bottom + pad);
      spot.style.left = sl + 'px'; spot.style.top = st + 'px';
      spot.style.width = Math.max(0, sr - sl) + 'px';
      spot.style.height = Math.max(0, sb - st) + 'px';
      /* Below if it fits, then above, then beside, then over the bottom
         of the screen: the card must never cover the part it explains
         when there is anywhere else to put it. */
      if (sb + gap + ch <= vh) { top = sb + gap; left = sl; }
      else if (st - gap - ch >= 0) { top = st - gap - ch; left = sl; }
      else if (sr + gap + cw <= vw) { left = sr + gap; top = st; }
      else if (sl - gap - cw >= 0) { left = sl - gap - cw; top = st; }
      else { left = (vw - cw) / 2; top = vh - ch - 16; }
    }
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
