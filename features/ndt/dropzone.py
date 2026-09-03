"""
Taking in a campaign folder without uploading a byte of it.

The page needs filenames and nothing else. That is the whole premise of the
module: the name is the record, the folder structure is noise, and the contents
of a .scn are of no interest to anything here. So nothing is uploaded. The
browser reads the names off the dropped folder and sends the list; six hundred
files cost six hundred strings and arrive at once, rather than six hundred
uploads and however many hundred megabytes.

That also fixes the thing that did not work. `ui.upload` is a file input, and a
file input cannot take a folder: dropping one on it produces no files at all,
which is why nothing happened. Reading a dropped directory needs the
DataTransferItem entry API, which is what the script below uses, and choosing
one needs `webkitdirectory` on the input, which is the other half.

One detail matters more than it looks. `readEntries` returns at most a hundred
entries per call and an empty array when it is finished, so it has to be called
in a loop. Called once -- which is the obvious way to write it -- a campaign of
six hundred files silently becomes a campaign of a hundred, and every count on
the page would be confidently wrong.
"""

from typing import Callable, List

from nicegui import ui

CSS = """
<style>
/* Sizing and colour come from .ndt-well in report.py, beside the rest of
   the page. What is here is only what a drop target needs to be one. */
.ndt-drop { cursor: pointer; transition: background-color .12s ease,
                                         border-color .12s ease; }
.ndt-drop:hover { border-color: var(--text-faint); }
/* Set while something is being dragged over it. A drop target that does not
   say it is a drop target is one people drop next to. */
.ndt-drop.ndt-over { border-color: var(--accent); background: var(--accent-soft); }
.ndt-drop input[type=file] { display: none; }
</style>
"""

_SCRIPT = """
<script>
(function () {
  if (window.__ndtDrop) { return; }
  window.__ndtDrop = true;

  /* readEntries hands back at most 100 at a time and an empty array when it
     is done. Called once, six hundred files quietly become a hundred. */
  function readAll(reader) {
    return new Promise(function (done) {
      var found = [];
      (function again() {
        reader.readEntries(function (batch) {
          if (!batch.length) { done(found); return; }
          found = found.concat(batch);
          again();
        }, function () { done(found); });
      })();
    });
  }

  /* The path, not just the name. Two reasons, and the second is a bug that
     would be invisible: a campaign laid out as one folder per joint names its
     files MW.scn in every one of them, so by name alone sixty files are one
     file. And when the folder carries the joint id the filename cannot, the
     path is the only place left to read it from. */
  /* The size, from the File object the entry hands over. That is metadata:
     the bytes are never read, nothing is uploaded, and the premise of the
     module is unchanged. It is asked for because a set-aside file of nought
     bytes and a set-aside file of forty megabytes are different problems and
     the list could not tell them apart. */
  /* The File objects, kept by the path they were dropped under.

     Reading a name costs a string and reading the bytes costs the file, so
     the bytes are still never read here. What is kept is the handle: a File
     is a reference to something on disk, not a copy of it, and without one
     the campaign cannot be filed to Merit later without asking somebody to
     find the folder again. They live until the tab is closed. */
  window.ndtFiles = window.ndtFiles || new Map();

  function keep(path, file) {
    if (file) { window.ndtFiles.set(path, file); }
  }

  function sizeOf(entry, path) {
    return new Promise(function (done) {
      if (!entry.file) { done(null); return; }
      entry.file(function (f) { keep(path, f); done(f.size); },
                 function () { done(null); });
    });
  }

  async function walk(entry, out, prefix) {
    if (!entry) { return; }
    if (entry.isFile) {
      var path = prefix + entry.name;
      out.push({p: path, s: await sizeOf(entry, path)});
      return;
    }
    if (entry.isDirectory) {
      var kids = await readAll(entry.createReader());
      var deeper = prefix + entry.name + '/';
      for (var i = 0; i < kids.length; i++) { await walk(kids[i], out, deeper); }
    }
  }

  function zone() { return document.querySelector('.ndt-drop'); }

  document.addEventListener('dragover', function (e) {
    var z = e.target.closest && e.target.closest('.ndt-drop');
    if (!z) { return; }
    e.preventDefault();
    z.classList.add('ndt-over');
  });

  document.addEventListener('dragleave', function (e) {
    var z = e.target.closest && e.target.closest('.ndt-drop');
    if (z) { z.classList.remove('ndt-over'); }
  });

  document.addEventListener('drop', async function (e) {
    var z = e.target.closest && e.target.closest('.ndt-drop');
    if (!z) { return; }
    e.preventDefault();
    z.classList.remove('ndt-over');

    var items = e.dataTransfer.items, entries = [], i;
    for (i = 0; i < items.length; i++) {
      var entry = items[i].webkitGetAsEntry && items[i].webkitGetAsEntry();
      if (entry) { entries.push(entry); }
    }
    var out = [];
    if (entries.length) {
      for (i = 0; i < entries.length; i++) { await walk(entries[i], out, ''); }
    } else {
      /* A browser without the entry API still gives loose files. */
      var files = e.dataTransfer.files;
      for (i = 0; i < files.length; i++) {
        keep(files[i].name, files[i]);
        out.push({p: files[i].name, s: files[i].size});
      }
    }
    emitEvent('ndt_names', out);
  });

  document.addEventListener('click', function (e) {
    var pick = e.target.closest && e.target.closest('[data-ndt-pick]');
    if (!pick) { return; }
    var input = document.querySelector(
      'input[data-ndt-input="' + pick.dataset.ndtPick + '"]');
    if (input) { input.value = ''; input.click(); }
  });

  document.addEventListener('change', function (e) {
    var input = e.target.closest && e.target.closest('[data-ndt-input]');
    if (!input) { return; }
    var out = [], files = input.files, i;
    for (i = 0; i < files.length; i++) {
      /* webkitRelativePath is set by a folder picker and empty otherwise.
         A picked file is already a File, so its size costs nothing. */
      var path = files[i].webkitRelativePath || files[i].name;
      keep(path, files[i]);
      out.push({p: path, s: files[i].size});
    }
    emitEvent('ndt_names', out);
  });
})();
</script>
"""


def wire(on_names: Callable[[List[tuple]], None]) -> None:
    """
    Listen for a dropped or chosen folder. Call once per page.

    Hands over (path, size) pairs. A bare string is still accepted, because
    that is what this sent before sizes and a saved session can still be
    holding one.
    """
    ui.add_head_html(CSS + _SCRIPT)
    ui.on('ndt_names', lambda event: on_names(
        _pairs(getattr(event, 'args', None) or [])))


def _pairs(sent) -> List[tuple]:
    """(path, size) for each item, whatever shape it arrived in."""
    out = []
    for item in sent:
        if isinstance(item, dict):
            path, size = item.get('p'), item.get('s')
        else:
            path, size = item, None
        path = str(path or '')
        if not path:
            continue
        try:
            size = int(size) if size is not None else None
        except (TypeError, ValueError):
            size = None
        out.append((path, size))
    return out


def draw() -> None:
    """
    The drop target, and the two ways of choosing instead of dragging.

    Written as markup rather than NiceGUI elements because the file inputs
    carry attributes NiceGUI has no way to set -- `webkitdirectory` is what
    makes a file dialog offer a folder at all -- and because nothing here has
    any Python behaviour to bind.
    """
    ui.html("""
      <div class="ndt-drop ndt-well">
        <div class="ndt-well-t">Drop the campaign folder here</div>
        <div class="ndt-well-p">
          The whole folder, subfolders and all. Nothing is uploaded: only the
          filenames are read.
        </div>
        <div class="ndt-well-acts">
          <button type="button" class="go" data-ndt-pick="folder"
            >Choose a folder</button>
          <button type="button" class="also" data-ndt-pick="files"
            >Choose files</button>
          <button type="button" class="also" data-ndt-fromxl
            >From a spreadsheet</button>
        </div>
        <div class="ndt-well-p">A spreadsheet of paths describes a campaign
          well enough to read and sort it. Filing to Merit needs the folder,
          because that holds the files and a list holds their names.</div>
        <input type="file" data-ndt-input="folder" webkitdirectory directory
               multiple>
        <input type="file" data-ndt-input="files" multiple>
        <input type="file" data-ndt-xlfile accept=".xlsx,.xlsm" hidden>
      </div>
    """)
