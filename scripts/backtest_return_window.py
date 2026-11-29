"""回程高速雪带时间窗的逐段回测（2026-11-29，离线，不取数）。

起因：11-26 把回程高速的雪带时间窗从 13–20 时拉长到 05–20 时，依据的回测按天打分——
去程、回程两段的雪量合在一起取最大，标签是“去程 09–11 时北行或回程 19–20 时南行任一段封着”。
这样上午的雪带让回程也亮红时，只要去程时段封着，这一天就整天算“接住”，回程那一格错没错看不出来。
这里把两段分开：回程的信号只对回程 19–20 时（三笠IC→札幌IC，南行）有没有封，去程的信号只对去程 09–11 时（北行）。

数据：
- 雪量：data/backtest/msm_prev_day1_cold_hourly.json.gz（backtest_snowband.py 存下的前一天那一轮 MSM 逐时冷降水，
  气温 ≤0.5 ℃ 的小时的降水，0 的小时不列，这里按 0 补）。
- 标签：scripts/labels/x_labels.py 按 NEXCO 东日本北海道支社 X 帖子的时刻逐段算出的封闭区间，取 data/labels.csv 里“逐日核对”为“是”的日子。
输出：data/backtest/return_window.md
"""
import csv, datetime as dt, gzip, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'scripts' / 'labels'))
import backtest_snowband as BS   # noqa: E402
import x_labels as XL           # noqa: E402

RED = (7, 10)
ORG = (4.5, 6)
VARIANTS = [('05–20 时（11-26 起的现行）', (6, 20)), ('13–20 时（11-26 以前；Fable 11-25 的建议）', (14, 20)),
            ('11–20 时', (12, 20)), ('15–20 时', (16, 20))]


def series():
    j = json.load(gzip.open(ROOT / 'data' / 'backtest' / 'msm_prev_day1_cold_hourly.json.gz', 'rt', encoding='utf-8'))
    out = {}
    for name, v in j['points'].items():
        t0 = dt.datetime.fromisoformat(v['start'])
        hrs = {dt.datetime.fromisoformat(k): x for k, x in v['hours'].items()}
        cold = {}
        for k in range(v['n_hours'] + 24 * 400):
            t = t0 + dt.timedelta(hours=k)
            if t > max(hrs) + dt.timedelta(days=2):
                break
            cold[t] = hrs.get(t, 0.0)
        out[name] = (BS.rolling(cold, 3), BS.rolling(cold, 6))
    return out


def slot_hit(spans, d, trip):
    units, sign, h0, h1 = trip
    w0, w1 = dt.datetime.combine(d, dt.time(h0)), dt.datetime.combine(d, dt.time(h1))
    return any(s_ == sign and (road, i) in units and any(a < w1 and b > w0 for a, b in iv)
               for (road, i, s_), iv in spans.items())


def main():
    days, warn, spans = XL.simulate(*XL.load(), with_spans=True)
    checked = []
    with open(ROOT / 'data' / 'labels.csv', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if r['逐日核对'] == '是':
                checked.append(dt.date.fromisoformat(r['日期']))
    S = series()
    last = min(max(t for t in s[0]) for s in S.values()).date() - dt.timedelta(days=1)
    checked = [d for d in checked if d <= last]
    out_t, ret_t = XL.TRIP
    rows = []
    for d in checked:
        lab_out, lab_ret = slot_hit(spans, d, out_t), slot_hit(spans, d, ret_t)
        o = max((BS.win_max(S[n][0], S[n][1], d, -5, 11) for n in BS.P9), key=lambda x: max(x[0] / 7, x[1] / 10))
        rv = {}
        for name, (a, b) in VARIANTS:
            rv[name] = max((BS.win_max(S[n][0], S[n][1], d, a, b) for n in BS.RET5), key=lambda x: max(x[0] / 7, x[1] / 10))
        rows.append((d, lab_out, lab_ret, o, rv))

    def lvl(m):
        m3, m6 = m
        return 'red' if (m3 >= RED[0] or m6 >= RED[1]) else ('org' if (m3 >= ORG[0] or m6 >= ORG[1]) else '')

    L = []
    L.append('# 回程高速雪带时间窗：按路段分开打分的回测\n')
    L.append(f'生成：{dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")} JST；脚本 scripts/backtest_return_window.py。\n')
    n_ret = sum(1 for r in rows if r[2]); n_out = sum(1 for r in rows if r[1])
    L.append(f'逐日核对过的 {len(rows)} 天（{rows[0][0]}～{rows[-1][0]}）；回程 19–20 时（三笠IC→札幌IC 南行）封着的 {n_ret} 天，去程 09–11 时（北行）封着的 {n_out} 天。'
             '雪量是前一天那一轮 MSM 在回程 5 个格点（三笠IC、岩見沢、江別東IC 与岩見沢IC 之间、江別東IC、札幌）0.5 ℃ 以下的降水；没有算气象厅雪的信号（两种窗口一样）。\n')
    L.append('| 回程时间窗 | 判红天数 | 其中回程时段真封 | 判红但回程没封 | 其中当天去程时段封着（旧打分会算“接住”） | 回程封了但没判红 | 判橙以上天数 | 其中回程真封 |')
    L.append('|---|---|---|---|---|---|---|---|')
    for name, _ in VARIANTS:
        red = [r for r in rows if lvl(r[4][name]) == 'red']
        org = [r for r in rows if lvl(r[4][name]) in ('red', 'org')]
        hit = [r for r in red if r[2]]
        fa = [r for r in red if not r[2]]
        fa_out = [r for r in fa if r[1]]
        miss = [r for r in rows if r[2] and lvl(r[4][name]) != 'red']
        L.append(f'| {name} | {len(red)} | {len(hit)} | {len(fa)} | {len(fa_out)} | {len(miss)} | {len(org)} | {sum(1 for r in org if r[2])} |')
    L.append('')
    a, b = VARIANTS[0][0], VARIANTS[1][0]
    L.append(f'## 两种窗口判的不一样的日子（{a} 对 {b}）\n')
    L.append('| 日期 | 05–20 时最大（3 小时／6 小时，mm） | 13–20 时最大 | 回程 19–20 时封着 | 去程 09–11 时封着 |')
    L.append('|---|---|---|---|---|')
    for d, lo, lr, o, rv in rows:
        x, y = rv[a], rv[b]
        if lvl(x) != lvl(y):
            L.append(f'| {d} | {x[0]:.1f}／{x[1]:.1f}（{lvl(x) or "绿"}） | {y[0]:.1f}／{y[1]:.1f}（{lvl(y) or "绿"}） | {"是" if lr else "否"} | {"是" if lo else "否"} |')
    L.append('')
    L.append('## 回程 19–20 时封着的日子\n')
    L.append('| 日期 | 05–20 时最大 | 13–20 时最大 | 去程 09–11 时封着 |')
    L.append('|---|---|---|---|')
    for d, lo, lr, o, rv in rows:
        if lr:
            x, y = rv[a], rv[b]
            L.append(f'| {d} | {x[0]:.1f}／{x[1]:.1f}（{lvl(x) or "绿"}） | {y[0]:.1f}／{y[1]:.1f}（{lvl(y) or "绿"}） | {"是" if lo else "否"} |')
    # 2026-11-29：去程加候选格点旭川鷹栖IC（深川IC—旭川北IC 之间原来没有格点），按去程 09–11 时北行的封路打分
    if 'E6 旭川鷹栖IC' in S:
        L.append('## 去程：加不加旭川鷹栖IC 格点（取数时间窗前一天 18 时到当天 11 时，对去程 09–11 时北行有没有封）\n')
        L.append(f'去程 09–11 时北行（札幌IC→旭川鷹栖IC）封着的 {n_out} 天。\n')
        L.append('| 格点 | 判红天数 | 其中去程真封 | 判红但去程没封 | 去程封了但没判红 | 判橙以上天数 | 其中去程真封 |')
        L.append('|---|---|---|---|---|---|---|')
        for nm, pts in (('现行 9 个（札幌—深川）', list(BS.P9)), ('加旭川鷹栖IC（10 个）', list(BS.P9) + ['E6 旭川鷹栖IC'])):
            ov = {r[0]: max((BS.win_max(S[n][0], S[n][1], r[0], -5, 11) for n in pts), key=lambda x: max(x[0] / 7, x[1] / 10)) for r in rows}
            red = [r for r in rows if lvl(ov[r[0]]) == 'red']; org = [r for r in rows if lvl(ov[r[0]]) in ('red', 'org')]
            L.append(f'| {nm} | {len(red)} | {sum(1 for r in red if r[1])} | {sum(1 for r in red if not r[1])} | {sum(1 for r in rows if r[1] and lvl(ov[r[0]]) != "red")} | {len(org)} | {sum(1 for r in org if r[1])} |')
        L.append('')
        L.append('加了格点后等级变了的日子：\n')
        L.append('| 日期 | 9 个格点最大（3 小时／6 小时） | 旭川鷹栖IC（3 小时／6 小时） | 去程 09–11 时封着 |')
        L.append('|---|---|---|---|')
        for d, lo, lr, o, rv in rows:
            e6 = BS.win_max(S['E6 旭川鷹栖IC'][0], S['E6 旭川鷹栖IC'][1], d, -5, 11)
            both = max((o, e6), key=lambda x: max(x[0] / 7, x[1] / 10))
            if lvl(both) != lvl(o):
                L.append(f'| {d} | {o[0]:.1f}／{o[1]:.1f}（{lvl(o) or "绿"}） | {e6[0]:.1f}／{e6[1]:.1f}（{lvl(e6) or "绿"}） | {"是" if lo else "否"} |')
        L.append('')
    (ROOT / 'data' / 'backtest' / 'return_window.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
