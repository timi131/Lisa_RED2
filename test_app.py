import unittest, io, json, base64, csv, sys
from xml.etree import ElementTree
from zipfile import ZipFile
from pathlib import Path
from unittest.mock import Mock
from app import Handler

def request(body):
    conn = Mock()
    conn.makefile.return_value = io.BytesIO(b'POST /calculate HTTP/1.0\r\nX-SMS: 1\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body)
    Handler(conn, ('127.0.0.1',1), None)
    response = b''.join(call.args[0] for call in conn.sendall.call_args_list)
    headers, value = response.split(b'\r\n\r\n',1)
    return int(headers.split()[1]),json.loads(value)

class Tests(unittest.TestCase):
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
        self.assertEqual([x[1] for x in d['operators'][0]['bins']],[1,1,2,2,2,1])
        self.assertEqual(d['operators'][1]['sms'],0)
        self.assertEqual(d['duplicates'],2*d['sms'])
        with ZipFile(io.BytesIO(base64.b64decode(d['excel']))) as z:
            for name in z.namelist():
                ElementTree.fromstring(z.read(name))
            self.assertIn('Нет данных по оператору',z.read('xl/worksheets/sheet1.xml').decode())

if __name__=='__main__':
    unittest.main()
