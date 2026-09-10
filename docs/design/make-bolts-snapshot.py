"""
Write a standalone HTML snapshot of the Bolts & Inserts page, for a designer.

Real markup and real CSS, from the modules that draw the page, over data
shaped like a real site: 128 inspections across an offshore/onshore pair,
mostly bolts, a few inserts, three statuses, two years of dates. Every state
the page can be in is laid out down the one file, because a designer is
asked to design the states and cannot reach them without a Merit session.

The right column is captured from the code that draws it. The form's fields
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

from features.bolts import finder, look, page                # noqa: E402
from ui import blocks, sitepicker, theme                     # noqa: E402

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
        return self

    def element(self, *_a, **_k):
        return self

    def classes(self, *_a, **_k):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False

    def clear(self):
        pass

    @property
    def client(self):
        return object()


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
    was, page.ui = page.ui, cap
    try:
        fn(*args)
    finally:
        page.ui = was
    return ''.join(cap.out)


def render():
    rows = site_rows()
    state = page._fresh()
    state['rows'] = finder.read_all(rows)
    state['found'] = True
    state['whole'] = True
    state['sites'] = [OFFSHORE[0], ONSHORE[0]]
    state['since'] = datetime(2024, 9, 10)
    state['until'] = datetime(2026, 9, 10, 23, 59, 59)
    state['off']['kind'].add(str(finder.INSERT))
    state['excluded'] = {r.id for r in page._group(state)[:3]}

    names = {OFFSHORE[0]: OFFSHORE[1], ONSHORE[0]: ONSHORE[1]}
    was_names = page.sites.options
    page.sites.options = lambda: names
    try:
        group = page._deletable(state)
        breaks = grab(page._draw_breaks, state)
        rows_html = grab(page._draw_rows, state)
        state['bar'] = Capture()
        bar = grab(page._draw_bar, state)
        sentence = page._sentence(state)
        short = dict(state, whole=False,
                     trouble='searchBoltsAndInsertsInspections counts 1,038 '
                             'and serves 100.')
        short['bar'] = Capture()
        bar_short = grab(page._draw_bar, short)
        done = [(one, True, '') for one in group[:37]]
        done += [(group[37], False, 'Inspection is referenced by a certificate')]
        running = grab(page._draw_run, dict(
            state, busy='deleting',
            run={'total': len(group), 'current': group[38].serial,
                 'done': done}))
        outcome = grab(page._draw_outcome, dict(
            state, outcome={'total': len(group), 'stopped': True,
                            'done': done}))
        facets = finder.facets(page._dated(state))
    finally:
        page.sites.options = was_names

    chips = ''
    for name in finder.FACETS:
        gone = state['off'][name]
        opts = ''.join(
            f'<button type="button" class="bi-opt{" off" if o["key"] in gone else ""}">'
            f'<span>{html.escape(o["label"])}</span><span class="n">{o["count"]:,}'
            '</span></button>' for o in facets[name])
        chips += (f'<div class="bi-facet"><div class="bi-facet-head">'
                  f'<span class="bi-label" style="margin:0">'
                  f'{page.FACET_NAMES[name]}</span>'
                  + ('<button type="button" class="bi-facet-clear">all</button>'
                     if gone else '')
                  + f'</div><div class="bi-opts">{opts}</div></div>')

    return PAGE.format(
        theme='<style>' + theme.CSS + '</style>',
        blocks='<style>' + blocks.CSS + sitepicker.CSS + '</style>',
        look=look.CSS,
        n=len(group), total=len(state['rows']),
        offshore=html.escape(OFFSHORE[1]), onshore=html.escape(ONSHORE[1]),
        since='2024-09-10', until='2026-09-10',
        chips=chips, breaks=breaks, rows=rows_html, bar=bar,
        bar_short=bar_short, running=running, outcome=outcome,
        sentence=html.escape(sentence),
        presets=''.join(f'<button type="button" class="ndt-only">{label}'
                        '</button>' for label, _d in page.PRESETS),
    ), rows


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Bolts &amp; Inserts - current design</title>
{theme}
{blocks}
{look}
<style>
  body {{ margin: 0; background: var(--surface-sunken);
         font-family: "Inter", "Segoe UI", system-ui, sans-serif; }}
  .wrap {{ max-width: 1320px; margin: 0 auto; padding: 26px 32px; }}
  .page-title {{ font-size: 1.35rem; font-weight: 620; margin: 0; }}
  .panel {{ background: var(--surface); border: 1px solid var(--border);
           border-radius: 8px; }}
  .stand-in {{ border: 1px solid var(--border-strong); border-radius: 6px;
              padding: 7px 10px; font-size: .84rem; background: var(--surface);
              color: var(--text); display: block; }}
  .chip {{ display: inline-block; background: var(--accent-soft);
          border-radius: 12px; padding: 2px 9px; font-size: .78rem;
          margin-right: 6px; }}
  .state {{ margin: 34px 0 10px; font-size: .7rem; font-weight: 700;
           letter-spacing: .08em; text-transform: uppercase;
           color: var(--text-faint); }}
  .dlg-back {{ background: rgba(20,24,30,.28); padding: 40px;
              border-radius: 8px; }}
  .ndt-dlg {{ margin: 0 auto; }}
</style>
</head><body><div class="wrap">

<h1 class="page-title">Bolts &amp; Inserts</h1>
<p class="bi-intro" style="margin:2px 0 24px">Name a group of inspections precisely,
then delete it. Deleting cannot be undone.</p>

<div class="bi-cols">
<div class="bi-col">
  <div class="panel">
    <div class="ndt-panel-head"><span class="ndt-panel-name">Which inspections</span>
      <span class="ndt-panel-note">2 sites</span>
      <span class="ndt-panel-acts"><button type="button" class="ndt-only">Start over</button></span></div>
    <div class="bi-body">
      <div><div class="bi-label">Sites</div>
        <div class="ndt-rigs"><div class="ndt-chips">
          <span class="ndt-rig"><span>{offshore}</span><button type="button">&times;</button></span>
          <span class="ndt-rig"><span>{onshore}</span><button type="button">&times;</button></span>
        </div><input class="ndt-rig-in" type="text" placeholder="Add a site"></div></div>
      <div><div class="bi-label">Inspected between</div>
        <div class="bi-dates"><span class="stand-in" style="flex:1">{since}</span>
        <span class="bi-note" style="margin:0">to</span>
        <span class="stand-in" style="flex:1">{until}</span></div>
        <div class="bi-presets">{presets}</div>
        <div class="bi-note">4 undated inspections on these sites are left out by any range.</div></div>
    </div>
  </div>
  <div class="panel">
    <div class="ndt-panel-head"><span class="ndt-panel-name">Narrow the group</span>
      <span class="ndt-panel-note">1 narrowed</span></div>
    <div class="bi-body">
      <div>{chips}</div>
      <div><div class="bi-label">Serial begins with</div>
        <input class="bi-serial" type="text" placeholder="PE 42, IN 10">
        <div class="bi-note faint">Separate several with a comma. Leave empty for every serial.</div></div>
    </div>
  </div>
  <div><button type="button" class="ndt-top-btn go bi-find">Find again</button>
    <div class="bi-precount">About {total} will be found. Nothing is deleted by finding.</div></div>
</div>

<div class="bi-col">
  {breaks}
  {rows}
  <div class="panel">{bar}</div>
</div>
</div>

<div class="state">Other states of the right column, for reference</div>

<div class="bi-empty"><div class="bi-empty-head">Nothing found yet</div>
  <p>Choose the sites and dates on the left, narrow the group if you need to,
  then find. Finding never deletes anything: the counts, the rows and the
  action come back here.</p>
  <div class="bi-gates"><div class="bi-gate"><span class="ndt-step todo">1</span>
  <span>The whole list must be read</span></div>
  <div class="bi-gate"><span class="ndt-step todo">2</span>
  <span>The number must be typed</span></div></div></div>

<div class="state">The list may be short: deleting is withheld</div>
<div class="panel">{bar_short}</div>

<div class="state">The run</div>
{running}

<div class="state">The outcome</div>
{outcome}

<div class="state">The confirmation</div>
<div class="dlg-back"><div class="ndt-dlg">
  <div class="ndt-dlg-title"><span class="bi-mark bad" style="width:22px;height:22px;font-size:.8rem;margin-right:8px">!</span>This cannot be undone</div>
  <p class="ndt-dlg-said">{sentence}</p>
  <p class="ndt-dlg-said">3 rows have been left out by hand, so {n} will be deleted.</p>
  <p class="ndt-dlg-said">Type <b>{n}</b> to confirm.</p>
  <span class="stand-in" style="max-width:140px;color:var(--text-faint)">{n}</span>
  <div class="bi-typed">The delete button stays inert until the number matches.</div>
  <div class="ndt-dlg-acts"><button type="button" class="ndt-top-btn">Cancel</button>
  <button type="button" class="ndt-top-btn bi-danger" style="opacity:.45">Delete {n} inspections</button></div>
</div></div>

</div></body></html>
"""

if __name__ == '__main__':
    markup, rows = render()
    OUT.write_text(markup, encoding='utf-8')
    DATA.write_text(json.dumps({'inspections': rows, 'total': len(rows)},
                               indent=2), encoding='utf-8')
    print(f'{OUT}  ({OUT.stat().st_size / 1024:.0f} KB)')
    print(f'{DATA}  ({DATA.stat().st_size / 1024:.0f} KB)')
