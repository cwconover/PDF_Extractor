import pandas as pd
from openpyxl import load_workbook

class ExcelExporter:
    def export(self,table,columns,filename):
        df=table.dataframe[columns]
        with pd.ExcelWriter(filename,engine="openpyxl") as writer:
            df.to_excel(writer,sheet_name="BOM",index=False)
        wb=load_workbook(filename)
        ws=wb['BOM']
        for col in ws.columns:
            width=max(len(str(c.value or '')) for c in col)+3
            ws.column_dimensions[col[0].column_letter].width=width
        ws.freeze_panes='A2'
        ws.auto_filter.ref=ws.dimensions
        wb.save(filename)
