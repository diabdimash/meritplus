"""
How the report builder looks.

A working tool, read at a desk for minutes at a time, so it is drawn like
one: 13px text, controls the height of a line of it, hairline borders, and
colour kept for what colour means here -- the record a column comes from,
and what is wrong. The first version drew every control at poster size
with a filled block for whatever was selected, and a condition editor that
was a third buttons; it read as a toy.

The library is on the left and the workbench on the right. The workbench
reads top to bottom: what the report is, as lines each joined to the one
above; the spreadsheet, as the header row of the file, dragged into order;
and the run.

Small text is --text-muted rather than --text-faint: the faint grey is
under 3:1 on white and these labels are read, not glanced at.
"""

#: Each record's colour, used on its column headers, its group in the
#: column chooser and the legend. Chosen to stay apart for the common
#: colour-blindnesses and to clear 4.5:1 as text on white.
SOURCE_COLOURS = {
    'risers': '#1f3a5f',
    'assessments': '#6b4fa0',
    'inspections': '#8a5212',
    'operations': '#7a3e2b',
    'lines': '#2f7d5b',
    'welds': '#2c6a7a',
    'days': '#4b6584',
    'library': '#3f5f2a',
    'certificates': '#3f5f2a',
    'bolts': '#5a4a3a',
    'bolt_inspections': '#8a5212',
}

CSS = """
.rp-shell { display: grid; grid-template-columns: 288px minmax(0, 1fr);
            gap: 16px; align-items: start; width: 100%; font-size: 13px;
            line-height: 1.45; color: var(--text); }
@media (max-width: 960px) { .rp-shell { grid-template-columns: 1fr; } }
.rp-main { display: flex; flex-direction: column; gap: 16px; min-width: 0; }
/* 16px between any two cards, as on every other page. Each part of the page
   is a slot that may be empty; an empty one took a gap of its own and set
   its neighbours twice as far apart. A slot holding two cards spaces them
   the same way. */
.rp-main > div:empty { display: none; }
.rp-main > div { display: flex; flex-direction: column; gap: 16px;
                 min-width: 0; }

.rp-card { background: var(--surface); border: 1px solid var(--border);
           border-radius: 8px; }
/* Every card on the page: 18px in from its edges and 16px from the next,
   the spacing the app's own panels use. */
.rp-card-head { display: flex; justify-content: space-between;
                align-items: center; gap: 10px; padding: 12px 18px;
                flex-wrap: wrap; min-height: 48px; }
.rp-card-head.ruled { border-bottom: 1px solid var(--border); }
/* A line height of its own: an h2 otherwise keeps Quasar's 60px, which
   made every card's head, and the run bar, half as tall again. */
.rp-h { margin: 0; font-size: 12px; font-weight: 600; letter-spacing: .04em;
        line-height: 18px; text-transform: uppercase;
        color: var(--text-muted); }
.rp-note { font-size: 12px; color: var(--text-muted); }
.rp-bad-text { color: var(--critical); }
.rp-quiet { font-size: 12px; color: var(--text-muted); line-height: 1.4; }
.rp-label { font-size: 12px; font-weight: 600; color: var(--text-muted);
            margin-bottom: 6px; }

/* Buttons: two kinds, both small. */
.rp-small-btn.q-btn { min-height: 28px; padding: 0 12px; border-radius: 6px;
                      font-size: 13px; font-weight: 600;
                      background: var(--accent) !important;
                      color: #fff !important; }
.rp-small-btn.q-btn .q-icon { font-size: 16px; }
.rp-quiet-btn.q-btn { min-height: 28px; padding: 0 10px; border-radius: 6px;
                      font-size: 13px; font-weight: 500;
                      color: var(--text) !important;
                      border: 1px solid var(--border); }
.rp-quiet-btn.q-btn .q-icon { font-size: 16px; color: var(--text-muted); }
.rp-icon-btn.q-btn { padding: 0 6px; }

/* ----------------------------------------------------------- the library */

.rp-lib { padding: 10px; display: flex; flex-direction: column; gap: 10px; }
.rp-new.q-btn { min-height: 32px; border-radius: 6px; font-size: 13px;
                font-weight: 600; background: var(--accent) !important;
                color: #fff !important; }
.rp-new.q-btn .q-icon { font-size: 16px; }
.rp-find .q-field__control { height: 30px; min-height: 30px; }
.rp-find .q-field__marginal { height: 30px; }
.rp-find input { font-size: 13px; }
/* The list stays in view while the builder scrolls. */
@media (min-width: 961px) {
  .rp-lib-card { position: sticky; top: 12px;
                 max-height: calc(100vh - 24px); overflow-y: auto;
                 overflow-x: hidden; scrollbar-width: thin; }
}
/* Every level of the list may be narrower than its longest line, or that
   line widens the panel past its card. */
.rp-lib > div, .rp-shelf, .rp-shelf > div { min-width: 0; width: 100%; }
.rp-shelf { display: flex; flex-direction: column; gap: 1px; }
.rp-shelf + .rp-shelf { padding-top: 8px; border-top: 1px solid var(--border); }
.rp-shelf-hint { font-size: 11.5px; color: var(--text-muted);
                 padding: 0 6px 4px; line-height: 1.35; }
.rp-shelf-list { display: flex; flex-direction: column; gap: 1px;
                 min-width: 0; }
/* Twenty of your own reports at once; past that the list scrolls. */
.rp-shelf-list.own { max-height: calc(20 * 30px + 19px); overflow-y: auto;
                     overflow-x: hidden; scrollbar-width: thin; }
.rp-shelf-head { display: flex; justify-content: space-between;
                 padding: 2px 6px 4px; }
.rp-shelf-name { font-size: 11px; font-weight: 600; letter-spacing: .05em;
                 text-transform: uppercase; color: var(--text-muted); }
.rp-shelf-count { font-size: 11px; color: var(--text-muted); }
.rp-item { display: flex; align-items: center; border-radius: 6px;
           min-width: 0; }
.rp-item:hover { background: var(--surface-sunken); }
/* Open, it looks like the page that is open in the app's own menu. */
.rp-item.on { background: var(--accent-soft); }
.rp-item-pick { flex: 1 1 auto; min-width: 0; text-align: left; border: 0;
                background: transparent; padding: 0 2px 0 9px;
                min-height: 30px; align-items: center;
                font: inherit; color: inherit; cursor: pointer;
                display: flex; overflow: hidden; }
.rp-item-pick > span { flex: 1 1 auto; min-width: 0; }
.rp-item-name { display: flex; align-items: center; gap: 7px; min-width: 0;
                font-weight: 500; color: var(--text); font-size: 13px; }
.rp-item-name .rp-dot { flex: none; }
.rp-item-text { min-width: 0; overflow: hidden; text-overflow: ellipsis;
                white-space: nowrap; }
.rp-item.on .rp-item-name { color: var(--accent); font-weight: 600; }
.rp-item-act.q-btn { flex: none; margin-right: 3px; opacity: 0;
                     color: var(--text-muted) !important; }
.rp-item-act.q-btn .q-icon { font-size: 16px; }
.rp-item:hover .rp-item-act, .rp-item:focus-within .rp-item-act,
.rp-item.on .rp-item-act { opacity: 1; }
@media (hover: none) { .rp-item-act.q-btn { opacity: 1; } }
.rp-none { font-size: 12px; color: var(--text-muted); padding: 2px 6px; }

/* -------------------------------------------------------------- the head */

.rp-head { display: flex; justify-content: space-between;
           align-items: center; gap: 12px; flex-wrap: wrap;
           padding: 14px 18px; }
.rp-head-text { flex: 1 1 360px; min-width: 0; display: flex;
                flex-direction: column; gap: 2px; }
.rp-head-says { margin: 0; display: flex; align-items: center; gap: 7px;
                font-size: 12.5px; color: var(--text-muted); min-width: 0; }
.rp-head-says .rp-dot { flex: none; }
.rp-title-row { display: flex; align-items: center; gap: 10px;
                flex-wrap: wrap; }
.rp-title-text { margin: 0; font-size: 16px; font-weight: 600;
                 line-height: 30px; overflow-wrap: anywhere; }
.rp-title-pen.q-btn { margin-left: -6px; color: var(--text-muted) !important; }
.rp-title-pen.q-btn .q-icon { font-size: 15px; }
.rp-title { width: min(440px, 100%); margin-left: -9px; }
.rp-title .q-field__control { height: 32px; min-height: 32px;
                              padding: 0 8px; }
.rp-title-keys { font-size: 12px; color: var(--text-muted); }
.rp-title input { font-size: 16px !important; font-weight: 600 !important;
                  color: var(--text) !important; }
.rp-state { display: inline-flex; align-items: center; gap: 4px;
            font-size: 11.5px; font-weight: 500; color: var(--positive);
            padding: 2px 8px 2px 6px; border-radius: 999px;
            background: color-mix(in srgb, var(--positive) 9%, transparent);
            white-space: nowrap; }
.rp-state .q-icon { font-size: 14px; }
.rp-state.quiet { color: var(--text-muted);
                  background: var(--surface-sunken); }
.rp-state.bad { color: var(--critical); }

/* ---------------------------------------------------- what the report is */

.rp-clauses { display: flex; flex-direction: column; padding: 4px 18px 8px; }
.rp-clause { display: grid; grid-template-columns: 84px minmax(0, 1fr) 28px;
             align-items: center; gap: 10px; min-height: 40px;
             padding: 5px 0; border-top: 1px solid #eef0f3; }
.rp-clause:first-child { border-top: 0; }
.rp-clause.sub { border-top: 0; min-height: 34px; padding-top: 0; }
.rp-clause.sub .rp-join { padding-left: 12px; }
.rp-clause.bad .rp-what { }
.rp-join { color: var(--text-muted); font-size: 13px; }
.rp-what { display: flex; flex-wrap: wrap; align-items: center; gap: 6px;
           min-width: 0; }
.rp-hint { font-size: 12px; color: var(--text-muted); }
.rp-why { font-size: 12px; color: var(--critical); display: inline-flex;
          align-items: center; gap: 4px; }
.rp-why-quiet { font-size: 12px; color: var(--text-muted);
                display: inline-flex; align-items: center; gap: 4px; }
.rp-why .q-icon, .rp-why-quiet .q-icon { font-size: 14px; }
@media (max-width: 640px) {
  .rp-clause { grid-template-columns: 1fr 28px; }
  .rp-join { grid-column: 1 / -1; }
}

.rp-token.q-btn { min-height: 28px; height: 28px; padding: 0 4px 0 9px;
                  border-radius: 6px; border: 1px solid #d3dce8;
                  background: #f3f6fa !important;
                  color: var(--accent) !important; font-size: 13px;
                  font-weight: 600; text-transform: none; }
.rp-token.q-btn .q-icon { font-size: 16px; margin-left: 2px; opacity: .7; }
.rp-token.q-btn:hover { border-color: #a9bbd2; background: #ebf0f6 !important; }
.rp-token.bad.q-btn { border-color: #e2b4b0; color: var(--critical) !important;
                      background: #fdf4f3 !important; }
.rp-token.q-btn.disabled { opacity: 1 !important; background: transparent !important;
                           border-color: transparent; padding-left: 0;
                           color: var(--text) !important; }
.rp-add.q-btn { min-height: 28px; height: 28px; padding: 0 8px;
                border-radius: 6px; color: var(--text-muted) !important;
                font-size: 13px; font-weight: 500; text-transform: none; }
.rp-add.q-btn .q-icon { font-size: 15px; margin-right: 2px; }
.rp-add.q-btn:hover { color: var(--accent) !important;
                      background: var(--surface-sunken); }
.rp-add.q-btn.disabled { opacity: .5 !important; }
.rp-x.q-btn { color: var(--text-muted); }
.rp-x.q-btn .q-icon { font-size: 15px; }
.rp-tick-box { font-size: 12px; color: var(--text-muted); }
.rp-tick-box .q-checkbox__label { padding-left: 6px; }

.rp-cond { display: inline-flex; align-items: stretch; height: 28px;
           border: 1px solid var(--border-strong); border-radius: 6px;
           background: var(--surface); overflow: hidden; max-width: 100%; }
.rp-cond.bad { border-color: #e2b4b0; background: #fdf4f3; }
.rp-cond-body { border: 0; background: transparent; padding: 0 8px 0 9px;
                font: inherit; font-size: 13px; cursor: pointer;
                white-space: nowrap; overflow: hidden;
                text-overflow: ellipsis; color: var(--text); }
.rp-cond-body:hover { background: var(--surface-sunken); }
.rp-cond-field { font-weight: 500; }
.rp-cond-op { color: var(--text-muted); }
.rp-cond-val { font-weight: 600; color: var(--accent); }
/* A value of several, removable on its own. */
.rp-cond-pill { display: inline-flex; align-items: center; gap: 1px;
                margin: 3px 0 3px 4px; padding: 0 2px 0 7px;
                border-radius: 4px; background: var(--accent-soft);
                color: var(--accent); font-size: 12.5px; font-weight: 600; }
.rp-pill-x { border: 0; background: transparent; color: var(--accent);
             width: 18px; height: 18px; border-radius: 3px; cursor: pointer;
             display: inline-flex; align-items: center;
             justify-content: center; padding: 0; opacity: .7; }
.rp-pill-x:hover { opacity: 1; background: #dbe4ef; }
.rp-pill-x .q-icon { font-size: 12px; }
.rp-cond-x { width: 24px; border: 0; border-left: 1px solid var(--border);
             background: transparent; color: var(--text-muted);
             cursor: pointer; display: flex; align-items: center;
             justify-content: center; }
.rp-cond-x .q-icon { font-size: 13px; }
.rp-cond-x:hover { background: var(--surface-sunken); color: var(--text); }
.rp-cond.locked .rp-cond-body { cursor: default; }
.rp-cond.locked .rp-cond-body:hover { background: transparent; }

.rp-fold { display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
           padding: 12px 18px; }
.rp-fold-says { flex: 1 1 320px; font-size: 13px; }

/* A menu entry: what it is, what it gives, and why not when it cannot. */
.rp-menu { border-radius: 8px !important;
           box-shadow: 0 8px 24px rgba(20, 30, 45, .14) !important;
           border: 1px solid var(--border); }
.rp-opt { min-height: 32px; padding: 6px 12px; max-width: 360px;
          font-size: 13px; }
.rp-opt-row { display: flex; align-items: center; gap: 8px; width: 100%; }
.rp-opt-title { font-weight: 500; color: var(--text); }
.rp-opt-means { font-size: 12px; color: var(--text-muted); line-height: 1.35;
                margin-top: 1px; }
.rp-opt-why { font-size: 12px; color: var(--caution); line-height: 1.35;
              margin-top: 2px; }
.rp-opt.on { background: var(--accent-soft); }
.rp-opt.on .rp-opt-title { color: var(--accent); font-weight: 600; }
.rp-opt.disabled { opacity: 1 !important; }
.rp-opt.disabled .rp-opt-title { color: var(--text-faint); }
.rp-tick { margin-left: auto; color: var(--accent); font-size: 15px; }
.rp-menu-note { padding: 8px 12px 4px; font-size: 11.5px; line-height: 1.4;
                color: var(--caution); max-width: 340px; }

/* ------------------------------------------------------- the spreadsheet */

.rp-legend { list-style: none; margin: 0; padding: 0; display: flex;
             gap: 12px; font-size: 12px; color: var(--text-muted);
             flex-wrap: wrap; }
.rp-legend li { display: inline-flex; align-items: center; gap: 5px; }
.rp-dot { width: 7px; height: 7px; border-radius: 2px; display: inline-block;
          flex: 0 0 auto; }

.rp-tabs { display: flex; gap: 0; padding: 0 10px; overflow-x: auto;
           border-top: 1px solid var(--border); }
.rp-tab { border: 0; background: transparent; font: inherit; font-size: 12.5px;
          color: var(--text-muted); padding: 7px 10px; cursor: pointer;
          border-bottom: 2px solid transparent; white-space: nowrap; }
.rp-tab:hover { color: var(--text); }
.rp-tab.on { color: var(--accent); border-bottom-color: var(--accent);
             font-weight: 600; }

/* Every row of a run is on the page, so the table scrolls inside its card
   with the header held at the top, rather than pushing the run bar off
   the bottom of a thousand-row page. */
.rp-sheet-wrap { overflow: auto; max-height: 70vh;
                 border-top: 1px solid var(--border); }
.rp-sheet thead th { position: sticky; top: 0; z-index: 2; }
.rp-sheet thead th.rp-th-add { z-index: 3; }
/* Two heading rows -- a spread column over the columns it became -- stick
   as one, so the second is not scrolled under the first. */
.rp-sheet thead:has(.rp-th-spread) { position: sticky; top: 0; z-index: 2; }
.rp-sheet thead:has(.rp-th-spread) th { position: static; }
.rp-sheet thead:has(.rp-th-spread) th.rp-th-add { position: sticky; }
.rp-sheet th.rp-th-spread { padding: 4px 8px; font-size: 11.5px;
                            font-weight: 500; color: var(--text-muted);
                            white-space: nowrap; }
.rp-sheet { border-collapse: separate; border-spacing: 0; width: 100%;
            min-width: 680px; font-size: 12.5px; }
.rp-sheet th { text-align: left; font-weight: 600; padding: 0;
               background: #fafbfc; border-bottom: 1px solid var(--border);
               border-right: 1px solid #eef0f3; vertical-align: top; }
.rp-col[draggable=true] { cursor: grab; }
.rp-col.rp-dragging { opacity: .45; }
.rp-col.rp-drop-before { box-shadow: inset 2px 0 0 var(--accent); }
.rp-col.rp-drop-after { box-shadow: inset -2px 0 0 var(--accent); }
.rp-sheet th.bad { background: #fdf4f3;
                   box-shadow: inset 0 2px 0 var(--critical); }
.rp-th { display: flex; align-items: flex-start; gap: 2px;
         padding: 6px 2px 6px 4px; }
.rp-grip { color: #a7afba; cursor: grab; display: flex; padding-top: 1px;
           border-radius: 4px; }
.rp-grip .material-icons { font-size: 15px; }
.rp-grip:focus-visible { outline: 2px solid var(--accent);
                         outline-offset: 1px; color: var(--accent); }
.rp-col:hover .rp-grip { color: var(--text-muted); }
.rp-th-text { display: flex; flex-direction: column; gap: 1px;
              flex: 1 1 auto; min-width: 0; padding-right: 2px; }
.rp-th-title { color: var(--text); white-space: nowrap; font-size: 12.5px; }
.rp-th-from { display: inline-flex; align-items: center; gap: 4px;
              font-size: 11px; font-weight: 400; color: var(--text-muted);
              white-space: nowrap; }
.rp-th-slow { color: var(--caution); }
.rp-th-bad { font-size: 11px; font-weight: 400; color: var(--critical);
             white-space: normal; max-width: 190px; line-height: 1.3; }
.rp-th-menu.q-btn { color: var(--text-muted); margin-top: -1px; }
.rp-th-menu.q-btn .q-icon { font-size: 16px; }
.rp-th-add { position: sticky; right: 0; background: #fafbfc !important;
             border-left: 1px solid var(--border); padding: 5px 6px !important;
             box-shadow: -6px 0 10px -8px rgba(20, 30, 45, .25);
             vertical-align: middle !important; width: 1%; }
.rp-th-add .q-btn__content { flex-wrap: nowrap; white-space: nowrap; }

.rp-sheet td { padding: 6px 10px; border-bottom: 1px solid #f0f2f4;
               white-space: nowrap; vertical-align: middle; }
.rp-sheet td.num { text-align: right; font-variant-numeric: tabular-nums; }
.rp-sheet td.ghost { color: var(--text-muted); }
.rp-sheet td.gap { color: var(--text-muted); font-style: italic;
                   white-space: normal; }
.rp-sheet td.end { position: sticky; right: 0; background: #fcfcfd;
                   border-left: 1px solid var(--border); }
.rp-bar { display: block; height: 7px; border-radius: 4px;
          background: #eceff3; }
.rp-bar.short { margin-left: auto; }

.rp-sheet-foot { display: flex; justify-content: space-between;
                 align-items: center; gap: 10px; flex-wrap: wrap;
                 padding: 9px 18px; border-top: 1px solid var(--border);
                 font-size: 12px; color: var(--text-muted); }

.rp-summary { padding: 14px 18px; }
.rp-summary table { border-collapse: collapse; font-size: 12.5px; }
.rp-summary td, .rp-summary th { padding: 5px 18px 5px 0;
                                 border-bottom: 1px solid #f0f2f4;
                                 text-align: left; }
.rp-summary th { font-weight: 600; color: var(--text-muted); }

/* The column chooser. */
.rp-pick { width: 320px; max-width: 92vw; }
.rp-pick-find { padding: 8px 10px 4px; }
.rp-pick-find .q-field__control { height: 30px; min-height: 30px; }
.rp-pick-group { padding: 8px 12px 2px; display: flex; align-items: center;
                 gap: 6px; font-size: 11px; font-weight: 600;
                 letter-spacing: .05em; text-transform: uppercase;
                 color: var(--text-muted); }
.rp-pick-sub { padding: 6px 12px 0 25px; display: flex; align-items: center;
               gap: 6px; font-size: 11.5px; font-weight: 600;
               color: var(--text-muted); }
.rp-pick-all { margin-left: auto; min-height: 20px; padding: 0 6px;
               font-size: 11px; font-weight: 500; letter-spacing: 0;
               text-transform: none; color: var(--accent); }
.rp-pick-item { min-height: 30px; padding: 4px 12px 4px 25px;
                font-size: 13px; }
.rp-pick-item.disabled { opacity: 1 !important; color: var(--text-faint); }
.rp-pick .rp-menu-note { padding-left: 25px; }
.rp-slow { font-size: 11px; color: var(--caution); margin-left: auto; }

/* --------------------------------------------------------- the condition */

.rp-dlg { width: 440px !important; max-width: 94vw !important;
          padding: 16px 18px 12px !important; border-radius: 10px !important;
          display: block !important; }
.rp-form-input { width: 100%; }
.rp-form-input.narrow { width: 120px; }
.rp-dlg-title { font-size: 15px; font-weight: 600; }
.rp-form { display: grid; grid-template-columns: 76px minmax(0, 1fr);
           gap: 10px 12px; align-items: center; margin-top: 14px; }
.rp-form-label { font-size: 12px; color: var(--text-muted); }
.rp-form-label.top { align-self: start; padding-top: 6px; }
.rp-form-value { display: flex; flex-direction: column; gap: 6px;
                 min-width: 0; }
.rp-form-input .q-field__control,
.rp-form-input .q-field__native,
.rp-form-input .q-field__marginal,
.rp-form-input .q-field__append { height: 30px !important;
                                  min-height: 30px !important; }
.rp-form-input .q-field__control { border-radius: 6px; }
.rp-form-input .q-field__native, .rp-form-input .q-field__input,
.rp-form-input input { font-size: 13px; padding-top: 0; padding-bottom: 0; }
.rp-form-input.narrow { width: 120px; }
.rp-select.q-btn { width: 100%; min-height: 30px; height: 30px;
                   justify-content: space-between; padding: 0 6px 0 10px;
                   border: 1px solid rgba(0, 0, 0, .24); border-radius: 6px;
                   font-size: 13px; font-weight: 400; text-transform: none;
                   color: var(--text) !important; }
.rp-select.q-btn:hover { border-color: rgba(0, 0, 0, .6); }
.rp-select.q-btn .q-btn__content { justify-content: space-between;
                                   width: 100%; flex-wrap: nowrap; }
.rp-select.q-btn .q-icon { font-size: 16px; color: var(--text-muted); }
.rp-checks { display: flex; flex-direction: column;
             border: 1px solid var(--border); border-radius: 6px;
             padding: 4px 8px; max-height: 210px; overflow-y: auto; }
.rp-check { font-size: 13px; min-height: 26px; }
.rp-check .q-checkbox__label { padding-left: 8px; }
.rp-check.disabled .q-checkbox__label { color: var(--text-faint); }
.rp-pair { display: flex; align-items: center; gap: 8px; }
.rp-pair .rp-form-input { flex: 1 1 0; }
.rp-dlg-foot { display: flex; justify-content: flex-end; gap: 6px;
               align-items: center; margin-top: 16px; }
.rp-dlg-err { color: var(--critical); font-size: 12px; margin-right: auto; }

/* --------------------------------------------------------------- the run */

.rp-runbar { background: var(--surface); border: 1px solid var(--border);
             border-radius: 8px; padding: 10px 18px; }
@media (min-height: 820px) {
  .rp-runbar { position: sticky; bottom: 12px; z-index: 5;
               box-shadow: 0 6px 20px rgba(20, 30, 45, .08); }
}
/* One line that keeps its size: where, then what it will ask, then go.
   The add button comes first so it never moves; two chips at most follow
   it, then "+N more", so choosing a tenth rig shifts nothing. The list
   opens upward over the page, from the add button. */
.rp-runbar-row { display: flex; align-items: center; gap: 12px;
                 min-height: 34px; }
.rp-runbar .rp-h { flex: none; white-space: nowrap; }
/* From nothing, not from its content, so a wrapping bar never puts the rigs
   on a line of their own and the chips give way instead. */
.rp-runbar .ndt-rigs { flex: 1 1 0; min-width: 0; display: flex;
                       align-items: center; gap: 6px; flex-wrap: nowrap; }
.rp-runbar .ndt-rigs > .ndt-chips { order: 2; flex: 0 1 auto; min-width: 0;
                                    flex-wrap: nowrap; overflow: hidden; }
.rp-runbar .ndt-rigs > .ndt-chips > div { display: flex; align-items: center;
                              gap: 6px; flex-wrap: nowrap; flex: 0 1 auto;
                              min-width: 0; }
.rp-runbar .ndt-rigs > div:not(.ndt-chips) { order: 1; flex: none; }
.rp-runbar .ndt-rig-empty { display: none; }
.rp-runbar .ndt-rig { flex: 0 1 auto; min-width: 0; max-width: 170px;
                      height: 28px; box-sizing: border-box;
                      padding: 0 6px 0 10px; border-radius: 999px;
                      font-size: 12.5px; font-weight: 500; }
.ndt-rig-more, .ndt-rig-add {
  flex: none; display: inline-flex; align-items: center; gap: 5px;
  height: 28px; padding: 0 11px; border-radius: 999px; font: inherit;
  font-size: 12.5px; font-weight: 500; white-space: nowrap; cursor: pointer;
}
.ndt-rig-more { border: 1px solid #c7d5e5; background: var(--surface);
                color: var(--accent); }
.ndt-rig-add { border: 1px solid var(--border-strong);
               background: var(--surface); color: var(--text); }
.ndt-rig-add > span { font-size: 15px; line-height: 1; margin-top: -1px; }
.ndt-rig-more:hover, .ndt-rig-add:hover { border-color: var(--accent); }
.rp-runbar .ndt-rig-list { position: absolute; left: 0;
                           bottom: calc(100% + 12px); width: 340px;
                           margin: 0; z-index: 30; border-radius: 10px;
                           border-color: var(--border-strong);
                           background: var(--surface);
                           box-shadow: 0 12px 32px rgba(20, 30, 45, .16); }
.ndt-rig-search { padding: 10px; border-bottom: 1px solid var(--border); }
.ndt-rig-search .ndt-rig-in { margin-top: 0; height: 32px; }
.rp-runbar .ndt-rig-scroll { max-height: 260px; padding: 4px 0; }
.rp-runbar-row > .rp-runbar-row { flex: none; margin-left: auto;
                                  justify-content: flex-end; }
/* Narrow, by the bar's own width rather than the window's: the rigs on one
   line, then what it will ask and Run on the next. Two lines as wide as
   the bar is, never more as rigs are added. */
.rp-runbar { container-type: inline-size; }
@container (max-width: 620px) {
  .rp-runbar-row { flex-wrap: wrap; }
  .rp-runbar-row > .rp-runbar-row { margin-left: 0; width: 100%;
                                    justify-content: space-between; }
}
.rp-cost { display: inline-flex; align-items: center; gap: 5px;
           font-size: 12px; color: var(--text-muted); max-width: 260px;
           white-space: nowrap; }
.rp-cost > span { overflow: hidden; text-overflow: ellipsis; }
.rp-cost .q-icon { font-size: 14px; flex: none; }
.rp-cost.slow { color: var(--caution); }
.rp-run.q-btn { min-height: 34px; padding: 0 16px; white-space: nowrap; }
.rp-run.q-btn .q-btn__content { flex-wrap: nowrap; }
.rp-run.q-btn.disabled { background: #a3adba !important; opacity: 1 !important; }
.rp-block { margin-top: 10px; padding-top: 10px;
            border-top: 1px solid var(--border);
            display: flex; flex-wrap: wrap; gap: 4px 14px;
            align-items: center; }
.rp-block-item { display: inline-flex; align-items: center; gap: 4px;
                 font-size: 12px; color: var(--critical); }
.rp-block-item .q-icon { font-size: 14px; }
.rp-block-item.quiet { color: var(--text-muted); }
.rp-tidy.q-btn { min-height: 24px; padding: 0 8px; border-radius: 6px;
                 font-size: 12px; font-weight: 600; text-transform: none;
                 color: var(--critical) !important;
                 border: 1px solid #e6c2bf; }

/* ------------------------------------------------------------ the status */

.rp-status { padding: 12px 18px; display: flex; gap: 12px;
             align-items: center; flex-wrap: wrap; }
.rp-status-icon { width: 28px; height: 28px; border-radius: 7px;
                  display: flex; align-items: center; justify-content: center;
                  flex: 0 0 auto; }
.rp-status-icon .q-icon { font-size: 17px; }
.rp-status-text { flex: 1 1 280px; min-width: 0; }
.rp-status-big { font-size: 14px; font-weight: 600; }
.rp-status-small { font-size: 12px; color: var(--text-muted); }
.rp-status.ok .rp-status-icon { background: #e8f3ec; color: var(--positive); }
.rp-status.busy .rp-status-icon { background: var(--accent-soft);
                                  color: var(--accent); }
.rp-status.fail { border-color: #e6c2bf; }
.rp-status.fail .rp-status-icon { background: #fbecea;
                                  color: var(--critical); }
.rp-status.empty .rp-status-icon { background: #fbf5e6;
                                   color: var(--caution); }
.rp-progress { width: 100%; margin-top: 6px; border-radius: 2px; }

/* ------------------------------------------------------------- the start */

.rp-start { padding: 18px 18px 16px; }
.rp-start-q { font-size: 16px; font-weight: 650; margin: 0 0 2px;
              line-height: 1.35; }
.rp-start-sub { font-size: 13px; color: var(--text-muted); margin: 0 0 14px; }
.rp-quick { text-align: left; width: 100%; padding: 12px 14px;
            border: 1px solid #c9d5e6; border-radius: 8px; font: inherit;
            background: var(--accent-soft); cursor: pointer; }
.rp-quick:hover { border-color: var(--accent); }
.rp-quick-tag { font-size: 11px; font-weight: 600; letter-spacing: .05em;
                text-transform: uppercase; color: var(--accent); }
.rp-quick-name { font-size: 14px; font-weight: 600; color: var(--text); }
.rp-quick-means { font-size: 12.5px; color: var(--text-muted); }
.rp-spines { display: grid; gap: 8px;
             grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); }
.rp-spine { text-align: left; border: 1px solid var(--border-strong);
            border-radius: 8px; background: var(--surface);
            padding: 10px 12px; font: inherit; cursor: pointer;
            min-height: 108px; }
.rp-spine:hover { border-color: var(--accent);
                  background: #fafbfd; }
.rp-spine-name { font-size: 13.5px; font-weight: 600; color: var(--accent); }
.rp-spine-means { font-size: 12.5px; color: var(--text); line-height: 1.4; }
.rp-spine-eg { font-size: 12px; color: var(--text-muted); margin-top: auto;
               line-height: 1.35; }
.rp-copies { margin-top: 16px; }
.rp-chip-row { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.rp-copy.q-btn { min-height: 26px; padding: 0 10px; border-radius: 6px;
                 border: 1px solid var(--border-strong); font-size: 12.5px;
                 text-transform: none; color: var(--text) !important; }
"""
