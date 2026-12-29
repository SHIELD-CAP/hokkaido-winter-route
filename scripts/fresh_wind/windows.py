"""时段口径：一日游去程 09–11（北行）、回程 19–20（南行 三笠→札幌）；机场线两段 06–24 每 3 小时一格。
标签由封路区间算；实测特征按分区算。"""
import datetime as dt, collections, sys, csv, lib, feat
H = lib.H
SP, _ = lib.all_spans()
XL = lib.XL
SEGS = {
 'A|S1': dict(units=XL.A_UNITS, sign='+', zones=lib.A_ZONES, slots=[(9, 11)]),
 'A|S4': dict(units=lib.rng('道央', '札幌IC', '三笠IC'), sign='-', zones=lib.A_ZONES[:2], slots=[(19, 20)]),
 'B|B1': dict(units=lib.rng('札樽', '小樽IC', '札幌JCT'), sign=None, zones=lib.B_ZONES[:2], slots=[(h, h + 3) for h in range(6, 24, 3)]),
 'B|B2': dict(units=lib.rng('道央', '新千歳空港IC', '札幌JCT'), sign=None, zones=lib.B_ZONES[2:], slots=[(h, h + 3) for h in range(6, 24, 3)]),
}
def label(seg, d, h0, h1, cats=('B', 'S', 'J', 'I'), pad=0):
    S = SEGS[seg]
    w0, w1 = dt.datetime.combine(d, dt.time()) + (h0 - pad) * H, dt.datetime.combine(d, dt.time()) + (h1 + pad) * H
    return any((S['sign'] is None or k[2] == S['sign']) and (k[0], k[1]) in S['units'] and any(x[0] < w1 and x[1] > w0 and x[2] in cats for x in v)
               for k, v in SP.items())
def days():
    for a, b in lib.SEASONS:
        d = a
        while d <= b: yield d; d += dt.timedelta(days=1)
def wfeat(seg, d, h0, h1, pre=0):
    """每个分区：窗口内整点的最大风（往前多看 pre 小时）、最低气温、到窗口结束为止的新雪"""
    out = {}
    base = dt.datetime.combine(d, dt.time())
    for z in SEGS[seg]['zones']:
        marks = [base + h * H for h in range(h0 - pre, h1 + 1)]
        fs = [feat.zfeat(z, t) for t in marks]
        fe = feat.zfeat(z, base + h1 * H); f0 = feat.zfeat(z, base + h0 * H)
        mx = lambda k: max((f[k] for f in fs if f[k] is not None), default=None)
        mn = lambda k: min((f[k] for f in fs if f[k] is not None), default=None)
        out[z] = dict(W=mx('w'), T=mn('T'), F24=fe['F24'], F48=fe['F48'], F12=fe['F12'], dD24=fe['dD24'], dD48=fe['dD48'], s3=fe['s3'], s6=fe['s6'],
                      F24s=f0['F24'], F48s=f0['F48'], Tmax24=fe['Tmax24'], Tmax48=fe['Tmax48'])
    return out
def check_labels():
    rows = {r['日期']: r for r in csv.DictReader(open(lib.REPO + '/data/labels.csv', encoding='utf-8'))}
    bad = 0
    for d in days():
        r = rows.get(d.isoformat())
        if not r or r['逐日核对'] != '是': continue
        a, b = label('A|S1', d, 9, 11), label('A|S4', d, 19, 20)
        if (a, b) != (r['去程时段封路'] == '是', r['回程时段封路'] == '是'):
            bad += 1; print('不一致', d, a, b, r['去程时段封路'], r['回程时段封路'])
    print('对照 labels.csv：不一致', bad)
if __name__ == '__main__':
    check_labels()
    for seg, S in SEGS.items():
        n = sum(1 for d in days() for h0, h1 in S['slots'])
        y = sum(label(seg, d, h0, h1) for d in days() for h0, h1 in S['slots'])
        yb = sum(label(seg, d, h0, h1, cats=('B', 'S')) for d in days() for h0, h1 in S['slots'])
        print(seg, '格数', n, '天气封路', y, '其中吹雪/雪', yb)
