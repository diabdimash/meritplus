"""
The house components, as bare CSS: panel heads, the two kinds of button,
the run bar, the dialog, the figures, chips, the search box, the progress
line.

They were born on the NDT File Loader and keep its `ndt-` prefix, because
renaming them would touch every place that page draws one. They live here
because a second page was asked to look like the first, and features must
not import each other: what two pages share belongs in ui/.

Bare CSS, like theme.CSS. A page wraps it in a <style> of its own.
"""

CSS = """
.ndt-dim  { color: var(--text-faint); }
/* --------------------------------------------------------- inside a fold
   A heading for one setting among several, small enough that the settings
   under it stay the loudest thing in the panel. */
.ndt-sub {
  font-size: .62rem; font-weight: 650; letter-spacing: .09em;
  text-transform: uppercase; color: var(--text-faint);
}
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
.ndt-step {
  width: 20px; height: 20px; border-radius: 50%; flex: 0 0 auto;
  background: var(--accent); color: #fff; font-size: .7rem; font-weight: 650;
  display: inline-flex; align-items: center; justify-content: center;
}
/* A step number that says whether its step has been done. Grey until then,
   so the rail read top to bottom shows how far somebody has got. */
.ndt-step.todo { background: var(--border); color: var(--text-faint); }
.ndt-chips { display: flex; gap: 6px; flex-wrap: wrap; }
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
.ndt-said-bad { color: #a32b23; }
.ndt-dlg-files {
  font-family: ui-monospace, Consolas, monospace; font-size: .72rem;
  overflow-wrap: anywhere;
}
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
"""
