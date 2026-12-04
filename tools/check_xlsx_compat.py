"""Optional independent QA. openpyxl lives in .runtime/xlsx-qa, never the app."""
import io
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'.runtime/xlsx-qa')]
try:import openpyxl
except ImportError:raise SystemExit('Install QA-only openpyxl==3.1.5 into .runtime/xlsx-qa first')
from platform_app.table_files import xlsx_bytes,read_xlsx

folder=ROOT/'.runtime/workspace-031';folder.mkdir(parents=True,exist_ok=True)
raw=xlsx_bytes(['name','city','phone','max','is_demo'],[['=Literal text','Казань','+79990000000','https://max.ru/u/example',True]])
workbook=openpyxl.load_workbook(io.BytesIO(raw));sheet=workbook.active
assert sheet['A2'].value=='=Literal text' and sheet['A2'].data_type=='s'
assert sheet['C2'].value=='+79990000000' and sheet['D2'].value=='https://max.ru/u/example'
assert sheet.freeze_panes=='A2' and sheet.auto_filter.ref=='A1:E2'
(folder/'independent-export.xlsx').write_bytes(raw)
other=openpyxl.Workbook();ws=other.active;ws.title='Компании'
ws.append(['name','city','phone','email','vk'])
ws.append(['Независимый экспорт','Сочи','+79990000000','test@example.org','https://vk.com/example'])
output=io.BytesIO();other.save(output)
records=read_xlsx(output.getvalue());assert records==[{'name':'Независимый экспорт','city':'Сочи','phone':'+79990000000','email':'test@example.org','vk':'https://vk.com/example'}]
(folder/'independent-import.xlsx').write_bytes(output.getvalue())
report={'independent_library':'openpyxl','version':openpyxl.__version__,'our_export_read':True,'foreign_export_read':True,'formula_like_text_stays_string':True,'phone_plus_preserved':True,'excel_desktop_opened':False,'production_dependency_added':False}
(folder/'xlsx-compat.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False))
