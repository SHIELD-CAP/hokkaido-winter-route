#!/usr/bin/env python3
"""取气象厅“過去の気象データ検索”的逐时值（气象台站 hourly_s1、AMeDAS hourly_a1），每站一个 CSV。带磁盘缓存，可重复跑。
用法：python3 scripts/fresh_wind/fetch_etrn.py [站名…]
输出在 data/obs/etrn/站名.csv；原始页面缓存在 ETRN_RAW（默认 /tmp/hwr_etrn_raw，不进仓库）。"""
import csv, datetime, html, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get('HWR_REPO') or os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(REPO, 'data', 'obs', 'etrn'); os.makedirs(OUT, exist_ok=True)
RAW = os.environ.get('ETRN_RAW') or '/tmp/hwr_etrn_raw'; os.makedirs(RAW, exist_ok=True)
ST = {  # 名: (prec, block, 类型)
 '札幌': (14, '47412', 's'), '岩見沢': (15, '47413', 's'), '旭川': (12, '47407', 's'), '小樽': (16, '47411', 's'),
 '新篠津': (14, '0030', 'a'), '江別': (14, '1507', 'a'), '石狩': (14, '1085', 'a'), '山口': (14, '0031', 'a'),
 '恵庭島松': (14, '0035', 'a'), '千歳': (14, '1459', 'a'), '美唄': (15, '0044', 'a'), '滝川': (15, '0041', 'a'),
 '深川': (15, '0039', 'a'), '月形': (15, '0999', 'a'), '長沼': (15, '0047', 'a'),
}
RANGES = [('2025-11-01', '2026-03-31'), ('2026-11-01', '2026-12-29')]   # 和 lib.SEASONS 一致
def num(s):
    s = s.replace(')', '').replace(']', '').strip()
    if s == '--': return 0.0
    try: return float(s)
    except ValueError: return None
def page(name, d):
    prec, block, k = ST[name]
    fn = os.path.join(RAW, f'{name}_{d.isoformat()}.html')
    today = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)).date()   # 日本时间的今天；最近两天的页面不用缓存
    if os.path.exists(fn) and os.path.getsize(fn) > 5000 and d < today - datetime.timedelta(days=1):
        return open(fn, encoding='utf-8', errors='ignore').read()
    url = f'https://www.data.jma.go.jp/stats/etrn/view/hourly_{k}1.php?prec_no={prec}&block_no={block}&year={d.year}&month={d.month}&day={d.day}&view='
    for i in range(4):
        try:
            t = urllib.request.urlopen(url, timeout=40).read().decode('utf-8', 'ignore')
            if 'class="mtx"' in t:
                open(fn, 'w', encoding='utf-8').write(t); return t
        except Exception as e:
            pass
        time.sleep(2 + 3 * i)
    print('FAIL', name, d, file=sys.stderr); return ''
def rows(name, d):
    t = page(name, d); k = ST[name][2]; out = []
    for r in re.findall(r'<tr class="mtx"[^>]*>(.*?)</tr>', t, re.S):
        c = [html.unescape(re.sub(r'<[^>]+>', '', x)).strip() for x in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', r, re.S)]
        if not c or not c[0].isdigit(): continue
        if k == 's' and len(c) == 17:   # 時 気圧 気圧 降水 気温 露点 蒸気圧 湿度 風速 風向 日照 日射 降雪 積雪 天気 雲量 視程
            out.append([d.isoformat(), int(c[0]), num(c[3]), num(c[4]), num(c[8]), c[9], num(c[12]), num(c[13]), num(c[16]), num(c[7])])
        elif k == 'a' and len(c) == 11:  # 時 降水 気温 露点 蒸気圧 湿度 風速 風向 日照 降雪 積雪
            out.append([d.isoformat(), int(c[0]), num(c[1]), num(c[2]), num(c[6]), c[7], num(c[9]), num(c[10]), None, num(c[5])])
    return out
def station(name):
    days = []
    for a, b in RANGES:
        d, e = datetime.date.fromisoformat(a), datetime.date.fromisoformat(b)
        while d <= e: days.append(d); d += datetime.timedelta(days=1)
    with ThreadPoolExecutor(3) as ex: res = list(ex.map(lambda d: rows(name, d), days))
    with open(os.path.join(OUT, name + '.csv'), 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\n'); w.writerow(['date', 'hour', 'prec', 'temp', 'wind', 'dir', 'snow', 'depth', 'vis', 'rh'])
        for rr in res: w.writerows(['' if v is None else v for v in r] for r in rr)
    print(name, sum(len(r) for r in res), flush=True)
if __name__ == '__main__':
    names = sys.argv[1:] or list(ST)
    with ThreadPoolExecutor(2) as ex: list(ex.map(station, names))
