"""Small, bounded XLSX contact tables; no macros, formulas, external links or Excel."""
import base64
import binascii
import io
import posixpath
import re
import zipfile
import zlib
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

MAIN='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
NS={'s':MAIN,'r':REL}
MAX_FILE=5_000_000


def column(index):
    out='';index+=1
    while index:index,rem=divmod(index-1,26);out=chr(65+rem)+out
    return out


def xlsx_bytes(headers,rows):
    def cell(value,index,row):
        value='' if value is None else str(value)
        value=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',value)
        return f'<c r="{column(index)}{row}" t="inlineStr"'+(' s="1"' if row==1 else '')+'><is><t xml:space="preserve">'+escape(value)+'</t></is></c>'
    data=[]
    for row,values in enumerate([headers,*rows],1):data.append(f'<row r="{row}">'+''.join(cell(v,i,row) for i,v in enumerate(values))+'</row>')
    sheet=f'<worksheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>'+''.join(f'<col min="{i+1}" max="{i+1}" width="{32 if i<5 else 24}" customWidth="1"/>' for i in range(len(headers)))+'</cols><sheetData>'+''.join(data)+f'</sheetData><autoFilter ref="A1:{column(len(headers)-1)}{len(rows)+1}"/></worksheet>'
    files={
      '[Content_Types].xml':'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>',
      '_rels/.rels':f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
      'xl/workbook.xml':f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><sheets><sheet name="Компании" sheetId="1" r:id="rId1"/></sheets></workbook>',
      'xl/_rels/workbook.xml.rels':f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{REL}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="{REL}/styles" Target="styles.xml"/></Relationships>',
      'xl/styles.xml':f'<styleSheet xmlns="{MAIN}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF126B5A"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="49" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
      'xl/worksheets/sheet1.xml':sheet,
    }
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in files.items():z.writestr(name,'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+data)
    return output.getvalue()


def read_xlsx(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_FILE:raise ValueError('XLSX должен быть не больше 5 МБ')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist();names=[i.filename for i in infos]
            if len(infos)>100 or len(set(names))!=len(names) or sum(i.file_size for i in infos)>20_000_000:raise ValueError('Слишком большой или повторяющийся состав XLSX')
            if any(i.flag_bits&1 or i.file_size>15_000_000 or '\\' in i.filename or i.filename.startswith('/') or '..' in i.filename.split('/') for i in infos):raise ValueError('Неподдерживаемая структура XLSX')
            if any('vbaproject' in n.lower() or 'externallinks/' in n.lower() or n.lower().endswith(('.bin','.exe')) for n in names):raise ValueError('Макросы и внешние связи XLSX не поддерживаются')
            def xml(name):
                content=z.read(name)
                if b'\0' in content or b'<!DOCTYPE' in content.upper() or b'<!ENTITY' in content.upper():raise ValueError('DTD/ENTITY и не-UTF8 XML не поддерживаются')
                root=ET.fromstring(content)
                if sum(1 for _ in root.iter())>350000:raise ValueError('Слишком сложный лист XLSX')
                return root
            wb=xml('xl/workbook.xml');sheets=wb.findall('s:sheets/s:sheet',NS)
            if not sheets:raise ValueError('В XLSX нет листа компаний')
            relations=xml('xl/_rels/workbook.xml.rels')
            if any(r.get('TargetMode')=='External' for r in relations):raise ValueError('Внешние связи XLSX не поддерживаются')
            rid=sheets[0].get('{'+REL+'}id');relation=next((r for r in relations if r.get('Id')==rid),None)
            if relation is None or not relation.get('Type','').endswith('/worksheet'):raise ValueError('Первый лист не является таблицей')
            target=relation.get('Target','')
            if '..' in target.split('/') or '\\' in target:raise ValueError('Неподдерживаемый путь листа')
            target=target.lstrip('/') if target.startswith('/') else posixpath.join('xl',target)
            if not target.startswith('xl/'):raise ValueError('Неподдерживаемый путь листа')
            strings=[]
            if 'xl/sharedStrings.xml' in names:
                for item in xml('xl/sharedStrings.xml').findall('s:si',NS):strings.append(''.join(t.text or '' for t in item.iter('{'+MAIN+'}t')))
                if len(strings)>50000:raise ValueError('Слишком много строк в словаре XLSX')
            rows=[]
            for row in xml(target).findall('s:sheetData/s:row',NS):
                values={}
                for cell in row.findall('s:c',NS):
                    if cell.find('s:f',NS) is not None:raise ValueError('Лист содержит формулы. Сохраните таблицу как значения перед импортом.')
                    ref=cell.get('r','');match=re.fullmatch(r'([A-Z]{1,3})([1-9][0-9]{0,6})',ref)
                    if not match:raise ValueError('Не прочитан адрес ячейки XLSX')
                    index=0
                    for ch in match[1]:index=index*26+ord(ch)-64
                    if index>60 or index in values:raise ValueError('В таблице допустимо до 60 уникальных колонок')
                    kind=cell.get('t','n');value=cell.findtext('s:v','',NS)
                    if kind=='inlineStr':value=''.join(t.text or '' for t in cell.findall('s:is//s:t',NS))
                    elif kind=='s':
                        if not value.isdigit() or not 0<=int(value)<len(strings):raise ValueError('Не прочитана строка XLSX')
                        value=strings[int(value)]
                    elif kind not in ('n','b','str','d'):raise ValueError('Неподдерживаемая ячейка XLSX')
                    if len(value)>8000:raise ValueError('Ячейка таблицы превышает 8000 символов')
                    values[index]=value
                if any(v.strip() for v in values.values()):rows.append([values.get(i,'') for i in range(1,max(values,default=0)+1)])
                if len(rows)>5001:raise ValueError('Допустимо до 5000 компаний в одной таблице')
            if len(rows)<2:raise ValueError('Нужны заголовки и хотя бы одна компания')
            headers=[v.strip().lstrip('\ufeff') for v in rows[0]]
            if not all(headers) or len(set(headers))!=len(headers):raise ValueError('Колонки должны иметь непустые уникальные заголовки')
            if any(len(row)>len(headers) for row in rows[1:]):raise ValueError('В строке больше ячеек, чем заголовков')
            return [dict(zip(headers,row+['']*(len(headers)-len(row)))) for row in rows[1:]]
    except (zipfile.BadZipFile,KeyError,ET.ParseError,UnicodeError,RuntimeError,OSError,EOFError,NotImplementedError,zlib.error) as e:raise ValueError('XLSX повреждён или имеет неподдерживаемую структуру') from e


def decode_xlsx(value):
    if not isinstance(value,str) or not 1<=len(value)<=6_700_000:raise ValueError('Выберите XLSX до 5 МБ')
    try:raw=base64.b64decode(value,validate=True)
    except (ValueError,binascii.Error) as e:raise ValueError('Не удалось прочитать файл XLSX') from e
    return read_xlsx(raw)
