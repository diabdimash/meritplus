"""
The Bolts & Inserts page's own stylesheet: what is not a house component.

The house components -- panel heads, the two buttons, the run bar, the
dialog, the figures, chips, the search box -- come from ui/blocks.py and
keep their names, so this page and the NDT page are dressed alike by the
same rules rather than by two copies of them. What is here is this page's
own shape: the two columns, the site chips and the facet chips in the form,
the rows grid with its tick, the group bar, the run and outcome figures.

Colour comes from the app's tokens; this page has no accent of its own on
purpose, because it was asked to look like its sibling.
"""

CSS = """<style>
/* Two columns: the form at a fixed width on the left, the answer taking
   the rest. Below 1000px they stack, in the same order. */
.bi-head {
  display: flex; align-items: flex-end; justify-content: space-between;
  gap: 28px; flex-wrap: wrap; margin-bottom: 18px;
}
.bi-eyebrow {
  font-size: .62rem; font-weight: 650; letter-spacing: .09em;
  text-transform: uppercase; color: var(--text-faint);
}
.bi-intro { font-size: .85rem; color: var(--text-muted); margin: 3px 0 0; }
.bi-cols {
  display: grid; grid-template-columns: minmax(0, 364px) minmax(0, 1fr);
  gap: 18px; align-items: start;
}
@media (max-width: 1000px) { .bi-cols { grid-template-columns: 1fr; } }
.bi-col { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
.bi-body { padding: 14px 16px 16px; display: flex; flex-direction: column;
           gap: 15px; }
.bi-label { font-size: .72rem; font-weight: 600; color: var(--text-muted);
            margin-bottom: 6px; }
.bi-note { font-size: .73rem; color: var(--text-muted); line-height: 1.5;
           margin-top: 8px; }
.bi-note.faint { color: var(--text-faint); }

/* Dates: two fields and the presets under them. */
.bi-dates { display: flex; align-items: center; gap: 8px; }
.bi-dates .q-field { flex: 1; min-width: 0; }
.bi-presets { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 7px; }

/* A facet: its name, an "all" to clear it, and its options as chips that
   carry a count. A chip that is off is struck through, not hidden: what has
   been left out is part of what is being said. */
.bi-facet + .bi-facet { margin-top: 12px; }
.bi-facet-head { display: flex; align-items: baseline; gap: 9px; }
.bi-facet-clear {
  margin-left: auto; border: 0; background: none; padding: 0;
  font-family: inherit; font-size: .72rem; color: var(--accent);
  cursor: pointer;
}
.bi-opts { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 7px; }
.bi-opt {
  display: inline-flex; align-items: center; gap: 6px; padding: 4px 9px;
  border: 1px solid var(--border-strong); border-radius: 6px;
  background: var(--surface); color: var(--text); font-family: inherit;
  font-size: .76rem; cursor: pointer;
}
.bi-opt:hover { background: var(--surface-sunken); }
.bi-opt.off { color: var(--text-faint); text-decoration: line-through;
              border-style: dashed; }
.bi-opt .n { font-size: .68rem; color: var(--text-faint);
             font-variant-numeric: tabular-nums; }
.bi-serial {
  width: 100%; box-sizing: border-box; height: 32px; margin-top: 7px;
  padding: 0 11px; border: 1px solid var(--border-strong); border-radius: 6px;
  background: var(--surface); font-size: .78rem; color: var(--text);
  font-family: ui-monospace, "SF Mono", Consolas, monospace; outline: none;
}
.bi-serial:focus { border-color: var(--accent); }
.bi-find { width: 100%; height: 38px; font-size: .85rem; font-weight: 560;
           display: inline-flex; align-items: center; justify-content: center;
           gap: 9px; }
/* Reading, and saying so on the button itself. Somebody who loads a sheet
   without reading the assets first has nowhere else to learn that the
   reading has begun. */
.bi-find.busy { background: var(--surface-sunken) !important;
                border-color: var(--border-strong) !important;
                color: var(--text-muted) !important; cursor: default; }
.bi-find .ndt-spinner { border-top-color: var(--accent); }
.bi-precount { font-size: .74rem; color: var(--text-muted); line-height: 1.5;
               text-align: center; margin-top: 6px; }

/* Before a find: what will happen, and the two gates. */
.bi-empty {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: 8px; padding: 44px 34px; text-align: center;
}
.bi-empty-head { font-size: .95rem; font-weight: 620; }
.bi-empty p { font-size: .82rem; color: var(--text-muted); line-height: 1.6;
              margin: 8px auto 0; max-width: 56ch; }
.bi-gates { display: flex; justify-content: center; margin-top: 24px; }
.bi-gate { display: flex; align-items: center; gap: 11px; padding: 0 16px;
           border-left: 1px solid var(--border); font-size: .78rem;
           color: var(--text-muted); text-align: left; }
.bi-gate:first-child { border-left: 0; }
.bi-gate .ndt-step { flex: none; }

/* The breakdowns: four cells in a hairline grid, like the NDT figures. */
.bi-breaks { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
             gap: 1px; background: var(--border); }
@media (max-width: 900px) { .bi-breaks { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.bi-break { background: var(--surface); padding: 13px 16px 14px; }
.bi-break-label { font-size: .66rem; font-weight: 650; letter-spacing: .06em;
                  text-transform: uppercase; color: var(--text-faint); }
.bi-break-rows { display: flex; flex-direction: column; gap: 5px;
                 margin-top: 9px; }
.bi-break-row { display: flex; align-items: baseline; gap: 10px; }
.bi-break-row .name { min-width: 0; flex: 1; font-size: .78rem;
                      color: var(--text-muted); overflow: hidden;
                      text-overflow: ellipsis; white-space: nowrap; }
.bi-break-row .n { flex: none; font-size: .82rem; font-weight: 600;
                   font-variant-numeric: tabular-nums; }

/* The rows. A grid, not a table, so the tick column and the ellipsis
   behave; one block of markup with one handler. */
.bi-rows { }
.bi-rhead, .bi-row {
  display: grid; align-items: center; padding: 0 16px;
  grid-template-columns: 44px minmax(0, .95fr) minmax(0, 1.6fr)
    minmax(0, .95fr) minmax(0, 1.25fr) minmax(0, .8fr) minmax(0, .75fr)
    minmax(0, .85fr) minmax(0, 1.1fr);
}
.bi-rhead { background: var(--surface-sunken);
            border-bottom: 1px solid var(--border-strong); }
.bi-rhead button {
  display: flex; align-items: center; gap: 4px; padding: 8px 0; border: 0;
  background: none; cursor: pointer; font-family: inherit; font-size: .64rem;
  font-weight: 650; letter-spacing: .06em; text-transform: uppercase;
  color: var(--text-faint); text-align: left;
}
.bi-rhead button.on { color: var(--text); }
.bi-row { min-height: 34px; border-bottom: 1px solid var(--border); }
.bi-row:hover { background: var(--surface-sunken); }
.bi-row.out .c { color: var(--text-faint); text-decoration: line-through; }
/* The tick is the site picker's box, so the two lists look like one
   tool. The button around it is only a click target. */
.bi-tick {
  display: flex; align-items: center; padding: 0; border: 0; background: none;
  cursor: pointer; line-height: 1;
}
.bi-tick .ndt-tick { cursor: pointer; }
.bi-row .c { min-width: 0; padding-right: 10px; font-size: .78rem;
             overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bi-row .c.mono { font-family: ui-monospace, "SF Mono", Consolas, monospace;
                  font-size: .77rem; font-weight: 600; }
.bi-row .c.rfid { font-family: ui-monospace, "SF Mono", Consolas, monospace;
                  font-size: .71rem; color: var(--text-faint); }
.bi-status { display: inline-block; padding: 1px 7px; border-radius: 10px;
             font-size: .68rem; font-weight: 600; background: var(--surface-sunken);
             color: var(--text-muted); }
.bi-status.confirmed { background: #e9f3ee; color: var(--positive); }
.bi-status.pending { background: #fbf3e1; color: var(--caution); }
.bi-status.draft { background: var(--surface-sunken); color: var(--text-muted); }
.bi-status.rejected { background: #fbf1f0; color: var(--critical); }
.bi-none { padding: 26px 16px; text-align: center; font-size: .8rem;
           color: var(--text-muted); }
.bi-none b { display: block; color: var(--text); margin-bottom: 4px; }
.bi-rfoot { display: flex; align-items: center; justify-content: space-between;
            gap: 10px; padding: 7px 16px; border-top: 1px solid var(--border);
            background: var(--surface-sunken); font-size: .72rem;
            color: var(--text-muted); }
/* Every row is drawn; the box scrolls. A thousand rows of markup is
   fine, it is a control per row that stalls. */
.bi-scroll { max-height: 640px; overflow: auto; }

/* The group bar: the number, what it is, and what can be done to it. */
.bi-bar { display: flex; align-items: center; gap: 16px; flex-wrap: wrap;
          padding: 12px 16px; }
.bi-big { font-size: 1.5rem; font-weight: 650; letter-spacing: -.01em;
          font-variant-numeric: tabular-nums; }
.bi-bar-words { font-size: .8rem; color: var(--text-muted); }
.bi-bar-acts { margin-left: auto; display: flex; gap: 9px; flex-wrap: wrap; }
.bi-danger { background: var(--critical) !important;
             border-color: var(--critical) !important; color: #fff !important; }
.bi-danger:hover { background: #8c241e !important; }

/* Running, and done. Figures in a row, like the NDT figures. */
.bi-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 1px; background: var(--border); border-top: 1px solid var(--border);
            border-bottom: 1px solid var(--border); }
.bi-stat { background: var(--surface); padding: 12px 16px; }
.bi-stat .v { font-family: ui-monospace, "SF Mono", Consolas, monospace;
              font-size: 1.1rem; font-weight: 600; letter-spacing: -.01em;
              font-variant-numeric: tabular-nums; }
.bi-stat .l { font-size: .68rem; color: var(--text-faint); margin-top: 2px; }
.bi-stat.good .v { color: var(--positive); }
.bi-stat.bad .v { color: var(--critical); }
.bi-stat.faint .v { color: var(--text-faint); }
.bi-current { font-size: .8rem; color: var(--text-muted); padding: 10px 16px; }
.bi-refused { padding: 10px 16px; }
.bi-refused-head { font-size: .66rem; font-weight: 650; letter-spacing: .06em;
                   text-transform: uppercase; color: var(--critical); }
.bi-refusal { display: flex; gap: 12px; font-size: .76rem; padding: 5px 0;
              border-bottom: 1px solid var(--border); }
.bi-refusal .s { font-family: ui-monospace, "SF Mono", Consolas, monospace;
                 font-weight: 600; flex: none; }
.bi-refusal .w { color: var(--text-muted); }
.bi-mark { width: 30px; height: 30px; border-radius: 50%; display: inline-flex;
           align-items: center; justify-content: center; font-weight: 700;
           font-size: 1rem; line-height: 1; color: #fff;
           background: var(--positive); flex: none; }
.bi-mark.bad { background: var(--critical); }
.bi-done-head { display: flex; align-items: center; gap: 12px;
                padding: 14px 16px; }
.bi-done-head b { font-size: .95rem; }
/* The sub-line only. Written as `.bi-done-head span` this reached the mark
   as well, and outranked it: the tick came out grey on green, which is the
   one thing in that block nobody could read. */
.bi-done-head > div span { font-size: .76rem; color: var(--text-muted); }

/* The switch between the two things this page does. One control, not two
   buttons: they are two views of one page, and a segmented control is what
   says so. */
.bi-modes {
  display: flex; align-items: center; justify-content: space-between;
  gap: 16px; flex-wrap: wrap; margin-bottom: 16px;
}
.bi-switch {
  display: inline-flex; border: 1px solid var(--border-strong);
  border-radius: 7px; overflow: hidden; background: var(--surface);
}
/* The same width, both of them. Two words of different lengths made one
   half of the switch look like the smaller thing to do, which is not what
   is meant by either. Sized against Start over beside it: one row, three
   controls, one height. */
.bi-mode {
  border: 0; background: none; height: 30px; padding: 0 15px;
  font-family: inherit; font-size: .78rem; font-weight: 560;
  color: var(--text-muted); cursor: pointer; white-space: nowrap;
  min-width: 104px; text-align: center;
}
/* Start over, the same height as the switch it shares a row with. */
.bi-over { height: 32px; padding: 0 15px; border-radius: 7px; }
.bi-mode + .bi-mode { border-left: 1px solid var(--border); }
.bi-mode:hover { background: var(--surface-sunken); color: var(--text); }
.bi-mode.on { background: var(--accent); color: #fff; }
.bi-mode.on:hover { background: var(--accent); color: #fff; }

/* The sheet card: three numbered steps, like the rail on the NDT page. */
.ba-step { display: flex; gap: 11px; align-items: flex-start; }
.ba-step + .ba-step { margin-top: 16px; padding-top: 15px;
                      border-top: 1px solid var(--border); }
.ba-step-body { min-width: 0; flex: 1; }
.ba-step-name { font-size: .82rem; font-weight: 620; margin-bottom: 8px; }
.ba-acts { display: flex; gap: 6px; flex-wrap: wrap; }
.ba-rules { font-size: .75rem; color: var(--text-muted); line-height: 1.7; }
.ba-rules b { color: var(--text); font-weight: 600; }

/* What came of the sheet: its name, the count, and the columns as chips.
   A run of nineteen column names on one line was the page reciting the
   template back rather than saying what the sheet asked for. */
.ba-sheet {
  margin-top: 10px; padding: 10px 11px 11px; border-radius: 6px;
  background: var(--surface-sunken); border: 1px solid var(--border);
  font-size: .74rem; color: var(--text-muted); line-height: 1.5;
}
.ba-sheet-name {
  display: block; color: var(--text); font-size: .77rem; font-weight: 600;
  font-family: ui-monospace, "SF Mono", Consolas, monospace;
  overflow-wrap: anywhere;
}
.ba-sheet-count { display: block; margin-top: 3px; }
.ba-sheet-row { display: flex; gap: 7px; align-items: baseline;
                margin-top: 7px; }
.ba-sheet-row > b { flex: none; font-weight: 600; color: var(--text-muted);
                    font-size: .7rem; }
.ba-sheet-cols { display: flex; gap: 5px; flex-wrap: wrap; }
.ba-col {
  display: inline-block; padding: 1px 8px; border-radius: 10px;
  background: var(--accent-soft); color: var(--accent); font-size: .72rem;
  font-weight: 600;
}
.ba-col.off { background: var(--surface); color: var(--text-faint);
              border: 1px solid var(--border); font-weight: 400; }
.ba-sheet-note { display: block; margin-top: 7px; color: var(--caution); }
.ba-sheet.bad { border-color: var(--critical); background: #fbf1f0;
                color: var(--critical); }
.ba-sheet.bad .ba-sheet-name { color: var(--critical); }

/* The sentence, and the caveats under it in their own weight. */
.ba-asides {
  padding: 0 16px 12px; font-size: .76rem; color: var(--text-muted);
  line-height: 1.6;
}

/* The changes: one line each, a table like the rows opposite, with a tick
   apiece so a change can be left out without touching the sheet.

   The two value columns take the room, because a value is what somebody is
   checking and an RFID is twenty-four characters: they were the narrowest
   columns and the only ones that wrapped. Nothing wraps now; anything too
   long to fit ends in an ellipsis and says itself in full on hover. */
.ba-head, .ba-change {
  display: grid; align-items: center; padding: 0 16px; gap: 14px;
  grid-template-columns: 26px minmax(0, 108px) minmax(0, 92px)
    minmax(0, 104px) minmax(0, 1fr) minmax(0, 1fr);
}
.ba-head {
  background: var(--surface-sunken);
  border-top: 1px solid var(--border);
  border-bottom: 1px solid var(--border-strong);
  padding-top: 8px; padding-bottom: 8px;
  font-size: .64rem; font-weight: 650; letter-spacing: .06em;
  text-transform: uppercase; color: var(--text-faint);
}
.ba-change {
  padding-top: 8px; padding-bottom: 8px; font-size: .78rem;
  border-bottom: 1px solid var(--border);
}
.ba-change:hover { background: var(--surface-sunken); }
.ba-change > span { min-width: 0; overflow: hidden; text-overflow: ellipsis;
                    white-space: nowrap; }
.ba-change .s {
  font-family: ui-monospace, "SF Mono", Consolas, monospace; font-weight: 600;
}
.ba-change .w, .ba-change .f { color: var(--text-muted); }
.ba-change .was { color: var(--text-faint); }
.ba-change .now { color: var(--text); font-weight: 600; }
.ba-change.out .s, .ba-change.out .w, .ba-change.out .f,
.ba-change.out .was, .ba-change.out .now {
  color: var(--text-faint); text-decoration: line-through;
}
.ba-tick { display: flex; align-items: center; padding: 0; border: 0;
           background: none; cursor: pointer; line-height: 1; }
/* What the sheet asked for and could not have. Amber, because none of it
   is an error: it is the sheet saying more than Merit can answer. */
.ba-notes {
  padding: 11px 16px 13px; border-top: 1px solid var(--border);
  background: #fdfbf5; font-size: .76rem; color: var(--text-muted);
  line-height: 1.6;
}
.ba-notes-head {
  font-size: .64rem; font-weight: 650; letter-spacing: .06em;
  text-transform: uppercase; color: var(--caution); margin-bottom: 5px;
}

/* The typed gate in the dialog. */
.bi-typed { font-size: .75rem; margin-top: 7px; color: var(--text-muted); }
.bi-typed.ok { color: var(--positive); }
.bi-typed.no { color: var(--critical); }
</style>"""
