"""
How the gap analysis looks.

The same two-column shape as the other tools, and the same house tokens, so
this reads as another room in the building rather than another building.

One idea is this page's own: the condition scale is shown as a colour. A
grade is a small integer and five of them in a row is a puzzle; the same
five as a run of chips is a shape somebody can see from across a desk. The
colours run green to red, and grade 0 is deliberately outside that run --
grey and struck, because it is not the mild end of the scale, it is the
absence of a reading.
"""

CSS = """<style>
.ig-cols {
  display: grid; grid-template-columns: minmax(0, 364px) minmax(0, 1fr);
  gap: 18px; align-items: start;
}
@media (max-width: 1000px) { .ig-cols { grid-template-columns: 1fr; } }
.ig-col { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
.ig-body { padding: 14px 16px 16px; display: flex; flex-direction: column;
           gap: 15px; }
.ig-label { font-size: .72rem; font-weight: 600; color: var(--text-muted);
            margin-bottom: 6px; }
.ig-note { font-size: .73rem; color: var(--text-muted); line-height: 1.5; }
.ig-note.faint { color: var(--text-faint); }

.ig-find { display: flex; flex-direction: column; gap: 10px; }
/* One row, both the same size. Stacked, Start over sat under a
   full-width Read and Stop was tucked against the spinner it interrupts. */
.ig-acts { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.ig-acts .ndt-busy { margin: 0; flex: 1 1 auto; min-width: 0; }
.ig-act {
  flex: 0 0 auto; padding: 0 16px; height: 34px; border-radius: 7px;
  border: 1px solid var(--border-strong); background: var(--surface);
  color: var(--text); font-family: inherit; font-size: .79rem;
  font-weight: 560; cursor: pointer; white-space: nowrap;
}
.ig-act:hover:not(:disabled) { border-color: var(--accent);
                               color: var(--accent); }
.ig-act.go { background: var(--accent); border-color: var(--accent);
             color: #fff; }
.ig-act.go:hover:not(:disabled) { background: var(--accent-strong, #17304f);
                                  color: #fff; }
.ig-act:disabled { opacity: .5; cursor: default; }

/* The rows. A grid, one block of markup, one delegated handler. */
.ig-rows { }
.ig-rhead, .ig-row-top {
  display: grid; align-items: center; padding: 0 16px;
  grid-template-columns: 40px minmax(0, 1.15fr) minmax(0, 1.2fr)
    minmax(0, .95fr) minmax(0, .95fr) minmax(0, 2fr) 26px;
  gap: 10px;
}
/* Which two kinds of inspection were compared. The first thing asked about
   a comparison: an annual against a major is not the same question as two
   majors, and this is also where not-like-for-like is said, which is why
   that no longer needs a badge of its own. */
.ig-kinds { font-size: .73rem; color: var(--text-muted); min-width: 0;
            white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ig-kinds.odd { color: #8a6414; font-weight: 600; }
/* The joint number with its serial under it rather than beside it: one
   column back, and the sentence on the right gets the room. */
.ig-who { min-width: 0; padding: 7px 0; }
.ig-who .c { line-height: 1.35; }
.ig-rhead { background: var(--surface-sunken); padding-top: 8px;
            padding-bottom: 8px; border-bottom: 1px solid var(--border-strong);
            font-size: .64rem; font-weight: 650; letter-spacing: .06em;
            text-transform: uppercase; color: var(--text-faint); }
.ig-row { border-bottom: 1px solid var(--border); }
.ig-row-top { min-height: 40px; cursor: pointer; }
.ig-row:hover { background: var(--surface-sunken); }
.ig-row.out .c { color: var(--text-faint); text-decoration: line-through; }
.ig-row.out .gr, .ig-row.out .ig-badge { opacity: .4; }
.ig-row .c { min-width: 0; font-size: .78rem; overflow: hidden;
             text-overflow: ellipsis; white-space: nowrap; }
.ig-row .c.mono { font-family: ui-monospace, "SF Mono", Consolas, monospace;
                  font-size: .75rem; font-weight: 600; }
.ig-row .c.faint { color: var(--text-faint); font-size: .73rem; }
.ig-tick { display: flex; align-items: center; padding: 0; border: 0;
           background: none; cursor: pointer; line-height: 1; }
.ig-tick .ndt-tick { cursor: pointer; }
/* Big enough to see and to aim at. At .7rem it was a mark rather than a
   control, and the row it opens is forty pixels tall. */
.ig-caret { color: var(--text-faint); font-size: 1rem; line-height: 1;
            text-align: center; transition: transform .14s ease;
            transform-origin: 50% 50%; }
.ig-row:hover .ig-caret { color: var(--accent); }
.ig-row.open .ig-caret { transform: rotate(90deg); }

/* Between the dates: what the interval was, and the way into the form.
   One line, always -- wrapped, it made its row twice the height of the ones
   either side of it.

   Drawn as something to press. Left as plain text it was a button nobody
   could see: the question asked of this page first was how to open an
   inspection from it, and the answer was that the dates were already it. */
.ig-span { display: flex; align-items: center; gap: 2px; min-width: 0;
           font-size: .74rem; color: var(--text-muted); white-space: nowrap;
           overflow: hidden; font-variant-numeric: tabular-nums; }
.ig-span .to { color: var(--text-faint); margin-left: 4px; }
/* Each date opens its own inspection, and the pair between them opens
   both. Drawn as something to press: left as plain text they were buttons
   nobody could see, and the first question asked of this page was how to
   open an inspection from it. */
.ig-date, .ig-both {
  padding: 2px 5px; border: 1px solid transparent; border-radius: 5px;
  background: none; cursor: pointer; font-family: inherit;
  font-size: .74rem; color: var(--text-muted); white-space: nowrap;
  font-variant-numeric: tabular-nums; text-decoration: underline;
  text-decoration-color: var(--border-strong);
  text-underline-offset: 3px;
}
.ig-both { color: var(--text-faint); text-decoration: none;
           font-size: .8rem; line-height: 1; }
.ig-date:hover, .ig-both:hover {
  border-color: var(--border-strong); background: var(--surface);
  color: var(--accent); text-decoration-color: var(--accent);
}
.ig-date:focus-visible, .ig-both:focus-visible {
  outline: 2px solid var(--accent); outline-offset: 1px;
}

/* Grades are marked by `.gr` out of ui/inspection_form.py, which is what
   the record beside this one uses. A 4 here and a 4 there were two
   different-looking things, which is one scale wearing two faces.

   Two additions only: a smaller size for a grade inside a note, and a
   hatch on the empty chip where the grade is nought rather than missing.
   "Nobody could reach it" and "nobody wrote it down" are the difference
   this page is most careful about, and the shared chip draws both the
   same. */
.gr-sm {
  min-width: 15px !important; height: 15px !important; padding: 0 3px !important;
  border-radius: 3px !important; font-size: .61rem !important;
  margin-top: 1px; flex: none;
}
.gr-blocked {
  background: repeating-linear-gradient(135deg,
    var(--surface-sunken) 0 4px, var(--border) 4px 5px) !important;
}

.ig-badges { display: flex; gap: 5px; flex-wrap: wrap; align-items: center; }
.ig-badge { display: inline-flex; align-items: center; gap: 3px;
            padding: 1px 7px; border-radius: 10px; font-size: .68rem;
            font-weight: 650; background: var(--surface-sunken);
            color: var(--text-muted); white-space: nowrap; }
.ig-badge.worse { background: #f8dcda; color: #97231c; }
.ig-badge.blocked { background: #fbf1da; color: #8a6414; }
.ig-badge.dropped { background: #ece9f5; color: #4a4a8a; }
.ig-badge.better { background: #e4f1e9; color: #1f6b43; }
.ig-badge.quiet { color: var(--text-faint); }
.ig-said { font-size: .77rem; color: var(--text); overflow: hidden;
           text-overflow: ellipsis; white-space: nowrap; }
.ig-row.quiet .ig-said { color: var(--text-muted); }

/* The detail, opened by clicking the row. Drawn with the row and hidden,
   so opening one costs the browser a class and the server nothing.

   A riser is two ends and a body, so the parts sit in a column each --
   Box-End, Main Tube, Pin-End -- rather than in one list sorted by
   severity. Every part is shown, moved or not: grouped this way the panel
   is a picture of the joint, and the changes stand out of it. */
.ig-shifts { display: none; padding: 4px 16px 16px 50px;
             background: var(--surface-sunken); }
.ig-row.open .ig-shifts { display: block; }
.ig-parts { display: grid; gap: 10px; align-items: start;
            grid-template-columns: repeat(auto-fit, minmax(252px, 1fr)); }
.ig-partcol { background: var(--surface); border: 1px solid var(--border);
              border-radius: 8px; padding: 0 0 4px; min-width: 0; }
.ig-partcol.still { opacity: .72; }
.ig-partcol-head {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 8px; padding: 8px 11px; border-bottom: 1px solid var(--border);
}
.ig-partcol-head .nm { font-size: .72rem; font-weight: 650;
                       letter-spacing: .04em; text-transform: uppercase;
                       color: var(--text); }
.ig-partcol-head .ct { font-size: .67rem; color: var(--text-faint);
                       white-space: nowrap; }
.ig-part { display: grid; grid-template-columns: minmax(0, 1fr) 72px;
           gap: 4px 10px; align-items: center; padding: 6px 11px;
           border-top: 1px solid var(--border); }
.ig-part:first-of-type { border-top: 0; }
.ig-part .nm { font-size: .76rem; color: var(--text-muted); min-width: 0;
               overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ig-part.moved .nm { color: var(--text); font-weight: 600; }
.ig-part .pair { display: flex; align-items: center; gap: 4px;
                 justify-content: flex-end; }
.ig-part .pair .arrow { color: var(--text-faint); font-size: .7rem; }
.ig-part .vd { grid-column: 1 / -1; font-size: .68rem; color: var(--text-faint); }
.ig-part.moved .vd { font-weight: 650; }
.ig-part .vd.worse { color: #97231c; }
.ig-part .vd.blocked { color: #8a6414; }
.ig-part .vd.better { color: #1f6b43; }
.ig-part .vd.dropped, .ig-part .vd.added, .ig-part .vd.first { color: #4a4a8a; }
.ig-part .vd.same { display: none; }
/* Both inspectors' words, each against the date it was written. The label
   is what makes two notes readable as then and now rather than as one long
   note somebody has to guess the halves of. */
/* The note, read rather than dumped. A finding a line, its own grade in
   front of it where it stated one, under the date it was written. */
.ig-part .nt { grid-column: 1 / -1; margin-top: 2px; }
.ig-part .nt-when { font-size: .63rem; font-weight: 650; letter-spacing: .05em;
                    text-transform: uppercase; color: var(--text-faint);
                    margin: 5px 0 2px; font-variant-numeric: tabular-nums; }
.ig-part .nt-when.then { margin-top: 7px; }
.ig-part .f { display: flex; align-items: flex-start; gap: 6px;
              padding: 1px 0 1px 7px;
              border-left: 2px solid var(--border-strong); }
.ig-part .f.quiet { border-left-color: var(--border); }
.ig-part .f .ft { font-size: .72rem; color: var(--text-muted);
                  line-height: 1.45; min-width: 0; }
.ig-part .f.quiet .ft { color: var(--text-faint); font-style: italic; }
.ig-part .f .ft b { color: var(--text); font-weight: 600; }
.ig-part .f .fe { display: inline-block; margin-right: 4px; padding: 0 4px;
                  border-radius: 3px; background: var(--surface-sunken);
                  color: var(--text-faint); font-size: .62rem;
                  font-weight: 650; }
/* A grade inside a finding sits beside the words, not over them. */

/* What was passed over, said rather than hidden. */
.ig-aside { margin-top: 9px; font-size: .68rem; color: var(--text-faint); }

.ig-badge.unlike { background: #f3f0e6; color: #7a6a2c; font-weight: 600; }

/* As tall as the screen leaves it. A fixed 620px left a band of page
   under the table on anything bigger than a laptop, and scrolled a list
   of forty joints inside a box while the window itself had room. */
.ig-scroll { max-height: calc(100vh - 300px); min-height: 260px;
             overflow: auto; }
.ig-rfoot { display: flex; align-items: center; justify-content: space-between;
            gap: 10px; padding: 7px 16px; border-top: 1px solid var(--border);
            background: var(--surface-sunken); font-size: .72rem;
            color: var(--text-muted); }
.ig-none { padding: 26px 16px; text-align: center; font-size: .8rem;
           color: var(--text-muted); }
.ig-none b { display: block; color: var(--text); margin-bottom: 4px; }

/* The figures, and the bar under them. */
.ig-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 1px; background: var(--border);
            border-top: 1px solid var(--border);
            border-bottom: 1px solid var(--border); }
.ig-stat { background: var(--surface); padding: 12px 16px; }
.ig-stat .v { font-family: ui-monospace, "SF Mono", Consolas, monospace;
              font-size: 1.1rem; font-weight: 600; letter-spacing: -.01em;
              font-variant-numeric: tabular-nums; }
.ig-stat .l { font-size: .68rem; color: var(--text-faint); margin-top: 2px; }
.ig-bar { display: flex; align-items: center; gap: 16px; flex-wrap: wrap;
          padding: 12px 16px; }
.ig-big { font-size: 1.5rem; font-weight: 650; letter-spacing: -.01em;
          font-variant-numeric: tabular-nums; }
.ig-bar-words { font-size: .8rem; color: var(--text-muted); }
.ig-bar-acts { margin-left: auto; display: flex; gap: 9px; flex-wrap: wrap; }
.ig-eyebrow { font-size: .62rem; font-weight: 650; letter-spacing: .09em;
              text-transform: uppercase; color: var(--text-faint); }
.ig-intro { font-size: .85rem; color: var(--text-muted); margin: 3px 0 0; }
.ig-legend { display: flex; gap: 12px; flex-wrap: wrap; padding: 10px 16px;
             border-top: 1px solid var(--border); font-size: .7rem;
             color: var(--text-faint); align-items: center; }
.ig-legend span { display: inline-flex; align-items: center; gap: 5px; }
.ig-legend .ig-hint { margin-left: auto; color: var(--text-muted); }
</style>"""
