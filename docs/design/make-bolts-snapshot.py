"""
Write a standalone HTML snapshot of the Bolts & Inserts page, for a designer.

Real markup and real CSS, from the modules that draw the page, over data
shaped like a real site: 128 inspections across an offshore/onshore pair,
mostly bolts, a few inserts, three statuses, two years of dates. Every state
the page can be in is laid out down the one file, because a designer is
asked to design the states and cannot reach them without a Merit session.

The results panel is captured from the code that draws it. The form controls
are Quasar components at runtime, which cannot be captured, so they are
written out as plain HTML that stands in for them at the same size -- the
point of the file is the layout and the reading order, not the widgets.

Also writes bolts-sample-data.json: the same inspections as Merit's search
would answer them, for laying out with directly.

Run from anywhere: python docs/design/make-bolts-snapshot.py
"""

import html
import json
import pathlib
import random
import sys
from datetime import datetime, timedelta

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import nicegui                                             # noqa: E402

from features.bolts import finder, look, page              # noqa: E402
from ui import theme                                       # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / 'bolts-current.html'
DATA = HERE / 'bolts-sample-data.json'

OFFSHORE = ('c220e4f2-3c7c-11ea-91fd-0e6ba5b74c62',
            'Diamond BlackRhino - Offshore')
ONSHORE = ('c220e420-3c7c-11ea-91fd-0e6ba5b74c62',
           'Diamond BlackRhino - Onshore')
PEOPLE = ['Reece Silverman', 'Eduardo Santos', 'Jan Swanepoel',
          'Marta Oyelaran', 'Dev Ramanathan']


class Capture:
    """Stands in for nicegui.ui, keeping the markup instead of drawing it."""

    def __init__(self):
        self.out = []

    def html(self, markup):
        self.out.append(markup)


def site_rows():
    """A site's worth of inspections, as searchBoltsAndInsertsInspections
    answers them."""
    rng = random.Random(7)
    rows = []
    start = datetime(2024, 6, 3)
    for n in range(128):
        site = OFFSHORE if n < 96 else ONSHORE
        kind = finder.INSERT if n % 8 == 5 else finder.BOLT
        status = (3, 'CONFIRMED') if n % 11 else (2, 'PENDING')
        if n % 23 == 0:
            status = (1, 'DRAFT')
        itype = (1, 'Major') if n % 5 else (2, 'Annual')
        when = start + timedelta(days=rng.randint(0, 800),
                                 hours=rng.randint(6, 18))
        serial = (f'PE {rng.randint(9, 48):02d}-{rng.randint(1, 30):03d}'
                  if kind == finder.BOLT else
                  f'IN {rng.randint(1, 12):02d}-{rng.randint(1, 60):03d}')
        rows.append({
            'boltInsert': {
                'account': {'id': '53970534-3c7c-11ea-8a10-0e6ba5b74c62',
                            'name': 'HMH'},
                'assetType': kind,
                'boltInsertState': 3,
                'id': f'4ce0{n:04x}-efa9-11ef-a050-0242ac130003',
                'rfid': 'E200' + ''.join(rng.choice('0123456789ABCDEF')
                                         for _ in range(20)),
                'serialNumber': serial,
                'site': {'id': site[0], 'name': site[1]},
                'status': {'id': 1},
                'tagTwo': None,
            },
            'confirmedBy': rng.choice(PEOPLE) if status[0] == 3 else None,
            'createdBy': rng.choice(PEOPLE),
            'dateCreated': int(when.timestamp()),
            'id': f'8fd8{n:04x}-4630-11f0-98a7-0242ac120002',
            'status': {'id': status[0], 'name': status[1]},
            'type': {'id': itype[0], 'name': itype[1]},
        })
    return rows


def grab(fn, *args):
    cap = Capture()
    page.ui = cap
    try:
        fn(*args)
    finally:
        page.ui = nicegui.ui
    return ''.join(cap.out)


def render():
    rows = site_rows()
    found = finder.read_all(rows)
    since, until = datetime(2024, 9, 10), datetime(2026, 9, 10, 23, 59, 59)
    names = [OFFSHORE[1], ONSHORE[1]]
    inrange = finder.within(found, since, until)
    bolts = finder.of_kind(inrange, finder.BOLT)

    sentence = finder.sentence(bolts, names, since, until, finder.BOLT)
    counts = grab(page._counts, bolts)
    table = grab(page._table, bolts)

    # The refusals list, from the code that draws it, over a made-up run.
    done = [(one, True, '') for one in bolts[:-2]]
    done += [(bolts[-2], False, 'Inspection is referenced by a certificate'),
             (bolts[-1], False, 'Not permitted for this account')]
    outcome = grab(page._outcome, {'done': done, 'stopped': True})

    return PAGE.format(
        theme='<style>' + theme.CSS + '</style>',
        look=look.CSS,
        accent=look.ACCENT,
        n=len(bolts), total=len(found), inserts=len(inrange) - len(bolts),
        sentence=html.escape(sentence),
        counts=counts, table=table, outcome=outcome,
        since=since.strftime('%Y-%m-%d'), until=until.strftime('%Y-%m-%d'),
        offshore=html.escape(OFFSHORE[1]), onshore=html.escape(ONSHORE[1]),
    ), rows


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Bolts &amp; Inserts - current design</title>
{theme}
{look}
<style>
  body {{ margin: 0; background: var(--surface-sunken);
         font-family: "Inter", "Segoe UI", system-ui, sans-serif; }}
  .wrap {{ max-width: 1320px; margin: 0 auto; padding: 26px 32px; }}
  h1 {{ font-size: 1.35rem; font-weight: 620; margin: 0; }}
  .sub {{ font-size: .85rem; color: var(--text-muted); margin: 2px 0 24px; }}
  .panel {{ background: var(--surface); border: 1px solid var(--border);
           border-radius: 8px; margin-bottom: 12px; }}
  .panel-header {{ padding: 11px 16px; border-bottom: 1px solid var(--border);
                  font-size: .7rem; font-weight: 640; letter-spacing: .06em;
                  text-transform: uppercase; }}
  .panel-body {{ padding: 14px 16px; }}
  .form-hint {{ font-size: .78rem; color: var(--text-muted); }}
  .stand-in {{ border: 1px solid var(--border); border-radius: 6px;
              padding: 7px 10px; font-size: .84rem; background: var(--surface);
              color: var(--text); display: inline-block; min-width: 260px; }}
  .chip {{ display: inline-block; background: var(--accent-soft);
          border-radius: 12px; padding: 2px 9px; font-size: .78rem;
          margin-right: 6px; }}
  .btn {{ display: inline-block; border-radius: 6px; padding: 8px 14px;
         font-size: .84rem; font-weight: 600; color: #fff;
         background: {accent}; }}
  .btn.outline {{ background: none; color: var(--text); border: 1px solid
                 var(--border-strong); font-weight: 500; }}
  .btn.delete {{ background: var(--critical); }}
  .field {{ display: grid; gap: 6px; margin-bottom: 14px; }}
  .state {{ margin: 34px 0 10px; font-size: .7rem; font-weight: 700;
           letter-spacing: .08em; text-transform: uppercase;
           color: var(--text-faint); }}
  .status {{ display: flex; align-items: center; gap: 6px; font-size: .82rem; }}
  .status-positive {{ color: var(--positive); }}
  .status-caution {{ color: var(--caution); }}
  .status-critical {{ color: var(--critical); }}
  .status-neutral {{ color: var(--text-muted); }}
  .dlg-back {{ background: rgba(20,24,30,.28); padding: 40px;
              border-radius: 8px; }}
  .bi-dlg {{ margin: 0 auto; }}
</style>
</head><body><div class="wrap">

<h1>Bolts &amp; Inserts</h1>
<p class="sub">Bolt and insert inspections, found by site and date and deleted in bulk</p>

<div class="panel">
  <div class="panel-header">1 &nbsp; Which inspections</div>
  <div class="panel-body">
    <div class="field"><span class="form-hint">Sites</span>
      <span class="stand-in"><span class="chip">{offshore} &times;</span>
      <span class="chip">{onshore} &times;</span></span></div>
    <div class="field"><span class="form-hint">Kind</span>
      <span class="stand-in">Bolts (kind 0) &nbsp;&#9662;</span></div>
    <div class="field"><span class="form-hint">Inspected between</span>
      <span><span class="stand-in" style="min-width:150px">{since} &nbsp;&#128197;</span>
      <span class="form-hint"> and </span>
      <span class="stand-in" style="min-width:150px">{until} &nbsp;&#128197;</span></span></div>
    <div class="status status-positive">&#10003; {n} found.</div>
    <div style="margin-top:12px"><span class="btn">Find inspections</span></div>
  </div>
</div>

<div class="panel">
  <div class="panel-header">2 &nbsp; What was found</div>
  <div class="panel-body">
    <p class="bi-sentence">{sentence}</p>
    {counts}
    {table}
    <span class="btn delete" style="margin-top:12px">Delete these {n}...</span>
  </div>
</div>

<div class="state">Other states, for reference</div>

<div class="panel">
  <div class="panel-header">2 &nbsp; What was found &mdash; before anything is asked</div>
  <div class="panel-body"><p class="form-hint">Choose sites and dates above, then find.</p></div>
</div>

<div class="panel">
  <div class="panel-header">2 &nbsp; What was found &mdash; while Merit is asked</div>
  <div class="panel-body"><div class="bi-busy"><span class="bi-spinner"></span>
    <span>Asking Merit for every bolt and insert inspection on those sites...</span></div></div>
</div>

<div class="panel">
  <div class="panel-header">2 &nbsp; What was found &mdash; the list may be short (deleting is off)</div>
  <div class="panel-body">
    <p class="bi-sentence">{sentence}</p>
    <div class="bi-short">searchBoltsAndInsertsInspections counts 1,038 and serves 100.
      The list may be short, so deleting is off: deleting part of the answer and
      calling the site clean is the one thing this tool must not do.</div>
    {counts}
    <p class="form-hint">(the table follows as above; there is no delete button)</p>
  </div>
</div>

<div class="panel">
  <div class="panel-header">2 &nbsp; What was found &mdash; the search was refused</div>
  <div class="panel-body">
    <p class="bi-sentence">0 bolt inspections on {offshore}, {onshore} inspected between 10 Sep 2024 and 10 Sep 2026.</p>
    <div class="bi-short">searchBoltsAndInsertsInspections failed: Merit answered 500.
      The list may be short, so deleting is off: deleting part of the answer and
      calling the site clean is the one thing this tool must not do.</div>
  </div>
</div>

<div class="state">The confirmation</div>
<div class="dlg-back"><div class="bi-dlg">
  <div class="bi-dlg-title">Delete these inspections?</div>
  <div>{sentence}</div>
  <div class="form-hint">This cannot be undone. Type the number to confirm.</div>
  <span class="stand-in" style="min-width:120px;color:var(--text-faint)">{n}</span>
  <div style="display:flex;justify-content:flex-end;gap:8px">
    <span class="btn outline">Cancel</span>
    <span class="btn delete" style="opacity:.45">Delete {n}</span></div>
</div></div>

<div class="state">The run</div>
<div class="panel">
  <div class="panel-header">2 &nbsp; What was found &mdash; deleting</div>
  <div class="panel-body">
    <p class="bi-sentence">{sentence}</p>
    {counts}
    <p class="form-hint">(the table follows as above)</p>
    <div class="bi-progress">37 of {n}: PE 42-015</div>
    <span class="btn outline">Stop</span>
  </div>
</div>

<div class="state">The outcome</div>
<div class="panel">
  <div class="panel-header">2 &nbsp; What was found &mdash; after a run that was stopped</div>
  <div class="panel-body">
    <p class="bi-sentence">{sentence}</p>
    {outcome}
  </div>
</div>

<p class="form-hint" style="margin-top:30px">Snapshot: {total} inspections on the
two sites, {inserts} of them inserts and left out by the kind filter.</p>
</div></body></html>
"""

if __name__ == '__main__':
    markup, rows = render()
    OUT.write_text(markup, encoding='utf-8')
    DATA.write_text(json.dumps({'inspections': rows, 'total': len(rows)},
                               indent=2), encoding='utf-8')
    print(f'{OUT}  ({OUT.stat().st_size / 1024:.0f} KB)')
    print(f'{DATA}  ({DATA.stat().st_size / 1024:.0f} KB)')
