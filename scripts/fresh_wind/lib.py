"""“新雪×风”回测公用：封路区间（带原因）、逐时实测、分区。只读仓库，不写。"""
import collections, csv, datetime as dt, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get('HWR_REPO') or os.path.abspath(os.path.join(HERE, '..', '..'))
OBS = os.path.join(REPO, 'data', 'obs', 'etrn')   # 气象厅“過去の気象データ検索”逐时实测，由 fetch_etrn.py 生成
sys.path.insert(0, REPO + '/scripts/labels')
import x_labels as XL
H = dt.timedelta(hours=1)
SEASONS = [(dt.date(2025, 11, 1), dt.date(2026, 3, 31)), (dt.date(2026, 11, 1), dt.date(2026, 12, 29))]
NOW_OPEN = dt.datetime(2026, 12, 30, 6, 0)   # “还封着”的行，暂按这个时刻截断

def rcat(reason):
    """原因分类：B 吹雪（含視界不良）、S 雪、J 除雪、I 凍結、None 非天气"""
    if not reason: return None
    if '吹雪' in reason or '視界' in reason: return 'B'
    if '除雪' in reason: return 'J'
    if '凍結' in reason: return 'I'
    if '雪' in reason: return 'S'
    return None

def spans_from_posts():
    """{(road, unit, sign): [(t0, t1, cat, known_start)]}，2025-26 冬和 2026-11-01～11-29（X 帖原文）"""
    ev, cover = XL.load()
    warn = set()
    state = collections.defaultdict(dict)   # k -> {cat: (t0, known)}
    spans = collections.defaultdict(list)
    covd = sorted({a + dt.timedelta(days=k) for a, b in cover for k in range((b - a).days + 1)})
    covset = set(covd)
    prev = None
    def flush(t):
        for k, st in state.items():
            for c, (t0, kn) in st.items(): spans[k].append((t0, t, c, kn))
        state.clear()
    for e in ev:
        d = e['t'].date()
        if d not in covset or e['type'] not in ('開始', '解除', '原因変更'): continue
        if prev and (d - prev).days > 1 and any((prev + dt.timedelta(days=i)) not in covset for i in range(1, (d - prev).days)):
            flush(dt.datetime.combine(prev + dt.timedelta(days=1), dt.time()))
        prev = d
        newc, oldc = rcat(e['new']), (rcat(e['old']) if e['old'] else None)
        d0 = dt.datetime.combine(d, dt.time())
        for road, a, arrow, b in e['pairs']:
            us, ds = XL.units_dirs(road, a, arrow, b, warn)
            for u in us:
                for s in ds:
                    k = (u[0], u[1], s); st = state[k]
                    if e['type'] == '開始':
                        if newc and newc not in st:
                            # 同一段已有别的天气原因在封：不另开，沿用原来的
                            if not st: st[newc] = (e['t'], True)
                    elif e['type'] == '解除':
                        if newc:
                            if not st: spans[k].append((d0, e['t'], newc, False))
                            for c, (t0, kn) in st.items(): spans[k].append((t0, e['t'], c, kn))
                            st.clear()
                    else:
                        if oldc and st:
                            for c, (t0, kn) in st.items(): spans[k].append((t0, e['t'], c, kn))
                            st.clear()
                        if newc and not st: st[newc] = (e['t'], True)
    if prev: flush(dt.datetime.combine(prev + dt.timedelta(days=1), dt.time()))
    return spans, warn

def spans_from_csv():
    """closures_nexco.csv（2026-12）。起止写成“最早~最晚”的：开始取最早，解除取最晚。"""
    spans = collections.defaultdict(list)
    P = lambda s: dt.datetime.strptime(s.strip(), '%Y-%m-%d %H:%M')
    for r in csv.DictReader(open(REPO + '/data/closures_nexco.csv', encoding='utf-8')):
        if (r.get('类别') or '').strip() == '计划封闭': continue   # NEXCO 事先公告的封闭（2026-12-31 加类别列）
        c = rcat(r['原因'])
        if not c: continue
        road = r['道路'][:2]
        a, b = r['区间'].split('—')
        pos = XL.POS[road]; lo, hi = sorted((pos[a], pos[b]))
        st = r['开始'].split('~'); en = r['解除'].split('~')
        t0 = P(st[0]); t0late = P(st[-1]) if st[-1].strip() else t0
        t1 = P(en[-1]) if en[-1].strip() else NOW_OPEN
        ds = {'两个方向': ['+', '-'], '下り': ['+'], '上り': ['-']}[r['方向']]
        for i in range(lo, hi):
            for s in ds: spans[(road, i, s)].append((t0, t1, c, True, t0late))
    return spans

def all_spans():
    a, warn = spans_from_posts()
    b = spans_from_csv()
    out = collections.defaultdict(list)
    for k, v in a.items(): out[k] += [x + (x[0],) for x in v]
    for k, v in b.items(): out[k] += v
    return out, warn

D = XL.POS['道央']; S = XL.POS['札樽']
def rng(road, a, b):
    p = XL.POS[road]; return {(road, i) for i in range(p[a], p[b])}
# 分区：名字 -> (小段集合, 风站, 雪站)
ZONES = collections.OrderedDict([
    ('江別（札幌IC—江別東IC）', (rng('道央', '札幌IC', '江別東IC'), ['江別'], ['新篠津', '札幌'])),
    ('岩見沢（江別東IC—三笠IC）', (rng('道央', '江別東IC', '三笠IC'), ['岩見沢'], ['岩見沢'])),
    ('美唄（三笠IC—奈井江砂川IC）', (rng('道央', '三笠IC', '奈井江砂川IC'), ['美唄'], ['美唄'])),
    ('滝川（奈井江砂川IC—深川JCT）', (rng('道央', '奈井江砂川IC', '深川JCT'), ['滝川'], ['滝川'])),
    ('深川（深川JCT—旭川鷹栖IC）', (rng('道央', '深川JCT', '旭川鷹栖IC'), ['深川'], ['深川'])),
    ('札樽西（小樽IC—銭函IC）', (rng('札樽', '小樽IC', '銭函IC'), ['小樽', '山口'], ['小樽'])),
    ('札樽東（銭函IC—札幌JCT）', (rng('札樽', '銭函IC', '札幌JCT'), ['山口', '石狩', '札幌'], ['札幌', '石狩'])),
    ('道央南1（札幌JCT—北広島IC）', (rng('道央', '札幌南IC', '札幌JCT') | rng('道央', '北広島IC', '札幌南IC'), ['札幌', '恵庭島松'], ['札幌', '恵庭島松'])),
    ('道央南2（北広島IC—新千歳空港IC）', (rng('道央', '新千歳空港IC', '北広島IC'), ['恵庭島松', '千歳'], ['恵庭島松', '千歳'])),
])
A_ZONES = list(ZONES)[:5]; B_ZONES = list(ZONES)[5:]

def load_obs():
    """{站: {datetime(该小时结束): dict(prec,temp,wind,snow,depth,vis)}}"""
    out = {}
    for fn in os.listdir(OBS):
        if not fn.endswith('.csv'): continue
        o = {}
        for r in csv.DictReader(open(os.path.join(OBS, fn), encoding='utf-8')):
            t = dt.datetime.fromisoformat(r['date']) + int(r['hour']) * H
            f = lambda k: float(r[k]) if r[k] != '' else None
            o[t] = dict(prec=f('prec'), temp=f('temp'), wind=f('wind'), dir=r['dir'], snow=f('snow'), depth=f('depth'), vis=f('vis'), rh=f('rh'))
        out[fn[:-4]] = o
    return out

def in_season(t):
    d = t.date() if isinstance(t, dt.datetime) else t
    return any(a <= d <= b for a, b in SEASONS)
