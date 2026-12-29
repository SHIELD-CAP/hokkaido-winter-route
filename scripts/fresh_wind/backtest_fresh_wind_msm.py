#!/usr/bin/env python3
"""“新雪×风”规则的预报口径回测（道央道 札幌IC—旭川鷹栖IC，一日游去程 09–11、回程 19–20）。
要连 previous-runs-api.open-meteo.com（由 .github/workflows/backtest-fresh-wind.yml 在 GitHub Actions 上跑）。

用法：
  1) 逐时实测在 data/obs/etrn/（由 scripts/fresh_wind/fetch_etrn.py 生成，约 3 分钟）；
  2) python3 scripts/fresh_wind/backtest_fresh_wind_msm.py > data/backtest/fresh_wind_msm.md
     取 MSM 并回测；MSM 存到 data/backtest/msm_prev_day1_north_wind.json.gz（可用环境变量 FRESH_WIND_MSM_CACHE 换地方），再跑不重取。

口径：
- MSM 用“提前一天那一轮”（_previous_day1）：逐时降水、气温、10 m 风速，取各分区的格点（见 ZPT，和网站的取样点相同，另加旭川鷹栖IC）。
- 新雪（24 小时，到时段结束为止）两种算法：
    纯 MSM：气温 ≤0.5 ℃ 的小时的降水相加（mm，按 1 mm≈1 cm 和门槛比）；
    实测＋MSM：发布时刻之前用测站实测降雪（cm），之后用 MSM 冷降水（mm）。发布时刻取前一晚 21 时、当天 07 时两种。
- 风：时段内整点的 MSM 风速最大值（去程 9、10、11 时；回程 19、20 时）。气温：时段内 MSM 最低气温 ≤0 ℃。
- 新雪和风要在同一个分区同时达到。标签：时段内该方向有天气类封闭在生效（和 data/labels.csv 一致）。
- 气象厅危险度时间序列的风没有历史存档，回测不了；12 月的对照见 dec_zone.py。
"""
import datetime as dt, gzip, json, os, sys, time, urllib.parse, urllib.request
import lib, feat, windows as W
H = lib.H
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.environ.get('FRESH_WIND_MSM_CACHE') or os.path.join(lib.REPO, 'data', 'backtest', 'msm_prev_day1_north_wind.json.gz')
PTS = {'A1': (43.06, 141.35), 'A2': (43.20, 141.76), 'A3': (43.53, 141.91), 'A4': (43.72, 142.05), 'E1': (43.107, 141.598), 'E2': (43.142, 141.681),
       'E3': (43.243, 141.827), 'E4': (43.334, 141.890), 'E5': (43.450, 141.915), 'E6': (43.802, 142.325)}
ZPT = {lib.A_ZONES[0]: ['E1'], lib.A_ZONES[1]: ['E2', 'A2', 'E3'], lib.A_ZONES[2]: ['E4'], lib.A_ZONES[3]: ['E5', 'A3'], lib.A_ZONES[4]: ['A4', 'E6']}
VARS = ['wind_speed_10m', 'precipitation', 'temperature_2m']
def fetch(a, b):
    q = {'latitude': ','.join(str(v[0]) for v in PTS.values()), 'longitude': ','.join(str(v[1]) for v in PTS.values()), 'models': 'jma_msm',
         'hourly': ','.join(v + '_previous_day1' for v in VARS), 'wind_speed_unit': 'ms', 'start_date': a.isoformat(), 'end_date': b.isoformat(),
         'timezone': 'Asia/Tokyo', 'elevation': ','.join('nan' for _ in PTS), 'cell_selection': 'land'}
    url = 'https://previous-runs-api.open-meteo.com/v1/forecast?' + urllib.parse.urlencode(q, safe=',/')
    last = None
    for k in range(5):
        try:
            with urllib.request.urlopen(url, timeout=120) as r: j = json.loads(r.read())
            return j if isinstance(j, list) else [j]
        except Exception as e:
            last = e; time.sleep(10 * (k + 1))
    raise RuntimeError(f'previous-runs-api 取不到：{last}')
def load_msm():
    """{点: {该小时的时刻: (风, 降水, 气温)}}"""
    if os.path.exists(CACHE): raw = json.load(gzip.open(CACHE, 'rt', encoding='utf-8'))
    else:
        raw = {n: {} for n in PTS}
        for a, b in lib.SEASONS:
            a2 = a - dt.timedelta(days=2)   # 多取两天，开头几天的 24 小时合计才完整
            for name, j in zip(PTS, fetch(a2, b)):
                h = j['hourly']
                for i, t in enumerate(h['time']): raw[name][t] = [h[v + '_previous_day1'][i] for v in VARS]
        with gzip.open(CACHE, 'wt', encoding='utf-8') as f: json.dump(raw, f, separators=(',', ':'))
    return {n: {dt.datetime.fromisoformat(t): tuple(v) for t, v in s.items()} for n, s in raw.items()}
def cold(s, a, b):
    return sum(v[1] for t, v in s.items() if a < t <= b and v[1] is not None and v[2] is not None and v[2] <= 0.5)
def feats(M, seg, d, h0, h1, issue):
    out = {}
    base = dt.datetime.combine(d, dt.time()); t0, t1 = base + h0 * H, base + h1 * H
    for z in W.SEGS[seg]['zones']:
        best = None
        for p in ZPT[z]:
            s = M.get(p) or {}
            ws = [s[t][0] for t in (t0 + k * H for k in range(h1 - h0 + 1)) if t in s and s[t][0] is not None]
            ts = [s[t][2] for t in (t0 + k * H for k in range(h1 - h0 + 1)) if t in s and s[t][2] is not None]
            if not ws or not ts: continue
            fo = max((feat.ssum(st, t1 - 24 * H, min(issue, t1)) or 0) for st in lib.ZONES[z][2]) if issue and issue > t1 - 24 * H else 0
            v = dict(W=max(ws), T=min(ts), P24=cold(s, t1 - 24 * H, t1), MIX=(fo + cold(s, max(issue, t1 - 24 * H), t1)) if issue else None)
            best = v if best is None else dict(W=max(best['W'], v['W']), T=min(best['T'], v['T']), P24=max(best['P24'], v['P24']), MIX=None if v['MIX'] is None else max(best['MIX'], v['MIX']))
        if best: out[z] = best
    return out
def main():
    M = load_msm()
    try:
        import wineval as WE; band = WE.band
    except Exception: band = lambda seg, d: None
    days = list(W.days())
    for seg, nm in (('A|S1', '去程高速 09–11 时'), ('A|S4', '回程高速 19–20 时')):
        h0, h1 = W.SEGS[seg]['slots'][0]
        print(f'\n## {nm}')
        for ver, issue_of in (('纯 MSM（24 小时冷降水 mm）', None), ('前一晚 21 时发布：实测降雪＋MSM', lambda d: dt.datetime.combine(d, dt.time()) - 3 * H),
                              ('当天 07 时发布：实测降雪＋MSM', lambda d: dt.datetime.combine(d, dt.time()) + 7 * H)):
            rows = []
            for d in days:
                f = feats(M, seg, d, h0, h1, issue_of(d) if issue_of else None)
                if not f: continue
                rows.append((d, W.label(seg, d, h0, h1), W.label(seg, d, h0, h1, pad=12), f, band(seg, d)))
            ny = sum(r[1] for r in rows)
            print(f'\n### {ver}：{len(rows)} 天，时段封着 {ny} 天')
            print('| 新雪门槛 | MSM 风门槛 | 亮 | 中 | 空报 | 其中±12小时内封过 | 漏 | 雪带（前一天 MSM）没红的日子里多中 | 多空报 |')
            print('|---|---|---|---|---|---|---|---|---|')
            key = 'P24' if issue_of is None else 'MIX'
            for X in (8, 10, 12, 15, 20):
                for Y in (3, 4, 5, 6, 7):
                    lit = [r for r in rows if any(v['T'] <= 0 and v[key] >= X and v['W'] >= Y for v in r[3].values())]
                    hit = sum(r[1] for r in lit); near = sum(1 for r in lit if not r[1] and r[2])
                    nb = [r for r in lit if r[4] is not None and r[4] != 'red']
                    print(f'| ≥{X} | ≥{Y} | {len(lit)} | {hit} | {len(lit)-hit} | {near} | {ny-hit} | {sum(r[1] for r in nb)} | {sum(1 for r in nb if not r[1])} |')
            if key == 'MIX':
                print('\n门槛 ≥15、风 ≥5 时亮了的日子：' + '、'.join(f"{r[0]}{'（封）' if r[1] else ('（±12h 内封过）' if r[2] else '（没封）')}" for r in rows if any(v['T'] <= 0 and v[key] >= 15 and v['W'] >= 5 for v in r[3].values())))
if __name__ == '__main__':
    main()
