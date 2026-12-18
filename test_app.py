import unittest, io, json, base64, csv, sys
from xml.etree import ElementTree
from zipfile import ZipFile
from pathlib import Path
from unittest.mock import Mock
from app import Handler

def request(body, path="/calculate"):
    conn = Mock()
    conn.makefile.return_value = io.BytesIO(b'POST '+path.encode()+b' HTTP/1.0\r\nX-SMS: 1\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body)
    Handler(conn, ('127.0.0.1',1), None)
    response = b''.join(call.args[0] for call in conn.sendall.call_args_list)
    headers, value = response.split(b'\r\n\r\n',1)
    return int(headers.split()[1]),json.loads(value)

class Tests(unittest.TestCase):
    def test_routes(self):
        for path, expected in [('/', b'200'), ('/apps/analyzatorsms', b'308'),
                               ('/apps/analyzatorsms/?v=1', b'200'),
                               ('/apps/analyzatorsms/health', b'200'),
                               ('/health', b'200'), ('/apps/other/', b'404')]:
            conn = Mock()
            conn.makefile.return_value = io.BytesIO(
                f'GET {path} HTTP/1.1\r\nHost: localhost\r\n\r\n'.encode())
            Handler(conn, ('127.0.0.1',1), None)
            raw = b''.join(call.args[0] for call in conn.sendall.call_args_list)
            self.assertEqual(raw.split()[1], expected)
            if expected == b'308':
                self.assertIn(b'Location: /apps/analyzatorsms/', raw)
            elif path.endswith('health'):
                self.assertIn(b'redsms-local', raw)
            elif expected == b'200':
                self.assertIn(b"fetch('./calculate'", raw)

    def test_invalid(self):
        self.assertEqual(request(b'invalid')[0],400)

    def test_csv(self):
        f = io.StringIO()
        w = csv.writer(f,delimiter=';')
        row = ['']*18
        for i,k in zip([0,3,5,7,8,11],['Тип','Номер','Оператор','Текст сообщения','Дата создания','Статус']):
            row[i]=k
        w.writerow(row)
        row[0],row[5],row[8],row[11]='sms','билайн','2026-01-01 10:00:00','smsc_success'
        for n in (1,2,3,5,6,10,11,20,21):
            for j in range(n):
                row[7]=f'текст;"{j}"'
                for prefix in ('8','+7',''):
                    row[3]=prefix+f'9000{n:06}'
                    w.writerow(row)
        code,d=request(f.getvalue().encode('cp1251'))
        self.assertEqual(code,200)
        status, prefixed = request(f.getvalue().encode('cp1251'), '/apps/analyzatorsms/calculate')
        self.assertEqual(status, 200)
        self.assertEqual(prefixed['operators'], d['operators'])
        self.assertEqual([x[1] for x in d['operators'][0]['bins']],[1,1,2,2,2,1])
        self.assertEqual(d['operators'][1]['sms'],0)
        self.assertEqual(d['duplicates'],2*d['sms'])
        with ZipFile(io.BytesIO(base64.b64decode(d['excel']))) as z:
            for name in z.namelist():
                ElementTree.fromstring(z.read(name))
            self.assertIn('Нет данных по оператору',z.read('xl/worksheets/sheet1.xml').decode())

if __name__=='__main__':
    unittest.main()
