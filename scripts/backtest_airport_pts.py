"""v6.9 机场线取样点：旧点 vs 沿高速的新点，用机场线回测存下的前一天 MSM 网格（180 天）按天比较各条规则亮了几天、其中封路几天。
格点：先按坐标找到 MSM 格子（纬度 0.05°、经度 0.0625° 的整数倍），再取缓存里对应那一格（缓存请求坐标比 MSM 格子偏西 0.0125°）。"""
import sys, json, datetime as dt, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT/'scripts')); sys.path.insert(0, str(ROOT/'scripts'/'labels'))
import backtest_snowband as B
import backtest_airport as A
L = B.labels('机场线高速段封路')
checked = sorted(dt.date.fromisoformat(d) for d, (c, _) in L.items() if c == '是' and B.in_season(L, d))
air = json.load(open(ROOT/'data'/'backtest'/'airport.json'))
closed = {s: {dt.date.fromisoformat(x) for x in air['segments'][s]['closed_dates']} for s in ('B1','B2')}
pts = A.grid(); raw = A.load_or_fetch(pts, L); series = {n: A.point_series(raw[n]) for n in pts}
def ck(lat, lon):
    la = round(lat / 0.05) * 0.05; lo = round(lon / 0.0625) * 0.0625 - 0.0125
    k = f'{la:.3f},{lo:.4f}'
    if k not in raw: raise SystemExit(f'缓存里没有 {k}（{lat},{lon}）')
    return k
P = {'小樽': (43.19, 141.00), '钱函': (43.14, 141.21), '手稻IC': (43.1095, 141.2407), '新川IC': (43.1024, 141.3150), '伏古IC': (43.0982, 141.3918),
     '札幌JCT': (43.0770, 141.4206), '札幌': (43.06, 141.35), '大谷地IC': (43.0416, 141.4378), '札幌南IC': (43.0150, 141.4642), '北广岛IC': (42.9767, 141.4785),
     '轮厚PA': (42.9511, 141.5118), '惠庭': (42.88, 141.58), '惠庭IC': (42.8713, 141.5546), '千岁IC': (42.8081, 141.6225), '新千岁机场': (42.78, 141.69), '北广岛': (42.98, 141.56)}
C = {n: ck(*p) for n, p in P.items()}
for n in P: print(f'{n:8s} {P[n]} → 缓存 {C[n]}')
SETS = {'B1': [('旧：小樽、钱函', ['小樽', '钱函']), ('新：＋手稻IC、新川IC、伏古IC、札幌JCT', ['小樽', '钱函', '手稻IC', '新川IC', '伏古IC', '札幌JCT'])],
        'B2': [('旧：札幌、北广岛、惠庭、新千岁机场', ['札幌', '北广岛', '惠庭', '新千岁机场']),
               ('新：旧四点＋札幌JCT、大谷地、札幌南、北广岛IC、轮厚、惠庭IC、千岁IC', ['札幌JCT', '札幌', '大谷地IC', '札幌南IC', '北广岛IC', '北广岛', '轮厚PA', '惠庭', '惠庭IC', '千岁IC', '新千岁机场'])]}
def csum(k, t, hours):
    s = raw[k]; tot = 0
    for j in range(hours):
        x = s.get(t - dt.timedelta(hours=j))
        if x is None: return None
        if x[1] <= 0.5: tot += x[0]
    return tot
def lit(names, d, rule):
    base = dt.datetime.combine(d, dt.time())
    for h0, h1 in A.SLOTS:
        ws, we = base + dt.timedelta(hours=h0), base + dt.timedelta(hours=h1)
        for n in names:
            k = C[n]; s = raw[k]; f = series[k]
            for hh in range(h0 + 1, h1 + 1):
                t = base + dt.timedelta(hours=hh); x = s.get(t)
                if x is None: continue
                if rule == 'wo' and x[2] >= 8 and x[1] <= 2 and x[0] >= 0.2: return True
                if rule in ('vis500', 'vis200'):
                    v = f.get(t, {}).get('vis') if isinstance(f.get(t), dict) else None
                    if v is not None and v < (500 if rule == 'vis500' else 200): return True
                if rule in ('p12o', 'p12r', 'K'):
                    a, b = csum(k, t, 12), csum(k, t, 24)
                    if rule == 'p12o' and a is not None and a >= 15: return True
                    if rule == 'p12r' and ((a or 0) >= 22 or (b or 0) >= 28): return True
                    if rule == 'K' and ((a or 0) >= 30 or (b or 0) >= 35): return True
            if rule == 'band':
                for hh in range(h0 - 6 + 3, h1 + 1):   # 本时段和之前 6 小时里结束的 3 小时、6 小时合计
                    t = base + dt.timedelta(hours=hh)
                    a = csum(k, t, 3); b = csum(k, t, 6) if hh - 6 >= h0 - 6 else None
                    if (a or 0) >= 7 or (b or 0) >= 10: return True
    return False
RULES = {'B1': [('wo', '风≥8 m/s 且有雪（O1）'), ('vis500', '推定视程<500 m（O1）'), ('vis200', '推定视程<200 m（R3/O8）'), ('p12o', '12 小时冷降水≥15（O2）'), ('p12r', '12h≥22 或 24h≥28（R4m）'), ('K', '12h≥30 或 24h≥35（⬛模式条件）')],
         'B2': [('band', '雪带 3h≥7 或 6h≥10（R8）'), ('wo', '风≥8 m/s 且有雪（O1）'), ('vis500', '推定视程<500 m（O1）'), ('vis200', '推定视程<200 m（R3/O8）'), ('p12o', '12 小时冷降水≥15（O2）'), ('p12r', '12h≥22 或 24h≥28（R4m）'), ('K', '12h≥30 或 24h≥35（⬛模式条件）')]}
k0 = next(iter(series)); t0 = next(iter(series[k0])); print('series 样例', k0, t0, series[k0][t0])
out = {}
for seg in ('B1', 'B2'):
    print(f'\n===== {seg} 封路日 {len(closed[seg] & set(checked))} 天／{len(checked)} 天')
    for r, rn in RULES[seg]:
        res = []
        for sn, names in SETS[seg]:
            l = {d for d in checked if lit(names, d, r)}; res.append(l)
            print(f'  {rn:26s} {sn[:14]:14s} 亮 {len(l):3d} 天，其中封 {len(l & closed[seg]):2d}')
        add = sorted(res[1] - res[0]); rm = sorted(res[0] - res[1])
        if add: print('      新点多亮：', ' '.join(d.isoformat()[2:] + ('●' if d in closed[seg] else '○') for d in add))
        if rm: print('      新点不再亮：', ' '.join(d.isoformat()[2:] + ('●' if d in closed[seg] else '○') for d in rm))
        out[f'{seg}|{r}'] = [[d.isoformat() for d in sorted(x)] for x in res]
json.dump(out, open(ROOT / 'data' / 'backtest' / 'airport_pts_v69.json', 'w'), ensure_ascii=False)
