#!/usr/bin/env python3
"""机场线的提前 3～5 天回测：一日游第 4～6 天的雪带规则（R8f、O9f）照搬到机场线，会亮几天、亮的日子封了几天。

起因（2026-12-26 晚 M 问）：12/29、12/30 一日游去程、回程高速是🔴（两家全球模式都报雪多），机场线却是🟢——
第 4～6 天的雪带规则只用于一日游，机场线当时没有回测（rules/v6.md 2026-11-28 那一条），所以机场线这几天
只剩一周预报、早期注意信息、集合预报的风这些信号。这里补上回测，看照搬过来行不行。

口径（事先定好，全部报告，不挑）：
- 模式和提前量与 scripts/backtest_lead.py 相同：ecmwf_ifs025、jma_gsm，*_previous_day3/4/5。
- 目标日 D 的预测量：D 日 0–24 时冷降水（该小时气温 ≤0.5 ℃ 的降水）合计，取这一段各点里的最大值（和网站的 farP24 一样）。
- 两套取样点：
    现行：v6.8 机场线用的点（札樽道段 小樽、钱函；道央道段 札幌、北广岛、惠庭、新千岁机场）；
    v6.9（沿高速）：2026-12-27 起网站机场线用的点（原来的点都留着，札樽道段补手稻、新川、伏古三个出入口和札幌 JCT；道央道段补札幌 JCT、大谷地、
    札幌南、北广岛、惠庭、千岁出入口和轮厚停车区），坐标取自 OpenStreetMap 和日文维基百科。
- 门槛就用一日游的（R8f 红线 ECMWF 4.8、GSM 4.2 mm；O9f 橙线 3.6、3.3 mm；都是“大于”），没有为机场线调。
- 标签：data/backtest/airport.json 里两段各自“06–24 时因天气封过路”的日子（不含夜间排雪），
  日子范围是 labels.csv 里逐日核对过的（和 scripts/backtest_airport.py 一样）。
- 样本内、样本很小；封路日常连着几天，实际不确定性比数字看起来大。
用法：python3 scripts/backtest_lead_airport.py（要能连 previous-runs-api.open-meteo.com，在 GitHub Actions 里跑）
结果：data/backtest/lead3to5_airport.md、lead3to5_airport.json
"""
import datetime as dt, json, math, pathlib, sys, time, urllib.error, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
import backtest_snowband as B  # noqa: E402

PTS = {
    '小樽': (43.19, 141.00), '钱函': (43.14, 141.21), '札幌': (43.06, 141.35),
    '北广岛': (42.98, 141.56), '惠庭': (42.88, 141.58), '新千岁机场': (42.78, 141.69),
    # 2026-12-27：高速上的出入口坐标取自 OpenStreetMap 和日文维基百科（和网站 engine.js 的 C1–C10 一致）
    '手稻IC': (43.1095, 141.2407), '新川IC': (43.1024, 141.3150), '伏古IC': (43.0982, 141.3918), '札幌JCT': (43.0770, 141.4206),
    '大谷地IC': (43.0416, 141.4378), '札幌南IC': (43.0150, 141.4642), '北广岛IC': (42.9767, 141.4785), '轮厚PA': (42.9511, 141.5118),
    '惠庭IC': (42.8713, 141.5546), '千岁IC': (42.8081, 141.6225),
}
SETS = {
    '现行': {'B1': ['小樽', '钱函'], 'B2': ['札幌', '北广岛', '惠庭', '新千岁机场']},
    'v6.9（沿高速）': {'B1': ['小樽', '钱函', '手稻IC', '新川IC', '伏古IC', '札幌JCT'],
                     'B2': ['札幌JCT', '札幌', '大谷地IC', '札幌南IC', '北广岛IC', '北广岛', '轮厚PA', '惠庭', '惠庭IC', '千岁IC', '新千岁机场']},
}
SEG_NAME = {'B1': '札樽道段（小樽IC—札幌JCT）', 'B2': '道央道段（札幌JCT—新千歳空港IC）'}
MODELS = ['ecmwf_ifs025', 'jma_gsm']
LEADS = [3, 4, 5]


def month_ranges(days):
    """按月分段取数：每段从这个月第一个核对过的日子到最后一个。"""
    by = {}
    for d in days:
        by.setdefault(d[:7], []).append(d)
    return [(min(v), max(v)) for k, v in sorted(by.items())]
RED = {'ecmwf_ifs025': 4.8, 'jma_gsm': 4.2}
ORG = {'ecmwf_ifs025': 3.6, 'jma_gsm': 3.3}
COLD = 0.5


def fetch(model, a, b):
    names = list(PTS)
    hourly = ','.join(f'{v}_previous_day{n}' for n in LEADS for v in ('precipitation', 'temperature_2m'))
    b2 = (dt.date.fromisoformat(b) + dt.timedelta(days=1)).isoformat()
    q = {'latitude': ','.join(str(PTS[n][0]) for n in names), 'longitude': ','.join(str(PTS[n][1]) for n in names),
         'hourly': hourly, 'models': model, 'start_date': a, 'end_date': b2, 'timezone': 'Asia/Tokyo'}
    url = 'https://previous-runs-api.open-meteo.com/v1/forecast?' + urllib.parse.urlencode(q, safe=',')
    last = None
    for i in range(4):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                j = json.load(r)
                return dict(zip(names, j if isinstance(j, list) else [j]))
        except urllib.error.HTTPError as e:
            last = f'HTTP {e.code} {e.read().decode()[:200]}'
            if e.code != 429 and e.code < 500:
                break
        except Exception as e:  # noqa: BLE001
            last = str(e)
        time.sleep(20 * 2 ** i)
    raise RuntimeError(f'{model} {a}–{b} 取不到：{last}')


def main():
    L = B.labels('机场线高速段封路')
    checked = sorted(d for d, (c, _) in L.items() if c == '是' and B.in_season(L, d))
    air = json.load(open(ROOT / 'data' / 'backtest' / 'airport.json', encoding='utf-8'))
    closed = {seg: set(air['segments'][seg]['closed_dates']) for seg in ('B1', 'B2')}

    series = {m: {L_: {n: {} for n in PTS} for L_ in LEADS} for m in MODELS}
    for m in MODELS:
        for a, b in month_ranges(checked):
            res = fetch(m, a, b)
            for n, loc in res.items():
                h = loc['hourly']
                for L_ in LEADS:
                    for t, p, tt in zip(h['time'], h[f'precipitation_previous_day{L_}'], h[f'temperature_2m_previous_day{L_}']):
                        series[m][L_][n][t] = (p, tt)
            time.sleep(2)

    def p24(m, L_, names, d):
        d0 = dt.datetime.fromisoformat(d + 'T00:00')
        hrs = [(d0 + dt.timedelta(hours=k)).strftime('%Y-%m-%dT%H:%M') for k in range(1, 25)]
        best = None
        for n in names:
            vals = [series[m][L_][n].get(t) for t in hrs]
            if any(v is None or v[0] is None or v[1] is None for v in vals):
                return None
            s = sum(p for p, tt in vals if tt <= COLD)
            best = s if best is None else max(best, s)
        return best

    out = {'days': len(checked), 'closed_days': {s: len(closed[s] & set(checked)) for s in closed}, 'results': {}}
    md = ['# 机场线提前 3～5 天回测：一日游第 4～6 天的雪带门槛照搬过来', '',
          f'生成：{dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%MZ")}（世界时），脚本 `scripts/backtest_lead_airport.py`，口径见脚本开头。',
          f'逐日核对过的 {len(checked)} 天；06–24 时因天气封过路：札樽道段 {out["closed_days"]["B1"]} 天，道央道段 {out["closed_days"]["B2"]} 天（不含夜间排雪）。',
          '门槛是一日游的（两家都过红线＝ECMWF >4.8 且 GSM >4.2 mm；两家都过橙线＝ECMWF >3.6 且 GSM >3.3 mm），没有为机场线调。'
          '“红”这一档还没有加“一周预报写了雪”这个条件（去年的一周预报没有存档）。样本内、样本小。数据：Weather data by Open-Meteo.com（CC BY 4.0），往期预报接口。', '']
    for sname, sets in SETS.items():
        for seg in ('B1', 'B2'):
            names = sets[seg]
            md += [f'## {SEG_NAME[seg]}，{sname}取样点（{"、".join(names)}）', '',
                   '| 提前 | 有数的天数 | 两家都过红线：天数／其中封过 | 只过橙线：天数／其中封过 | 只有一家过橙线：天数／其中封过 | 都没过：天数／其中封过 | 封过的日子里亮红或橙的 |',
                   '|---|---|---|---|---|---|---|']
            for L_ in LEADS:
                rows = {'red': [], 'org': [], 'one': [], 'none': []}
                n_ok = 0
                for d in checked:
                    e, g = p24('ecmwf_ifs025', L_, names, d), p24('jma_gsm', L_, names, d)
                    if e is None or g is None:
                        continue
                    n_ok += 1
                    if e > RED['ecmwf_ifs025'] and g > RED['jma_gsm']:
                        k = 'red'
                    elif e > ORG['ecmwf_ifs025'] and g > ORG['jma_gsm']:
                        k = 'org'
                    elif e > ORG['ecmwf_ifs025'] or g > ORG['jma_gsm']:
                        k = 'one'
                    else:
                        k = 'none'
                    rows[k].append((d, d in closed[seg], round(e, 1), round(g, 1)))
                cnt = {k: (len(v), sum(c for _, c, _, _ in v)) for k, v in rows.items()}
                n_closed = sum(c for _, c in cnt.values())
                lit_closed = cnt['red'][1] + cnt['org'][1]
                md.append(f"| {L_} 天 | {n_ok} | {cnt['red'][0]}／{cnt['red'][1]} | {cnt['org'][0]}／{cnt['org'][1]} | "
                          f"{cnt['one'][0]}／{cnt['one'][1]} | {cnt['none'][0]}／{cnt['none'][1]} | {lit_closed}／{n_closed} |")
                out['results'][f'{sname}|{seg}|{L_}'] = {k: [list(x) for x in v] for k, v in rows.items()}
            md.append('')
    md += ['## 对照：一日游（网站依据里写的数，按天）', '',
           '提前 3、4、5 天两家都过红线的日子 31、28、19 天，当天札幌—旭川任一段封过 21、20、13 天；'
           '只过橙线的日子 12、10、12 天，封过 4、3、7 天（scripts/backtest_lead.py 的口径，标签是一日游高速段全天）。', '']
    (ROOT / 'data' / 'backtest' / 'lead3to5_airport.md').write_text('\n'.join(md), encoding='utf-8')
    json.dump(out, open(ROOT / 'data' / 'backtest' / 'lead3to5_airport.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('\n'.join(md))


if __name__ == '__main__':
    main()
