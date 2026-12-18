import base64
import io
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
from sms import calculate, Path, csv

ROOT = Path(__file__).resolve().parent
LIMIT = 64 * 1024**2

def workbook(data):
    # All labels are fixed, dates are parsed, no user text is exported.
    rows = [['REDSMS', 'Абоненты по частоте SMS'], ['Период', data['period']],
            ['Абоненты', data['total']], ['SMS', data['sms']], ['Дубли', data['duplicates']]]
    for op in data['operators']:
        rows += [[], [op['name'], 'Абоненты', 'SMS']]
        if op['sms']:
            rows.extend(op['bins'])
            rows.append(['Всего', op['total'], op['sms']])
        else:
            rows.append(['Нет данных по оператору'])
    sheet = []
    for i, row in enumerate(rows, 1):
        cells = []
        for col, value in zip('ABC', row):
            ref = f'{col}{i}'
            if isinstance(value, int):
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{value}</t></is></c>')
        sheet.append(f'<row r="{i}">'+''.join(cells)+'</row>')
    out = io.BytesIO()
    ns = 'http://schemas.openxmlformats.org/'
    rel = ns+'officeDocument/2006/relationships'
    main = ns+'spreadsheetml/2006/main'
    def link(kind, target):
        return f'<Relationships xmlns="{ns}package/2006/relationships"><Relationship Id="rId1" Type="{rel}/{kind}" Target="{target}"/></Relationships>'
    with ZipFile(out, 'w', ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', f"""<Types xmlns="{ns}package/2006/content-types">
        <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
        <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
        <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>""")
        z.writestr('_rels/.rels', link('officeDocument','xl/workbook.xml'))
        z.writestr('xl/_rels/workbook.xml.rels', link('worksheet','worksheets/sheet1.xml'))
        z.writestr('xl/workbook.xml', f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets><sheet name="SMS" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr('xl/worksheets/sheet1.xml', f'<worksheet xmlns="{main}"><cols><col min="1" max="1" width="32" customWidth="1"/><col min="2" max="2" width="48" customWidth="1"/><col min="3" max="3" width="16" customWidth="1"/></cols><sheetData>'+''.join(sheet)+'</sheetData></worksheet>')
    return base64.b64encode(out.getvalue()).decode()

def analyze(path):
    period, duplicates, rows, counts, tables = calculate(path)
    data = dict(period=period, duplicates=duplicates, sms=sum(rows.values()),
                total=len(set().union(*counts.values())),
                operators=[dict(name=k, total=len(counts[k]), sms=rows[k], bins=v)
                           for k,v in tables.items()])
    data['excel'] = workbook(data)
    return data

PREFIX = '/apps/analyzatorsms'

class Handler(BaseHTTPRequestHandler):
    def route(self):
        path = self.path.partition('?')[0]
        if path.startswith(PREFIX + '/'):
            return path[len(PREFIX):]
        return path

    def reply(self, status, data):
        html = isinstance(data, bytes)
        body = data if html else json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', ('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.route()
        if path == PREFIX:
            self.send_response(308)
            self.send_header('Location', PREFIX + '/')
            self.end_headers()
        elif path == '/':
            self.reply(200, (ROOT/'index.html').read_bytes())
        elif path == '/health':
            self.reply(200, {'service':'redsms-local'})
        else:
            self.reply(404, {})

    def do_POST(self):
        if self.route() != '/calculate' or self.headers.get('X-SMS') != '1':
            return self.reply(403, {})
        try:
            size = int(self.headers.get('Content-Length','0'))
            if not 0 < size <= LIMIT:
                return self.reply(413, {'error':'Выберите непустой CSV до 64 МБ.'})
            with TemporaryDirectory() as folder:
                path = Path(folder)/'input.csv'
                with path.open('wb') as f:
                    while size:
                        chunk = self.rfile.read(min(size, 262144))
                        if not chunk:
                            raise ValueError('Загрузка прервалась.')
                        f.write(chunk)
                        size -= len(chunk)
                result = analyze(path)
        except (ValueError, RuntimeError, csv.Error) as exc:
            return self.reply(400, {'error':str(exc)})
        except OSError:
            return self.reply(500, {'error':'Не удалось обработать файл. Проверьте свободное место.'})
        self.reply(200, result)

if __name__ == '__main__':
    HTTPServer((os.getenv('SMS_HOST','127.0.0.1'), int(os.getenv('SMS_PORT','8080'))), Handler).serve_forever()
