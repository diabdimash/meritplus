"""
Write a standalone HTML snapshot of the NDT page, for a designer to work on.

Real markup and real CSS, from the modules that draw the page, over data
shaped like a real campaign. No server, no NiceGUI runtime: it opens in a
browser and can be restyled in place, and whatever comes back can be compared
against what is here rather than described.

The tables and lists are markup already, so they are captured as they are. The
form controls are Quasar components at runtime, which cannot be captured, so
they are written out as plain HTML that stands in for them at the same size --
the point of the file is the layout and the reading order, not the widgets.
"""
import pathlib
import sys

# Run from anywhere: python docs/design/make-snapshot.py
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from features.ndt import gather, grid, layout, match, report, style  # noqa: E402,E501
from ui import theme                                     # noqa: E402

OUT = pathlib.Path(__file__).resolve().parent / 'ndt-current.html'


class Capture:
    """Stands in for nicegui.ui, keeping the markup instead of drawing it."""

    def __init__(self):
        self.out = []

    def html(self, markup):
        self.out.append(markup)

    def label(self, text):
        self.out.append(f'<p class="ndt-dim">{text}</p>')
        return self

    def classes(self, *_a, **_k):
        return self

    def style(self, *_a, **_k):
        return self


def campaign():
    """A drop shaped like the ones that turn up: 40 joints, three days."""
    files, rows = [], []
    for n in range(1, 41):
        j = f'AMS-{n:03d}'
        rows.append({'id': f'r{n}', 'jointNumber': j,
                     'serialNumber': f'11053607-001-{76000 + n}',
                     'rig': {'name': 'Deepwater Aquila'}})
        day = ('01022026', '01292026', '02022026')[n % 3]
        for w in gather.OWED:
            files.append(f'PROJECT/{day}/{j}/{j}-{w}.scn')
            if not (n % 7 == 0 and w == 'KL'):
                files.append(f'PROJECT/{day}/{j}/{j}-{w}.CSV')
        if n % 3 == 0:
            files.append(f'PROJECT/{day}/{j}/{j}-B0X-GW.wld')
            files.append(f'PROJECT/{day}/{j}/{j}-MID-GW.wld')
    files += [f'PROJECT/CAL/AMS-{n:03d}-CAL5-MW.scn' for n in range(1, 9)]
    files += ['PROJECT/notes.txt', 'PROJECT/REGATED FILES/report.pdf',
              'PROJECT/02022026/AMS-041-9TRANSDUCER-SPEED-125-MW.scn']
    return files, rows


def render():
    files, rows = campaign()
    got = gather.gather(files)
    found = match.merge(match.resolve(got.joints, rows))
    tally = report.counts(found, got)
    sizes = {f: (2_400_000 if f.endswith('.scn') else 51_200) for f in files}
    sizes['PROJECT/CAL/AMS-001-CAL5-MW.scn'] = 0

    def grab(fn, *args, **kwargs):
        cap = Capture()
        report.ui = cap
        try:
            fn(*args, **kwargs)
        finally:
            import nicegui
            report.ui = nicegui.ui
        return ''.join(cap.out)

    # One grid now, not two tables. The first joint is drawn open so the
    # snapshot shows both states.
    opened = {found[0].joint.id} if found else set()
    lines = ('<div class="ndt-scroll"><div class="ndt-grid">'
             + grid.heading('joint', False)
             + grid.rows(report.in_order(found, 'joint', False), opened)
             + '</div></div>' + grid.LEGEND)
    welds = ''
    tree = grab(report.tree_html, layout.tree(files), layout.Plan())
    cal = grab(report.aside_table, got.calibrations,
               __import__('features.ndt.edits', fromlist=['Edits']).Edits(),
               0, sizes)
    aside = grab(report.aside_table, got.review,
                 __import__('features.ndt.edits', fromlist=['Edits']).Edits(),
                 len(got.calibrations), sizes)

    figures = ''.join(
        f'<div class="ndt-fig {tone}"><div class="ndt-fig-n">{n}</div>'
        f'<div class="ndt-fig-l">{label}</div>'
        f'<div class="ndt-fig-note">{note}</div></div>'
        for n, label, note, tone in [
            (f'{tally["complete"]} of {tally["joints"]}', 'joints complete',
             '', 'owed'),
            (str(tally['MW']), 'main tube',
             f'{tally["joints"] - tally["MW"]} owed'
             if tally['joints'] - tally['MW'] else 'all in',
             'owed' if tally['joints'] - tally['MW'] else 'done'),
            (str(tally['BR']), 'mud boost', 'all in', 'done'),
            (str(tally['CK']), 'choke line', 'all in', 'done'),
            (str(tally['KL']), 'kill line',
             f'{tally["joints"] - tally["KL"]} owed', 'owed'),
            (f'{tally["welded"]} of {tally["joints"]}', 'joints with a weld',
             f'{tally["welds"]} girth welds in all', ''),
        ])

    ok, out = got.accounted
    return PAGE.format(
        # theme.CSS is bare CSS; style.CSS brings its own <style>.
        theme='<style>' + theme.CSS + '</style>',
        ndt=style.CSS,
        figures=figures,
        accounted=f'{out} of {got.seen} files accounted for. Every one is '
                  f'against a joint, in the calibration list, or set aside.',
        lines=lines, welds=welds, tree=tree, cal=cal, aside=aside,
        ncal=len(got.calibrations), naside=len(got.review),
        read=len(files))


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>NDT File Loader - current design</title>
{theme}
{ndt}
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
                  text-transform: uppercase; display: flex; gap: 14px;
                  align-items: center; flex-wrap: wrap; }}
  .panel-body {{ padding: 14px 16px; }}
  .stand-in {{ border: 1px solid var(--border); border-radius: 6px;
              padding: 5px 10px; font-size: .8rem; background: var(--surface);
              color: var(--text-muted); }}
  .stand-in.on {{ background: var(--accent); border-color: var(--accent);
                 color: #fff; }}
  .spacer {{ flex: 1 1 auto; }}
  .drop {{ border: 1.5px dashed var(--border); border-radius: 8px;
          padding: 22px; text-align: center; }}
  .note {{ font-size: .78rem; color: var(--text-muted); margin: 6px 0 0; }}
</style>
</head><body><div class="wrap">

<h1>NDT File Loader</h1>
<p class="sub">Scans sorted onto the joints they belong to, and filed</p>

<div class="panel">
  <div class="panel-body">
    <div class="panel-header" style="border:0;padding:0 0 10px">1 &nbsp; WHICH RIG</div>
    <div class="stand-in" style="max-width:420px">Deepwater Aquila &times;</div>
    <p class="note">Files are matched against the joints on these rigs, which
       is what settles a joint number somebody mistyped</p>
    <div class="panel-header" style="border:0;padding:16px 0 10px">2 &nbsp; THE FILES</div>
    <div class="drop">
      <div style="font-weight:560">Drop the campaign folder here</div>
      <div class="note">The whole folder, subfolders and all. Nothing is
        uploaded: only the filenames are read.</div>
      <div class="note"><u>choose a folder</u> &nbsp; <u>choose files</u></div>
    </div>
    <p class="note">{read} files read &nbsp; <u>Start again</u></p>
  </div>
</div>

<details class="ndt-fold">
  <summary><span class="ndt-fold-name">3 &nbsp; HOW TO READ THEM</span>
  <span class="ndt-fold-note">labels worked out per file</span></summary>
  <div class="ndt-fold-body">
    <div class="panel-header" style="border:0;padding:0 0 8px">HOW JOINTS ARE LABELLED</div>
    <div class="stand-in" style="max-width:320px">AMS-###</div>
    <p class="note">Found in these files:
       <span class="stand-in">AMS-### (1832)</span></p>
    <div class="panel-header" style="border:0;padding:16px 0 8px">FOLDERS TO IGNORE</div>
    {tree}
    <div class="panel-header" style="border:0;padding:16px 0 8px">WHAT THE LEVELS ARE</div>
    <p class="note">Level 1 &mdash; not used &mdash; 1 folder: PROJECT</p>
    <p class="note">Level 2 &mdash; the day &mdash; 3 folders: 01022026, 01292026 and 1 more</p>
    <p class="note">Level 3 &mdash; the joint &mdash; 40 folders: AMS-001, AMS-002 and 38 more</p>
  </div>
</details>

<div class="panel"><div class="panel-body">
  <div class="ndt-figures">{figures}</div>
  <p class="note">{accounted}</p>
</div></div>

<div class="panel">
  <div class="panel-header">THE JOINTS<span class="spacer"></span>
    <span class="stand-in">find a joint or a file</span>
    <span class="stand-in on">Lines</span><span class="stand-in">Girth welds</span>
    <span class="stand-in">Only unfinished</span>
  </div>
  <div class="panel-body">{lines}</div>
</div>

<details class="ndt-fold">
  <summary><span class="ndt-fold-name">CALIBRATION RUNS ({ncal})</span>
  <span class="ndt-fold-note">19.2 MB</span></summary>
  <div class="ndt-fold-body">{cal}</div>
</details>

<details class="ndt-fold">
  <summary><span class="ndt-fold-name">SET ASIDE ({naside})</span>
  <span class="ndt-fold-note">7.1 MB</span></summary>
  <div class="ndt-fold-body">{aside}</div>
</details>

</div></body></html>
"""

if __name__ == '__main__':
    OUT.write_text(render(), encoding='utf-8')
    print(f'{OUT}  ({OUT.stat().st_size / 1024:.0f} KB)')
