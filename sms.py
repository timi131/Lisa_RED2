"""Python 3.9+. Запуск: python3 sms.py [файл.csv]"""
import csv
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime
from html import escape
from pathlib import Path

GROUPS = {
    'Билайн': [(1,'1 SMS'),(2,'2 SMS'),(5,'3–5 SMS'),(10,'6–10 SMS'),
               (20,'11–20 SMS'),(float('inf'),'21 SMS и более')],
    'МТС': [(5,'1–5 SMS'),(float('inf'),'От 6 SMS')],
    'МегаФон': [(5,'1–5 SMS'),(20,'6–20 SMS'),(float('inf'),'От 21 SMS')]
}

def calculate(path):
    names = {name.casefold():name for name in GROUPS}
    counts = {name:Counter() for name in GROUPS}
    rows = Counter()
    seen = {}
    duplicates = 0
    start, end = datetime.max, datetime.min
    with path.open(encoding='cp1251', newline='') as stream:
        reader = csv.reader(stream, delimiter=';', strict=True)
        header = next(reader, [])
        expected = {0:'Тип',3:'Номер',5:'Оператор',7:'Текст сообщения',
                    8:'Дата создания',11:'Статус'}
        if len(header)!=18 or any(header[i].strip().lower()!=s.lower() for i,s in expected.items()):
            raise ValueError('Проверьте заголовок, кодировку Windows-1251 и разделитель «;».')
        for row in reader:
            if not row:
                continue
            if len(row)!=18:
                raise ValueError(f'Строка {reader.line_num}: ожидалось 18 полей.')
            try:
                date = datetime.fromisoformat(row[8].strip())
            except ValueError:
                raise ValueError(f'Строка {reader.line_num}: нужна дата ГГГГ-ММ-ДД ЧЧ:ММ:СС.')
            start, end = min(start,date), max(end,date)
            name = names.get(row[5].strip().casefold())
            if not name or row[0]!='sms' or row[11]!='smsc_success':
                continue
            phone = re.sub(r'\D','',row[3])
            if not phone:
                raise ValueError(f'Строка {reader.line_num}: отсутствует номер.')
            if len(phone)==10:
                phone = '7'+phone
            elif len(phone)==11 and phone.startswith('8'):
                phone = '7'+phone[1:]
            key = phone,row[8],row[7]
            if key in seen:
                if seen[key]!=name:
                    raise ValueError(f'Строка {reader.line_num}: у дубля разные операторы.')
                duplicates += 1
                continue
            seen[key] = name
            rows[name] += 1
            counts[name][phone] += 1
    tables = {}
    for name, numbers in counts.items():
        groups = GROUPS[name]
        bins = Counter(next(label for limit,label in groups if n<=limit)
                       for n in numbers.values())
        if sum(bins.values())!=len(numbers) or sum(numbers.values())!=rows[name]:
            raise RuntimeError('Не сошлись итоги по оператору '+name)
        tables[name] = [(label,bins[label]) for _,label in groups
                        if label!='21 SMS и более' or bins[label]]
    period = f'{start} — {end}' if start<=end else 'нет записей'
    return period, duplicates, rows, counts, tables

def fmt(n):
    return f'{n:,}'.replace(',', ' ')

def report(path):
    period, duplicates, rows, counts, tables = calculate(path)
    total = len(set().union(*counts.values()))
    page = """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Отчёт по SMS</title><style>
body{font:16px/1.5 system-ui;color:#192239;background:#f4f6fa;margin:4% auto;max-width:860px;padding:0 16px}
section{background:white;border-radius:16px;padding:18px 24px;margin:16px 0;break-inside:avoid}
h2{margin:0}table{border-collapse:collapse;width:100%}td,th{padding:7px 0;text-align:left;border-bottom:1px solid #e8ebf0}
td:last-child,th:last-child{text-align:right}tr:last-child{font-weight:bold}b{color:#c52039}
button{float:right;border:0;border-radius:9px;padding:10px;background:#c52039;color:white;cursor:pointer}
@media print{button{display:none}body{font-size:12px;margin:0}section{padding:5px;margin:6px}td,th{padding:3px}}
</style><button onclick="window.print()">Печать / PDF</button><h1>Абоненты по частоте SMS</h1>"""
    page += f'{escape(path.name)}<br>Период создания сообщений · {period}'
    for name, entries in tables.items():
        page += f'<section><h2>{name}</h2>'
        if not rows[name]:
            page += 'Нет данных по оператору</section>'
            continue
        page += f'<b>{fmt(rows[name])} SMS</b><table><tr><th>SMS на абонента</th><th>Уникальных абонентов</th></tr>'
        for label,n in entries+[('Всего',len(counts[name]))]:
            page += f'<tr><td>{label}</td><td>{fmt(n)}</td></tr>'
        page += '</table></section>'
    page += f'<h2>Итого · {fmt(total)} уникальных абонентов · {fmt(sum(rows.values()))} SMS</h2>'
    page += f"""<p>Проверены суммы по интервалам и число SMS по каждому оператору.
Удалено дублей по номеру, дате создания и тексту сообщения — {fmt(duplicates)}.</p>
<p>Учтены записи sms со статусом smsc_success. Каждое сообщение учитывается один раз независимо от числа сегментов.
Фактическая доставка абоненту не проверялась. В общем итоге номер учитывается один раз среди всех операторов.</p></html>"""
    return page

def main():
    if len(sys.argv)>1:
        path = Path(sys.argv[1]).resolve()
    else:
        selected = subprocess.run(['osascript','-e',
            'POSIX path of (choose file with prompt "Выберите CSV с детализацией SMS")'],
            capture_output=True,text=True)
        if selected.returncode:
            if '-128' in selected.stderr:
                return
            raise OSError(selected.stderr)
        path = Path(selected.stdout.rstrip('\n'))
    page = report(path)
    out = path.with_name(path.stem+'-SMS-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.html')
    with out.open('x',encoding='utf-8') as stream:
        stream.write(page)
    print(out)
    if len(sys.argv)==1:
        subprocess.run(['open',str(out)],check=True)

if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,csv.Error,RuntimeError) as error:
        sys.exit(f'Ошибка: {error}')
