"""去程高速的风、推定视程两条规则：加不加旭川鷹栖IC 格点（2026-11-29，在 GitHub Actions 上跑，要取 Open-Meteo）。

和网站的算法一致（site/src/engine.js）：
- 只看去程时段 09、10、11 时三个整点（hoursOf 取 [09:00, 11:00]）；
- 推定视程：visOf(风, 气温 ≤1 ℃ 时的每小时降水, 气温, 地上有没有新雪)，不到 200 m 记“视程<200”（网站上有气象厅信号时判红，没有判橙），
  不到 500 m 记“视程<500”（橙）；
- 风＋雪：估算降雪（降雪量和“气温 ≤2 ℃ 时降水×0.7”取大的）每小时 0.1 cm 以上，并且平均风 8 m/s 以上（橙）。
数值用前一天那一轮 MSM（previous_day1）。标签按 NEXCO 东日本北海道支社 X 帖子的时刻逐段算：去程 09–11 时札幌IC→旭川鷹栖IC 北行有没有封，
只用 data/labels.csv 里“逐日核对”为“是”的日子。现行格点：岩見沢、砂川与滝川之间、深川；候选：旭川鷹栖IC。
输出：data/backtest/wind_points.md
"""
import csv, datetime as dt, json, math, pathlib, sys, time, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'scripts' / 'labels'))
import backtest_return_window as R   # noqa: E402
import x_labels as XL                # noqa: E402

PTS = {'A2 岩見沢': (43.20, 141.76), 'A3 砂川・滝川': (43.53, 141.91), 'A4 深川': (43.72, 142.05), 'E6 旭川鷹栖IC': (43.802, 142.325)}
SEASONS = [(dt.date(2025, 11, 1), dt.date(2026, 3, 31)), (dt.date(2026, 11, 1), dt.date(2026, 11, 25))]
VARS = ['wind_speed_10m', 'precipitation', 'temperature_2m', 'snowfall', 'rain']


def fetch(a, b):
    q = {'latitude': ','.join(str(v[0]) for v in PTS.values()), 'longitude': ','.join(str(v[1]) for v in PTS.values()),
         'models': 'jma_msm', 'hourly': ','.join(v + '_previous_day1' for v in VARS), 'wind_speed_unit': 'ms',
         'start_date': a.isoformat(), 'end_date': b.isoformat(), 'timezone': 'Asia/Tokyo',
         'elevation': ','.join('nan' for _ in PTS), 'cell_selection': 'land'}
    url = 'https://previous-runs-api.open-meteo.com/v1/forecast?' + urllib.parse.urlencode(q, safe=',/')
    last = None
    for k in range(5):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                j = json.loads(r.read())
            return j if isinstance(j, list) else [j]
        except Exception as e:
            last = e
            time.sleep(10 * (k + 1))
    raise RuntimeError(f'previous-runs-api 取不到：{last}')


def vis_of(V, P, T, fresh):   # 与 engine.js visOf 相同
    N = (P or 0) * 0.2778 / 1.2
    if T <= 0 and fresh and V > 0:
        N += 18 * math.pow(8, -0.35 / (0.4 * 0.036 * V))
    Mf = max(N * 0.81 * V, 1e-6)
    return math.pow(10, 2.85 - 0.773 * math.log10(Mf))


def main():
    series = {n: {} for n in PTS}
    for a, b in SEASONS:
        for name, j in zip(PTS, fetch(a, b)):
            h = j['hourly']
            for i, t in enumerate(h['time']):
                series[name][dt.datetime.fromisoformat(t)] = {v: h[v + '_previous_day1'][i] for v in VARS}
    # 逐点算“新雪”标记（与 engine.js freshFlags 相同）
    sig = {n: {} for n in PTS}
    for n, s in series.items():
        fresh = False
        for t in sorted(s):
            x = s[t]; T, P, Rn, S, W = x['temperature_2m'], x['precipitation'], x['rain'], x['snowfall'], x['wind_speed_10m']
            if T is None:
                continue
            if (Rn is not None and Rn >= 0.2 and T > 0) or T > 1:
                fresh = False
            if T <= 0 and ((S is not None and S >= 0.2) or (P is not None and P >= 0.3)):
                fresh = True
            if t.hour in (9, 10, 11) and W is not None and P is not None:
                Q = max(S or 0, P * 0.7 if T <= 2 else 0)
                v = vis_of(W, P if T <= 1 else 0, T, fresh and T <= 0)
                d = sig[n].setdefault(t.date(), {'vis': 1e9, 'wo': False})
                d['vis'] = min(d['vis'], v)
                d['wo'] = d['wo'] or (Q >= 0.1 and W >= 8)
    days, warn, spans = XL.simulate(*XL.load(), with_spans=True)
    out_t = XL.TRIP[0]
    checked = []
    with open(ROOT / 'data' / 'labels.csv', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if r['逐日核对'] == '是' and any(a <= dt.date.fromisoformat(r['日期']) <= b for a, b in SEASONS):
                checked.append(dt.date.fromisoformat(r['日期']))
    lab = {d: R.slot_hit(spans, d, out_t) for d in checked}
    n_closed = sum(lab.values())
    L = ['# 去程高速的风、推定视程：加不加旭川鷹栖IC 格点\n',
         f'生成：{dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")} JST；脚本 scripts/backtest_wind_points.py。\n',
         f'逐日核对过的 {len(checked)} 天里，去程 09–11 时（札幌IC→旭川鷹栖IC 北行）封着的 {n_closed} 天。数值是前一天那一轮 MSM，只看 09、10、11 时。'
         '网站上推定视程不到 200 m 要气象厅同时有信号才判红，这里没有气象厅的历史数据，所以“视程<200”只是红的上限。\n',
         '| 格点 | 信号 | 亮的天数 | 其中去程真封 | 亮了没封 | 封了没亮 |', '|---|---|---|---|---|---|']
    sets = (('现行 3 个（岩見沢、砂川・滝川、深川）', ['A2 岩見沢', 'A3 砂川・滝川', 'A4 深川']),
            ('加旭川鷹栖IC（4 个）', ['A2 岩見沢', 'A3 砂川・滝川', 'A4 深川', 'E6 旭川鷹栖IC']))
    tests = (('视程<200', lambda x: x['vis'] < 200), ('视程<500 或 风≥8 并有雪（橙以上）', lambda x: x['vis'] < 500 or x['wo']))
    fired_by = {}
    for sname, names in sets:
        for tname, fn in tests:
            fired = {d for d in checked if any(d in sig[n] and fn(sig[n][d]) for n in names)}
            fired_by[(sname, tname)] = fired
            hit = sum(1 for d in fired if lab[d])
            L.append(f'| {sname} | {tname} | {len(fired)} | {hit} | {len(fired) - hit} | {n_closed - hit} |')
    L.append('')
    for tname, _ in tests:
        a, b = fired_by[(sets[0][0], tname)], fired_by[(sets[1][0], tname)]
        extra = sorted(b - a)
        L.append(f'“{tname}”加了旭川鷹栖IC 才亮的日子：' + ('、'.join(f'{d}（去程{"封" if lab[d] else "没封"}）' for d in extra) or '无'))
    L.append('')
    (ROOT / 'data' / 'backtest' / 'wind_points.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
