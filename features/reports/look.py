"""
How the report builder looks.

Two columns: the reports somebody keeps on the left, the one in hand on the
right. A shelf and a workbench, which is the shape of the job -- most
visits are "run the monthly list", not "design something", and a page that
opens on a blank builder makes the common case do the rare case's work.

The right-hand side leads with the sentence. A definition shown as six
labelled fields is a database form; read back as a line of English it is
checkable by somebody who has never seen the builder, and it stays on
screen while they change it.
"""

CSS = """
.rp-shell { display: grid; grid-template-columns: 290px minmax(0, 1fr);
            gap: 16px; align-items: start; width: 100%; }
@media (max-width: 900px) { .rp-shell { grid-template-columns: 1fr; } }

/* ------------------------------------------------------------- the shelf */

.rp-shelf { display: flex; flex-direction: column; gap: 6px; padding: 8px; }

.rp-card {
    text-align: left; width: 100%; border: 1px solid transparent;
    border-radius: 9px; padding: 9px 11px; cursor: pointer;
    background: transparent; transition: background .12s, border-color .12s;
}
.rp-card:hover { background: var(--surface-sunken); }
.rp-card.on { background: var(--surface-sunken); border-color: var(--accent); }
.rp-card-name {
    font-size: .82rem; font-weight: 600; color: var(--text);
    display: block; margin-bottom: 2px;
}
.rp-card.on .rp-card-name { color: var(--accent); }
.rp-card-note { font-size: .72rem; color: var(--text-faint); display: block; }
.rp-card-tag {
    font-size: .62rem; letter-spacing: .04em; text-transform: uppercase;
    color: var(--text-faint); border: 1px solid var(--border);
    border-radius: 4px; padding: 0 4px; margin-left: 6px;
    white-space: nowrap; flex: 0 0 auto; align-self: flex-start;
}

/* --------------------------------------------------------- the sentence */

.rp-says {
    background: var(--surface-sunken); border-left: 3px solid var(--accent);
    border-radius: 0 8px 8px 0; padding: 11px 14px; margin-bottom: 4px;
    font-size: .86rem; line-height: 1.55; color: var(--text);
}
.rp-says b { color: var(--accent); font-weight: 600; }

/* ----------------------------------------------------------- the phrases */

/* One line of the builder: a few words, a control, a few more words. The
   controls sit inside the sentence rather than under labels, so what is
   being chosen is legible without reading the label and the value and
   putting them together. */
.rp-phrase {
    display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
    padding: 9px 0; border-top: 1px solid var(--border);
    font-size: .84rem; color: var(--text-muted);
}
.rp-phrase:first-child { border-top: 0; }
.rp-phrase .q-field { min-width: 150px; }
.rp-phrase-drop { width: 170px; }
.rp-phrase-wide { width: 230px; }

.rp-aside { font-size: .74rem; color: var(--text-faint); }

/* ----------------------------------------------------------- the columns */

.rp-cols { display: flex; flex-wrap: wrap; gap: 6px; padding: 4px 0 2px; }
.rp-col {
    display: inline-flex; align-items: center; gap: 6px;
    background: var(--surface-sunken); border: 1px solid var(--border);
    border-radius: 999px; padding: 3px 5px 3px 11px; font-size: .76rem;
}
.rp-col.costly { border-color: var(--caution); }
.rp-col-x {
    cursor: pointer; color: var(--text-faint); font-size: .8rem;
    line-height: 1; padding: 0 3px; border-radius: 50%;
}
.rp-col-x:hover { color: var(--critical); background: var(--surface); }
.rp-col-none { font-size: .76rem; color: var(--text-faint); padding: 4px 0; }

/* The chooser. Grouped by what the field is about, because a flat list of
   sixty is a list nobody reads to the end. */
.rp-pick-group {
    font-size: .64rem; letter-spacing: .07em; text-transform: uppercase;
    color: var(--text-faint); margin: 12px 0 5px;
}
.rp-pick {
    display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
    gap: 4px;
}
.rp-pick-one {
    text-align: left; border: 1px solid var(--border); border-radius: 7px;
    padding: 6px 9px; font-size: .78rem; cursor: pointer;
    background: var(--surface); color: var(--text);
}
.rp-pick-one:hover { border-color: var(--accent); }
.rp-pick-one.taken { opacity: .45; cursor: default; }
.rp-pick-one.taken:hover { border-color: var(--border); }
.rp-pick-cost {
    font-size: .64rem; color: var(--caution); display: block; margin-top: 1px;
}

/* --------------------------------------------------------------- the run */

.rp-cost {
    display: flex; align-items: center; gap: 8px; font-size: .78rem;
    color: var(--text-muted); padding: 8px 0;
}
.rp-cost.heavy { color: var(--caution); }

.rp-done {
    border: 1px solid var(--positive); background: var(--positive-soft, #E9F4EC);
    border-radius: 9px; padding: 12px 14px; display: flex;
    align-items: center; gap: 12px; flex-wrap: wrap;
}
.rp-done-what { font-size: .84rem; font-weight: 600; }
.rp-done-note { font-size: .74rem; color: var(--text-muted); }

.rp-empty { padding: 26px 18px; text-align: center; }
.rp-empty-head { font-size: .9rem; font-weight: 600; margin-bottom: 5px; }
.rp-empty p { font-size: .78rem; color: var(--text-muted); margin: 0 auto;
              max-width: 420px; line-height: 1.5; }
"""
