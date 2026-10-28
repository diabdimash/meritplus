"""
How the report builder looks.

A library and a workbench. The reports somebody keeps on the left, the one
in hand on the right, because most visits are "run the monthly list" rather
than "design something".

The workbench reads top to bottom in the order a person thinks:

  * What the report is -- one line per choice, each starting with the word
    that joins it to the line above: "One row per [riser]", "with [the
    latest] [assessment]", "where [Status is Confirmed]", "split into [each
    line]". The highlighted words are the controls. A choice the lines
    above rule out is still there, greyed, with the reason beside it.
  * The spreadsheet -- the columns as the header row of the file they will
    become, each tagged with the record it comes from in that record's
    colour. A column a later change has stranded is marked in red rather
    than quietly dropped.
  * Run on -- the rigs, what it will cost, and the run, with whatever stops
    it listed underneath.

After a run the definition folds to its sentence and the result takes its
place, so the page shows what was asked and what came back without a
scroll between them.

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
    'match': '#5f6b7a',
}

CSS = """
.rp-shell { display: grid; grid-template-columns: 290px minmax(0, 1fr);
            gap: 22px; align-items: start; width: 100%; }
@media (max-width: 960px) { .rp-shell { grid-template-columns: 1fr; } }
.rp-main { display: flex; flex-direction: column; gap: 18px; min-width: 0; }

.rp-card { background: var(--surface); border: 1px solid var(--border);
           border-radius: 12px; }
.rp-card-head { display: flex; justify-content: space-between;
                align-items: center; gap: 12px; padding: 14px 20px;
                flex-wrap: wrap; }
.rp-card-head.ruled { border-bottom: 1px solid var(--border); }
.rp-h { margin: 0; font-size: 12px; font-weight: 600; letter-spacing: .06em;
        text-transform: uppercase; color: var(--text-muted); }
.rp-note { font-size: 13px; color: var(--text-muted); }

/* ----------------------------------------------------------- the library */

.rp-lib { padding: 14px; display: flex; flex-direction: column; gap: 14px; }
.rp-new.q-btn { min-height: 42px; border-radius: 9px; font-weight: 600;
                background: var(--accent) !important; color: #fff !important; }
.rp-shelf { display: flex; flex-direction: column; gap: 4px; }
.rp-shelf-head { display: flex; justify-content: space-between;
                 padding: 0 4px 4px; }
.rp-shelf-name { font-size: 11px; font-weight: 600; letter-spacing: .06em;
                 text-transform: uppercase; color: var(--text-muted); }
.rp-shelf-count { font-size: 12px; color: var(--text-muted); }
.rp-item { text-align: left; width: 100%; border: 1px solid transparent;
           background: transparent; border-radius: 9px; padding: 10px 11px;
           font: inherit; cursor: pointer; display: flex;
           flex-direction: column; gap: 2px; min-height: 44px; }
.rp-item:hover { background: var(--surface-sunken); }
.rp-item.on { border-color: #b9c7da; background: var(--accent-soft); }
.rp-item-name { font-weight: 600; color: var(--text); font-size: 14px; }
.rp-item.on .rp-item-name { color: var(--accent); }
.rp-item-says { font-size: 12px; color: var(--text-muted);
                display: -webkit-box; -webkit-line-clamp: 2;
                -webkit-box-orient: vertical; overflow: hidden; }
.rp-item.on .rp-item-says { color: #4a5563; }
.rp-none { font-size: 13px; color: var(--text-muted); padding: 4px; }

/* -------------------------------------------------------------- the head */

.rp-head { display: flex; justify-content: space-between;
           align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.rp-crumb { display: flex; gap: 6px; font-size: 13px;
            color: var(--text-muted); }
.rp-title-row { display: flex; align-items: center; gap: 12px;
                flex-wrap: wrap; }
.rp-title input { font-size: 24px !important; font-weight: 700 !important;
                  letter-spacing: -0.01em; color: var(--text) !important; }
.rp-title { width: 460px; max-width: 100%; }
.rp-title .q-field__control { padding: 0 8px; }
.rp-title.q-field--readonly .q-field__control:before { border: 0; }
.rp-state { display: inline-flex; align-items: center; gap: 6px;
            font-size: 13px; color: var(--positive); }
.rp-state.quiet { color: var(--text-muted); }
.rp-state.bad { color: var(--critical); }
.rp-head-btn.q-btn { min-height: 40px; border-radius: 9px; font-weight: 600;
                     border: 1px solid var(--border-strong);
                     background: var(--surface) !important;
                     color: var(--text) !important; }

.rp-lock { display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
           padding: 12px 16px; border-radius: 10px;
           background: var(--accent-soft); border: 1px solid #c9d5e6;
           color: var(--text); font-size: 14px; }
.rp-lock .q-btn { min-height: 38px; border-radius: 9px; font-weight: 600;
                  background: var(--accent) !important;
                  color: #fff !important; }

/* ---------------------------------------------------- what the report is */

.rp-clauses { display: flex; flex-direction: column; padding: 6px 20px 10px; }
.rp-clause { display: grid; grid-template-columns: 104px minmax(0, 1fr) 40px;
             align-items: center; gap: 12px; min-height: 56px;
             border-bottom: 1px solid #eef0f3; padding: 6px 0; }
.rp-clause:last-child { border-bottom: 0; }
.rp-clause.sub .rp-join { padding-left: 14px; }
.rp-clause.bad { background: #fdf3f2; margin: 0 -20px; padding: 6px 20px; }
.rp-join { color: var(--text-muted); }
.rp-what { display: flex; flex-wrap: wrap; align-items: center; gap: 8px;
           min-width: 0; }
.rp-hint { font-size: 13px; color: var(--text-muted); }
.rp-why { font-size: 13px; color: var(--critical); display: inline-flex;
          align-items: center; gap: 6px; }
.rp-why-quiet { font-size: 13px; color: var(--text-muted);
                display: inline-flex; align-items: center; gap: 6px; }
@media (max-width: 640px) {
  .rp-clause { grid-template-columns: 1fr 40px; }
  .rp-join { grid-column: 1 / -1; }
}

.rp-token.q-btn { height: 38px; padding: 0 8px 0 12px; border-radius: 9px;
                  border: 1px solid #c9d5e6;
                  background: var(--accent-soft) !important;
                  color: var(--accent) !important; font-weight: 600;
                  text-transform: none; }
.rp-token.q-btn:hover { border-color: var(--accent); }
.rp-token.bad.q-btn { border-color: var(--critical);
                      color: var(--critical) !important;
                      background: #fdf3f2 !important; }
.rp-add.q-btn { height: 38px; padding: 0 12px; border-radius: 9px;
                border: 1px dashed #b7c3d4; background: transparent;
                color: var(--accent) !important; font-weight: 600;
                text-transform: none; }
.rp-add.q-btn.disabled { opacity: .55 !important; }
.rp-x.q-btn { width: 36px; height: 36px; color: var(--text-muted); }

.rp-cond { display: inline-flex; align-items: stretch; height: 38px;
           border: 1px solid #c9d5e6; border-radius: 9px;
           background: var(--surface); overflow: hidden; max-width: 100%; }
.rp-cond.bad { border-color: var(--critical); background: #fdf3f2; }
.rp-cond-part { border: 0; border-right: 1px solid var(--border);
                background: transparent; padding: 0 12px; font: inherit;
                color: var(--text); cursor: pointer; white-space: nowrap; }
.rp-cond-part:hover { background: var(--surface-sunken); }
.rp-cond-part.op { color: var(--text-muted); }
.rp-cond-part.val { font-weight: 600; color: var(--accent);
                    overflow: hidden; text-overflow: ellipsis; }
.rp-cond-x { width: 34px; border: 0; background: transparent;
             color: var(--text-muted); cursor: pointer; font-size: 16px; }
.rp-cond-x:hover { background: var(--surface-sunken); }
.rp-cond.locked .rp-cond-part { cursor: default; }

.rp-fold { display: flex; align-items: center; gap: 14px; flex-wrap: wrap;
           padding: 16px 20px; }
.rp-fold-says { flex: 1 1 360px; font-size: 15px; line-height: 1.6; }

/* A menu entry: what it is, what it gives, and why not when it cannot. */
.rp-opt { min-height: 48px; padding: 8px 16px; max-width: 420px; }
.rp-opt-row { display: flex; align-items: center; gap: 10px; width: 100%; }
.rp-opt-title { font-weight: 600; color: var(--text); }
.rp-opt-means { font-size: 12.5px; color: var(--text-muted);
                line-height: 1.4; margin-top: 2px; }
.rp-opt-why { font-size: 12.5px; color: var(--caution); line-height: 1.4;
              margin-top: 3px; display: flex; gap: 5px;
              align-items: flex-start; }
.rp-opt.q-item--active, .rp-opt.on { background: var(--accent-soft); }
.rp-opt.disabled { opacity: 1 !important; }
.rp-opt.disabled .rp-opt-title { color: var(--text-muted); }
.rp-tick { margin-left: auto; color: var(--accent); }

/* ------------------------------------------------------- the spreadsheet */

.rp-legend { list-style: none; margin: 0; padding: 0; display: flex;
             gap: 14px; font-size: 12px; color: var(--text-muted);
             flex-wrap: wrap; }
.rp-legend li { display: inline-flex; align-items: center; gap: 6px; }
.rp-dot { width: 8px; height: 8px; border-radius: 2px; display: inline-block;
          flex: 0 0 auto; }

.rp-tabs { display: flex; gap: 2px; padding: 0 12px; overflow-x: auto;
           border-top: 1px solid var(--border);
           background: var(--surface-sunken); }
.rp-tab { border: 0; background: transparent; font: inherit; font-size: 13px;
          color: var(--text-muted); padding: 10px 14px; cursor: pointer;
          border-top: 2px solid transparent; white-space: nowrap;
          min-height: 40px; }
.rp-tab.on { color: var(--accent); background: var(--surface);
             border-top-color: var(--accent); font-weight: 600; }

.rp-sheet-wrap { overflow-x: auto; border-top: 1px solid var(--border); }
.rp-sheet { border-collapse: separate; border-spacing: 0; width: 100%;
            min-width: 720px; font-size: 13px; }
.rp-sheet th { text-align: left; font-weight: 600;
               background: var(--surface-sunken);
               border-bottom: 1px solid var(--border);
               border-right: 1px solid #eef0f3; padding: 0;
               vertical-align: top; }
.rp-sheet th.bad { background: #fdf3f2;
                   box-shadow: inset 0 3px 0 var(--critical); }
.rp-th { display: flex; align-items: flex-start; gap: 6px;
         padding: 10px 6px 10px 12px; }
.rp-th-text { display: flex; flex-direction: column; gap: 3px;
              flex: 1 1 auto; min-width: 0; }
.rp-th-title { color: var(--text); white-space: nowrap; }
.rp-th-from { display: inline-flex; align-items: center; gap: 5px;
              font-size: 11px; font-weight: 500; color: var(--text-muted);
              white-space: nowrap; }
.rp-th-slow { color: var(--caution); }
.rp-th-bad { font-size: 11px; color: var(--critical); white-space: normal;
             max-width: 200px; line-height: 1.35; }
.rp-th-menu.q-btn { width: 28px; height: 28px; min-height: 28px;
                    color: var(--text-muted); }
.rp-th-add { position: sticky; right: 0; background: var(--surface-sunken);
             border-left: 1px solid var(--border); padding: 8px !important;
             box-shadow: -8px 0 12px -10px rgba(20, 30, 45, .25);
             vertical-align: middle !important; width: 1%; }
.rp-add-col.q-btn { height: 36px; padding: 0 12px; border-radius: 8px;
                    border: 1px dashed #b7c3d4;
                    background: var(--surface) !important;
                    color: var(--accent) !important; font-weight: 600;
                    white-space: nowrap; text-transform: none; }
.rp-add-col.q-btn .q-btn__content { flex-wrap: nowrap; }

.rp-sheet td { padding: 11px 12px; border-bottom: 1px solid #eef0f3;
               white-space: nowrap; vertical-align: middle; }
.rp-sheet td.num { text-align: right; font-variant-numeric: tabular-nums; }
.rp-sheet td.ghost { color: var(--text-muted); }
.rp-sheet td.gap { color: var(--text-muted); font-style: italic;
                   white-space: normal; }
.rp-sheet td.end { position: sticky; right: 0; background: #fbfbfc;
                   border-left: 1px solid var(--border); }
.rp-bar { display: block; height: 9px; border-radius: 5px;
          background: #e6e9ee; }
.rp-bar.short { width: 34px; margin-left: auto; }

.rp-sheet-foot { display: flex; justify-content: space-between;
                 align-items: center; gap: 12px; flex-wrap: wrap;
                 padding: 12px 20px; border-top: 1px solid var(--border);
                 background: #fbfbfc; font-size: 13px;
                 color: var(--text-muted); border-radius: 0 0 12px 12px; }
.rp-sheets { display: inline-flex; align-items: center; gap: 8px; }

.rp-summary { padding: 16px 20px; }
.rp-summary table { border-collapse: collapse; font-size: 13px; }
.rp-summary td, .rp-summary th { padding: 8px 18px 8px 0;
                                 border-bottom: 1px solid #eef0f3;
                                 text-align: left; }
.rp-summary th { font-weight: 600; color: var(--text-muted); }

/* The column chooser. */
.rp-pick { width: 380px; max-width: 92vw; }
.rp-pick-find { padding: 12px 14px 6px; }
.rp-pick-group { padding: 10px 16px 4px; display: flex; align-items: center;
                 gap: 8px; font-size: 11px; font-weight: 600;
                 letter-spacing: .06em; text-transform: uppercase;
                 color: var(--text-muted); }
.rp-pick-off { padding: 0 16px 10px 32px; font-size: 12.5px;
               color: var(--text-muted); line-height: 1.45; }
.rp-pick-off b { color: var(--caution); font-weight: 600; }
.rp-pick-item { min-height: 40px; }
.rp-slow { font-size: 11px; font-weight: 600; color: var(--caution);
           border: 1px solid #e8cf96; background: #fbf5e6;
           border-radius: 4px; padding: 0 6px; margin-left: auto; }
.rp-pick-foot { padding: 10px 16px 12px; font-size: 12px;
                color: var(--text-muted); border-top: 1px solid var(--border);
                line-height: 1.45; }

/* --------------------------------------------------------- the condition */

.rp-dlg { width: 560px; max-width: 94vw; padding: 0 !important; }
.rp-dlg-head { padding: 18px 22px 6px; }
.rp-dlg-title { font-size: 17px; font-weight: 700; }
.rp-dlg-body { padding: 10px 22px 6px; display: flex; flex-direction: column;
               gap: 16px; }
.rp-dlg-label { font-size: 12px; font-weight: 600; color: var(--text-muted);
                margin-bottom: 6px; letter-spacing: .02em; }
.rp-dlg-foot { display: flex; justify-content: flex-end; gap: 8px;
               padding: 14px 22px 18px; align-items: center; }
.rp-dlg-err { color: var(--critical); font-size: 13px; margin-right: auto; }
.rp-field.q-btn { width: 100%; justify-content: space-between; height: 42px;
                  border: 1px solid var(--border-strong); border-radius: 9px;
                  text-transform: none; font-weight: 600;
                  color: var(--text) !important; }
.rp-field.q-btn .q-btn__content { justify-content: space-between;
                                  width: 100%; }
.rp-ops .q-btn { text-transform: none; min-height: 36px; }
.rp-chips { display: flex; flex-wrap: wrap; gap: 8px; }
.rp-chip { border: 1px solid var(--border-strong); border-radius: 999px;
           background: var(--surface); padding: 0 14px; height: 36px;
           font: inherit; font-size: 13px; cursor: pointer;
           display: inline-flex; align-items: center; gap: 6px;
           color: var(--text); }
.rp-chip.on { background: var(--accent); border-color: var(--accent);
              color: #fff; font-weight: 600; }
.rp-chip:disabled { cursor: not-allowed; color: var(--text-faint);
                    border-style: dashed; }
.rp-chip-row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.rp-quiet { font-size: 12.5px; color: var(--text-muted); line-height: 1.45; }

/* --------------------------------------------------------------- the run */

.rp-runbar { background: var(--surface); border: 1px solid #d9dee5;
             border-radius: 12px; padding: 14px 16px 14px 20px;
             box-shadow: 0 10px 28px rgba(20, 30, 45, .08); }
/* Kept in reach while scrolling a long sheet -- but only where there is
   height to spare. On a laptop held short it would sit over the rows. */
@media (min-height: 820px) {
  .rp-runbar { position: sticky; bottom: 12px; z-index: 5; }
}
.rp-runbar-row { display: flex; flex-wrap: wrap; align-items: center;
                 gap: 14px; }
.rp-runbar .ndt-rigs { flex: 1 1 360px; }
.rp-cost { display: inline-flex; align-items: center; gap: 6px;
           font-size: 13px; color: var(--text-muted); }
.rp-cost.slow { color: var(--caution); }
.rp-run.q-btn { min-height: 44px; padding: 0 22px; border-radius: 10px;
                font-weight: 600; background: var(--accent) !important;
                color: #fff !important; }
.rp-run.q-btn.disabled { background: #9aa6b5 !important; }
.rp-block { margin-top: 12px; padding-top: 10px;
            border-top: 1px dashed var(--border-strong);
            display: flex; flex-wrap: wrap; gap: 6px 14px;
            align-items: center; }
.rp-block-item { display: inline-flex; align-items: center; gap: 6px;
                 font-size: 13px; color: var(--critical); }
.rp-block-item.quiet { color: var(--text-muted); }
.rp-tidy.q-btn { min-height: 34px; border-radius: 8px; font-weight: 600;
                 text-transform: none; color: var(--critical) !important;
                 border: 1px solid #e6b7b3; }

/* ------------------------------------------------------------ the status */

.rp-status { padding: 18px 20px; display: flex; gap: 16px;
             align-items: center; flex-wrap: wrap; }
.rp-status-icon { width: 40px; height: 40px; border-radius: 10px;
                  display: flex; align-items: center; justify-content: center;
                  flex: 0 0 auto; }
.rp-status-text { flex: 1 1 320px; min-width: 0; }
.rp-status-big { font-size: 18px; font-weight: 700; }
.rp-status-small { font-size: 13px; color: var(--text-muted); margin-top: 2px; }
.rp-status .q-btn { min-height: 42px; border-radius: 9px; font-weight: 600;
                    text-transform: none; }
.rp-primary.q-btn { background: var(--accent) !important;
                    color: #fff !important; }
.rp-plain.q-btn { border: 1px solid var(--border-strong);
                  background: var(--surface) !important;
                  color: var(--text) !important; }
.rp-status.ok .rp-status-icon { background: #e7f2ec; color: var(--positive); }
.rp-status.busy .rp-status-icon { background: var(--accent-soft);
                                  color: var(--accent); }
.rp-status.fail { border-color: #e6b7b3; }
.rp-status.fail .rp-status-icon { background: #fbe9e7;
                                  color: var(--critical); }
.rp-status.empty .rp-status-icon { background: #fbf5e6;
                                   color: var(--caution); }
.rp-progress { width: 100%; }

/* ------------------------------------------------------------- the start */

.rp-start { padding: 26px 26px 24px; }
.rp-start-kicker { font-size: 12px; font-weight: 600; letter-spacing: .06em;
                   text-transform: uppercase; color: var(--text-muted); }
.rp-start-q { font-size: 22px; font-weight: 700; margin: 4px 0 4px; }
.rp-start-sub { font-size: 14px; color: var(--text-muted); margin: 0 0 18px; }
.rp-spines { display: grid; gap: 12px;
             grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); }
.rp-spine { text-align: left; border: 1px solid var(--border-strong);
            border-radius: 12px; background: var(--surface);
            padding: 16px; font: inherit; cursor: pointer;
            display: flex; flex-direction: column; gap: 6px;
            min-height: 150px; }
.rp-spine:hover { border-color: var(--accent);
                  box-shadow: 0 6px 18px rgba(20, 30, 45, .08); }
.rp-spine-name { font-size: 16px; font-weight: 700; color: var(--accent); }
.rp-spine-means { font-size: 13px; color: var(--text); line-height: 1.45; }
.rp-spine-eg { font-size: 12.5px; color: var(--text-muted); margin-top: auto;
               line-height: 1.45; }
.rp-copies { margin-top: 22px; }
.rp-copy.q-btn { min-height: 36px; border-radius: 999px;
                 border: 1px solid var(--border-strong);
                 text-transform: none; color: var(--text) !important; }
"""
