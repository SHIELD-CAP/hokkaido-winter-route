#!/usr/bin/env python3
"""回程高速第 4～6 天雪带（R8f、O9f）只看三笠 IC 以南 5 个点，回测数是多少（2026-12-27 M 定：回程只走三笠—札幌，先上线再观察）。

原来去程、回程都取沿线 9 个点（札幌到深川）里最多的一点；回程不经过美呗、奈井江砂川、砂川泷川、深川，那里的雪不该让回程变红。
口径和网站一样：目标日 01–24 时、气温 ≤0.5 ℃ 那几个小时的降水合计，取几个点里最多的一点；两家全球模式
（ecmwf_ifs025、jma_gsm，previous_day3/4/5）都过红线（ECMWF >4.8、GSM >4.2 mm）算“红”，都过橙线（>3.6、>3.3 mm）而不到红算“橙”。
标签是 data/labels.csv 逐日核对过的日子：当天一日游高速段任一段封过、去程 09–11 时封过、回程 19–20 时封过。
同时算 9 个点的版本，核对能不能重现网站依据里写的数（31、21、8、6 等）。样本内、门槛没有为回程调。
用法：在 GitHub Actions 里跑（要连 previous-runs-api.open-meteo.com）。结果：data/backtest/lead3to5_return5.md、.json
"""
import csv, datetime as dt, json, pathlib, sys, time, urllib.error, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
PTS = [('A1', 43.06, 141.35), ('A2', 43.20, 141.76), ('A3', 43.53, 141.91), ('A4', 43.72, 142.05),
       ('E1', 43.107, 141.598), ('E2', 43.142, 141.681), ('E3', 43.243, 141.827), ('E4', 43.334, 141.890), ('E5', 43.450, 141.915)]
SETS = {'9 个点（札幌到深川，现在去程用的）': ['A1', 'A2', 'A3', 'A4', 'E1', 'E2', 'E3', 'E4', 'E5'],
        '5 个点（三笠 IC 以南，改后回程用的）': ['A1', 'A2', 'E1', 'E2', 'E3']}
MODELS = ['ecmwf_ifs025', 'jma_gsm']
LEADS = [3, 4, 5]
RED = {'ecmwf_ifs025': 4.8, 'jma_gsm': 4.2}
ORG = {'ecmwf_ifs025': 3.6, 'jma_gsm': 3.3}


def labels():
    out = {}
    with open(ROOT / 'data' / 'labels.csv', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if r['逐日核对'] == '是':
                out[r['日期']] = (r['一日游高速段封路'] == '是', r['去程时段封路'] == '是', r['回程时段封路'] == '是')
    return out


def month_ranges(days):
    by = {}
    for d in days:
        by.setdefault(d[:7], []).append(d)
    return [(min(v), max(v)) for _, v in sorted(by.items())]


def fetch(model, a, b):
    hourly = ','.join(f'{v}_previous_day{n}' for n in LEADS for v in ('precipitation', 'temperature_2m'))
    b2 = (dt.date.fromisoformat(b) + dt.timedelta(days=1)).isoformat()
    q = {'latitude': ','.join(str(p[1]) for p in PTS), 'longitude': ','.join(str(p[2]) for p in PTS),
         'hourly': hourly, 'models': model, 'start_date': a, 'end_date': b2, 'timezone': 'Asia/Tokyo'}
    url = 'https://previous-runs-api.open-meteo.com/v1/forecast?' + urllib.parse.urlencode(q, safe=',')
    last = None
    for i in range(4):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                j = json.load(r)
                return j if isinstance(j, list) else [j]
        except urllib.error.HTTPError as e:
            last = f'HTTP {e.code} {e.read().decode()[:200]}'
            if e.code != 429 and e.code < 500:
                break
        except Exception as e:  # noqa: BLE001
            last = str(e)
        time.sleep(20 * 2 ** i)
    raise RuntimeError(f'{model} {a}–{b} 取不到：{last}')


def main():
    lab = labels()
    days = sorted(lab)
    series = {m: {L: [dict() for _ in PTS] for L in LEADS} for m in MODELS}
    for m in MODELS:
        for a, b in month_ranges(days):
            for pi, loc in enumerate(fetch(m, a, b)):
                h = loc['hourly']
                for L in LEADS:
                    for t, p, tt in zip(h['time'], h[f'precipitation_previous_day{L}'], h[f'temperature_2m_previous_day{L}']):
                        series[m][L][pi][t] = (p, tt)
            time.sleep(2)
    idx = {p[0]: i for i, p in enumerate(PTS)}

    def p24(m, L, names, d):
        d0 = dt.datetime.fromisoformat(d + 'T00:00')
        hrs = [(d0 + dt.timedelta(hours=k)).strftime('%Y-%m-%dT%H:%M') for k in range(1, 25)]
        best = None
        for n in names:
            vals = [series[m][L][idx[n]].get(t) for t in hrs]
            if any(v is None or v[0] is None or v[1] is None for v in vals):
                return None
            s = sum(p for p, tt in vals if tt <= 0.5)
            best = s if best is None else max(best, s)
        return best

    md = ['# 回程高速第 4～6 天雪带：9 个点和 5 个点的回测对照', '',
          f'生成：{dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%MZ")}（世界时），脚本 `scripts/backtest_lead_return5.py`，口径见脚本开头。',
          f'逐日核对过的 {len(days)} 天。每格写“天数 / 当天一日游高速任一段封过 / 去程 09–11 时封过 / 回程 19–20 时封过”。'
          '“红”还没有加“一周预报写了雪”的条件（去年的一周预报没有存档）。样本内。数据：Weather data by Open-Meteo.com（CC BY 4.0），往期预报接口。', '']
    out = {}
    for name, names in SETS.items():
        md += [f'## {name}', '', '| 提前 | 两家都过红线 | 只过橙线 | 只有一家过橙线 | 都没过 |', '|---|---|---|---|---|']
        for L in LEADS:
            b = {k: [0, 0, 0, 0] for k in ('red', 'org', 'one', 'none')}
            for d in days:
                e, g = p24('ecmwf_ifs025', L, names, d), p24('jma_gsm', L, names, d)
                if e is None or g is None:
                    continue
                k = ('red' if e > RED['ecmwf_ifs025'] and g > RED['jma_gsm'] else
                     'org' if e > ORG['ecmwf_ifs025'] and g > ORG['jma_gsm'] else
                     'one' if e > ORG['ecmwf_ifs025'] or g > ORG['jma_gsm'] else 'none')
                b[k][0] += 1
                for j in range(3):
                    b[k][j + 1] += int(lab[d][j])
            out[f'{name}|{L}'] = b
            md.append(f'| {L} 天 | ' + ' | '.join('/'.join(str(x) for x in b[k]) for k in ('red', 'org', 'one', 'none')) + ' |')
        md.append('')
    (ROOT / 'data' / 'backtest' / 'lead3to5_return5.md').write_text('\n'.join(md), encoding='utf-8')
    json.dump(out, open(ROOT / 'data' / 'backtest' / 'lead3to5_return5.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('\n'.join(md))


if __name__ == '__main__':
    sys.exit(main())
