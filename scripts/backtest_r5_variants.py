#!/usr/bin/env python3
"""12/18–19 暴风雪复盘用：拿网站存档重算 R5（气象厅解说信息“警戒”）几种收窄写法下的判级，和封路对照。

只模拟、不改规则。结果写在 analysis/2026-12-20_暴风雪复盘.md 第四节。

做法：
- 格子和封路结果取 data/score/days/2026/12/{18,19}.json（判级对照 05:50 的输出），
  每格按 eve（前一晚）、morn（当天早上）、pre（时段开始前）三个版本，找到对应的网站存档 data/site_log/…/HHMM.json.gz，
  读出这一格当时的全部判级依据（reasons），再按下面的写法重算等级。
- 有封路数据的格子：天气封路和时段重叠记“封”，否则“没封”；一般道（旭川—美瑛—白金、回程山路）没有封路数据，记“无数据”。

几种写法（R7 是“早期注意信息‘高’＋本段佐证”，它认的佐证本身包括 R5，所以凡是收窄 R5 的写法，R7 一并按同样条件处理）：
- V0：现行规则。
- V1（按时段）：只认解说信息里“猛ふぶき・吹きだまりによる交通障害に警戒”那一句写的时段；标题没写起点时取正文那一句的起点。
  时段起点取气象厅时间用语的最早一端（明け方 03 时、夜のはじめ頃 18 时），终点取最晚一端。只写“暴風に警戒”、没有雪的句子不算。
  R5 不在时段里就去掉；R7 去掉 R5 后若没有别的佐证，降为橙。
- V2（按市町强度）：路线所在市町在危险度时间序列里是警报级才给红，否则 R5、R7 最高橙。
  12/18–19 路线经过的市町都只到注意报级（警报级只有不在路线上的石狩市沿海），所以这两天 V2 等于 R5、R7 一律降橙。
- V3（要求本段佐证）：本格另有下列依据之一时 R5、R7 才保持红，否则降橙：
  R1–R4（预报文字、危险度时间序列警报级）、实况（dk=obs）、模式的 O1/O2/O7/O9/R4m/R8（风＋雪、12 小时降水、山区冷＋雪、雪带橙线、模式大雪、雪带红线）。
  注意报、危险度时间序列注意报级（dk=warn/tl/fc 的 O1、O2）不算。
- V3严：同 V3，但模式的 O1（风＋雪，注意报级）也不算。
- V1+V3、V1+V3严：两样都做。

用法：python3 scripts/backtest_r5_variants.py [--cells]
"""
import collections
import glob
import gzip
import json
import os
import sys
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LV = {'black': 3, 'red': 2, 'orange': 1, 'green': 0, 'gray': 0, None: 0}
NAME = {3: '⬛', 2: '🔴', 1: '🟠', 0: '🟢'}
R7_EVID = {'O1', 'O2', 'W2', 'K1', 'K4', 'R1', 'R2', 'R3', 'R4', 'R4m', 'R5', 'R8', 'O9', 'R9', 'R9o'}   # engine.js 的 EVID


def T(s):
    return datetime.strptime(s, '%Y-%m-%d %H:%M').replace(tzinfo=JST)


# 北海道地方気象解説情報（暴風雪・高波）里“日本海側 … 猛ふぶきや吹きだまりによる交通障害 … 警戒”那一句的时段。
# 原文存档：data/archive/2026/12/{17,18,19}/jma/info_*_VPCJ51_010100.json.gz
BUL = [
    ('2026-12-17 11:01', '2026-12-18 03:00', '2026-12-20 00:00', '第1号：标题“18日明け方から19日にかけて”'),
    ('2026-12-17 16:00', '2026-12-18 03:00', '2026-12-20 00:00', '第2号：同上'),
    ('2026-12-18 05:15', '2026-12-18 18:00', '2026-12-20 00:00', '第3号：标题“19日夜にかけて”，正文“18日夜のはじめ頃から19日夜にかけて”'),
    ('2026-12-18 16:00', '2026-12-18 18:00', '2026-12-20 00:00', '第4号：标题“19日夜遅くにかけて”，正文“18日夜のはじめ頃から19日夜遅くにかけて”'),
    ('2026-12-19 04:45', None, '2026-12-20 06:00', '第5号：“20日明け方にかけて”'),
    ('2026-12-19 16:00', None, '2026-12-20 06:00', '第6号：同上'),
]


def bulletin_at(run):
    cur = None
    for iss, a, b, txt in BUL:
        if T(iss) <= run:
            cur = (T(iss), T(a) if a else T(iss), T(b), txt)
    return cur


_cache = {}


def cell_reasons(run_jst, date, key):
    if run_jst not in _cache:
        d, t = run_jst.split(' ')
        y, m, dd = d.split('-')
        _cache[run_jst] = json.load(gzip.open(f'{ROOT}/data/site_log/{y}/{m}/{dd}/{t.replace(":", "")}.json.gz'))
    parts = key.split('|')
    for route in _cache[run_jst]['routes']:
        if route['id'] != parts[0]:
            continue
        for day in route['days']:
            if day['date'] != date:
                continue
            if parts[0] == 'A':
                for s in day['segments']:
                    if s['id'] == parts[1]:
                        return s['reasons']
            else:
                g = day['grid']
                ri = [r.split()[0] for r in g['rows']].index(parts[1])
                ci = g['cols'].index(parts[2])
                return g['cells'][ri][ci]['reasons']
    return None


def is_ev(x, strict):
    dk = (x.get('dk') or '').split('|')[0]
    r = x['rule']
    if r in {'R1', 'R2', 'R3', 'R4', 'K1', 'K4'}:
        return True
    if dk == 'obs':
        return True
    return dk == 'model' and r in ({'O2', 'O7', 'O9', 'R4m', 'R8'} | (set() if strict else {'O1'}))


def level(rs, win, run, var):
    if var == 'V0':
        return max([LV[x['level']] for x in rs] or [0])
    a, b = win
    bul = bulletin_at(run)
    in_time = bul is not None and bul[1] < b and bul[2] > a
    use_time, need_ev, strict = 'V1' in var, 'V3' in var, '严' in var
    has_ev = any(is_ev(x, strict) for x in rs)
    out = []
    for x in rs:
        lv, r = LV[x['level']], x['rule']
        if r == 'R5':
            if use_time and not in_time:
                continue
            if var == 'V2' or (need_ev and not has_ev):
                lv = min(lv, 1)
        if r == 'R7':
            others = [y for y in rs if y['rule'] in R7_EVID and y['rule'] != 'R5' and LV[y['level']] >= 1]
            if use_time and not in_time and not others:
                lv = min(lv, 1)
            if var == 'V2' or (need_ev and not has_ev):
                lv = min(lv, 1)
        out.append(lv)
    return max(out or [0])


def outcome(lv, closed):
    if closed is None:
        return '无数据'
    if closed:
        return '中' if lv >= 2 else ('漏报（🟠）' if lv == 1 else '漏报')
    return '空报' if lv >= 2 else '正确'


VARS = ['V0', 'V1', 'V2', 'V3', 'V3严', 'V1+V3', 'V1+V3严']


def rows():
    out = []
    for day in ('18', '19'):
        d = json.load(open(f'{ROOT}/data/score/days/2026/12/{day}.json', encoding='utf-8'))
        for r in d['rows']:
            closed = None if r['result']['pre'].startswith('无') else (r['weather_closure'] != '')
            win = tuple(T(w) for w in r['window'])
            for v in ('eve', 'morn', 'pre'):
                ver = r['versions'].get(v)
                if not ver or not ver.get('run_jst'):
                    continue
                rs = cell_reasons(ver['run_jst'], d['date'], r['key'])
                if rs is None:
                    continue
                run = T(ver['run_jst'])
                out.append({'date': d['date'], 'key': r['key'], 'time': r['time'], 'ver': v, 'run': ver['run_jst'], 'closed': closed,
                            'lv': {k: level(rs, win, run, k) for k in VARS},
                            'red': sorted({x['rule'] for x in rs if LV[x['level']] >= 2})})
    return out


def lead(date='2026-12-19', seg='S1', w=('2026-12-19 09:00', '2026-12-19 11:00')):
    """命中格在各写法下从什么时候起是红"""
    win = (T(w[0]), T(w[1]))
    prev = None
    for f in sorted(glob.glob(f'{ROOT}/data/site_log/2026/12/1[6789]/*.json.gz')):
        dd, hm = f.split('/')[-2], os.path.basename(f)[:4]
        run = T(f'2026-12-{dd} {hm[:2]}:{hm[2:]}')
        if run > win[0]:
            break
        a = json.load(gzip.open(f))
        rs = next((s['reasons'] for r in a['routes'] if r['id'] == 'A' for d in r['days'] if d['date'] == date
                   for s in d['segments'] if s['id'] == seg), None)
        if rs is None:
            continue
        lv = {k: level(rs, win, run, k) for k in ('V0', 'V1+V3严', 'V2')}
        key = (tuple(lv.values()), tuple(sorted({x['rule'] for x in rs})))
        if key != prev:
            print(run.strftime('%m-%d %H:%M'), ' '.join(f'{k}{NAME[v]}' for k, v in lv.items()), list(key[1]))
            prev = key


if __name__ == '__main__':
    R = rows()
    print('| 版本 | ' + ' | '.join(VARS) + ' |')
    print('|' + '---|' * (len(VARS) + 1))
    for v in ('eve', 'morn', 'pre'):
        cells = []
        for k in VARS:
            c = collections.Counter(outcome(x['lv'][k], x['closed']) for x in R if x['ver'] == v)
            cells.append(' '.join(f'{n}{c[n]}' for n in ('中', '漏报（🟠）', '漏报', '空报', '正确', '无数据') if c[n]))
        print(f'| {v} | ' + ' | '.join(cells) + ' |')
    if '--cells' in sys.argv:
        print()
        for x in R:
            print(x['date'], x['ver'], x['key'], x['run'], {None: '无数据', True: '封', False: '没封'}[x['closed']],
                  ' '.join(f"{k}{NAME[x['lv'][k]]}" for k in VARS), '红色依据', x['red'])
    print()
    lead()
