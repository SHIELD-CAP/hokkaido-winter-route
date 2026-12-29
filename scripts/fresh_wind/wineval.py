"""时段口径、实测条件（完美预报的上限）。一日游去程、回程；与 MSM 雪带（前一天那一轮，R8/O9 的降水一半）对照。"""
import datetime as dt, sys, json, glob, lib, windows as W
sys.path.insert(0, lib.REPO + '/scripts')
import backtest_snowband as BS, backtest_return_window as RW
S = RW.series()
last_msm = min(max(t for t in s[0]) for s in S.values()).date() - dt.timedelta(days=1)
def band(seg, d):
    if d > last_msm: return None
    if seg == 'A|S1': m = max((BS.win_max(S[n][0], S[n][1], d, -5, 11) for n in BS.P9), key=lambda x: max(x[0] / 7, x[1] / 10))
    else: m = max((BS.win_max(S[n][0], S[n][1], d, 6, 20) for n in BS.RET5), key=lambda x: max(x[0] / 7, x[1] / 10))
    return 'red' if (m[0] >= 7 or m[1] >= 10) else 'org' if (m[0] >= 4.5 or m[1] >= 6) else 'grn'
def site_level(seg, d, ver):
    fn = f'{lib.REPO}/data/score/days/{d.year}/{d.month:02d}/{d.day:02d}.json'
    try: j = json.load(open(fn))
    except FileNotFoundError: return None
    for r in j['rows']:
        if r['key'] == seg and ver in r['versions']: return r['versions'][ver]['level'], r['versions'][ver].get('rules')
    return None
def cond(f, X, Y, Z, F='F24'):
    return any(v['T'] is not None and v['T'] <= Z and v[F] is not None and v[F] >= X and v['W'] is not None and v['W'] >= Y for v in f.values())
DATA = {}
for seg in ('A|S1', 'A|S4'):
    h0, h1 = W.SEGS[seg]['slots'][0]
    for d in W.days():
        DATA[(seg, d)] = dict(y=W.label(seg, d, h0, h1), f=W.wfeat(seg, d, h0, h1, pre=2), band=band(seg, d), site=site_level(seg, d, 'eve'), near=W.label(seg, d, h0, h1, pad=12))
if __name__ == '__main__':
    for seg in ('A|S1', 'A|S4'):
        rows = [(d, v) for (s, d), v in DATA.items() if s == seg]
        print(f'\n===== {seg}  {len(rows)} 天，时段封着 {sum(v["y"] for d, v in rows)} 天')
        print('候选条件（任一分区：到时段结束为止 24h 新雪≥X、时段及此前 2 小时整点最大风≥Y、气温≤0）')
        print('  X   Y | 亮 中 空报(其中±12h内封过) 漏 ')
        for F in ('F24', 'F48', 'dD24'):
            print(' --', F)
            for X in (5, 10, 15, 20, 25):
                for Y in (0, 4, 5, 6, 7, 8):
                    on = [(d, v) for d, v in rows if cond(v['f'], X, Y, 0.0, F)]
                    hit = sum(v['y'] for d, v in on); near = sum(1 for d, v in on if not v['y'] and v['near'])
                    print(f'  {X:>2} {Y:>2} | {len(on):>3} {hit:>2} {len(on)-hit:>3}({near:>2}) {sum(v["y"] for d, v in rows)-hit:>2}')
        # 现行近似：风≥8 且有雪
        on = [(d, v) for d, v in rows if any(z['W'] is not None and z['W'] >= 8 and (z['s3'] or 0) >= 1 for z in v['f'].values())]
        print('  实测风≥8 且 3h降雪≥1：亮', len(on), '中', sum(v['y'] for d, v in on))
        # 封着的日子逐日列出
        print('  封着的日子：日期｜雪带(MSM前一天)｜网站前一晚｜各分区 风/气温/F24/F48/dD24/s3')
        for d, v in rows:
            if v['y']:
                zs = '；'.join(f"{z.split('（')[0]} {x['W']}/{x['T']}/{x['F24']:.0f}/{x['F48']:.0f}/{(x['dD24'] if x['dD24'] is not None else -1):.0f}/{(x['s3'] or 0):.0f}" for z, x in v['f'].items())
                print(f"   {d} {v['band'] or '—'} {(v['site'][0] if v['site'] else '—')} | {zs}")
