"""逐时特征：每个分区每个整点的风、气温、降雪、过去 24/48 小时新雪。"""
import datetime as dt, lib
H = lib.H
O = lib.load_obs()
def g(st, t, k):
    r = O[st].get(t); return None if r is None else r[k]
def mx(vals):
    v = [x for x in vals if x is not None]; return max(v) if v else None
def mn(vals):
    v = [x for x in vals if x is not None]; return min(v) if v else None
def ssum(st, a, b, k='snow'):
    """(a, b] 的合计"""
    s, n, t = 0.0, 0, a + H
    while t <= b:
        v = g(st, t, k)
        if v is not None: s += v; n += 1
        t += H
    return s if n else None
_cache = {}
def zfeat(zone, t):
    """t 为整点（该小时结束）。返回 dict。"""
    key = (zone, t)
    if key in _cache: return _cache[key]
    units, wst, sst = lib.ZONES[zone]
    f = {}
    f['w'] = mx(g(s, t, 'wind') for s in wst)
    f['w3'] = mx(g(s, t - k * H, 'wind') for s in wst for k in range(3))          # 过去 3 个整点最大
    f['T'] = mn(g(s, t, 'temp') for s in wst)
    f['s1'] = mx(g(s, t, 'snow') for s in sst)
    f['s3'] = mx(ssum(s, t - 3 * H, t) for s in sst)
    f['s6'] = mx(ssum(s, t - 6 * H, t) for s in sst)
    f['F12'] = mx(ssum(s, t - 12 * H, t) for s in sst)
    f['F24'] = mx(ssum(s, t - 24 * H, t) for s in sst)
    f['F48'] = mx(ssum(s, t - 48 * H, t) for s in sst)
    f['F72'] = mx(ssum(s, t - 72 * H, t) for s in sst)
    # 积雪深增量：现在 − 过去 24/48 小时里的最小值
    def dd(n):
        out = []
        for s in sst:
            now = g(s, t, 'depth'); lo = mn(g(s, t - k * H, 'depth') for k in range(n + 1))
            if now is not None and lo is not None: out.append(now - lo)
        return mx(out)
    f['dD24'], f['dD48'] = dd(24), dd(48)
    f['depth'] = mx(g(s, t, 'depth') for s in sst)
    f['Tmax24'] = mx(g(s, t - k * H, 'temp') for s in wst for k in range(24))
    f['Tmax48'] = mx(g(s, t - k * H, 'temp') for s in wst for k in range(48))
    f['p24'] = mx(ssum(s, t - 24 * H, t, 'prec') for s in sst)
    f['vis'] = mn(g(s, t, 'vis') for s in set(wst + sst))
    _cache[key] = f
    return f
