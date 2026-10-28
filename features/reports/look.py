"""
How the report builder looks.

A shelf and a workbench. The reports somebody keeps on the left, the one in
hand on the right, because most visits are "run the monthly list" rather
than "design something".

The workbench is three panels, top to bottom, in the order a person thinks:

  * What it gives you -- the report as a sentence, and the sentence is the
    control. Every highlighted word is a button that changes that word.
    The first version printed the sentence and then repeated each choice
    as a dropdown underneath it, so every choice was on screen twice.
  * The spreadsheet -- the columns as the header row of the file they
    will become. A header is clicked to move or remove it, and the + at
    the end of the row adds one. A separate column list beside a preview
    was the same thing drawn twice.
  * Rigs, and the run.

Small text is --text-muted rather than --text-faint: the faint grey is
under 3:1 on white and these labels are read, not glanced at.
"""

CSS = """
.rp-shell { display: grid; grid-template-columns: 300px minmax(0, 1fr);
            gap: 18px; align-items: start; width: 100%; }
@media (max-width: 900px) { .rp-shell { grid-template-columns: 1fr; } }

.rp-gap { margin-bottom: 16px; }
.rp-body { padding: 16px 20px 18px; }
.rp-rigs { padding: 12px 20px 4px; }

/* ------------------------------------------------------------- the shelf */

.rp-shelf { display: flex; flex-direction: column; gap: 10px; padding: 12px; }
.rp-cards { display: flex; flex-direction: column; gap: 4px; }

.rp-card {
    text-align: left; width: 100%; border: 1px solid transparent;
    border-radius: 10px; padding: 11px 12px; cursor: pointer; min-height: 44px;
    background: transparent; font: inherit;
    transition: background .12s, border-color .12s;
}
.rp-card:hover { background: var(--surface-sunken); }
.rp-card.on { background: var(--accent-soft); border: 1.5px solid var(--accent); }
.rp-card-top { display: flex; justify-content: space-between; gap: 8px;
               align-items: baseline; }
.rp-card-name { font-size: .86rem; font-weight: 600; color: var(--text); }
.rp-card.on .rp-card-name { color: var(--accent); }
.rp-card-note { font-size: .76rem; color: var(--text-muted); display: block;
                margin-top: 2px; }
.rp-card-tag {
    font-size: .66rem; color: var(--text-muted); white-space: nowrap;
    border: 1px solid var(--border); border-radius: 4px; padding: 0 5px;
    flex: 0 0 auto;
}
.rp-none { font-size: .78rem; color: var(--text-muted); padding: 6px 4px; }

/* --------------------------------------------------------- the sentence */

.rp-name { width: 240px; }

/* Inline flow rather than flex, so a comma sits against the word before
   it and a long sentence wraps like a sentence. */
.rp-sentence { font-size: 1.3rem; line-height: 2.5; color: var(--text); }
.rp-w { vertical-align: middle; }

.rp-token.q-btn {
    background: var(--accent-soft) !important; color: var(--accent) !important;
    border: 1px solid #c9d5e6; border-radius: 8px; margin: 0 3px;
    font-size: 1.15rem; font-weight: 600; min-height: 38px;
    padding: 0 6px 0 10px; vertical-align: middle; text-transform: none;
}
.rp-token.q-btn:hover { border-color: var(--accent); }

.rp-add.q-btn {
    border: 1px dashed #b7c3d4; border-radius: 8px; margin: 0 3px;
    color: var(--accent) !important; font-weight: 600; font-size: .9rem;
    min-height: 38px; padding: 0 10px; vertical-align: middle;
    text-transform: none;
}

.rp-cond {
    display: inline-flex; align-items: center; gap: 2px; margin: 0 3px;
    height: 38px; padding: 0 2px 0 12px; border-radius: 8px;
    border: 1px solid #c9d5e6; background: var(--surface);
    font-size: 1.05rem; vertical-align: middle;
}
.rp-cond b { color: var(--accent); font-weight: 600; }

.rp-help { margin: 10px 0 0; font-size: .8rem; color: var(--text-muted); }

/* ------------------------------------------------------- the spreadsheet */

.rp-sheet-wrap { overflow-x: auto; border-top: 1px solid var(--border); }
.rp-sheet { border-collapse: collapse; width: 100%; min-width: 640px;
            font-size: .82rem; }
.rp-sheet thead tr { background: var(--accent); }
.rp-sheet th { padding: 0; text-align: left; font-weight: 600;
               border-right: 1px solid rgba(255, 255, 255, .18); }
.rp-sheet td { padding: 9px 12px; border-top: 1px solid var(--border);
               vertical-align: top; }

.rp-th.q-btn {
    width: 100%; min-height: 44px; justify-content: space-between;
    color: #ffffff !important; font-weight: 600; text-transform: none;
    padding: 0 6px 0 12px; border-radius: 0;
}
.rp-th.q-btn .q-btn__content { justify-content: space-between; width: 100%;
                               flex-wrap: nowrap; white-space: nowrap; }
.rp-th.costly.q-btn { box-shadow: inset 0 -3px 0 #e8b64a; }
/* Pinned to the right edge of the scrolling table. Adding a column is the
   thing this row is for, and at the end of a wide sheet it would scroll out
   of sight exactly when the sheet got interesting. */
.rp-th-add { width: 52px; background: #2c4a73; position: sticky; right: 0;
             z-index: 1; }
.rp-th-plus.q-btn { width: 52px; min-height: 44px; color: #ffffff !important;
                    border-radius: 0; }

/* One line a cell. A header or a hint wrapping onto two lines makes a
   narrow column look like two rows; the table scrolls sideways instead. */
.rp-sheet td { white-space: nowrap; }
.rp-ghost { color: var(--text-muted); font-style: italic; }
.rp-num { text-align: right; font-variant-numeric: tabular-nums; }
.rp-empty-cell { background: var(--surface-sunken); position: sticky;
                  right: 0; min-width: 52px; }

.rp-menu-group {
    font-size: .66rem; font-weight: 600; letter-spacing: .06em;
    text-transform: uppercase; color: var(--text-muted);
    padding: 10px 16px 4px;
}
.rp-menu-field { min-height: 40px; display: flex; align-items: center;
                 justify-content: space-between; gap: 12px; }
.rp-menu-cost { font-size: .7rem; color: var(--caution); white-space: nowrap; }
.rp-menu-none { font-size: .8rem; color: var(--text-muted); padding: 12px 16px; }

/* The workbook's sheets, drawn as the tabs they will be in Excel. Spans
   rather than buttons: they describe the file, they do not switch it. */
.rp-book { display: flex; flex-wrap: wrap; align-items: center; gap: 2px;
           padding: 0 12px; background: var(--surface-sunken);
           border-top: 1px solid var(--border); border-radius: 0 0 10px 10px; }
.rp-book-label { font-size: .74rem; color: var(--text-muted);
                 margin-right: 8px; }
.rp-book-tab { font-size: .78rem; color: var(--text-muted); padding: 9px 12px;
               border-top: 2px solid transparent; }
.rp-book-tab.first { color: var(--accent); background: var(--surface);
                     border-top-color: var(--accent); font-weight: 600; }

/* --------------------------------------------------------------- the run */

.rp-run { display: flex; flex-wrap: wrap; align-items: center; gap: 14px;
          padding: 4px 20px 18px; }
.rp-cost { display: flex; align-items: center; gap: 8px; font-size: .8rem;
           color: var(--text-muted); flex: 1 1 220px; }
.rp-cost.heavy { color: var(--caution); }

.rp-done {
    border: 1px solid var(--positive); background: #e9f4ec; width: 100%;
    border-radius: 10px; padding: 12px 14px; display: flex;
    align-items: center; gap: 12px; flex-wrap: wrap;
}
.rp-done-what { font-size: .86rem; font-weight: 600; }
.rp-done-note { font-size: .76rem; color: var(--text-muted); }

.rp-empty { padding: 26px 18px; text-align: center; }
.rp-empty-head { font-size: .92rem; font-weight: 600; margin-bottom: 5px; }
.rp-empty p { font-size: .8rem; color: var(--text-muted); margin: 0 auto;
              max-width: 420px; line-height: 1.5; }
"""
