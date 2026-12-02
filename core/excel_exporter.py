import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment

from core.bom_detector import normalize_headers, remove_duplicate_rows


class ExcelExporter:
    def export(self, table, columns, filename):
        df = normalize_headers(table.dataframe[columns].copy())
        df = remove_duplicate_rows(df)

        with pd.ExcelWriter(filename, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="BOM", index=False)

        wb = load_workbook(filename)
        ws = wb["BOM"]

        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

        for row in ws.iter_rows():
            for cell in row:
                cell.alignment = Alignment(vertical="top")

        part_columns = [
            index
            for index, header in enumerate(df.columns, 1)
            if str(header).upper().strip() == "PART NUMBER"
        ]
        for column_index in part_columns:
            for cell in (
                ws.cell(row=row_index, column=column_index)
                for row_index in range(2, ws.max_row + 1)
            ):
                cell.data_type = "s"
                cell.value = None if cell.value is None else str(cell.value)
                cell.number_format = "@"

        for column_index, header in enumerate(df.columns, 1):
            values = [str(header)]
            values.extend(str(value) for value in df.iloc[:, column_index - 1].fillna(""))
            width = min(max(len(value) for value in values) + 3, 60)
            ws.column_dimensions[ws.cell(row=1, column=column_index).column_letter].width = width

        wb.save(filename)
