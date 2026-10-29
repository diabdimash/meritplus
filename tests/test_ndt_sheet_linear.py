"""
The NDT export must not ask openpyxl for the sheet's size once per row.

`max_row` and `max_column` are worked out by looking at every cell the sheet
holds, so asking per row made the export quadratic: five thousand files was
four seconds with the event loop held.
"""
from openpyxl.worksheet.worksheet import Worksheet

from features.ndt import sheet


def _rows(n):
    return [{'joint': f'AMS-{i // 8:03d}', 'line': 'Main Tube', 'kind': 'scan',
             'file': f'f{i}.scn', 'path': f'P/AMS-{i // 8:03d}/f{i}.scn',
             'size': i} for i in range(n)]


def test_the_sheet_size_is_not_asked_for_per_row(monkeypatch):
    asked = {'n': 0}
    real_row, real_col = Worksheet.max_row, Worksheet.max_column

    def counted(real):
        def get(self):
            asked['n'] += 1
            return real.fget(self)
        return property(get)

    monkeypatch.setattr(Worksheet, 'max_row', counted(real_row))
    monkeypatch.setattr(Worksheet, 'max_column', counted(real_col))
    sheet.write(_rows(50), 'c')
    few = asked['n']
    asked['n'] = 0
    sheet.write(_rows(1000), 'c')
    # The same handful either way: header, validation, the About sheet.
    assert asked['n'] <= few + 5, (few, asked['n'])


def test_bands_and_group_fonts_still_land_on_their_rows():
    import io
    import openpyxl
    blob = sheet.write(_rows(24), 'c')
    page = openpyxl.load_workbook(io.BytesIO(blob))[sheet.SHEET]
    # Joint AMS-000 is rows 2-9 (banded), AMS-001 rows 10-17 (not), ...
    assert page.cell(2, 1).value == 'AMS-000' and page.cell(2, 1).font.b
    assert not page.cell(3, 1).value
    assert all(page.cell(r, c).fill == sheet.BAND_FILL
               for r in range(2, 10) for c in range(1, 7))
    assert page.cell(10, 1).fill != sheet.BAND_FILL
    assert page.cell(18, 6).fill == sheet.BAND_FILL
