"""
Read worksheet cell values from a source workbook in openpyxl's read-only
mode. Read-only mode streams cell values only, so cell comments (ISM
industry commentary in some workbooks) are never loaded. Used by the update
and validation scripts; the app itself never opens a workbook.
"""

from types import SimpleNamespace

import openpyxl


class SheetValues:
    """
    One worksheet's cached cell values, with the 1-based
    cell(row, column).value / max_row / max_column interface of an openpyxl
    worksheet, so the extraction code reads it like a sheet.
    """

    def __init__(self, ws) -> None:
        ws.reset_dimensions()  # the stored sheet size can be wrong; read every row
        self._rows = [tuple(r) for r in ws.iter_rows(values_only=True)]
        self.max_row = len(self._rows)
        self.max_column = max((len(r) for r in self._rows), default=0)

    def cell(self, row: int, column: int) -> SimpleNamespace:
        """The cell at (row, column), 1-based; empty beyond the data."""
        values = self._rows[row - 1] if 1 <= row <= self.max_row else ()
        value = values[column - 1] if 1 <= column <= len(values) else None
        return SimpleNamespace(value=value)


def read_sheets(path: str, names: list[str] | None = None) -> dict[str, SheetValues]:
    """{sheet name: SheetValues} for `names` (default: every sheet), read-only."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return {name: SheetValues(wb[name]) for name in (names or wb.sheetnames)}
    finally:
        wb.close()
