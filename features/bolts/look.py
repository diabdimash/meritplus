"""
The Bolts & Inserts page's own stylesheet.

Small, and its own: the page first borrowed class names from the NDT tool's
stylesheet without loading it, so the busy line, the dialog and the table
were unstyled on the real page and looked styled only in the tests. Features
must not import each other, so what this page needs it carries.

Colour comes from the app's tokens; the one number of its own is this tool's
accent, matching its card.
"""

ACCENT = '#7a6a2c'

CSS = """<style>
/* Waiting on Merit. */
.bi-busy {
  display: flex; align-items: center; gap: 10px; padding: 12px 0;
  font-size: .82rem; color: var(--text-muted);
}
.bi-spinner {
  width: 14px; height: 14px; border-radius: 50%; flex: none;
  border: 2px solid var(--border-strong); border-top-color: var(--accent);
  animation: bi-spin .8s linear infinite;
}
@keyframes bi-spin { to { transform: rotate(360deg); } }

/* The sentence somebody reads, and then types the number against. */
.bi-sentence { font-weight: 650; font-size: .92rem; margin: 0 0 4px; }

/* The counts under it: by site, by kind, by inspection, by status. */
.bi-counts { font-size: .78rem; color: var(--text-muted); margin: 6px 0 12px; }
.bi-counts b { color: var(--text); font-weight: 650; }

/* The whole-list gate, when it is shut. Red, and in a box: this is the
   thing that must not be missed. */
.bi-short {
  border: 1px solid var(--critical); border-left-width: 4px; border-radius: 6px;
  padding: 10px 12px; margin: 8px 0 12px; font-size: .82rem;
  color: var(--critical); background: #fbf1f0;
}

/* The rows. One block of markup; a widget per row is what stalls. */
.bi-scroll { overflow-x: auto; }
.bi-table { border-collapse: collapse; width: 100%; font-size: .8rem; }
.bi-table th {
  text-align: left; font-size: .66rem; font-weight: 650; letter-spacing: .06em;
  text-transform: uppercase; color: var(--text-faint); padding: 6px 10px;
  border-bottom: 1px solid var(--border-strong); white-space: nowrap;
}
.bi-table td {
  padding: 6px 10px; border-bottom: 1px solid var(--border);
  white-space: nowrap; color: var(--text);
}
.bi-table td.serial, .bi-table td.rfid {
  font-family: ui-monospace, Consolas, monospace; font-size: .76rem;
}
.bi-table tr:hover td { background: var(--surface-sunken); }
.bi-more { font-size: .76rem; color: var(--text-faint); margin: 6px 0 0; }

/* The action. Its own colour, because it deletes. */
.bi-delete {
  background: var(--critical) !important; color: #fff !important;
  margin-top: 12px;
}

/* The dialog. */
.bi-dlg {
  background: var(--surface); border-radius: 8px; padding: 18px 20px;
  min-width: 440px; max-width: 560px; display: flex; flex-direction: column;
  gap: 10px;
}
.bi-dlg-title { font-weight: 700; font-size: 1rem; }

/* The run and what came of it. */
.bi-progress { font-weight: 600; font-size: .84rem; margin: 10px 0 6px; }
.bi-refused {
  margin: 8px 0 0; padding: 0 0 0 18px; font-size: .78rem;
  color: var(--critical);
  font-family: ui-monospace, Consolas, monospace;
}
</style>"""
