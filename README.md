# Merit Plus

Tools built around [merit.mertonriser.com](https://merit.mertonriser.com):
producing inspection reports and service certificates, and filing documents
back to Merit. **Merit is the system of record.** This app reads from it,
generates documents, and uploads them back; it stores nothing a person
would go looking for later.

For the vocabulary — riser, joint number, serial, sub-component, condition —
see [CONTEXT.md](CONTEXT.md). It is the glossary this code is written in, and
it is worth reading before the code.

## Running it

Python 3.12, as the container uses.

```bash
pip install -r requirements.txt
python main.py
```

It serves on `http://localhost:8091` by default (`PORT` overrides it, which
is how Railway runs it). Copy `.env.example` to `.env` for local settings;
`STORAGE_SECRET` must be set in any deployment or everyone is signed out on
every restart.

Signing in uses your own Merit credentials. The app authenticates nobody
itself: the cookies Merit returns are what authorise every call it makes,
and they are held in memory, per browser, in `core/session.py`.

```bash
docker build -t meritplus . && docker run -p 8080:8080 meritplus
```

The image carries LibreOffice because a certificate is a Word template
converted to PDF, and there is no Word in a container.

## The layers

Four, each knowing only the ones beneath it, over `config/`, which the
three above `domain/` read their settings from. These are not aspirations —
they are checked by `tests/test_architecture.py`, and a breach names the
file and the line.

| | holds | may import |
|---|---|---|
| `config/` | `settings.py`: what is read from the environment — port, secret, folders, retention | nothing but Python |
| `domain/` | the business: risers, assessments, conditions, comparison | nothing but Python |
| `core/` | Merit's API, sessions, jobs, logging, housekeeping | `domain`, `config` |
| `ui/` | what any page might draw: theme, controls, pickers, the inspection form | `core`, `domain`, `config` |
| `features/` | one tool each | `ui`, `core`, `domain`, `config` |

Two rules carry most of the weight:

- **`domain/` knows nothing about the app around it.** No NiceGUI, no
  `requests`, no openpyxl. It is the one layer you can reason about without
  running anything.
- **No feature knows another exists.** If two need the same thing it belongs
  in `core/` or `ui/`. The single exception is `features/registry.py`.

## The tools

Declared once in `features/registry.py`, which `main.py` routes from and the
home page draws its cards from — so a card cannot point at a route that does
not exist.

| | |
|---|---|
| Disposition Report | riser disposition workbooks, Transocean and HMH formats |
| COS Generator | certificates of service, from a joint list or from documents |
| Databook Uploader | data books filed against the joints they belong to |
| NDT File Loader | scans sorted onto their joints, and filed |
| Bolts & Inserts | bolt and insert inspections, and bulk asset edits |
| Inspection Gap Analysis | the latest inspection against the one before it |
| Analytics Dashboard | the fleet, and what each riser's record says |
| Report Builder | any report over Merit's records as a workbook, defined once and run again |

## Adding one

1. `features/<name>/page.py` with a `create_<name>_page()`.
2. One `Feature(...)` entry in `features/registry.py`.

That is all. The route and the home page card both come from that entry.

A page begins the same way as every other one:

```python
def create_thing_page():
    if not require_sign_in():
        return
    app_shell('Thing', 'What it is for')
    with ui.column().classes('w-full gap-4 page-width'):
        ...
```

Past those three lines the pages differ, and deliberately: some run
background jobs and poll them, some wire browser events and redraw on
interaction. Copy the one whose shape matches what you are building rather
than the one you opened first.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

`requirements-dev.txt` is `requirements.txt` plus pytest and what the tests
use to make their fixtures; the image installs only `requirements.txt`.

Around 2,500 of them, and they are the specification in practice. Several
guard the architecture rather than the behaviour:

- `test_architecture.py` — the layer rules above
- `test_names_resolve.py` — every global actually resolves, per module
- `test_layout.py`, `test_ui_sitepicker.py` — the shared look holding together
- `test_docs_are_true.py` — the documentation naming only paths that exist

That last one exists because this README spent months describing a
directory tree that had been gone for just as long.
