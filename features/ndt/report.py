"""
What the pile turned out to be, file by file, and the means to correct it.

Sixty joints and eight hundred files is past the size where a list of joints
tells anybody anything. The two questions that remain are "which files landed
on this joint" and "which ones did not land where I expected", and both are
answered per file or not at all.

So the joints are a table of one row per joint per tube -- four rows a joint,
always four, with the missing ones written out as missing. A gap in a column is
the thing being looked for, and a table that only lists what it has cannot show
a gap. Welds are a table of their own underneath, because how many a joint has
is not fixed and mixing a variable-length list into a fixed one hides both.

Every row can be corrected. The correction goes into an Edits, the pile is read
again from the filenames, and the counts change; nothing is edited in place, so
anything done here can be undone and nothing is lost by doing it wrong.
"""

import html as html_lib
import re
from typing import Dict, List, Optional

from nicegui import ui

from features.ndt import gather, naming

CSS = """
<style>
/* Hidden means hidden, for the things this page hides.

   `hidden` works by the browser's own `[hidden] { display: none }`, which any
   author rule setting `display` outranks. Half the things this page hides
   carry their own display -- a row is a grid, a joint in a picker is a flex
   -- so marking them hidden set a property and changed nothing on screen.
   Both searches looked as though they filtered and did not, and the check
   that read the property rather than the rendering agreed with them.

   Named one by one rather than as a blanket [hidden] rule. Tried that first:
   Quasar's own dialogs collapsed to nothing, because an app this size has
   parts that rely on outranking the browser's default themselves. */
.ndt-jrow[hidden], .ndt-jopen[hidden], .ndt-pick[hidden],
.ndt-rig-opt[hidden], .ndt-file-row[hidden], .ndt-run[hidden],
.ndt-nohit[hidden], .ndt-picks-none[hidden], .ndt-rig-none[hidden],
.ndt-rig-list[hidden] { display: none !important; }
.ndt-table { width: 100%; border-collapse: collapse; font-size: .8rem; }
.ndt-table th {
  text-align: left; font-weight: 600; font-size: .68rem; letter-spacing: .05em;
  text-transform: uppercase; color: var(--text-muted);
  padding: 7px 10px; border-bottom: 1px solid var(--border); white-space: nowrap;
}
.ndt-table td {
  padding: 5px 10px; border-bottom: 1px solid var(--border-soft, #f0f2f4);
  vertical-align: baseline;
}
/* The joint's own cell, written once per joint rather than on every row, so
   the eye groups the four tubes without a border doing it. */
/* Bounded, and wrapping. A joint id can be AMS-008-9TRANSDUCER-SPEED-125-
   2SCAN-WET, and nowrap on that pushes every other column off the screen. */
.ndt-table td.ndt-joint {
  font-weight: 600; border-bottom: none;
  max-width: 260px; width: 260px; overflow-wrap: anywhere;
}
.ndt-asfiled { font-weight: 400; font-size: .72rem; color: var(--text-faint);
               overflow-wrap: anywhere; }
.ndt-table tr.ndt-first td { border-top: 1px solid var(--border); }
.ndt-file { font-family: ui-monospace, "Cascadia Mono", Consolas, monospace;
            font-size: .74rem; word-break: break-all; }
.ndt-gone { color: #b4232a; font-weight: 600; }
.ndt-ok   { color: #2f7d5f; }
.ndt-dim  { color: var(--text-faint); }
.ndt-num  { text-align: right; font-variant-numeric: tabular-nums; }
.ndt-scroll { max-height: 620px; overflow: auto; }
.ndt-pill {
  display: inline-block; padding: 1px 7px; border-radius: 999px;
  font-size: .68rem; border: 1px solid var(--border);
}
.ndt-pill.on { background: #2f7d5f; border-color: #2f7d5f; color: #fff; }
.ndt-pill.off { background: #b4232a; border-color: #b4232a; color: #fff; }
.ndt-pill.part { background: #9c6329; border-color: #9c6329; color: #fff; }


/* The folder tree. Markup with one delegated handler, and opening a folder is
   a <details> the browser handles by itself: a tree that asked the server on
   every expand would be a round trip to look at a folder. */
.ndt-tree, .ndt-tree ul { list-style: none; margin: 0; padding: 0; }
.ndt-tree ul { margin-left: 15px; border-left: 1px solid var(--border); }
.ndt-tree li { margin: 0; }
.ndt-tree summary, .ndt-row-leaf {
  display: flex; align-items: center; gap: 7px; padding: 4px 5px;
  border-radius: 5px; font-size: .74rem; cursor: default;
  font-family: ui-monospace, Consolas, monospace;
}
.ndt-tree summary { cursor: pointer; }
.ndt-tree summary:hover, .ndt-row-leaf:hover { background: var(--surface-sunken); }
.ndt-tree summary::-webkit-details-marker { display: none; }
.ndt-tree summary::before {
  /* A drawn triangle, not a character. The glyph escape was eaten on
     the way in and became a control code, and a font missing the
     character would have failed differently but just as visibly. */
  content: ''; width: 0; height: 0; flex: none;
  border-left: 5px solid var(--text-faint);
  border-top: 4px solid transparent;
  border-bottom: 4px solid transparent;
  transition: transform .12s ease;
}
.ndt-tree details[open] > summary::before { transform: rotate(90deg); }
.ndt-row-leaf { padding-left: 21px; }
.ndt-fname { flex: 1; min-width: 0; overflow: hidden;
             text-overflow: ellipsis; white-space: nowrap; }
.ndt-fcount {
  flex: none; font-size: .71rem; color: var(--text-faint);
  font-variant-numeric: tabular-nums;
}
/* A folder left out, and everything under it. Struck through rather than
   hidden: a folder you cannot see is one you cannot put back. */
.ndt-off > summary > .ndt-fname, .ndt-off > summary > .ndt-fcount,
.ndt-row-leaf.ndt-off > .ndt-fname, .ndt-row-leaf.ndt-off > .ndt-fcount {
  text-decoration: line-through; opacity: .45;
}
/* A folder left out says "include" and is filled in, rather than saying
   "ignore" in red. What the button does next is what it should be labelled,
   and a red button on a folder somebody deliberately excluded reads as a
   fault rather than as a decision. */
.ndt-skip {
  flex: none; font: inherit; font-size: .68rem; height: 22px; padding: 0 8px;
  border-radius: 4px; cursor: pointer; background: var(--surface);
  border: 1px solid var(--border); color: var(--text-muted);
}
.ndt-skip:hover { border-color: var(--border-strong); color: var(--text); }
.ndt-skip.on {
  border-color: var(--accent); background: var(--accent); color: #fff;
}
.ndt-treebox {
  margin-top: 9px; border: 1px solid var(--border); border-radius: 6px;
  max-height: 280px; overflow: auto; padding: 6px;
}

/* A panel that folds. The open state is restored from the server on every
   redraw, because the page rebuilds itself whenever a correction is made and
   a section somebody opened must not close under them. */
.ndt-fold { border: 1px solid var(--border); border-radius: 8px;
            background: var(--surface); }
.ndt-fold + .ndt-fold { margin-top: 12px; }
.ndt-fold > summary {
  display: flex; align-items: center; gap: 9px; cursor: pointer;
  padding: 12px 16px; list-style: none; border-radius: 8px;
}
.ndt-fold > summary::-webkit-details-marker { display: none; }
.ndt-fold > summary:hover { background: var(--surface-sunken); }
/* The caret sits at the far end rather than in front of the name, so a fold
   reads as a heading with a control on it rather than as a bullet. Drawn
   rather than typed: the glyph escape was eaten on the way in once already
   and came out as a control code. */
.ndt-fold > summary::after {
  content: ''; width: 0; height: 0; flex: none; margin-left: auto;
  border-top: 5px solid var(--text-muted);
  border-left: 4px solid transparent; border-right: 4px solid transparent;
  transition: transform .12s ease;
}
.ndt-fold[open] > summary::after { transform: rotate(180deg); }
.ndt-fold > summary:hover::after { border-top-color: var(--text); }
.ndt-fold[open] > summary { border-bottom: 1px solid var(--border);
                            border-radius: 8px 8px 0 0; }
/* The same heading as the cards in the rail above, so the steps read as
   several of a kind rather than two cards and a fold. */
.ndt-fold-name {
  font-size: .8rem; font-weight: 600; letter-spacing: .03em;
  text-transform: uppercase; color: var(--text-muted); flex: none;
}
/* What the section says while it is shut, so it does not have to be opened
   to be understood. */
/* The spacing lives here rather than on the summary's flex gap: both spans
   are emitted in one ui.html, which wraps them in a div of its own, so they
   are one flex item and the gap never falls between them. */
/* Beside the name rather than against the right edge, because it finishes
   the sentence the name starts, and the caret has the right edge. */
.ndt-fold-note {
  font-size: .74rem; color: var(--text-faint); margin-left: 6px;
  min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ndt-fold > summary > div { display: contents; }
.ndt-fold-body { padding: 14px 16px 16px; }

/* --------------------------------------------------------- inside a fold
   A heading for one setting among several, small enough that the settings
   under it stay the loudest thing in the panel. */
.ndt-sub {
  font-size: .62rem; font-weight: 650; letter-spacing: .09em;
  text-transform: uppercase; color: var(--text-faint);
}
/* With what that setting currently comes to, on the right of its own line. */
.ndt-sub-row {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 10px;
}
.ndt-sub-note { font-size: .72rem; color: var(--text-faint); flex: none; }
/* One setting from the next. A rule rather than white space, because three
   settings in a column with only air between them read as one long form. */
.ndt-block {
  margin-top: 18px; padding-top: 15px; border-top: 1px solid var(--border);
}

/* The label pattern: the one setting that fixes a whole campaign at once, so
   it is a field of its own rather than a row in a form. Monospace and accent
   coloured because what goes in it is a pattern, not prose. */
.ndt-pattern {
  width: 100%; box-sizing: border-box; height: 32px; margin-top: 8px;
  padding: 0 11px; border: 1px solid var(--border-strong); border-radius: 6px;
  background: var(--surface); color: var(--accent); font-weight: 600;
  font-family: ui-monospace, 'SF Mono', Consolas, monospace;
  font-size: .79rem; outline: none;
}
.ndt-pattern:focus { border-color: var(--accent); }
.ndt-found { font-size: .74rem; color: var(--text-muted); margin: 8px 0 0; }
.ndt-shapes { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 6px; }
.ndt-shape {
  padding: 4px 9px; border-radius: 5px; cursor: pointer;
  font-family: ui-monospace, Consolas, monospace; font-size: .73rem;
  border: 1px solid var(--border); background: var(--surface);
  color: var(--text-muted);
}
.ndt-shape:hover { border-color: var(--border-strong); color: var(--text); }
.ndt-shape.on {
  border-color: var(--accent); background: var(--accent); color: #fff;
}
.ndt-shape span {
  font-variant-numeric: tabular-nums; font-size: .7rem; margin-left: 3px;
  color: var(--text-faint);
}
.ndt-shape.on span { color: rgba(255, 255, 255, .75); }

/* A sortable heading. The arrow is drawn rather than typed, and only the
   column being sorted shows one. */
.ndt-sort { cursor: pointer; user-select: none; white-space: nowrap; }
.ndt-sort:hover { color: var(--text); }
.ndt-sort .ndt-arrow {
  display: inline-block; width: 0; height: 0; margin-left: 5px;
  border-left: 3.5px solid transparent; border-right: 3.5px solid transparent;
}
.ndt-sort.up .ndt-arrow { border-bottom: 4px solid var(--text-muted); }
.ndt-sort.down .ndt-arrow { border-top: 4px solid var(--text-muted); }
.ndt-sort.on { color: var(--text); }

/* The figures across the top: white cells on a border-coloured ground, with
   a one-pixel gap, so the ground shows through as hairlines and the six read
   as one block rather than six things that happen to be near each other. */
/* Three across, two down. Six figures divide into three; left to auto-fit
   they land as four and two, and the two sit beside a hole where the eye
   goes looking for a fifth. */
.ndt-figures {
  display: grid; gap: 1px; background: var(--border);
  grid-template-columns: repeat(3, minmax(0, 1fr));
  border-bottom: 1px solid var(--border);
}
@media (max-width: 900px) {
  .ndt-figures { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 560px) {
  .ndt-figures { grid-template-columns: minmax(0, 1fr); }
}
.ndt-fig { background: var(--surface); padding: 16px 20px; }
.ndt-fig-n { font-size: 1.3rem; font-weight: 650; line-height: 1.15; }
.ndt-fig-l { font-size: .75rem; color: var(--text-muted); margin-top: 2px; }
.ndt-fig-note { font-size: .7rem; color: var(--text-faint); }
/* Colour only where there is work. A figure with nothing owed is black,
   because six amber numbers say no more than one does. */
.ndt-fig.owed .ndt-fig-n, .ndt-fig.owed .ndt-fig-note { color: #8a6100; }

/* What the counts rest on, on its own line under them. */
/* It reads as the footer of the figures it accounts for, on its own ground
   and above its own rule, rather than as a sentence left under them. This
   line has caught two real data-loss bugs, so it stays visible and it goes
   red rather than quiet when it does not balance. */
.ndt-acct {
  display: flex; align-items: center; gap: 9px; padding: 9px 16px;
  border-top: 1px solid var(--border); background: var(--surface-sunken);
  font-size: .78rem; color: var(--text-muted);
}
.ndt-acct::before {
  content: ''; width: 7px; height: 7px; border-radius: 50%; flex: none;
  background: #1f6b4d;
}
.ndt-acct.bad { color: #a32b23; }
.ndt-acct.bad::before { background: #a32b23; }

/* ------------------------------------------------------------ the grid
   One row per joint, not four. A cell per tube holding two badges: the
   letter says which file, the number says how many arrived, and the colour
   says whether the pair is complete. A dashed outline is the one that never
   came, which is the thing being looked for and so is the thing that must be
   visible without reading anything. */
.ndt-grid { font-size: .8rem; }
.ndt-grid-head, .ndt-jrow {
  display: grid;
  /* Sized to fit the answer column rather than the page. A tube cell only
     has to hold two badges and a border, which is 78px; asking for more put
     a horizontal scrollbar under a grid whose whole point is being read at a
     glance. */
  grid-template-columns: minmax(112px, 1.4fr) repeat(4, minmax(84px, 1fr))
                         minmax(116px, 1.3fr);
  align-items: center; gap: 8px; padding: 0 16px;
}
.ndt-grid-head {
  position: sticky; top: 0; z-index: 2; background: var(--surface-sunken);
  border-bottom: 1px solid var(--border-strong); padding-top: 8px;
  padding-bottom: 8px; font-size: .62rem; font-weight: 650;
  letter-spacing: .07em; text-transform: uppercase; color: var(--text-faint);
}
/* Only the column being sorted is spoken for. A head that darkened on every
   column would say the table is sorted six ways. */
.ndt-grid-head .ndt-sort.on { color: var(--accent); }
.ndt-jrow {
  min-height: 46px; border-bottom: 1px solid var(--border-soft, #f0f2f4);
}
.ndt-jrow:hover { background: var(--surface-sunken); }

/* The joint's own cell: a caret, a dot for how it stands, and the name. */
.ndt-jname {
  display: flex; align-items: center; gap: 8px; cursor: pointer;
  font-weight: 600; font-size: .84rem; min-width: 0;
}
.ndt-caret {
  width: 0; height: 0; flex: none;
  border-left: 5px solid var(--text-faint);
  border-top: 4px solid transparent; border-bottom: 4px solid transparent;
  transition: transform .12s ease;
}
.ndt-jrow.open .ndt-caret { transform: rotate(90deg); }
.ndt-dot { width: 7px; height: 7px; border-radius: 50%; flex: none; }
.ndt-dot.done { background: #1f6b4d; }
.ndt-dot.part { background: #8a6100; }
.ndt-dot.none { background: #a32b23; }
.ndt-jid { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* The number as a button, where the joint is on a rig: the way to say it
   is the wrong joint. Dotted, not boxed, because it is a name first. */
button.ndt-jid {
  background: none; border: 0; padding: 0; margin: 0; color: inherit;
  font: inherit; cursor: pointer; text-align: left;
  text-decoration: underline dotted var(--text-faint);
  text-underline-offset: 3px;
}
button.ndt-jid:hover {
  color: var(--accent); text-decoration-color: var(--accent);
}

/* A tube: one button holding the scan badge and the export badge. One button
   rather than two, because the pair is the unit of evidence -- a scan with no
   export proves nothing -- and because a handler per badge is twice as many
   handlers for no more meaning. */
.ndt-pair {
  display: inline-flex; gap: 3px; padding: 3px 5px; border-radius: 5px;
  border: 1px solid var(--border); background: var(--surface);
  cursor: pointer; font: inherit; width: fit-content;
}
/* A tube that owes something is tinted, so the gaps in a column of two
   hundred rows are a pattern seen before a single badge is read. A finished
   tube stays white: there is nothing to find in it. */
.ndt-pair.half {
  border-color: rgba(138, 97, 0, .27); background: rgba(138, 97, 0, .06);
}
.ndt-pair.gone {
  border-color: rgba(163, 43, 35, .27); background: rgba(163, 43, 35, .06);
}
.ndt-pair:hover { border-color: var(--text-faint); }
.ndt-b {
  min-width: 28px; height: 20px; display: inline-flex; align-items: center;
  justify-content: center; border-radius: 3px; font-size: .64rem;
  font-weight: 650; border: 1px solid transparent;
}
.ndt-b.both { background: #1f6b4d; border-color: #1f6b4d; color: #fff; }
.ndt-b.half { background: #8a6100; border-color: #8a6100; color: #fff; }
.ndt-b.gone {
  background: var(--surface); border: 1px dashed #a32b23; color: #a32b23;
}

/* The welds, as three places along the joint. Grey when nothing was taken
   there, which is not an error: how many welds a joint needs is not knowable
   from a filename. */
.ndt-welds { display: flex; gap: 4px; }
/* A weld place. Dashed when nothing was taken there, which is the same
   language the badges use for a file that never came, so the row reads one
   way throughout. Not an error: how many welds a joint needs is not knowable
   from a filename. */
.ndt-chip {
  text-align: center; padding: 2px 7px; border-radius: 4px;
  font-size: .66rem; font-weight: 600; letter-spacing: .02em;
  background: var(--surface); color: #c3c9d1;
  border: 1px dashed var(--border);
}
.ndt-chip.on {
  background: rgba(31, 58, 95, .08); border: 1px solid rgba(31, 58, 95, .2);
  color: #1f3a5f;
}
.ndt-jfiles {
  text-align: right; font-size: .74rem; color: var(--text-faint);
  font-variant-numeric: tabular-nums;
}

/* One joint opened: every tube and every weld with the filenames written out.
   This is the old four-row table, kept for the joint somebody is actually
   looking at rather than paid for on all two hundred. */
.ndt-jopen {
  padding: 4px 12px 14px 40px; border-bottom: 1px solid var(--border);
  background: var(--surface-sunken);
}
.ndt-jopen table { width: 100%; border-collapse: collapse; }
.ndt-jopen th {
  text-align: left; font-size: .62rem; letter-spacing: .05em;
  text-transform: uppercase; color: var(--text-faint); font-weight: 640;
  padding: 6px 10px 4px 0;
}
.ndt-jopen td { padding: 3px 10px 3px 0; vertical-align: baseline; }
.ndt-jopen .ndt-none { color: #a32b23; }
.ndt-jopen .ndt-na { color: var(--text-faint); }

/* The legend belongs to the table, so it sits on the table's own footer
   rather than floating under it. What the badges mean is said in words on
   the left, because a legend of four colours does not explain what S and D
   are or that a number means a second file. */
.ndt-foot {
  display: flex; align-items: center; gap: 20px; flex-wrap: wrap;
  padding: 10px 16px; border-top: 1px solid var(--border);
  background: var(--surface-sunken);
}
.ndt-foot-said { font-size: .72rem; color: var(--text-faint); min-width: 0; }
.ndt-legend {
  margin-left: auto; display: flex; gap: 14px; flex-wrap: wrap;
  font-size: .72rem; color: var(--text-muted);
}
.ndt-key { display: inline-flex; align-items: center; gap: 6px; }
.ndt-key i { width: 9px; height: 9px; border-radius: 2px; display: block; }

/* ------------------------------------------------ the table's own heading
   A plain field and a plain button. Both were Quasar controls inside the
   panel the page redraws, so every keystroke in the search destroyed the box
   it was typed into. They filter in the browser now and tell the server
   after, which is why they can be plain. */
.ndt-panel-head {
  display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
  padding: 11px 16px; border-bottom: 1px solid var(--border);
}
.ndt-panel-name {
  font-size: .8rem; font-weight: 600; letter-spacing: .03em;
  text-transform: uppercase; color: var(--text-muted);
}
.ndt-panel-note { font-size: .75rem; color: var(--text-faint); }
.ndt-panel-acts {
  margin-left: auto; display: flex; align-items: center; gap: 9px;
  flex-wrap: wrap;
}
.ndt-look {
  height: 31px; width: 194px; padding: 0 11px; box-sizing: border-box;
  border: 1px solid var(--border-strong); border-radius: 6px;
  background: var(--surface); font-family: inherit; font-size: .79rem;
  color: var(--text); outline: none;
}
.ndt-look:focus { border-color: var(--accent); }
.ndt-only {
  height: 31px; padding: 0 12px; border-radius: 6px; cursor: pointer;
  font-family: inherit; font-size: .78rem;
  border: 1px solid var(--border-strong); background: var(--surface);
  color: var(--text-muted);
}
.ndt-only:hover { color: var(--text); }
.ndt-only.on {
  border-color: var(--accent); background: var(--accent); color: #fff;
}
/* Nothing left after a search or a filter. Said inside the table rather than
   in place of it, so the way back out is still on screen. */
.ndt-nohit { padding: 36px 18px; text-align: center; }
.ndt-nohit b { font-size: .88rem; font-weight: 560; display: block; }
.ndt-nohit span {
  font-size: .78rem; color: var(--text-muted); margin-top: 5px; display: block;
}

/* ------------------------------------------------- the shell and its rail
   What is put in on the left, what came of it on the right. The three steps
   were full-width panels stacked above the answer, so somebody scrolled past
   the setup they touched once to reach the table they came for. */
.ndt-shell {
  display: grid; gap: 18px; align-items: start;
  grid-template-columns: minmax(0, 318px) minmax(0, 1fr);
}
@media (max-width: 1100px) {
  /* Below this the rail is wider than the answer deserves, so the two stack
     and the reading order is the same one the page already had. */
  .ndt-shell { grid-template-columns: minmax(0, 1fr); }
}
.ndt-rail { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
/* The same, on the side that holds the answer: the figures, the table
   and what did not count are three panels, not one. */
.ndt-answer { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
.ndt-card {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: 8px;
}
.ndt-card-head {
  display: flex; align-items: center; gap: 9px; padding: 12px 16px;
  border-bottom: 1px solid var(--border);
}
.ndt-step {
  width: 20px; height: 20px; border-radius: 50%; flex: 0 0 auto;
  background: var(--accent); color: #fff; font-size: .7rem; font-weight: 650;
  display: inline-flex; align-items: center; justify-content: center;
}
.ndt-card-name {
  font-size: .8rem; font-weight: 600; letter-spacing: .03em;
  text-transform: uppercase; color: var(--text-muted);
}
/* What the step says about itself, on the right of its own heading. Reading
   the rail top to bottom should say what the page has been told, without
   opening anything. */
.ndt-card-note {
  margin-left: auto; font-size: .74rem; color: var(--text-faint);
  text-align: right; overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap; max-width: 150px;
}
.ndt-card-body { padding: 12px 16px 14px; }
/* The heading's parts are emitted through ui.html, which wraps each in a div
   of its own; without this the step number and the name are one flex item and
   the gap never falls between them. It read as "1WHICH RIGS".

   Scoped away from the note, which is a real element and needs its own
   margin-left: auto to reach the right edge. Given display: contents it lost
   the box that margin belongs to and sat against the name instead. */
.ndt-card-head > div:not(.ndt-card-note) { display: contents; }

/* A step number that says whether its step has been done. Grey until then,
   so the rail read top to bottom shows how far somebody has got. */
.ndt-step.todo { background: var(--border); color: var(--text-faint); }
.ndt-hint {
  font-size: .75rem; color: var(--text-muted); line-height: 1.5;
  margin: 10px 0 0;
}

/* ------------------------------------------------------- the rig picker
   Chips and a plain input, not a select. A select puts what is chosen
   behind a control that has to be opened to be read; the rigs a campaign
   covers are the first thing somebody checks, so they are on the card.
   The list is filtered in the browser: typing is not worth a round trip,
   and the analytics page already learned that filtering in Python redraws
   the menu and takes the caret with it. */
.ndt-rigs { position: relative; }
.ndt-chips { display: flex; gap: 6px; flex-wrap: wrap; }
.ndt-rig {
  display: inline-flex; align-items: center; gap: 7px; max-width: 100%;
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
.ndt-rig-in {
  width: 100%; box-sizing: border-box; height: 32px; margin-top: 10px;
  padding: 0 11px; border: 1px solid var(--border-strong); border-radius: 6px;
  background: var(--surface); font-family: inherit; font-size: .79rem;
  color: var(--text); outline: none;
}
.ndt-rig-in:focus { border-color: var(--accent); }
/* The list sits in the card rather than floating over it. A rig is chosen
   once and checked against the folder for the rest of the session, so it is
   worth the room; a dropdown that covers the card is for a choice somebody
   makes and forgets. */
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
.ndt-rig-opt.on .ndt-tick {
  border-color: var(--accent); background: var(--accent);
}
/* Drawn rather than written, so ticking a row in the browser needs only a
   class and never has to put a character into the box. */
.ndt-rig-opt.on .ndt-tick::after {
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
.ndt-rig-none {
  padding: 16px 11px; font-size: .78rem; color: var(--text-faint);
}
.ndt-rig-empty { font-size: .78rem; color: var(--text-faint); }

/* The drop target, as the design has it: a dashed well with two real
   buttons rather than two underlined words. */
.ndt-well {
  border: 1px dashed var(--border-strong); border-radius: 6px;
  background: var(--surface-sunken); padding: 26px 14px; text-align: center;
}
.ndt-well-t { font-size: .85rem; font-weight: 560; }
.ndt-well-p {
  font-size: .75rem; color: var(--text-muted); line-height: 1.5;
  margin-top: 5px;
}
/* Three buttons in a card three hundred pixels wide. They wrap as buttons,
   never within one: "Choose a folder" broken across two lines with the words
   stacked on top of each other read as a fault rather than as a control. */
.ndt-well-acts {
  display: flex; gap: 8px; justify-content: center; margin-top: 12px;
  flex-wrap: wrap;
}
.ndt-well-acts button {
  height: 32px; padding: 0 13px; border-radius: 6px; font-family: inherit;
  font-size: .8rem; cursor: pointer; white-space: nowrap; flex: none;
}
.ndt-well-acts .go {
  border: 1px solid var(--accent); background: var(--accent); color: #fff;
  font-weight: 500;
}
.ndt-well-acts .also {
  border: 1px solid var(--border-strong); background: var(--surface);
  color: var(--text-muted);
}

/* What the drop came to, where the drop target was. */
.ndt-read { display: flex; align-items: center; gap: 11px; }
.ndt-read > div { min-width: 0; }
.ndt-read button {
  margin-left: auto; flex: none; height: 29px; padding: 0 11px;
  white-space: nowrap;
  border: 1px solid var(--border-strong); border-radius: 6px;
  background: var(--surface); color: var(--text-muted);
  font-family: inherit; font-size: .76rem; cursor: pointer;
}
.ndt-read button:hover { background: var(--surface-sunken); color: var(--text); }
.ndt-read-n {
  font-size: .95rem; font-weight: 620; font-variant-numeric: tabular-nums;
}
.ndt-read-l { font-size: .74rem; color: var(--text-muted); margin-top: 2px; }

/* ---------------------------------------------------------- the skeleton
   The answer before there is one, at its full size and greyed. Drawn out
   rather than replaced by a notice, because a page that shows a heading and
   then stops reads as one that failed halfway through loading, and the eye
   goes looking for what went wrong. Drawn out it reads as a page waiting for
   its data, and it says where every part of the answer will appear -- which
   is worth something before the first read. */
.ndt-bone {
  background: var(--surface-sunken); border-radius: 4px; display: inline-block;
  height: .74em; vertical-align: middle;
}
.ndt-skel .ndt-fig-n .ndt-bone { height: 1.1em; width: 66px; }
.ndt-skel .ndt-fig-l .ndt-bone { width: 84px; }
.ndt-skel .ndt-jrow { pointer-events: none; }
/* The skeleton is a picture of the answer, except for the one thing
   in it that works: the export, which with an empty table is the
   template somebody is there to fetch. */
.ndt-skel .ndt-panel-head, .ndt-skel .ndt-only { opacity: 1; }
.ndt-skel .ndt-only { pointer-events: auto; }
.ndt-skel .ndt-pair { border-color: var(--border); background: var(--surface); }
.ndt-skel .ndt-b {
  background: var(--surface-sunken); border-color: var(--surface-sunken);
  color: transparent;
}
.ndt-skel .ndt-chip {
  border-style: solid; border-color: var(--surface-sunken);
  background: var(--surface-sunken); color: transparent;
}
.ndt-skel .ndt-dot { background: var(--border); }
.ndt-waiting {
  padding: 26px 16px; text-align: center; font-size: .82rem;
  color: var(--text-muted);
}

/* The head of the page, and the two things that can be done to the whole of
   it. File to Merit is the half that is not built; it is shown disabled
   rather than hidden, because a tool that does not say where it stops is one
   people assume has already done it. */
.ndt-eyebrow {
  font-size: .64rem; font-weight: 640; letter-spacing: .09em;
  text-transform: uppercase; color: var(--text-faint);
}


/* One section for everything that did not count, with a tab per reason.
   Three lists competing with each other and with the answer was three
   scrolls past reference material. */
/* ------------------------------------------------- what did not count
   One section with a tab each, rather than three sections competing with
   each other and with the answer. The body sets its own padding block by
   block, so the fold gives it none. */
.ndt-fold-body.flush { padding: 0; }
.ndt-tabs { display: flex; gap: 7px; flex-wrap: wrap; padding: 12px 16px 0; }
.ndt-tab {
  font: inherit; font-size: .77rem; cursor: pointer; padding: 5px 11px;
  border-radius: 999px; border: 1px solid var(--border);
  background: var(--surface); color: var(--text-muted);
}
.ndt-tab:hover { border-color: var(--border-strong); color: var(--text); }
.ndt-tab.on {
  background: var(--accent); border-color: var(--accent); color: #fff;
}
.ndt-tab span {
  font-variant-numeric: tabular-nums; font-size: .72rem; margin-left: 4px;
  color: var(--text-faint);
}
.ndt-tab.on span { color: rgba(255, 255, 255, .75); }
.ndt-aside-body { padding: 12px 16px 16px; }
/* The line above the list saying why these did not count. Named apart from
   the reason on a row: they were both `.ndt-aside-why`, and the row's rule
   -- one line, ellipsised -- won and truncated this paragraph. */
.ndt-aside-said {
  font-size: .75rem; color: var(--text-muted); line-height: 1.5;
  margin: 0 0 10px;
}
/* How far through the correcting somebody is. Forty files to put right with
   nothing saying how many are left is forty files with no end in sight. */
.ndt-progress {
  display: flex; align-items: center; gap: 12px; padding: 11px 16px;
  border-bottom: 1px solid var(--border);
}
.ndt-progress-said {
  font-size: .75rem; color: var(--text-muted); white-space: nowrap;
}
.ndt-progress-bar {
  flex: 1; min-width: 80px; height: 5px; border-radius: 3px;
  background: var(--surface-sunken); overflow: hidden;
}
.ndt-progress-bar i {
  display: block; height: 100%; border-radius: 3px; background: var(--accent);
}
/* The list itself: markup with one delegated handler, in a box of its own so
   a long one scrolls inside the section rather than growing it. */
.ndt-aside-list {
  max-height: 320px; overflow-y: auto; border: 1px solid var(--border);
  border-radius: 6px;
}
.ndt-aside-row { border-bottom: 1px solid var(--border-soft, #f1f3f5); }
.ndt-aside-row:last-child { border-bottom: 0; }
.ndt-aside-row.done { opacity: .55; }
.ndt-aside-line {
  display: flex; align-items: center; gap: 12px; padding: 8px 11px;
}
.ndt-aside-what { min-width: 0; flex: 1 1 44%; }
.ndt-aside-name {
  display: block; font-family: ui-monospace, 'SF Mono', Consolas, monospace;
  font-size: .76rem; overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap;
}
.ndt-aside-where {
  display: block; font-size: .7rem; color: var(--text-faint); margin-top: 1px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ndt-aside-size {
  flex: none; width: 56px; text-align: right; font-size: .73rem;
  color: var(--text-faint); font-variant-numeric: tabular-nums;
}
.ndt-aside-why {
  min-width: 0; flex: 1 1 42%; font-size: .73rem; color: var(--text-muted);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ndt-act {
  flex: none; height: 27px; padding: 0 11px; border-radius: 5px;
  cursor: pointer; font-family: inherit; font-size: .75rem;
  border: 1px solid var(--border-strong); background: var(--surface);
  color: var(--accent); white-space: nowrap;
}
.ndt-act:hover { border-color: var(--accent); }
/* A file already put right offers the way back rather than the way in. */
.ndt-act.undo { color: var(--text-faint); }
.ndt-aside-none {
  padding: 24px 12px; text-align: center; font-size: .78rem;
  color: var(--text-faint);
}

/* ------------------------------------------------------------- the forms
   Correcting a file and placing a joint. Both were Quasar cards holding
   Quasar selects, which is the one place on this page that still looked like
   a different tool: a floating label, a drop-down arrow and a filled button,
   against a page made of plain fields and chips.

   A select is also the wrong control for the work. Four hundred joints
   behind a drop-down is four hundred options to scroll; the same four
   hundred as chips under a filter is three characters typed and one click,
   and it costs no widgets, which is what lets it be drawn at all. */
/* Quasar puts its own four pixel radius on whatever the dialog holds, and
   wins on specificity, so the corner is claimed back here. */
.ndt-dlg, .q-dialog__inner > .ndt-dlg {
  background: var(--surface); border-radius: 8px; padding: 16px 18px 15px;
  min-width: 480px; max-width: 620px;
}
.ndt-dlg-title { font-size: .95rem; font-weight: 600; }
.ndt-dlg-file {
  font-family: ui-monospace, 'SF Mono', Consolas, monospace;
  font-size: .85rem; font-weight: 600; overflow-wrap: anywhere;
}
.ndt-dlg-said {
  font-size: .75rem; color: var(--text-muted); line-height: 1.5;
  margin: 5px 0 0; overflow-wrap: anywhere;
}
.ndt-dlg-block { margin-top: 16px; }
.ndt-dlg-find {
  width: 100%; box-sizing: border-box; height: 32px; margin-top: 8px;
  padding: 0 11px; border: 1px solid var(--border-strong); border-radius: 6px;
  background: var(--surface); font-family: inherit; font-size: .79rem;
  color: var(--text); outline: none;
}
.ndt-dlg-find:focus { border-color: var(--accent); }
.ndt-picks {
  display: flex; gap: 6px; flex-wrap: wrap; margin-top: 8px;
  max-height: 148px; overflow-y: auto;
}
/* Joints, one to a line. As wrapped chips four hundred joint numbers are a
   wall of near-identical text with no edge to run the eye down, and the one
   being looked for is found by reading rather than by scanning. A column of
   rows has that edge. The short fixed sets -- the four lines and a weld --
   stay as chips, because five of them read better side by side. */
.ndt-picks.rows {
  display: block; max-height: 210px; border: 1px solid var(--border);
  border-radius: 6px; margin-top: 8px; padding: 0;
}
.ndt-picks.rows .ndt-pick {
  display: flex; align-items: center; width: 100%; box-sizing: border-box;
  border: 0; border-bottom: 1px solid var(--border-soft, #f1f3f5);
  border-radius: 0; padding: 7px 11px; text-align: left;
}
.ndt-picks.rows .ndt-pick:last-of-type { border-bottom: 0; }
.ndt-picks.rows .ndt-pick:hover { background: var(--surface-sunken); }
.ndt-picks.rows .ndt-pick.on {
  background: var(--accent-soft); color: var(--accent); font-weight: 600;
}
.ndt-picks.rows .ndt-picks-none { padding: 16px 11px; }
.ndt-pick {
  padding: 4px 10px; border-radius: 5px; cursor: pointer;
  font-family: ui-monospace, Consolas, monospace; font-size: .74rem;
  border: 1px solid var(--border); background: var(--surface);
  color: var(--text);
}
.ndt-pick:hover { border-color: var(--border-strong); }
.ndt-pick.on {
  border-color: var(--accent); background: var(--accent); color: #fff;
}
/* The lines are a fixed set of five, so they are named rather than filtered. */
.ndt-pick.word { font-family: inherit; }
.ndt-picks-none {
  font-size: .75rem; color: var(--text-faint); margin-top: 8px;
}
.ndt-dlg-acts {
  display: flex; align-items: center; gap: 9px; justify-content: flex-end;
  margin-top: 18px;
}
/* The one that undoes sits away from the two that decide, so it is not
   clicked on the way to them. */
.ndt-dlg-acts .apart { margin-right: auto; }
.ndt-dlg-find + .ndt-dlg-find { margin-top: 7px; }
.ndt-said-quiet { color: var(--text-faint); font-size: .72rem; }
.ndt-said-bad { color: #a32b23; }

/* The campaign's girth weld report, in its slot under the table. One row
   per file: the name, the folder it came out of (which is how two of them
   are told apart), and a way to say it is not the one. */
.ndt-weld-row {
  display: flex; align-items: center; gap: 10px; padding: 9px 11px;
  border: 1px solid var(--border); border-radius: 6px; background: #f6fbf8;
}
.ndt-weld-row + .ndt-weld-row { margin-top: 7px; }
.ndt-weld-name {
  font-size: .78rem; color: var(--text); font-weight: 600;
  overflow-wrap: anywhere;
}
.ndt-weld-where {
  font-size: .72rem; color: var(--text-faint); margin-left: auto;
  font-family: ui-monospace, Consolas, monospace; overflow-wrap: anywhere;
}
.ndt-weld-off {
  flex: none; border: 1px solid var(--border-strong); border-radius: 5px;
  background: var(--surface); color: var(--text-muted); cursor: pointer;
  font: inherit; font-size: .7rem; padding: 3px 9px;
}
.ndt-weld-off:hover { color: #a32b23; border-color: #a32b23; }

/* What an unplaced joint holds, under its row: the names are what say
   whether it is Merit's 083 or a typo for 038, and a count did not. */
.ndt-aside-files {
  margin: 4px 0 0 18px; font-size: .7rem; color: var(--text-faint);
  font-family: ui-monospace, Consolas, monospace; overflow-wrap: anywhere;
}
.ndt-act.quiet { color: var(--text-muted); }
.ndt-act.quiet:hover { color: #a32b23; border-color: #a32b23; }
.ndt-dlg-files {
  font-family: ui-monospace, Consolas, monospace; font-size: .72rem;
  overflow-wrap: anywhere;
}

/* The filing table's heading row, which carries the box that ticks the lot.
   It replaced two buttons: a heading with a box in it is where anybody looks
   for select-all, and it says what the columns are at the same time. */
.ndt-file-row.head {
  background: var(--surface-sunken); border-bottom: 1px solid
  var(--border-strong); font-size: .62rem; font-weight: 650;
  letter-spacing: .07em; text-transform: uppercase; color: var(--text-faint);
}
.ndt-file-row.head .ndt-file-id { font-family: inherit; font-weight: 650; }
/* The heading is a heading. Owed is amber on a row because it is a warning
   there; as a column name it is warning about nothing. */
.ndt-file-row.head .ndt-file-owed { color: inherit; }
.ndt-file-where.head {
  border: 0; background: none; color: inherit; cursor: default; padding: 0;
}

/* A line with something to say and something to do about it. One flex row
   rather than a paragraph and a button that happen to be near each other:
   both of these were emitted through ui.html, which wraps them in a div, so
   the margin meant to push the buttons right had nothing to push. */
.ndt-doing {
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border);
}
.ndt-doing-said {
  font-size: .75rem; color: var(--text-muted); min-width: 0; flex: 1 1 auto;
}
.ndt-doing-acts { display: flex; gap: 8px; flex: none; }
.ndt-doing.flat { margin-top: 0; padding-top: 0; border-top: 0; }

/* What just happened, where the thing that did it is. A result that appears
   only in a heading somewhere above is a result nobody sees. */
.ndt-result {
  display: flex; align-items: center; gap: 8px; margin-top: 10px;
  font-size: .75rem;
}
.ndt-result::before {
  content: ''; width: 7px; height: 7px; border-radius: 50%; flex: none;
  background: #1f6b4d;
}
.ndt-result.bad { color: #a32b23; }
.ndt-result.bad::before { background: #a32b23; }
.ndt-result.busy::before { background: var(--accent); animation: ndt-pulse
                           1s ease-in-out infinite; }

/* Something is happening. Without this the page looks identical for the
   fifteen seconds Merit takes to answer, and the only way to tell whether a
   button worked is to press it again. */
@keyframes ndt-pulse { 50% { opacity: .25; } }
@keyframes ndt-spin { to { transform: rotate(360deg); } }
.ndt-spinner {
  width: 13px; height: 13px; flex: none; border-radius: 50%;
  border: 2px solid var(--border); border-top-color: var(--accent);
  animation: ndt-spin .7s linear infinite;
}
/* A button that is waiting on Merit says so and cannot be pressed again. */
.ndt-top-btn[disabled], .ndt-only[disabled] {
  opacity: .55; cursor: not-allowed;
}
.ndt-busy { display: flex; align-items: center; gap: 9px; font-size: .75rem;
            color: var(--text-muted); }

/* ------------------------------------------------------ filing to Merit
   The one screen on this page that writes. Every row says where it is going
   before anything is sent, and what happened to it afterwards, because a
   count at the end is not something anybody can act on. */
.ndt-file-row {
  display: flex; align-items: center; gap: 12px; padding: 8px 11px;
  border-bottom: 1px solid var(--border-soft, #f1f3f5); font-size: .78rem;
}
.ndt-file-row:last-child { border-bottom: 0; }
.ndt-file-row.done { background: var(--surface-sunken); }
.ndt-file-tick {
  display: flex; align-items: center; gap: 8px; min-width: 0;
  flex: 1 1 34%; cursor: pointer;
}
.ndt-file-id {
  font-family: ui-monospace, Consolas, monospace; font-weight: 600;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ndt-file-n {
  flex: none; width: 62px; text-align: right; color: var(--text-faint);
  font-size: .73rem; font-variant-numeric: tabular-nums;
}
/* What an unfinished joint is short of. Said rather than used to hide it:
   whether a missing scan matters is the crew's call, not this tool's. */
.ndt-file-owed {
  flex: none; width: 116px; font-size: .72rem; color: #8a6100;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ndt-file-tick input[disabled] { cursor: not-allowed; }
.ndt-file-tick .ndt-dot { margin-right: 2px; }
.ndt-file-where {
  flex: 1 1 30%; min-width: 0; text-align: left; font: inherit;
  font-size: .74rem; padding: 3px 8px; border-radius: 5px; cursor: pointer;
  border: 1px solid var(--border); background: var(--surface);
  color: var(--text-muted); overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap;
}
.ndt-file-where:hover { border-color: var(--accent); color: var(--text); }
.ndt-file-where.none {
  border: 0; background: none; color: #a32b23; cursor: default;
}
/* An inspection whose NDT field already holds something. Amber rather than
   red: it is a thing to look at, not a thing that is wrong. */
/* Something worth reading before pressing send. Amber, because it is a
   thing to look at rather than a thing that is wrong. */
.ndt-warn {
  border: 1px solid rgba(138, 97, 0, .35); background: rgba(138, 97, 0, .07);
  color: #7a5600; border-radius: 6px; padding: 9px 12px; font-size: .75rem;
  line-height: 1.5; margin-bottom: 12px;
}
.ndt-warn b { font-weight: 640; }

.ndt-warn.quiet {
  border-color: var(--border-strong); background: var(--surface-sunken);
  color: var(--text-muted);
}

/* One inspection, and what is already in its NDT section. The files are
   named rather than counted: "three files already" is a warning, and
   "AMS-001-MW.scn already" is an answer. */
.ndt-where-list {
  margin-top: 10px; border: 1px solid var(--border); border-radius: 6px;
  max-height: 260px; overflow-y: auto;
}
.ndt-where-row {
  display: block; width: 100%; box-sizing: border-box; text-align: left;
  border: 0; border-bottom: 1px solid var(--border-soft, #f1f3f5);
  background: none; padding: 9px 11px; cursor: pointer; font: inherit;
}
.ndt-where-row:last-child { border-bottom: 0; }
.ndt-where-row:hover { background: var(--surface-sunken); }
.ndt-where-row.on { background: var(--accent-soft); }
.ndt-where-head { display: block; font-size: .78rem; color: var(--text); }
.ndt-where-row.on .ndt-where-head { color: var(--accent); }
.ndt-where-note { font-size: .72rem; color: var(--text-faint); }
.ndt-where-note.empty { color: #1f6b4d; }
.ndt-where-files {
  margin: 5px 0 0; padding: 0 0 0 14px; font-size: .72rem; color: #8a6100;
  font-family: ui-monospace, Consolas, monospace;
}

/* The same list, read rather than chosen from. These rows were built for
   picking an inspection, where a pointer and a hover are the truth; in a
   removal nothing is clickable and saying otherwise invites a click that does
   nothing. The filenames go red because that is what is about to be lost. */
.ndt-where-list.gone .ndt-where-row { cursor: default; }
.ndt-where-list.gone .ndt-where-row:hover { background: none; }
.ndt-where-list.gone .ndt-where-files { color: #a32b23; }

/* Read, and holding something. Read and empty is worth saying too: it is
   the answer somebody wanted, not the absence of one. */
.ndt-file-where.unread { border-style: dashed; color: var(--text-faint); }
.ndt-file-where.empty { color: var(--text-muted); }
.ndt-file-where.holds {
  border-color: rgba(138, 97, 0, .4); background: rgba(138, 97, 0, .06);
  color: #8a6100;
}
.ndt-file-said {
  flex: 1 1 26%; min-width: 0; font-size: .73rem; color: var(--text-faint);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ndt-file-said.ok { color: #1f6b4d; }
.ndt-file-said.bad { color: #a32b23; }
/* Confirmed is the end of the road for a row, and reads as one: filled
   rather than coloured, so a list part way through shows at a glance which
   joints are finished with and which are still waiting on somebody. */
.ndt-file-said.done {
  color: #1f6b4d; font-weight: 600;
}
.ndt-file-said.done::before {
  content: ''; display: inline-block; width: 6px; height: 6px;
  border-radius: 50%; background: #1f6b4d; margin-right: 6px;
  vertical-align: middle;
}

/* What the run is doing right now. A campaign is seventy gigabytes, so this
   is on screen for a long time and has to say more than "working". */
.ndt-run {
  display: flex; align-items: center; gap: 12px; padding: 11px 16px;
  border-bottom: 1px solid var(--border); background: var(--surface-sunken);
  font-size: .75rem; color: var(--text-muted);
}
.ndt-run-bar {
  flex: 1; min-width: 80px; height: 5px; border-radius: 3px;
  background: var(--border); overflow: hidden;
}
.ndt-run-bar i {
  display: block; height: 100%; border-radius: 3px; background: var(--accent);
  transition: width .2s ease;
}
.ndt-run-stop {
  flex: none; height: 26px; padding: 0 11px; border-radius: 5px;
  cursor: pointer; font-family: inherit; font-size: .74rem;
  border: 1px solid var(--border-strong); background: var(--surface);
  color: var(--text-muted); white-space: nowrap;
}
.ndt-run-stop:hover { border-color: #a32b23; color: #a32b23; }
.ndt-when { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.ndt-when input[type="date"] {
  height: 30px; padding: 0 8px; border: 1px solid var(--border-strong);
  border-radius: 6px; background: var(--surface); font-family: inherit;
  font-size: .77rem; color: var(--text); outline: none;
}

/* --------------------------------------------------- the page's own acts
   Markup, at the size the design gives them. As Quasar buttons they were a
   flat link and a filled one, which read as a suggestion and a command
   rather than as two things that can be done to the campaign. */
.ndt-top-btn {
  height: 34px; padding: 0 15px; border-radius: 6px; cursor: pointer;
  font-family: inherit; font-size: .82rem;
  border: 1px solid var(--border-strong); background: var(--surface);
  color: var(--text-muted); white-space: nowrap;
}
.ndt-top-btn:hover { background: var(--surface-sunken); color: var(--text); }
.ndt-top-btn.go {
  padding: 0 16px; font-weight: 500;
  border-color: var(--accent); background: var(--accent); color: #fff;
}
.ndt-top-btn.go:hover { background: var(--accent); color: #fff; }
/* Shown rather than hidden while the filing half is unbuilt: a tool that
   does not say where it stops is one people assume has done the rest. */
.ndt-top-btn[disabled] {
  border-color: var(--border-strong); background: var(--surface-sunken);
  color: #b9bfc6; cursor: not-allowed; font-weight: 500; padding: 0 16px;
}
.ndt-top-btn[disabled]:hover {
  background: var(--surface-sunken); color: #b9bfc6;
}

/* How many, beside a heading that would otherwise make somebody scroll to
   the bottom to find out. */
.ndt-count {
  font-size: .74rem; font-weight: 400; color: var(--text-faint);
  text-transform: none; letter-spacing: 0;
}


/* The third step folds, and sits in the rail beside two that do not, so it
   is shaped like them: the same border, the same heading, a step number in
   the same place. */
/* A fold in the rail is one of the numbered steps, so it is the card above
   it with a caret on the end: the same padding, the same heading, the note
   in the same place. It had its own tighter measurements, which made the
   third step look like a footnote to the first two. The rail's own gap
   spaces them, so the margin between folds comes off. */
.ndt-rail .ndt-fold { border-radius: 8px; }
.ndt-rail .ndt-fold + .ndt-fold { margin-top: 0; }
</style>
"""


def _esc(text) -> str:
    return html_lib.escape(str(text or ''))


#: Whether the rig has to be named beside a joint number. Set once per draw
#: rather than worked out per row: it is a fact about the whole answer, not
#: about any one joint, and asking it 240 times would be asking it 240 times.
_several_rigs = False


def counts(matches: List, found: gather.Gathering) -> Dict[str, int]:
    """
    The numbers worth putting at the top, counted once here.

    Per tube rather than per joint, because "eleven kill lines outstanding"
    sends somebody to do eleven scans, while "two joints unfinished" sends
    them to find out what is unfinished about them.
    """
    out = {'joints': len(matches), 'complete': 0, 'files': 0}
    for what in gather.OWED:
        out[what] = 0
    for placed in matches:
        joint = placed.joint
        out['files'] += joint.files
        if joint.complete:
            out['complete'] += 1
        for what in gather.OWED:
            piece = joint.pieces.get(what)
            if piece and piece.complete:
                out[what] += 1
    # What is owed, beside what is had. The page leads with the work rather
    # than the achievement: "six main tubes owed" sends somebody to do six
    # scans, where "sixty main tubes" is a number nobody acts on.
    for what in gather.OWED:
        out[f'{what}_owed'] = out['joints'] - out[what]
    out['unfinished'] = out['joints'] - out['complete']
    out['welds'] = sum(len(m.joint.welds) for m in matches)
    # How many joints have a weld at all, which is the question somebody
    # actually has. "332 girth welds" over 225 joints does not say whether
    # that is every joint welded once or forty joints welded eight times.
    out['welded'] = sum(1 for m in matches if m.joint.welds)
    out['calibrations'] = len(found.calibrations)
    out['review'] = len(found.review)
    return out


def aside_table(items: List[gather.Aside], edits, offset: int = 0,
                sizes: Optional[Dict[str, int]] = None) -> None:
    """
    The files that count towards nothing, as markup with one handler.

    This was a row of NiceGUI elements per file, each carrying two selects of
    every joint in the campaign. At sixty joints and seventy-eight set-aside
    files that is a hundred and fifty widgets and five thousand options in one
    update: the renderer stalls, the socket times out, NiceGUI reloads the page
    to recover, and the campaign somebody just dropped is gone. It appeared and
    then disappeared, which is exactly what it looked like.

    So the list is markup, which costs one element however long it is, and the
    controls for correcting a file live in a single dialog that is opened for
    one file at a time. Two selects exist on this page instead of a hundred and
    fifty.

    The name carries the folder under it rather than beside it. Two files
    called SCAN001.scn are told apart by where they sat and by nothing else,
    and a column wide enough for a path is a column that leaves no room for
    the reason the file is in this list.
    """
    ui.html('<div class="ndt-aside-list">'
            + ''.join(_aside_row(item, edits, at + offset, sizes)
                      for at, item in enumerate(items))
            + '</div>')


def _aside_row(item: gather.Aside, edits, at: int,
               sizes: Optional[Dict[str, int]]) -> str:
    plain = item.filename.replace(chr(92), '/')
    fixed = edits.touched(item.filename)
    said = item.why
    if fixed:
        said = ('left out by hand' if item.filename in edits.dropped
                else 'put right')
    # What the button does next is what it says. A file already corrected
    # offers the way back, because the only thing left to do to it is undo.
    act = (f'<button type="button" class="ndt-act undo" '
           f'data-ndt-undo="{at}">Undo</button>' if fixed else
           f'<button type="button" class="ndt-act" '
           f'data-ndt-fix="{at}">Put it right</button>')
    return (f'<div class="ndt-aside-row{" done" if fixed else ""}">'
            f'<div class="ndt-aside-line">'
            f'<span class="ndt-aside-what">'
            f'<span class="ndt-aside-name" title="{_esc(plain)}">'
            f'{_esc(item.shown)}</span>'
            f'<span class="ndt-aside-where">{_esc(item.folder)}</span>'
            f'</span>'
            f'<span class="ndt-aside-size">{_esc(_size(sizes, item.filename))}'
            f'</span>'
            f'<span class="ndt-aside-why" title="{_esc(said)}">{_esc(said)}'
            f'</span>{act}</div></div>')


#: One delegated handler for every "put it right" button on the page. The
#: index is into the list the panel was drawn from, which is safe because a
#: click can only arrive against the markup that is currently on screen.
WIRING = """
<script>
(function () {
  if (window.__ndtFix) { return; }
  window.__ndtFix = true;
  /* A section opening or closing. `toggle` does not bubble, so this listens
     in the capture phase; without that the server never hears about it and a
     redraw shuts everything somebody had opened. */
  document.addEventListener('toggle', function (e) {
    var fold = e.target;
    if (fold && fold.dataset && fold.dataset.ndtFold) {
      emitEvent('ndt_fold', {id: fold.dataset.ndtFold, open: fold.open});
    }
  }, true);

  document.addEventListener('click', function (e) {
    /* A button waiting on Merit is not a button. Without this the delegated
       handler fires for it anyway, because disabled stops the element's own
       listeners and not one bound to the document. */
    var pressed = e.target.closest && e.target.closest('button');
    if (pressed && pressed.disabled) { return; }

    var sort = e.target.closest && e.target.closest('[data-ndt-sort]');
    if (sort) {
      ndtKeepPlace(); emitEvent('ndt_sort', sort.dataset.ndtSort);
      return;
    }

    /* The joint number is a button inside the thing that opens the row, so
       it is looked for first: found the other way round, clicking the
       number opened and shut the joint and never asked which joint it is. */
    var riser = e.target.closest && e.target.closest('[data-ndt-riser]');
    if (riser) { emitEvent('ndt_riser', riser.dataset.ndtRiser); return; }

    var disown = e.target.closest && e.target.closest('[data-ndt-disown]');
    if (disown) { emitEvent('ndt_disown', disown.dataset.ndtDisown); return; }

    var open = e.target.closest && e.target.closest('[data-ndt-open]');
    if (open) {
      ndtKeepPlace(); emitEvent('ndt_open', open.dataset.ndtOpen); return; }

    var tab = e.target.closest && e.target.closest('[data-ndt-tab]');
    if (tab) { emitEvent('ndt_tab', tab.dataset.ndtTab); return; }

    var add = e.target.closest && e.target.closest('[data-ndt-rig]');
    if (add) {
      /* Tick it here rather than waiting for the redraw. The server is about
         to send new chips, but the row somebody clicked should answer at
         once, and the list must not be rebuilt or the box they typed in
         would go with it. */
      var now = add.classList.toggle('on');
      ndtRigCount();
      /* Both directions, because the row is a toggle. Sending 'added' for a
         row being unticked left the chip standing for a rig no longer in the
         list, and the two disagreed until something else redrew the page. */
      emitEvent(now ? 'ndt_rig' : 'ndt_unrig', add.dataset.ndtRig);
      return;
    }

    var off = e.target.closest && e.target.closest('[data-ndt-unrig]');
    if (off) { emitEvent('ndt_unrig', off.dataset.ndtUnrig); return; }

    if (e.target.closest && e.target.closest('[data-ndt-forget]')) {
      emitEvent('ndt_forget', 1);
      return;
    }

    var shape = e.target.closest && e.target.closest('[data-ndt-useshape]');
    if (shape) {
      /* Clicking the chip that is already on takes the pattern off again,
         so the one control both sets it and clears it. */
      emitEvent('ndt_shape', shape.classList.contains('on')
                             ? '' : shape.dataset.ndtUseshape);
      return;
    }

    if (e.target.closest && e.target.closest('[data-ndt-useall]')) {
      emitEvent('ndt_useall', 1);
      return;
    }

    /* A chip in one of the forms. Lit here and remembered on the server,
       which draws nothing back: a redraw would rebuild the dialog around
       the click that opened it and lose whatever else had been chosen. */
    /* `data-ndt-chip`, not `data-ndt-pick`: the drop well's own script
       claims that one for its file inputs, and both listeners are on the
       document, so choosing a folder fired this too -- emitting a pick with
       no field and toggling an `on` class onto the well's button. Nothing
       styled it and the server ignored the blank field, so it did no harm
       yet, which is the worst kind of collision to leave lying. */
    var pick = e.target.closest && e.target.closest('[data-ndt-chip]');
    if (pick) {
      var group = pick.parentNode;
      var was = pick.classList.contains('on');
      group.querySelectorAll('.ndt-pick.on').forEach(function (other) {
        other.classList.remove('on');
      });
      if (!was) { pick.classList.add('on'); }
      emitEvent('ndt_pick', {
        field: group.dataset.ndtField,
        value: was ? '' : pick.dataset.ndtChip
      });
      return;
    }

    var fixdo = e.target.closest && e.target.closest('[data-ndt-fixdo]');
    if (fixdo) { emitEvent('ndt_fixdo', fixdo.dataset.ndtFixdo); return; }

    var welddo = e.target.closest && e.target.closest('[data-ndt-welddo]');
    if (welddo) { emitEvent('ndt_welddo', welddo.dataset.ndtWelddo); return; }

    var weldoff = e.target.closest && e.target.closest('[data-ndt-weldoff]');
    if (weldoff) {
      emitEvent('ndt_weldoff', weldoff.dataset.ndtWeldoff);
      return;
    }

    if (e.target.closest && e.target.closest('[data-ndt-weldpick]')) {
      emitEvent('ndt_weldpick', 1); return;
    }

    var riserdo = e.target.closest && e.target.closest('[data-ndt-riserdo]');
    if (riserdo) {
      emitEvent('ndt_riserdo', riserdo.dataset.ndtRiserdo);
      return;
    }

    var undo = e.target.closest && e.target.closest('[data-ndt-undo]');
    if (undo) { emitEvent('ndt_undo', undo.dataset.ndtUndo); return; }


    if (e.target.closest && e.target.closest('[data-ndt-all]')) {
      emitEvent('ndt_all', 1); return;
    }
    if (e.target.closest && e.target.closest('[data-ndt-none]')) {
      emitEvent('ndt_none', 1); return;
    }
    if (e.target.closest && e.target.closest('[data-ndt-look-insp]')) {
      emitEvent('ndt_look_insp', 1); return;
    }
    if (e.target.closest && e.target.closest('[data-ndt-send]')) {
      emitEvent('ndt_send', 1); return;
    }
    /* Stopped in the browser first, so the loop breaks at the next file
       rather than after the server has been round to hear about it. */
    if (e.target.closest && e.target.closest('[data-ndt-stop]')) {
      window.ndtStopRun();
      emitEvent('ndt_stop', 1);
      return;
    }
    if (e.target.closest && e.target.closest('[data-ndt-approve]')) {
      emitEvent('ndt_approve', 1); return;
    }
    if (e.target.closest && e.target.closest('[data-ndt-toxl]')) {
      emitEvent('ndt_toxl', 1); return;
    }
    /* The hidden input is clicked for them: a file input cannot be made to
       look like the buttons beside it, and a row of controls where one is a
       browser's own file widget reads as two different tools. */
    if (e.target.closest && e.target.closest('[data-ndt-fromxl]')) {
      /* The hidden input is clicked for them: a file input cannot be made to
         look like the buttons beside it, and a row of controls where one is
         the browser's own file widget reads as two different tools. */
      var pick = document.querySelector('[data-ndt-xlfile]');
      if (pick) { pick.value = ''; pick.click(); }
      return;
    }

    var where = e.target.closest && e.target.closest('[data-ndt-where]');
    if (where) { emitEvent('ndt_where', where.dataset.ndtWhere); return; }

    var insp = e.target.closest && e.target.closest('[data-ndt-pickinsp]');
    if (insp) {
      emitEvent('ndt_pickinsp', insp.dataset.ndtPickinsp);
      return;
    }

    /* Taking filed files back off. Named apart from the [data-ndt-undo] above
       it, which undoes a correction and is a different thing entirely. */
    var offs = ['takeoff', 'widen', 'narrow', 'doremove'];
    for (var o = 0; o < offs.length; o++) {
      if (e.target.closest && e.target.closest('[data-ndt-' + offs[o] + ']')) {
        emitEvent('ndt_' + offs[o], 1);
        return;
      }
    }

    if (e.target.closest && e.target.closest('[data-ndt-confirmme]')) {
      emitEvent('ndt_confirmme', 1); return;
    }
    if (e.target.closest && e.target.closest('[data-ndt-undoall]')) {
      emitEvent('ndt_undoall', 1); return;
    }
    if (e.target.closest && e.target.closest('[data-ndt-noapprove]')) {
      emitEvent('ndt_noapprove', 1); return;
    }
    if (e.target.closest && e.target.closest('[data-ndt-doapprove]')) {
      /* Read at the moment of asking and cleared as it goes. The field does
         not go on holding a password while somebody reads the answer. */
      var who = document.querySelector('[data-ndt-who]');
      var secret = document.querySelector('[data-ndt-secret]');
      var said = {who: who ? who.value : '',
                  secret: secret ? secret.value : ''};
      if (secret) { secret.value = ''; }
      emitEvent('ndt_doapprove', said);
      return;
    }

    /* The box in the table heading, which took the place of two buttons. */
    var tickall = e.target.closest && e.target.closest('[data-ndt-tickall]');
    if (tickall) { emitEvent('ndt_tickall', tickall.checked); return; }
    var when = e.target.closest && e.target.closest('[data-ndt-when]');
    if (when) { emitEvent('ndt_when', when.dataset.ndtWhen); return; }

    var only = e.target.closest && e.target.closest('[data-ndt-only]');
    if (only) {
      var on = only.classList.toggle('on');
      ndtFilter();
      emitEvent('ndt_only', on);
      return;
    }

    var shut = e.target.closest && e.target.closest('[data-ndt-riglist]');
    if (shut) {
      var box = document.querySelector('.ndt-rig-list');
      if (box) { box.hidden = true; }
      return;
    }

    /* Clicking the box opens the list, as well as focusing it. Focus alone
       would do for a person, but a click is the thing that can be checked,
       and behaviour nobody can check is behaviour nobody knows about. */
    if (e.target.closest && e.target.closest('[data-ndt-rigfilter]')) {
      var open3 = document.querySelector('.ndt-rig-list');
      if (open3) { open3.hidden = false; }
      return;
    }

    var hit = e.target.closest && e.target.closest('[data-ndt-fix]');
    if (hit) { emitEvent('ndt_fix', hit.dataset.ndtFix); return; }

    var skip = e.target.closest && e.target.closest('[data-ndt-skip]');
    if (skip) {
      /* Inside a <summary>, so without this the folder opens or closes as
         well as being ignored, which is two things for one click. */
      e.preventDefault();
      e.stopPropagation();
      emitEvent('ndt_skip', skip.dataset.ndtSkip);
      return;
    }

  });

  /* Filtering the rig list, in the browser. Typing is not worth a round trip,
     and doing it on the server redraws the list and takes the caret with it,
     which the analytics page found out the hard way. */
  document.addEventListener('input', function (e) {
    var box = e.target.closest && e.target.closest('[data-ndt-rigfilter]');
    if (!box) { return; }
    var list = document.querySelector('.ndt-rig-list');
    if (!list) { return; }
    var want = box.value.trim().toLowerCase(), shown = 0;
    list.querySelectorAll('[data-name]').forEach(function (opt) {
      var hit = !want || opt.dataset.name.indexOf(want) >= 0;
      opt.style.display = hit ? '' : 'none';
      if (hit) { shown++; }
    });
    var none = list.querySelector('.ndt-rig-none');
    if (none) { none.hidden = shown > 0; }
  });

  document.addEventListener('focusin', function (e) {
    if (e.target.closest && e.target.closest('[data-ndt-rigfilter]')) {
      var list = document.querySelector('.ndt-rig-list');
      if (list) { list.hidden = false; }
    }
  });

  /* What the footer says, kept right without a redraw. */
  function ndtRigCount() {
    var said = document.querySelector('[data-ndt-rigcount]');
    if (!said) { return; }
    var on = document.querySelectorAll('.ndt-rig-opt.on').length;
    var all = document.querySelectorAll('.ndt-rig-opt').length;
    said.textContent = on + ' chosen of ' + all + ' rig'
                       + (all === 1 ? '' : 's');
  }
  window.ndtRigCount = ndtRigCount;

  /* ---------------------------------------------------------- the table

     Filtering happens here, over rows already on screen. On the server it
     redrew the table on every keystroke, which destroyed the box being typed
     into; and a round trip per character to hide rows the browser is already
     holding is a round trip for nothing. The server is told afterwards, so
     that a redraw for some other reason comes back filtered the same way. */
  function ndtFilter() {
    var box = document.querySelector('[data-ndt-look]');
    var only = document.querySelector('[data-ndt-only]');
    var want = box ? box.value.trim().toLowerCase() : '';
    var unfinished = only ? only.classList.contains('on') : false;
    var rows = document.querySelectorAll('[data-ndt-row]');
    var shown = 0;
    rows.forEach(function (row) {
      var ok = (!want || (row.dataset.hay || '').indexOf(want) >= 0)
               && (!unfinished || row.dataset.done !== '1');
      row.hidden = !ok;
      /* A joint left open keeps its detail, which is a sibling of the row
         rather than a child of it, so it has to be hidden alongside. */
      var open = row.nextElementSibling;
      if (open && open.classList.contains('ndt-jopen')) { open.hidden = !ok; }
      if (ok) { shown += 1; }
    });
    var none = document.querySelector('.ndt-nohit');
    if (none) { none.hidden = shown > 0; }
    var count = document.querySelector('[data-ndt-jcount]');
    if (count) {
      count.textContent = shown === rows.length
        ? rows.length + (rows.length === 1 ? ' joint' : ' joints')
        : shown + ' of ' + rows.length + ' joints';
    }
  }
  window.ndtFilter = ndtFilter;

  /* Filtering the chips in a form. The same shape as the rig list: the box
     is never redrawn, so the caret stays in it. */
  document.addEventListener('input', function (e) {
    if (!e.target.matches || !e.target.matches('[data-ndt-pickfind]')) {
      return;
    }
    var want = e.target.value.trim().toLowerCase();
    var group = e.target.nextElementSibling;
    if (!group) { return; }
    var shown = 0;
    group.querySelectorAll('.ndt-pick').forEach(function (chip) {
      var ok = !want || (chip.dataset.name || '').indexOf(want) >= 0;
      chip.hidden = !ok;
      if (ok) { shown += 1; }
    });
    var none = group.querySelector('.ndt-picks-none');
    if (none) { none.hidden = shown > 0; }
  });

  /* Sending one joint's files to Merit, one at a time and in order.

     In order because a browser told to post sixteen at once opens sixteen
     connections and reads sixteen files off the disk together, which turns a
     slow upload into a failed one. One at a time because a campaign is up to
     seventy gigabytes and the point of the whole arrangement is that none of
     it is ever held anywhere. */
  /* Sending a campaign to Merit.

     The browser drives the whole run, not one joint at a time. It used to:
     the server told the browser to do a joint, waited for it to say it was
     done, wrote the record, then told it to do the next. Two things wrong
     with that. Every joint cost a round trip through the server before the
     next byte moved, on a run that is already minutes long. And the loop
     depended on the server reaching the browser between joints -- if that
     one call did not land, the queue stopped with the bar showing a joint
     that would never start, and nothing said so.

     Now the whole plan goes over once and the browser works through it. The
     server writes each record as the "done" for that joint arrives, which
     happens while the next joint's files are already going up. Nothing has
     to reach the browser for the run to continue. */

  //: Files in flight at once, across the whole run rather than within one
  //: joint: the last two files of a joint used to leave one worker idle
  //: while the next joint waited to start.
  //:
  //: Six rather than three because the reason for three is gone. Three was a
  //: memory limit -- each file was read whole on the server and encoded
  //: again beside it, so three was two hundred and forty megabytes. It is
  //: streamed now and costs two megabytes a file, so the limit is what
  //: somebody else's API should be asked to take at once, not what this can
  //: hold.
  var AT_ONCE = 6;

  //: How long one file may take before it is called stuck. Generous: a
  //: forty megabyte scan on a poor line is slow, not broken.
  var PATIENCE = 10 * 60 * 1000;

  window.ndtStop = false;

  window.ndtStopRun = function () {
    window.ndtStop = true;
  };

  /* What the run line says while a file is in the air.

     Written straight into the element rather than sent to the server. The
     server owns this line between files and the browser owns it during one,
     which costs no round trip: progress ticks down the same connection the
     files are going up is how a run reported itself to a standstill once
     already. */
  function saySoFar(words, per) {
    var run = document.querySelector('.ndt-run');
    if (!run) { return; }
    var said = run.querySelector('span');
    if (said) { said.textContent = words; }
    var bar = run.querySelector('.ndt-run-bar > i');
    if (bar) { bar.style.width = Math.max(0, Math.min(100, per)) + '%'; }
  }

  function megabytes(n) {
    return n >= 1048576 ? (n / 1048576).toFixed(0) + ' MB'
                        : Math.max(1, Math.round(n / 1024)) + ' KB';
  }

  /* XHR rather than fetch, for one reason: fetch cannot say how much of a
     request body has gone.

     A campaign of one file therefore had no progress at all. The line read
     "Starting: 1 joint, 1 file" for the whole upload and then jumped to
     done, which reads as a tool that has hung -- and a 250 MB scan is
     minutes of it. `xhr.upload.onprogress` gives the bytes as they go, so
     the line moves inside a file as well as between them. */
  function sendOne(token, path, watch) {
    return new Promise(function (done) {
      var files = window.ndtFiles || new Map();
      var file = files.get(path);
      if (!file) {
        done({ok: false, said: 'This file is no longer in the browser: '
              + path + '. Drop the folder again.'});
        return;
      }
      if (window.ndtStop) { done({ok: false, said: 'Stopped'}); return; }

      var form = new FormData();
      form.append('token', token);
      form.append('path', path);
      form.append('size', String(file.size || 0));
      form.append('file', file, file.name);

      var xhr = new XMLHttpRequest();
      xhr.open('POST', '/ndt/file', true);
      /* A stuck request is answered rather than waited on for ever, which is
         what left a run looking hung with nothing to read. */
      xhr.timeout = PATIENCE;
      if (watch) {
        xhr.upload.onprogress = function (e) {
          if (e.lengthComputable) { watch(e.loaded); }
        };
      }
      xhr.onload = function () {
        var said = {};
        try { said = JSON.parse(xhr.responseText || '{}'); } catch (err) { }
        if (xhr.status < 200 || xhr.status >= 300 || !said.ok) {
          done({ok: false, said: said.said || ('Merit refused ' + path)});
          return;
        }
        done({ok: true});
      };
      xhr.ontimeout = function () {
        done({ok: false, said: 'Gave up on ' + path + ' after ten minutes.'});
      };
      xhr.onerror = function () {
        done({ok: false, said: 'The upload was cut off at ' + path});
      };
      xhr.onabort = function () {
        done({ok: false, said: 'Stopped at ' + path});
      };
      xhr.send(form);
    });
  }

  window.ndtFileAll = async function (plan) {
    window.ndtStop = false;

    /* One queue for the whole run, not one per joint.

       Six workers took a joint's files together and then waited for its
       slowest before touching the next joint: eight files and six workers is
       two rounds, the second of them a quarter full, eighteen times over. The
       queue is flat now and a worker takes the next file wherever it is, so
       nothing idles until the campaign is done.

       A joint is still written as a unit: its files are counted as they land
       and its "done" goes the moment the last of them arrives, which is now
       while later joints are still going up. */
    var jobs = [];
    plan.forEach(function (joint, at) {
      joint.paths.forEach(function (path) {
        jobs.push({at: at, joint: joint, path: path});
      });
    });

    var whole = jobs.length, done = 0, filed = 0, next = 0;
    var landed = plan.map(function () { return 0; });
    var trouble = plan.map(function () { return null; });

    /* Bytes and seconds, so the line can say megabytes a second. Thirty
       minutes for eighteen joints is either the connection or this tool
       getting in the way, and those want opposite fixes: a number on the
       screen settles it rather than another guess. */
    var began = Date.now(), bytes = 0;
    var files = window.ndtFiles || new Map();
    /* Weighed up front. Counting files makes a bar that sits still through a
       250 MB scan and then jumps a third, which is worse than no bar: it
       says the run is stuck at the moment it is working hardest. */
    var heft = 0;
    jobs.forEach(function (job) {
      var one = files.get(job.path);
      heft += (one && one.size) || 0;
    });

    /* What each worker has in the air, so the line adds them up. Six files
       going at once and each reporting only itself made the figure flick
       between them and sit at one file's size after both had left. */
    var flying = {};
    /* Files the browser has finished sending that Merit has not yet taken.
       The browser can see its own leg and nothing of the next one: the file
       goes to this server, is spooled, and only then goes up to Merit, and
       that second leg is where the time goes. Without a word for it the line
       froze at "176 MB of 350 MB" for a minute and read as stuck. */
    var handed = 0;
    /* Seconds on the clock while Merit has a file, ticking in the browser.
       "Waiting for Merit to take it" said the same thing at five seconds and
       at five minutes, and only the number tells slow from stuck. */
    var handedAt = 0, ticking = null, lastJob = null;

    function lineSoFar(job) {
      lastJob = job;
      var inAir = 0;
      Object.keys(flying).forEach(function (k) { inAir += flying[k]; });
      var far = bytes + inAir;
      var secs = (Date.now() - began) / 1000;
      var words = job.joint.joint + ' (joint ' + (job.at + 1) + ' of '
        + plan.length + ') - ' + done + ' of ' + whole + ' files, '
        + megabytes(far) + (heft ? ' of ' + megabytes(heft) : '')
        + (secs > 2 ? ' at ' + (far / 1048576 / secs).toFixed(1) + ' MB/s'
                    : '');
      if (handed > 0) {
        words += ' - ' + handed + ' sent, waiting for Merit to take '
          + (handed === 1 ? 'it' : 'them')
          + ' (' + Math.round((Date.now() - handedAt) / 1000) + ' s)';
      }
      saySoFar(words, heft ? far / heft * 100
                           : done / Math.max(whole, 1) * 100);
    }
    function rate() {
      var secs = (Date.now() - began) / 1000;
      return {mb: Math.round(bytes / 1048576),
              rate: secs > 1 ? (bytes / 1048576 / secs).toFixed(1) : ''};
    }

    async function worker() {
      while (true) {
        if (window.ndtStop) { return; }
        var mine = next++;
        if (mine >= jobs.length) { return; }
        var job = jobs[mine];
        if (trouble[job.at]) { continue; }   // this joint is already lost

        /* Bytes across the whole run, not this file, so the bar keeps
           meaning the same thing whether it is moving between files or
           inside one. */
        var size = (files.get(job.path) || {}).size || 0;
        var wasHanded = false;
        var got = await sendOne(job.joint.token, job.path, function (up) {
          flying[job.path] = up;
          if (!wasHanded && size && up >= size) {
            wasHanded = true;
            handed += 1;
            if (handed === 1) {
              handedAt = Date.now();
              ticking = setInterval(function () {
                if (lastJob) { lineSoFar(lastJob); }
              }, 1000);
            }
          }
          lineSoFar(job);
        });
        delete flying[job.path];
        if (wasHanded) {
          handed -= 1;
          if (handed === 0 && ticking) {
            clearInterval(ticking); ticking = null;
          }
        }
        if (!got.ok) {
          if (!trouble[job.at]) {
            trouble[job.at] = got.said;
            emitEvent('ndt_run_failed',
                      {token: job.joint.token, said: got.said});
          }
          continue;
        }

        landed[job.at] += 1;
        done += 1;
        var one = files.get(job.path);
        bytes += (one && one.size) || 0;
        var how = rate();
        emitEvent('ndt_run_on',
                  {joint: job.joint.joint, jointAt: job.at + 1,
                   joints: plan.length, done: done, whole: whole,
                   mb: how.mb, rate: how.rate,
                   at: heft ? Math.round(bytes / heft * 100)
                            : Math.round(done / Math.max(whole, 1) * 100)});

        /* The moment a joint's last file lands, wherever the run has got
           to. Its record is written while the rest is still going up. */
        if (landed[job.at] === job.joint.paths.length && !trouble[job.at]) {
          emitEvent('ndt_run_done', {token: job.joint.token});
          filed += 1;
        }
      }
    }

    var crew = [];
    for (var w = 0; w < Math.min(AT_ONCE, jobs.length); w++) {
      crew.push(worker());
    }
    await Promise.all(crew);
    if (ticking) { clearInterval(ticking); ticking = null; }

    if (window.ndtStop) {
      emitEvent('ndt_run_stopped', {joints: filed, files: done});
      return;
    }
    emitEvent('ndt_run_all', {joints: filed, files: done});
  };

  var lookTimer = null;  var lookTimer = null;
  document.addEventListener('input', function (e) {
    if (!e.target.matches || !e.target.matches('[data-ndt-look]')) { return; }
    ndtFilter();
    /* Told late and once. The server only needs to know where the filter
       ended up, not every letter on the way there. */
    clearTimeout(lookTimer);
    var said = e.target.value;
    lookTimer = setTimeout(function () {
      emitEvent('ndt_look', said);
    }, 400);
  });

  /* --------------------------------------------------- keeping your place

     Opening a joint redraws the answer column, and a rebuilt column starts
     at the top: the row somebody clicked went off screen at the moment they
     asked to see more of it. The two scroll positions are put back once the
     rebuild has settled. */
  function ndtKeepPlace() {
    var box = document.querySelector('.ndt-scroll');
    var page = window.scrollY;
    var inner = box ? box.scrollTop : 0;
    var quiet = null;
    var seen = new MutationObserver(function () {
      var now = document.querySelector('.ndt-scroll');
      if (now) { now.scrollTop = inner; }
      window.scrollTo(0, page);
      clearTimeout(quiet);
      /* Stops as soon as the page stops changing, so it cannot fight
         somebody who scrolls away while it is waiting. */
      quiet = setTimeout(function () { seen.disconnect(); }, 250);
    });
    seen.observe(document.body, { childList: true, subtree: true });
    setTimeout(function () { seen.disconnect(); }, 4000);
  }
  window.ndtKeepPlace = ndtKeepPlace;

  document.addEventListener('change', function (e) {
    if (e.target.matches && e.target.matches('[data-ndt-shape]')) {
      emitEvent('ndt_shape', e.target.value);
      return;
    }
    /* A joint ticked for filing. Remembered on the server without anything
       being drawn again: rebuilding the list would take the tick with it. */
    /* A workbook coming back. Read here and sent as text: it is one line
       per joint and no files, a few hundred kilobytes, so it does not want
       the upload route -- and that route is for scans and should go on
       taking only those. */
    if (e.target.matches && e.target.matches('[data-ndt-xlfile]')) {
      var file = e.target.files && e.target.files[0];
      if (!file) { return; }
      var reader = new FileReader();
      reader.onload = function () {
        emitEvent('ndt_fromxl', {name: file.name, data: reader.result});
      };
      reader.readAsDataURL(file);
      return;
    }
    if (e.target.matches && e.target.matches('[data-ndt-tick]')) {
      emitEvent('ndt_tick', {id: e.target.dataset.ndtTick,
                             on: e.target.checked});
      return;
    }
    if (e.target.matches && (e.target.matches('[data-ndt-from]')
                             || e.target.matches('[data-ndt-to]'))) {
      var a = document.querySelector('[data-ndt-from]');
      var b = document.querySelector('[data-ndt-to]');
      emitEvent('ndt_dates', {from: a ? a.value : '', to: b ? b.value : ''});
    }
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && e.target.matches
        && e.target.matches('[data-ndt-shape]')) {
      e.preventDefault();
      emitEvent('ndt_shape', e.target.value);
    }
  });

  /* An × on a chip is the same choice as unticking the row, so the row has
     to follow it or the two would disagree until the next redraw. */
  document.addEventListener('click', function (e) {
    var off = e.target.closest && e.target.closest('[data-ndt-unrig]');
    if (!off) { return; }
    var row = document.querySelector('.ndt-rig-opt[data-ndt-rig="'
                                     + off.dataset.ndtUnrig + '"]');
    if (row) { row.classList.remove('on'); }
    ndtRigCount();
  });
})();
</script>
"""


#: Folders at or below this depth start closed. One level open is enough to
#: see the shape of a drop; a campaign opened to its joints is nine hundred
#: rows on screen before anybody has asked for one.
OPEN_TO = 1


def tree_html(root, plan) -> None:
    """
    The folders of the drop, clickable, with what leaving one out would cost.

    Markup and one delegated handler, not a widget per folder. A campaign is
    nine hundred folders and this page has already been broken once by
    building a Quasar control for each of several hundred things.

    Opening and closing is a <details>, which the browser does by itself. A
    tree that asked the server on every expand would be a round trip to look
    inside a folder, and it would lose its open folders on every redraw.
    """
    if not root.children:
        ui.label('Everything was dropped loose, with no folders.')             .classes('ndt-dim text-sm')
        return
    ui.html('<div class="ndt-treebox"><ul class="ndt-tree">'
            + ''.join(_branch(kid, plan, 0) for kid in root.children)
            + '</ul></div>')


def _branch(node, plan, depth: int) -> str:
    off = plan.off(node)
    #: Only the folder actually clicked carries the button. One inside an
    #: ignored folder is already out, and offering to put it back on its own
    #: would be offering something that cannot happen.
    itself = node.path in plan.skip
    button = ''
    if not off or itself:
        button = (f'<button class="ndt-skip{" on" if itself else ""}" '
                  f'type="button" data-ndt-skip="{_esc(node.path)}">'
                  f'{"use it" if itself else "ignore"}</button>')
    label = (f'<span class="ndt-fname">{_esc(node.name)}</span>'
             f'<span class="ndt-fcount">{node.files}</span>{button}')

    if node.leaf:
        return (f'<li><div class="ndt-row-leaf{" ndt-off" if off else ""}">'
                f'{label}</div></li>')
    return (f'<li><details{" open" if depth < OPEN_TO else ""}'
            f'{" class=ndt-off" if off else ""}>'
            f'<summary>{label}</summary><ul>'
            + ''.join(_branch(kid, plan, depth + 1) for kid in node.children)
            + '</ul></details></li>')


def _size(sizes: Optional[Dict[str, int]], path: str) -> str:
    """
    A file size a person can read at a glance, or nothing when it is unknown.

    Nothing rather than a zero: a file whose size never arrived and a file of
    no bytes are different, and the second is the one worth chasing. An empty
    scan is a scanner that was not recording.
    """
    if not sizes or path not in sizes:
        return ''
    size = sizes[path]
    if size == 0:
        return 'empty'
    for unit, step in (('GB', 1 << 30), ('MB', 1 << 20), ('KB', 1 << 10)):
        if size >= step:
            return f'{size / step:.1f} {unit}'
    return f'{size} B'


# ---------------------------------------------------------------- sorting

#: How the joints can be ordered, and what each answer means. Ordered by a
#: joint rather than by a row: a joint owns four rows in the lines table and
#: sorting them apart would take a joint to pieces.
ORDERS = {
    'joint': 'Joint',
    'rig': 'Rig',
    'state': 'How much is done',
    'files': 'Files',
}


def _natural(text: str):
    """
    Sort AMS-9 before AMS-10.

    Joint numbers are digits inside words, and compared as text 10 comes
    before 9. Split into runs, the numbers compare as numbers.
    """
    out = []
    for run in re.findall(r'\d+|\D+', str(text or '').upper()):
        out.append((1, int(run), '') if run.isdigit() else (0, 0, run))
    return out


def _key_for(order: str):
    """One joint's place in the order somebody asked for."""
    def joint(m):
        return _natural(_head_of(m))

    def rig(m):
        return (_rig_of(m), _natural(_head_of(m)))

    def state(m):
        # Finished last when ascending, because the ones with work left are
        # what the page is for. Within a state, by joint.
        return (len(m.joint.done), _natural(_head_of(m)))

    def files(m):
        return (m.joint.files, _natural(_head_of(m)))

    return {'joint': joint, 'rig': rig, 'state': state, 'files': files}         .get(order, joint)


def _head_of(m) -> str:
    """What the joint is called on screen, which is what sorting must follow."""
    if getattr(m, 'placed', False) and m.riser.number:
        return m.riser.number
    return m.joint.id


def _rig_of(m) -> str:
    return m.riser.rig if getattr(m, 'placed', False) else ''


def in_order(matches: List, order: str, down: bool) -> List:
    """The joints in the order asked for. Stable, so equal rows keep their place."""
    return sorted(matches, key=_key_for(order), reverse=bool(down))



def skeleton_rows(how_many: int = 6) -> str:
    """
    Rows with nothing in them, at the size the real ones will be.

    Six, because that is enough to show the shape without pretending there is
    a campaign. Every cell is drawn: what the page is waiting for is as much
    the point as what it has.
    """
    bone = '<span class="ndt-bone" style="width:70px"></span>'
    row = ('<div class="ndt-jrow">'
           '<div class="ndt-jname"><span class="ndt-caret"></span>'
           '<span class="ndt-dot"></span>' + bone + '</div>'
           + '<div><span class="ndt-pair">'
             '<span class="ndt-b">S</span><span class="ndt-b">D</span>'
             '</span></div>' * 4
           + '<div class="ndt-welds">'
             '<span class="ndt-chip">BOX</span>'
             '<span class="ndt-chip">MID</span>'
             '<span class="ndt-chip">PIN</span></div>'
             '<div class="ndt-jfiles"></div></div>')
    return row * how_many
