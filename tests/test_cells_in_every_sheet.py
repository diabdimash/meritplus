"""
Every workbook the app writes puts other people's text through core.cells.

The Reports sheet was first (tests/test_report_sheet_safety.py). The others
each had their own guard or none: the NDT sheet kept a formula as text but
failed the whole export on a character the file format refuses, and Bolts,
COS, Gap and Analytics wrote Merit's text as it came. Here each is handed the
same hostile text and read back.
"""
import io
from datetime import datetime

from openpyxl import Workbook, load_workbook

from core import cells

FORMULA = '=HYPERLINK("http://example.invalid","click")'
WORD_BREAK = 'line one\x0bline two'


def _values(blob_or_path):
    if isinstance(blob_or_path, (bytes, bytearray)):
        book = load_workbook(io.BytesIO(blob_or_path))
    else:
        book = load_workbook(blob_or_path)
    return {page.title: [[c.value for c in row] for row in page.iter_rows()]
            for page in book.worksheets}


def _every(values):
    return [v for rows in values.values() for row in rows for v in row]


def test_append_writes_a_row_through_write():
    page = Workbook().active
    row = cells.append(page, [FORMULA, WORD_BREAK, float('nan'), 3])
    again = cells.append(page, ['next'])
    assert [c.value for c in row] == [FORMULA, 'line oneline two', None, 3]
    assert row[0].data_type == 's', 'a formula kept as the text it is'
    assert row[0].row == 1 and again[0].row == 2


def test_the_ndt_sheet():
    from features.ndt import sheet
    blob = sheet.write(
        [{'joint': 'AMS-001', 'line': 'MW', 'kind': 'scan',
          'file': WORD_BREAK, 'path': FORMULA, 'size': 10}],
        campaign=WORD_BREAK,
        joints=[{'joint': FORMULA, 'files': 1}])
    said = _every(_values(blob))
    assert FORMULA in said and 'line oneline two' in said
    # And the path still comes back as the path, which is the round trip
    # the sheet exists for.
    assert sheet.read(blob).files[0][0] == FORMULA


def test_the_bolts_sheet():
    from features.bolts import sheet
    blob = sheet.write([{'id': 'a-1', 'serialNumber': FORMULA,
                         'rig': {'id': 's', 'name': WORD_BREAK}}], {})
    said = _every(_values(blob))
    assert FORMULA in said and 'line oneline two' in said


def test_the_cos_sheet(tmp_path):
    from features.cos import sheet
    out = sheet.write_new([{'certNum': FORMULA, 'SerialNum': WORD_BREAK}],
                          tmp_path / 'joints.xlsx')
    said = _every(_values(out))
    assert FORMULA in said and 'line oneline two' in said
    book = load_workbook(out)
    formula_cells = [c for row in book['Joints'].iter_rows() for c in row
                     if c.value == FORMULA]
    assert formula_cells and all(c.data_type == 's' for c in formula_cells)


def test_the_analytics_export(tmp_path):
    from features.analytics import export
    from types import SimpleNamespace
    rig = SimpleNamespace(name=WORD_BREAK, joints=[])
    out = export.write(tmp_path / 'a.xlsx', [rig], now=datetime(2026, 1, 1))
    assert 'line oneline two' in _every(_values(out))
