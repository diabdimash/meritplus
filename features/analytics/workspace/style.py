"""The page's own stylesheet, in one place."""


CSS = '''
<style>
.ws-card {
  --line:  #e2e5e8;
  --ink:   #16181d;
  --muted: #6b7280;
  --faint: #9aa0a6;
  --edge:  #cfd4da;
  --hair:  #f1f3f5;
  --rule:  #eef0f3;
  --inset: #fafbfc;
  --wash:  #f2f5f9;
  --accent: #1f3a5f;
  --deep:  #16283f;

/* The card is as tall as it needs to be and the page scrolls it. Fixed to
   the viewport with its two columns scrolling inside, a window ended up with
   three scrollbars -- one for the page, one for the fleet and one for the
   rail -- and no way to see the bottom of one without losing the top of
   another. */
  /* No width of its own. It held max-width: 1320px and centred itself, which
     is the page's business and was a second copy of a number the page already
     had -- so when --page-width became a floor and the column grew, the card
     went on drawing at 1320 inside it. It fills what it is given. */
  display: flex; flex-direction: column; width: 100%; box-sizing: border-box;
  background: #fff; border: 1px solid var(--edge); border-radius: 10px;
  box-shadow: 0 14px 38px rgba(22,24,29,.13), 0 2px 6px rgba(22,24,29,.05);
  overflow: hidden;
}

.ws-bare { display: contents; }
.ws-eyebrow {
  font-size: .62rem; font-weight: 650; letter-spacing: .09em;
  text-transform: uppercase; color: var(--faint);
}
/* Drawn, not typed. The character it used to be is a "small" triangle by
   definition and Inter does not carry it, so its size came from whichever
   font the machine fell back to. Ten pixels wide, a stroke that matches the
   weight of the words beside it, and the same on every machine. */
.ws-caret {
  flex: none; width: 10px; height: 6px; fill: none; stroke: currentColor;
  stroke-width: 1.5; stroke-linecap: round; stroke-linejoin: round;
  color: var(--muted); transition: transform .12s ease;
}
.ws-caret.on { transform: rotate(180deg); }
/* An inline caret needs lifting onto the words' optical centre; a caret that
   is a flex item is already centred by the row it sits in. */
.ws-link-row { display: inline-flex; align-items: center; gap: 6px; }
.ws-dot {
  display: inline-block; flex: none; width: 11px; height: 11px;
  border-radius: 50%; box-sizing: border-box; border: 3px solid currentColor;
}
.ws-dot.big { width: 13px; height: 13px; border-width: 4px; }

/* -- the bar along the top --------------------------------------------- */
.ws-head {
  flex: none; display: flex; align-items: center; justify-content: space-between;
  gap: 24px; flex-wrap: wrap; padding: 15px 30px 14px;
  border-bottom: 1px solid var(--line);
}
.ws-head-left {
  display: flex; align-items: center; gap: 14px; flex-wrap: wrap;
  min-width: 0; row-gap: 4px;
}
.ws-head-right { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
/* Placeholders, breathing slowly. Slow on purpose: a fast pulse reads as
   something going wrong, and nothing is. */
.ws-skel {
  border-radius: 5px; background: var(--rule); flex: none;
  animation: ws-breathe 1.8s ease-in-out infinite;
}
@keyframes ws-breathe { 0%, 100% { opacity: 1 } 50% { opacity: .5 } }
.ws-skel-track { width: 100%; border-radius: 2px; margin: 16px 0 20px; }
.ws-strip-skel { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.ws-skel-stage {
  gap: 7px; border-top-color: var(--line); cursor: default;
}
.ws-skel-rack { gap: 6px; padding-top: 22px; justify-content: center; }
.ws-skel-jt {
  width: 34px; height: 34px; border-radius: 50%; box-sizing: border-box;
  border: 4px solid var(--rule);
  animation: ws-breathe 1.8s ease-in-out infinite;
}

.ws-unread { padding: 34px 30px 10px; text-align: center; }
.ws-unread-head { font-size: 1rem; font-weight: 620; display: block; }
.ws-unread-words {
  font-size: .82rem; color: var(--muted); line-height: 1.6; display: block;
  max-width: 52ch; margin: 8px auto 0;
}
.ws-unread-note { font-size: .78rem; color: var(--accent); display: block;
  margin-top: 12px; }

.ws-picker { position: relative; }
.ws-rigs {
  display: inline-flex; align-items: center; gap: 10px; height: 36px;
  padding: 0 13px; border: 1px solid var(--edge); border-radius: 8px;
  background: #fff; cursor: pointer; font-family: inherit;
}
.ws-rigs:hover { background: var(--inset); }
.ws-rigs-words {
  font-size: .84rem; font-weight: 560; color: var(--ink); white-space: nowrap;
  max-width: 220px; overflow: hidden; text-overflow: ellipsis;
}
.ws-btn {
  display: inline-flex; align-items: center; height: 36px; padding: 0 17px;
  border: 1px solid var(--edge); border-radius: 8px; background: #fff;
  color: var(--muted); font-family: inherit; font-size: .82rem; cursor: pointer;
}
.ws-btn.go {
  border-color: var(--accent); background: var(--accent); color: #fff;
  font-weight: 560;
}
.ws-btn.go:hover { background: var(--deep); }

.ws-menu {
  position: absolute; z-index: 9; top: calc(100% + 6px); right: 0; width: 340px;
  border: 1px solid var(--edge); border-radius: 8px; background: #fff;
  box-shadow: 0 12px 28px rgba(22,24,29,.16);
}
.ws-search-wrap { padding: 9px 10px; border-bottom: 1px solid var(--rule); }
.ws-search {
  width: 100%; box-sizing: border-box; height: 32px; padding: 0 10px;
  border: 1px solid var(--line); border-radius: 6px; font-family: inherit;
  font-size: .79rem; color: var(--ink); outline: none;
}
.ws-search:focus { border-color: var(--accent); }
.ws-menu-list { max-height: 264px; overflow-y: auto; padding: 5px; }
.ws-menu-row {
  display: flex; align-items: center; gap: 9px; width: 100%; padding: 7px 9px;
  border: 0; border-radius: 6px; background: none; cursor: pointer;
  font-family: inherit; font-size: .79rem; text-align: left; color: var(--ink);
}
.ws-menu-row:hover { background: var(--inset); }
/* Named apart from the timeline's month tick, which is also a `.ws-tick`
   and sets `width: 100%`. Sharing the name, the later rule won: the tick box
   in the rig menu came out three hundred pixels wide and squeezed every rig
   name beside it to nothing. */
.ws-check {
  display: inline-flex; align-items: center; justify-content: center;
  width: 15px; height: 15px; flex: none; border-radius: 3px; font-size: .6rem;
  color: #fff; border: 1px solid var(--edge); background: #fff;
}
.ws-check.on { border-color: var(--accent); background: var(--accent); }
/* `flex: 1; min-width: 0` or the name is a flex item that shrinks to
   nothing: it measured nought by nineteen while its text needed a hundred
   and twenty-one, so every rig in the menu was an empty row that could still
   be clicked. */
.ws-menu-name {
  flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap;
}
.ws-menu-n {
  margin-left: auto; flex: none; font-family: "IBM Plex Mono", ui-monospace,
  monospace; font-size: .72rem; color: var(--faint);
}
.ws-menu-foot {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 8px 12px; border-top: 1px solid var(--rule); background: var(--inset);
}
.ws-menu-count { font-size: .72rem; color: var(--muted); }
.ws-menu-acts { display: flex; gap: 12px; }
.ws-link {
  border: 0; background: none; padding: 0; font-family: inherit;
  font-size: .76rem; color: var(--accent); cursor: pointer;
}
.ws-link.quiet { color: var(--muted); }
.ws-empty { padding: 14px 9px; font-size: .78rem; color: var(--faint); }
.ws-no-match {
  display: none; padding: 14px 9px; font-size: .78rem; color: var(--faint);
}

/* -- where the numbers came from --------------------------------------- */
.ws-source-words { font-size: .74rem; color: var(--faint); }
.ws-source-note { font-size: .72rem; color: var(--muted); }
.ws-merit {
  flex-basis: 100%; border-top: 1px solid var(--rule); margin-top: 4px;
  padding: 12px 0 6px;
}
.ws-chips { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 7px; }
.ws-pill {
  padding: 4px 11px; border-radius: 999px; cursor: pointer; font-family: inherit;
  font-size: .76rem; border: 1px solid var(--line); background: #fff;
  color: var(--faint);
}
.ws-pill.on { border-color: var(--accent); background: var(--accent); color: #fff; }
/* Six fields on one grid rather than six rows down the left edge. Auto-fit
   so the panel is three across at full width and folds to two and then one
   without a breakpoint being named -- Quasar owns the breakpoint class
   names, and three controls on this page have vanished into one. */
.ws-merit-grid {
  display: grid; gap: 18px 26px;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
}
/* Three across at full width, which puts the three sets of chips on one row
   and the three narrow controls on the next -- and folds to two and then
   one without a breakpoint being named, because Quasar owns those names and
   three controls on this page have vanished into one. */
.ws-field {
  display: flex; flex-direction: column; gap: 6px; min-width: 0;
  align-content: start;
}
.ws-field-k {
  font-size: .72rem; font-weight: 600; color: var(--ink); cursor: help;
  align-self: flex-start;
}
.ws-field-in { display: flex; align-items: center; min-height: 26px; }

.ws-date {
  padding: 3px 7px; border: 1px solid var(--line); border-radius: 3px;
  background: #fff; color: var(--ink); font-family: inherit; font-size: .75rem;
}
.ws-date:focus {
  outline: none; border-color: var(--accent);
  box-shadow: 0 0 0 2px var(--accent-soft);
}
.ws-source-dirty {
  font-size: .71rem; font-weight: 600; color: #8a6100;
}

/* -- the strip of counts ------------------------------------------------ */
.ws-strip {
  flex: none; display: grid; gap: 1px; background: var(--line);
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  border-bottom: 1px solid var(--line);
}
.ws-soon {
  display: flex; align-items: center; gap: 6px; margin-left: 18px;
  padding-left: 18px; border-left: 1px solid var(--line);
}
.ws-soon-k { font-size: .72rem; color: var(--muted); white-space: nowrap; }
.ws-soon-in {
  width: 52px; padding: 3px 6px; border: 1px solid var(--line);
  border-radius: 3px; background: #fff; color: var(--ink);
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .78rem;
  font-variant-numeric: tabular-nums; text-align: right;
}
.ws-soon-in:focus {
  outline: none; border-color: var(--accent);
  box-shadow: 0 0 0 2px var(--accent-soft);
}
.ws-stage {
  display: flex; flex-direction: column; align-items: flex-start; gap: 3px;
  width: 100%; box-sizing: border-box; padding: 11px 16px 12px;
  border: 0; border-top: 3px solid transparent; cursor: pointer;
  background: #fff; text-align: left;
}
.ws-stage.quiet { background: var(--inset); }
.ws-stage.off { background: var(--inset); }
.ws-stage.on { background: var(--wash); box-shadow: inset 0 -2px 0 var(--accent); }
.ws-stage.flat { cursor: default; }
.ws-stage.flat .ws-stage-count, .ws-stage.flat .ws-stage-label {
  color: var(--faint);
}
.ws-owed-head {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 10px;
}
.ws-owed-note { font-size: .66rem; color: var(--faint); }
.ws-owed-row { align-items: flex-start; }
.ws-owed-row:hover { background: var(--inset); }
.ws-owed-row .ws-dot { margin-top: 6px; flex: none; }
.ws-owed-body { min-width: 0; flex: 1; }
.ws-owed-line {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 8px;
}
.ws-owed-joint {
  font-size: .78rem; font-weight: 600; color: var(--ink);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ws-owed-when {
  flex: none; font-family: "IBM Plex Mono", ui-monospace, monospace;
  font-size: .68rem; color: var(--muted); font-variant-numeric: tabular-nums;
}
.ws-owed-when.late { color: #a32b23; font-weight: 600; }
.ws-owed-more {
  width: 100%; margin-top: 8px; padding: 7px 8px; border: 1px dashed var(--line);
  border-radius: 4px; background: none; color: var(--muted);
  font-family: inherit; font-size: .7rem; cursor: pointer;
}
.ws-owed-more:hover { border-color: var(--accent); color: var(--accent); }
.ws-stage-count {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: 1.35rem;
  font-weight: 600; letter-spacing: -.02em; line-height: 1.1;
  font-variant-numeric: tabular-nums; color: var(--ink);
}
.ws-stage.off .ws-stage-count { color: #c3c9d1; }
.ws-stage.quiet .ws-stage-count { color: var(--muted); }
.ws-stage-name { display: flex; align-items: center; gap: 8px; min-width: 0; }
.ws-stage-label {
  font-size: .75rem; overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap;
}
.ws-stage.off .ws-stage-label { color: #b9bfc6; }
.ws-stage.quiet .ws-stage-label { color: var(--faint); }

/* -- the filter bar ----------------------------------------------------- */
.ws-filters {
  flex: none; display: flex; align-items: center; gap: 8px 20px;
  flex-wrap: wrap; padding: 7px 30px 8px; border-bottom: 1px solid var(--line);
  background: var(--inset);
}
.ws-filter-left, .ws-filter-right {
  display: flex; align-items: center; gap: 9px; flex-wrap: wrap;
}
.ws-filter-right { margin-left: auto; gap: 10px; }
.ws-grade {
  display: inline-flex; align-items: center; padding: 1px 9px 2px;
  border-radius: 6px; cursor: pointer; font-family: inherit; font-size: .78rem;
  font-weight: 650; font-variant-numeric: tabular-nums; background: #fff;
  border: 1px solid var(--line); border-bottom-width: 2px;
}
.ws-grade.on {
  background: var(--accent); border-color: var(--accent); color: #fff;
}
/* The grade is the thing; how many there are of it is a footnote, so it is
   set light against the grade's own weight. */
.ws-grade-n {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .7rem;
  font-weight: 400; font-variant-numeric: tabular-nums; margin-left: 6px;
  color: var(--faint);
}
.ws-grade.on .ws-grade-n { color: #fff; }
/* Four and five are filled, so their count has to be legible on the fill
   rather than against the page. */
.ws-grade[style*="#fff"] .ws-grade-n { color: rgba(255, 255, 255, .78); }
.ws-summary-cond { display: inline-flex; align-items: center; gap: 6px; }
/* The same chip as the filter bar, a shade smaller: it is a control inside a
   sentence here rather than one of a row of five. */
.ws-grade-step { padding: 0 7px 1px; font-size: .74rem; }
.ws-toggle {
  padding: 2px 12px 3px; border-radius: 8px; cursor: pointer;
  font-family: inherit; font-size: .76rem; border: 1px solid var(--line);
  background: #fff; color: var(--muted);
}
.ws-toggle.on { border-color: var(--accent); background: var(--accent); color: #fff; }
.ws-reset {
  border: 0; background: none; font-family: inherit; font-size: .76rem;
  color: var(--muted); cursor: pointer; text-decoration: underline dotted;
  padding: 0;
}
.ws-tabs {
  display: flex; border: 1px solid var(--line); border-radius: 8px;
  overflow: hidden; background: #fff;
}
.ws-tabs { align-items: stretch; height: 23px; }
.ws-tab {
  display: flex; align-items: center; padding: 0 12px; border: 0;
  cursor: pointer; font-family: inherit; font-size: .73rem; white-space: nowrap;
  background: transparent; color: var(--muted);
  border-right: 1px solid var(--line);
}
.ws-tab:last-child { border-right: 0; }
.ws-tab.on { background: var(--accent); color: #fff; font-weight: 620; }

/* -- the two columns ---------------------------------------------------- */
.ws-main { display: flex; align-items: stretch; }
.ws-left { flex: 1; min-width: 0; }
/* The rail follows the page down rather than scrolling on its own, so a
   joint stays readable while the fleet beside it is scrolled. */
.ws-rail { width: 330px; flex: none; border-left: 1px solid var(--line); }
.ws-rail-inner { position: sticky; top: 12px; }

/* -- movement ----------------------------------------------------------- */
/* Only what changes on a click, and only colour and shadow -- nothing that
   moves an element, because half this page is numbers lining up in columns
   and a transition on width or padding makes them wander while they settle.
   150ms is about the shortest that still reads as a change rather than a
   redraw. */
.ws-stage, .ws-grade, .ws-pill, .ws-toggle, .ws-disc, .ws-number,
.ws-owed-row, .ws-menu-row, .ws-tab, .ws-link, .ws-reset, .ws-btn,
.ws-cell, .ws-summary-row {
  transition: background-color .15s ease, color .15s ease,
              border-color .15s ease, box-shadow .15s ease, opacity .15s ease;
}
.ws-numbers { transition: opacity .2s ease; }
/* Nothing fades in on a redraw. There was a rule here that faded the card's
   contents up from half opacity, meant for a read landing -- but every click
   on this page redraws the whole card, so it ran on all of them and the page
   flickered on each one. An animation tied to "the DOM was rebuilt" is
   really tied to "somebody clicked", which is the one moment they need
   feedback that is instant.

   What is left animates only while something is genuinely happening: the
   line while Merit is waited on, the bar where a value has not arrived, and
   the mark on a component somebody has just opened a record at. */

/* Somebody who has asked not to be moved is not moved. */
@media (prefers-reduced-motion: reduce) {
  .ws-skel-bit, .ws-busy-line i { animation: none; }
  .ws-stage, .ws-grade, .ws-pill, .ws-toggle, .ws-disc, .ws-number,
  .ws-owed-row, .ws-menu-row, .ws-tab, .ws-link, .ws-reset, .ws-btn,
  .ws-cell, .ws-summary-row, .ws-numbers { transition: none; }
}

/* -- narrower than the page was drawn for ------------------------------- */
/* Widths, not device names: the page has to hold together on a laptop, in a
   half-screen window and beside a browser's own dev tools, and none of those
   is a breakpoint anybody named. Every rule here only ever relaxes a fixed
   width -- nothing is hidden, because a control that vanishes at 1100px is
   a control somebody cannot find. */
@media (max-width: 1180px) {
  /* The rail goes under the fleet rather than squeezing it. Its own width
     was the last fixed one on the page. */
  .ws-main { flex-direction: column; }
  .ws-rail {
    width: auto; border-left: 0; border-top: 1px solid var(--line);
  }
  .ws-rail-inner { position: static; }
  .ws-key { grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); }
}
@media (max-width: 900px) {
  .ws-head { flex-wrap: wrap; gap: 12px; }
  .ws-filters, .ws-head, .ws-busy, .ws-trouble, .ws-short,
  .ws-discs, .ws-fleet, .ws-when { padding-left: 18px; padding-right: 18px; }
  .ws-strip { grid-template-columns: repeat(auto-fit, minmax(132px, 1fr)); }
  .ws-owed, .ws-summary, .ws-summary-rows, .ws-picked, .ws-sheet {
    padding-left: 18px; padding-right: 18px;
  }
  .ws-trouble { flex-wrap: wrap; }
  .ws-trouble-acts { margin-left: 0; }
}
@media (max-width: 640px) {
  .ws-filter-right { margin-left: 0; }
  .ws-merit-grid { grid-template-columns: minmax(0, 1fr); }
}

/* -- what is folded away ------------------------------------------------ */
.ws-discs { padding: 13px 30px; border-bottom: 1px solid var(--line); }
.ws-disc-row { display: flex; gap: 9px; flex-wrap: wrap; align-items: center; }
.ws-disc {
  display: inline-flex; align-items: center; gap: 8px; padding: 2px 12px 3px;
  border-radius: 8px; cursor: pointer; font-family: inherit; font-size: .76rem;
  border: 1px solid var(--line); background: #fff; color: var(--ink);
}
.ws-disc.on { border-color: var(--edge); background: var(--wash); }
.ws-cell-chip {
  display: inline-flex; align-items: center; gap: 8px; padding: 5px 11px;
  border-radius: 8px; background: #eef1f5; font-size: .75rem; color: var(--accent);
}
.ws-x {
  border: 0; background: none; padding: 0; color: inherit; font-size: .85rem;
  line-height: 1; cursor: pointer; font-family: inherit;
}
.ws-x.big {
  width: 26px; height: 26px; flex: none; display: flex; align-items: center;
  justify-content: center; border-radius: 6px; color: var(--muted);
  font-size: 1rem;
}
.ws-x.big:hover { background: var(--rule); color: var(--ink); }

.ws-panel { padding-top: 14px; }
.ws-panel-head {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 16px; flex-wrap: wrap; margin-bottom: 9px;
}
.ws-panel-words { font-size: .74rem; color: var(--muted); }
.ws-panel-hint { font-size: .72rem; color: var(--faint); }
.ws-matrix { display: grid; gap: 3px; align-items: stretch; }
.ws-matrix-col {
  font-size: .66rem; color: var(--muted); text-align: center; line-height: 1.25;
}
.ws-matrix-row { display: flex; align-items: center; font-size: .74rem; color: var(--muted); }
.ws-cell {
  min-height: 38px; border: 0; border-radius: 6px; font-family: inherit;
  font-weight: 700; font-size: .92rem; font-variant-numeric: tabular-nums;
  cursor: pointer; outline: none;
}
.ws-cell.empty { font-weight: 400; font-size: .7rem; cursor: default; }
.ws-cell.on { outline: 2px solid var(--ink); outline-offset: -1px; }

.ws-numbers {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(272px, 1fr));
  gap: 14px 40px; padding-top: 16px;
}
.ws-numbers-head {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 12px; padding-bottom: 7px; border-bottom: 1px solid var(--edge);
}
.ws-numbers-note { font-size: .68rem; color: var(--faint); }
.ws-number {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 14px; width: 100%; box-sizing: border-box; padding: 9px 2px; border: 0;
  border-bottom: 1px solid var(--hair); background: none; font-family: inherit;
  text-align: left; cursor: pointer;
}
/* No rule under the last of each group. It closed nothing off -- there is
   only white space beneath it -- and read as a row that had lost its
   contents.

   Matched on the wrapper, not the button: every row is emitted through
   `_html`, which puts each one in a display:contents div of its own, so
   `.ws-number:last-child` was true of all six and took every rule out. */
.ws-numbers > div > :last-child .ws-number { border-bottom: 0; }
.ws-number.flat { cursor: default; }
.ws-number-k {
  font-size: .78rem; min-width: 0; overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap; color: var(--ink);
}
.ws-number.flat .ws-number-k { color: var(--muted); }
.ws-number-u {
  margin-left: 7px; font-size: .64rem; letter-spacing: .04em;
  text-transform: uppercase; color: var(--faint);
}
.ws-number-v {
  display: flex; align-items: baseline; gap: 8px; flex: none;
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: 1.05rem;
  font-weight: 600; letter-spacing: -.02em; font-variant-numeric: tabular-nums;
}
.ws-number-go { font-size: .8rem; color: var(--faint); }
/* Merit's own figure in the unit the rest of the page counts in. */
.ws-number-mine {
  font-family: "Inter", system-ui, sans-serif; font-size: .7rem;
  font-weight: 500; color: var(--faint); white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.ws-timing { padding: 4px 0 8px; }
.ws-timing-verdict {
  font-size: .8rem; font-weight: 600; color: var(--ink); margin-bottom: 8px;
}
.ws-timing-body {
  margin: 0; padding: 12px 14px; overflow-x: auto; background: var(--inset);
  border: 1px solid var(--line); border-radius: 4px;
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .7rem;
  line-height: 1.55; color: var(--ink); white-space: pre;
}
.ws-timing-foot {
  display: flex; align-items: baseline; gap: 12px; padding-top: 7px;
}
.ws-timing-note { font-size: .71rem; color: var(--faint); }
/* The figures answer a question nobody is asking any more. Marked rather
   than hidden: a number that came from Merit is still worth seeing, and
   blanking the panel would look like Merit had answered nought. */
.ws-numbers-stale {
  margin: 14px 0 2px; padding: 8px 11px; border-radius: 4px;
  background: #fdf6e8; border-left: 3px solid #8a6100;
  font-size: .73rem; color: var(--ink);
}
.ws-numbers-stale + .ws-numbers { opacity: .62; }
/* A panel the page draws rather than this file. It brings its own
   furniture, so it is given a plain box and left alone. */
.ws-guest { padding: 6px 0 2px; }
.ws-numbers-none { padding-top: 16px; font-size: .78rem; color: var(--faint); }

/* A value on its way, drawn as the space it will take. Sized to the text
   it stands in for, so nothing moves when the answer lands. */
.ws-skel-bit {
  display: inline-block; width: 46px; height: 13px; border-radius: 3px;
  background: linear-gradient(90deg, var(--inset) 25%, #e9edf1 45%,
                              var(--inset) 65%);
  background-size: 240% 100%; animation: ws-shimmer 1.3s ease-in-out infinite;
}
@keyframes ws-shimmer {
  0% { background-position: 130% 0; }
  100% { background-position: -30% 0; }
}

/* Something is happening. A line rather than a spinner: it says the page is
   busy without taking the fleet away from whoever is reading it. */
.ws-busy {
  display: flex; align-items: center; gap: 12px; padding: 7px 30px 8px;
  border-bottom: 1px solid var(--line); background: var(--wash);
}
.ws-busy-line {
  flex: 1; height: 2px; border-radius: 2px; background: var(--line);
  overflow: hidden;
}
.ws-busy-line i {
  display: block; height: 100%; width: 34%; border-radius: 2px;
  background: var(--accent); animation: ws-sweep 1.15s ease-in-out infinite;
}
@keyframes ws-sweep {
  0% { transform: translateX(-105%); }
  100% { transform: translateX(400%); }
}
.ws-busy-word { flex: none; font-size: .72rem; color: var(--muted); }

/* Merit counting more than it serves. A statement, not an alarm: reading
   again cannot change it, so it is set at the weight of a footnote. */
.ws-underserved {
  padding: 7px 30px 8px; border-bottom: 1px solid var(--line);
  background: var(--inset); font-size: .71rem; color: var(--muted);
  line-height: 1.45;
}

/* What went wrong. Not a toast: a read that failed leaves the old numbers on
   screen, and a message that fades leaves somebody reading them. */
.ws-trouble {
  display: flex; align-items: flex-start; gap: 16px;
  padding: 11px 30px 12px; border-bottom: 1px solid var(--line);
  background: #fdf2f0; border-left: 3px solid #a32b23;
}
.ws-trouble-one { min-width: 0; }
.ws-trouble-said { font-size: .76rem; font-weight: 620; color: #a32b23; }
.ws-trouble-detail {
  font-size: .7rem; color: var(--muted); line-height: 1.4;
  overflow-wrap: anywhere;
}
.ws-trouble-acts {
  margin-left: auto; display: flex; align-items: center; gap: 12px;
  flex: none;
}
.ws-btn.tight { padding: 4px 12px; font-size: .74rem; }
.ws-btn.quiet {
  background: #fff; color: var(--muted); border: 1px solid var(--line);
}
.ws-btn.quiet:hover { border-color: var(--edge); color: var(--ink); }

/* A short read. The only fault on this page that makes the numbers look
   better than they are, so it is the only one drawn in the alarm colour. */
.ws-short {
  padding: 12px 30px 13px; border-bottom: 1px solid var(--line);
  background: #fdf2f0; border-left: 3px solid #a32b23;
}
.ws-short-head {
  font-size: .78rem; font-weight: 650; color: #a32b23; margin-bottom: 3px;
}
.ws-short-line { font-size: .72rem; color: var(--ink); }
.ws-short-note { margin-top: 4px; font-size: .72rem; color: var(--muted); }

/* Three columns that each hold one whole idea: the drawing and what its
   parts mean, the condition scale, the stages. It was a nested grid with
   the flange spanning six rows and a list of letters threaded through it,
   which is why it read as a pile rather than as three things. */
/* Four columns on one row: the drawing, what its parts mean, the condition
   scale, the stages. The meanings were stacked under the drawing, which made
   that column twice the height of the other two and the panel twice as tall
   as it needed to be. */
.ws-key {
  display: grid; gap: 26px 40px; padding-top: 18px; align-items: start;
  grid-template-columns:
    auto minmax(150px, 0.9fr) minmax(0, 0.8fr) minmax(0, 1.15fr);
}
.ws-key-shape { flex: none; }
.ws-key-col { min-width: 0; display: flex; flex-direction: column; gap: 8px; }
/* Pulled in a little: the box is wider than the flange to leave room for the
   names, and that margin would otherwise read as a gap in the row. */
.ws-key-glyph { display: block; margin: -6px 0; }
/* Term and meaning in two columns rather than one line with punctuation
   holding them apart. */
/* One term to a line with its meaning under it, because beside the drawing
   there is a column's width rather than a page's. */
.ws-key-lines { display: flex; flex-direction: column; gap: 9px; }
.ws-key-term {
  font-size: .73rem; font-weight: 600; color: var(--ink); white-space: nowrap;
}
.ws-key-means-of {
  font-size: .7rem; color: var(--muted); line-height: 1.35;
  margin-top: 1px;
}
.ws-key-list { display: flex; flex-direction: column; gap: 4px; }
.ws-key-pair { display: flex; flex-direction: column; min-width: 0; }
.ws-key-item {
  display: flex; align-items: center; gap: 8px; font-size: .73rem;
  font-weight: 400; color: var(--muted);
}
.ws-key-stage { display: flex; align-items: flex-start; gap: 9px; }
.ws-key-stage-words {
  display: flex; flex-direction: column; font-size: .73rem; font-weight: 400;
}
.ws-key-means { font-size: .67rem; color: var(--faint); line-height: 1.3; }

.ws-badge {
  display: inline-flex; align-items: center; justify-content: center;
  min-width: 25px; height: 25px; padding: 0 5px; font-weight: 650;
  font-variant-numeric: tabular-nums; border-radius: 4px; font-size: .79rem;
  background: var(--inset); border: 1px solid var(--line); border-bottom-width: 2px;
}
/* Namespaced. Written `.sm` it collided with Quasar's own breakpoint class,
   which is declared inside a media query as `display: none` -- so every
   condition badge in the table was in the markup and invisible. This is the
   third time a bare utility name has done this here. */
.ws-badge.ws-sm { min-width: 22px; height: 22px; font-size: .74rem; }
/* Namespaced. A bare `none` in a class list is a name a framework can
   claim, and three controls on this page have gone missing that way. */
.ws-badge.ws-blank { border: 0; background: none; color: var(--edge); }

/* -- when each joint next needs something ------------------------------- */
.ws-when { padding: 16px 30px 18px; border-bottom: 1px solid var(--line); }
.ws-when-head {
  display: flex; align-items: flex-start; justify-content: space-between;
  gap: 24px; flex-wrap: wrap;
}
.ws-h2 { font-size: .85rem; font-weight: 620; line-height: 1.3; margin: 0; }
.ws-when-note { font-size: .74rem; color: var(--faint); margin-top: 3px; }
.ws-asof { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
.ws-asof-when { display: flex; align-items: baseline; gap: 9px; }
.ws-asof-date {
  font-size: 1.05rem; font-weight: 650; letter-spacing: -.015em;
  font-variant-numeric: tabular-nums;
}
.ws-asof-off { font-size: .72rem; color: var(--faint); font-variant-numeric: tabular-nums; }

.ws-slide { margin-top: 14px; }
.ws-range {
  -webkit-appearance: none; appearance: none; display: block; width: 100%;
  margin: 0; height: 18px; background-color: transparent; border-radius: 2px;
}
.ws-range::-webkit-slider-runnable-track { height: 4px; background: transparent; }
.ws-range::-webkit-slider-thumb {
  -webkit-appearance: none; width: 18px; height: 18px; margin-top: -7px;
  border-radius: 50%; background: #fff; border: 5px solid var(--accent);
  box-shadow: 0 1px 4px rgba(22,24,29,.4); cursor: grab;
}
.ws-range:active::-webkit-slider-thumb { cursor: grabbing; }
.ws-range::-moz-range-track { height: 4px; background: transparent; }
.ws-range::-moz-range-thumb {
  width: 18px; height: 18px; border-radius: 50%; background: #fff;
  border: 5px solid var(--accent); box-shadow: 0 1px 4px rgba(22,24,29,.4);
  cursor: grab;
}
.ws-scale { position: relative; height: 18px; margin-top: 2px; }
.ws-scale-tick {
  position: absolute; top: 0; width: 1px; height: 5px; background: #d6dae0;
}
.ws-scale-tick.on { background: var(--accent); }
.ws-scale-word {
  position: absolute; top: 7px; transform: translateX(-50%); white-space: nowrap;
  font-size: .65rem; font-variant-numeric: tabular-nums; color: var(--faint);
}
.ws-scale-word.on { font-weight: 600; color: var(--accent); }

.ws-grid {
  display: grid; grid-template-columns: minmax(0, 96px) 58px
  repeat(18, minmax(0, 1fr)); min-width: 0;
}
.ws-months { align-items: end; margin-top: 14px; }
/* Centred in its own column and ruled off from the next, so a month label
   sits over the joints that fall in it rather than between two of them. */
.ws-tick {
  display: block; width: 100%; text-align: center; border: 0;
  border-left: 1px solid var(--line);
  border-bottom: 2px solid transparent; background: transparent;
  cursor: pointer; font-family: inherit; font-size: .62rem;
  padding: 4px 0 7px; color: var(--faint); font-weight: 500;
}
.ws-tick.year { border-left-color: var(--edge); }
.ws-tick.over {
  border-left: 0; color: #a8544c; font-weight: 650; letter-spacing: -.03em;
  font-size: .58rem;
}
.ws-tick.on {
  border-bottom-color: var(--accent); background: #eef1f5; color: var(--accent);
  font-weight: 650;
}
.ws-lane { align-items: stretch; border-top: 1px solid var(--rule); min-height: 52px; }
/* Wraps rather than trails off: a rig is identified by the whole of its name,
   and "Deepwater Corcovado - Onshore Ex Paros" cut at the width of a column
   is three rigs that all read the same. */
.ws-lane-rig {
  display: flex; align-items: center; min-width: 0; font-size: .72rem;
  line-height: 1.25; color: var(--muted); padding: 4px 8px 4px 0;
  overflow-wrap: anywhere;
}
.ws-cell-lane {
  display: flex; flex-wrap: wrap; align-content: flex-start; gap: 2px;
  padding: 5px 2px; min-width: 0; border-left: 1px solid var(--rule);
}
.ws-cell-lane.first { border-left: 0; }
.ws-cell-lane.on { background: var(--wash); }
.ws-cell-lane.open {
  background: var(--wash); outline: 1px solid var(--edge); border-radius: 4px;
}
.ws-pip {
  width: 15px; height: 15px; flex: none; border: 0; border-radius: 3px;
  cursor: pointer; font-family: inherit; font-size: .6rem; font-weight: 650;
  line-height: 1; padding: 0; color: #fff;
}
.ws-pip.on { outline: 2px solid var(--accent); outline-offset: 1px; }
/* A block, not a footnote: it is the same kind of thing as the pips beside
   it -- some joints -- and it is what somebody clicks to see them. */
.ws-more {
  display: flex; align-items: center; justify-content: center;
  min-width: 15px; height: 15px; padding: 0 3px; border: 0; border-radius: 3px;
  background: var(--accent); color: #fff; font-family: inherit;
  font-size: .58rem; font-weight: 650; line-height: 1; cursor: pointer;
}
.ws-more.open { background: var(--muted); }
.ws-more:hover { filter: brightness(1.12); }

/* -- the fleet ---------------------------------------------------------- */
.ws-fleet { padding: 18px 30px 0; }
.ws-fleet-head {
  position: sticky; top: 0; z-index: 2; display: flex; align-items: baseline;
  justify-content: space-between; gap: 20px; flex-wrap: wrap;
  padding-bottom: 12px; background: #fff;
}
.ws-fleet-count { font-size: .74rem; color: var(--faint); }
.ws-fleet-body { padding-bottom: 26px; }

.ws-nothing {
  border: 1px dashed var(--edge); border-radius: 8px; padding: 34px 20px;
  text-align: center;
}
.ws-nothing-head { font-size: .88rem; font-weight: 600; display: block; }
.ws-nothing-words {
  font-size: .78rem; color: var(--muted); margin-top: 6px; line-height: 1.5;
  display: block; margin-bottom: 14px;
}

.ws-table { border-collapse: collapse; width: 100%; table-layout: fixed; }
/* The same left padding the cells have (10px), because the heading has to
   start where its column's text starts. The sort button's own padding is
   pulled back by an equal margin below, so the button can have a hit area
   without moving the word inside it. */
.ws-table th {
  border-bottom: 1px solid var(--edge); padding: 0 10px 6px; text-align: left;
  white-space: nowrap;
}
/* The heading is the control. A cell that sorts has to be reachable by a
   keyboard and has to say so to a screen reader, which a styled <th> is not
   and a button inside one is. */
.ws-sort {
  display: inline-flex; align-items: baseline; gap: 4px; padding: 2px 6px 3px;
  margin-left: -6px;
  border: 0; border-radius: 4px; background: none; cursor: pointer;
  font-family: inherit; font-size: .62rem; font-weight: 650;
  letter-spacing: .05em; text-transform: uppercase; color: var(--faint);
  transition: background-color .15s ease, color .15s ease;
}
.ws-sort:hover { background: var(--inset); color: var(--muted); }
.ws-table th.on .ws-sort { color: var(--accent); }
.ws-sort-arrow { font-size: .7rem; line-height: 1; color: var(--accent); }
/* One alignment for the whole table: every heading starts exactly where its
   data starts.

   Widths set by what each column holds.

   Every column used to pick its own: joint left, condition centred, next due
   right, type left, due in right. Read across a row, nothing lined up with
   anything, and where a right-aligned column met a left-aligned one the two
   values ended up at opposite ends of a gap the width of both. A table is
   read across as well as down, and five alignments is five columns that
   happen to be adjacent rather than one table.

   Left for all of them: every column here holds a label, a name or a short
   value rather than magnitudes anybody adds up, and tabular figures keep the
   digits under each other within a column anyway. */
.ws-table th.j { width: 9%; padding-left: 0; }
.ws-table th.r { width: 28%; }
.ws-table th.c { width: 8%; }
.ws-table th.w { width: 20%; }
.ws-table th.d { width: 12%; }
.ws-table th.t { width: 10%; }
.ws-table th.o { width: 13%; padding-right: 0; }
.ws-table td {
  border-bottom: 1px solid var(--hair); padding: 9px 10px; font-size: .8rem;
}
.ws-table td.j {
  padding-left: 0; font-family: "IBM Plex Mono", ui-monospace, monospace;
  font-weight: 500; box-shadow: inset 2px 0 0 0 transparent;
}
.ws-table td.r { color: var(--muted); overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap; }

.ws-table td.w { display: table-cell; }
.ws-table td.w .ws-dot { margin-right: 7px; vertical-align: -1px; }
.ws-table td.d {
  font-family: "IBM Plex Mono", ui-monospace, monospace;
  font-size: .78rem; font-variant-numeric: tabular-nums;
}
.ws-table td.t { font-size: .76rem; color: var(--muted); }
.ws-table td.o { padding-right: 0; }
.ws-row { cursor: pointer; }
.ws-row:hover { background: var(--inset); }
.ws-row.on { background: var(--wash); }
.ws-row.on td.j { font-weight: 600; box-shadow: inset 2px 0 0 0 var(--accent); }
.ws-days {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .78rem;
  font-variant-numeric: tabular-nums; color: var(--faint);
}
.ws-days.near { color: var(--ink); }
.ws-days.over { color: #a32b23; font-weight: 600; }
.ws-days.ws-blank { font-family: inherit; }
.ws-group td { padding: 16px 0 7px; border-bottom: 1px solid var(--edge); }
.ws-group-rig { font-size: .79rem; font-weight: 620; }
.ws-group-note { font-size: .72rem; color: var(--faint); float: right; }

.ws-shelf { margin-bottom: 26px; }
.ws-shelf-head {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 16px; flex-wrap: wrap; padding-bottom: 10px;
  border-bottom: 1px solid var(--rule);
}
.ws-shelf-rig { font-size: .8rem; font-weight: 620; }
.ws-shelf-note { font-size: .72rem; color: var(--faint); }
/* The flange is drawn on a 54 by 72 viewBox and carries its own number, so
   the tile is sized to that shape rather than to a square -- squashed into
   36 by 36 the ring went oval and the number underneath it disappeared. */
.ws-shelf-body { display: flex; flex-wrap: wrap; gap: 2px; padding-top: 12px; }
.ws-jt {
  display: flex; align-items: center; justify-content: center; flex: none;
  padding: 2px; border: 1px solid transparent; border-radius: 7px;
  cursor: pointer;
}
.ws-jt:hover { background: var(--inset); }
.ws-jt.on { border-color: var(--accent); background: var(--wash); }
.ws-jt svg { display: block; width: 42px; height: 56px; }
.ws-jt .jt { line-height: 0; }

/* -- the rail ----------------------------------------------------------- */
.ws-summary { padding: 20px 24px 18px; border-bottom: 1px solid var(--line); }
.ws-summary-count { display: flex; align-items: baseline; gap: 9px; margin-top: 8px; }
.ws-summary-n {
  font-size: 1.6rem; font-weight: 650; letter-spacing: -.02em;
  font-variant-numeric: tabular-nums; line-height: 1.1;
}
.ws-summary-of { font-size: .82rem; color: var(--muted); }
.ws-summary-rows { padding: 4px 24px 18px; }
.ws-summary-row {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 14px; padding: 9px 0; border-bottom: 1px solid var(--hair);
}
.ws-summary-k { font-size: .78rem; color: var(--muted); }
.ws-summary-v {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .86rem;
  font-weight: 600; font-variant-numeric: tabular-nums;
}
.ws-summary-note {
  padding: 0 24px 22px; font-size: .76rem; color: var(--muted); line-height: 1.55;
}
.ws-owed { padding: 2px 24px 16px; }
.ws-owed-row {
  display: flex; align-items: center; gap: 9px; padding: 7px 0;
  border-bottom: 1px solid var(--hair); cursor: pointer;
}
.ws-owed-k {
  font-size: .7rem; color: var(--muted); overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap;
}

.ws-picked { padding: 18px 24px 15px; border-bottom: 1px solid var(--line); }
.ws-picked-top {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 12px;
}
.ws-picked-who { min-width: 0; }
.ws-picked-name { display: flex; align-items: center; gap: 10px; }
.ws-picked-joint {
  font-size: 1.24rem; font-weight: 650; letter-spacing: -.016em; line-height: 1.15;
}
.ws-picked-rig {
  font-size: .78rem; color: var(--muted); margin-top: 4px; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap;
}
.ws-picked-facts {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px;
  margin-top: 14px;
}
.ws-picked-fact { font-size: .8rem; margin-top: 3px; }

.ws-band {
  padding: 12px 24px 13px; border-left: 4px solid transparent;
  border-top: 1px solid var(--line); border-bottom: 1px solid var(--line);
}
.ws-band-top { display: flex; align-items: center; gap: 9px; }
.ws-band-word { font-size: .88rem; font-weight: 650; }
.ws-band-means { font-size: .74rem; color: var(--muted); line-height: 1.45; margin-top: 3px; }
.ws-band-unfit { font-size: .74rem; font-weight: 620; color: #a32b23; line-height: 1.4; margin-top: 7px; }

/* Drawn on a 196 square viewBox and left at it. Stretched to the rail's
   width the lines slid off the ring they belong to. */
/* Variant D's switch is sized to its own words; here it sits above a column
   of rows and lines up with them, so it is given their width. */
/* `!important` because variant D sizes this row to its own words with an
   inline `width: fit-content`, and an inline style beats a rule. */
.ws-shape .nicegui-row {
  width: 100% !important; margin-left: 0 !important; margin-right: 0 !important;
}
.ws-shape .nicegui-row > div { flex: 1; text-align: center; }

/* The whole width, wrapping: variant D draws a note beside the flange when
   no record has been read, and in a 330px rail that note sat on top of it. */
.ws-shape {
  padding: 18px 20px 6px; display: flex; flex-wrap: wrap;
  justify-content: center; align-items: center; gap: 8px;
}
.ws-shape svg { display: block; flex: none; }
.ws-shape > div { min-width: 0; width: 100%; }
.ws-shape > div > div { justify-content: center; }
.ws-shape-tabs { padding: 2px 24px 16px; }

.ws-sheet { padding: 0 24px 6px; }
.ws-sheet-row {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 14px; padding: 8px 0; border-bottom: 1px solid var(--hair);
}
.ws-sheet-k { font-size: .72rem; color: var(--faint); }
.ws-sheet-v {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .79rem;
  font-weight: 560; font-variant-numeric: tabular-nums; text-align: right;
}
.ws-sheet-v.quiet { font-family: inherit; color: var(--faint); }
.ws-sheet-vs { display: flex; align-items: baseline; gap: 7px; }
.ws-sheet-note {
  font-size: .62rem; text-transform: uppercase; letter-spacing: .05em;
  color: var(--faint);
}

.ws-records { padding: 18px 24px 0; }
.ws-records-head { display: flex; align-items: baseline; gap: 8px; margin-bottom: 8px; }
.ws-records-n {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .72rem;
  color: var(--faint);
}
.ws-rec {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  width: 100%; padding: 8px 11px; margin-bottom: 6px; border: 1px solid var(--line);
  border-left: 3px solid var(--edge); border-radius: 7px; background: #fff;
  cursor: pointer;
}
.ws-rec:hover { background: var(--inset); }
.ws-rec-what { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.ws-rec-kind { font-size: .78rem; font-weight: 600; }
.ws-rec-who {
  font-size: .7rem; color: var(--muted); overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap;
}
.ws-rec-when { display: flex; flex-direction: column; gap: 2px; align-items: flex-end; flex: none; }
.ws-rec-state { font-size: .68rem; font-weight: 600; }
.ws-rec-date {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .7rem;
  color: var(--muted); font-variant-numeric: tabular-nums;
}
</style>
'''
