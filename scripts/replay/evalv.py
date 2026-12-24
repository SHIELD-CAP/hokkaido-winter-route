import json, sys, collections, os
W = os.environ.get('OUT_DIR', '.')
REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
SYM = {'red':'🔴','orange':'🟠','green':'🟢','gray':'⬜','black':'⬛', None:'—'}
def load_out(name):
    d = {}
    for line in open(f'{W}/out_{name}.jsonl'):
        r = json.loads(line)
        cells = {}
        for c in r['cells']:
            cells[(c['route'], c['date'], c['seg'].split(' ')[-1] if c['route']=='B' else c['seg'], c['time'])] = c
        d[r['file']] = cells
    return d
def score_rows(days):
    rows = []
    for dd in days:
        j = json.load(open(os.path.join(REPO, f'data/score/days/2026/12/{dd}.json')))
        for r in j['rows']:
            rows.append((j['date'], r))
    return rows
def fkey(run):  # '2026-12-18 21:42' -> '2026/12/18/2142.json.gz'
    return f"{run[0:4]}/{run[5:7]}/{run[8:10]}/{run[11:13]}{run[14:16]}.json.gz"
def cellkey(date, r):
    t = r['time']
    if r['route'] == 'B': t = t.replace('–', '–')
    return (r['route'], date, r['name'], t)
if __name__ == '__main__':
    variants = sys.argv[1].split(',')
    days = sys.argv[2].split(',')
    outs = {v: load_out(v) for v in variants}
    rows = score_rows(days)
    for ver in ('eve', 'morn', 'pre'):
        print(f'=== 版本 {ver} ===')
        tally = {v: collections.Counter() for v in variants}
        for date, r in rows:
            vv = r['versions'].get(ver)
            if not vv: continue
            fk = fkey(vv['run_jst']); ck = cellkey(date, r)
            closed = r['weather_closure']  # 确定/可能/''
            hasdata = r['result'][ver] not in ('无自动封路数据',)
            line = []
            for v in variants:
                c = outs[v].get(fk, {}).get(ck)
                lv = c['level'] if c else None
                line.append(lv)
                red = lv in ('red', 'black')
                if not hasdata: tally[v]['无数据·红' if red else '无数据·非红'] += 1
                elif closed == '确定': tally[v]['中' if red else '漏报'] += 1
                elif closed == '可能': tally[v]['可能中' if red else '可能漏'] += 1
                else: tally[v]['空报' if red else '符合'] += 1
            if '-c' in sys.argv and len(set(line)) > 1 or '-a' in sys.argv:
                print(f"  {date[5:]} {r['route']} {r['name']} {r['time']:<12} 封:{closed or ('无数据' if not hasdata else '没封'):<3} run {vv['run_jst'][5:]} | " + ' '.join(f"{v}{SYM[l]}" for v, l in zip(variants, line)))
        for v in variants:
            t = tally[v]
            print(f"  {v:<4} 中 {t['中']} 可能中 {t['可能中']} 空报 {t['空报']} 漏报 {t['漏报']} 可能漏 {t['可能漏']} 符合 {t['符合']} ｜一般道(无封路数据) 红 {t['无数据·红']} 非红 {t['无数据·非红']}")
