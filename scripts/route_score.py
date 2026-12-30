#!/usr/bin/env python3
"""网站判级和实际封路的逐日对照（自动打分），以及给网站用的“时段开始前的等级”。

2026-12-14 加（M：两项都做，“不影响现在的计算和推理方法”）。两件事都只读已有存档，不碰判级程序 site/src/engine.js：

  python3 scripts/route_score.py score            # 打分：默认对“前 3 天”（日本时间）逐日重算，再重写汇总
  python3 scripts/route_score.py score 2026-12-03 2026-12-13   # 指定一天或一段日期
  python3 scripts/route_score.py prewindow        # 写 data/latest/prewindow.json：今天各时段开始前最后一次存档的等级

打分用的数据（都在本仓库里，由 GitHub Actions 自动收）：
  - 网站判级：data/site_log/年/月/日/时分.json.gz（约每 3 小时一份，网站同一套程序算的）
  - 实际封路：data/ihighway/events.csv（已解除的）＋ active.json（还封着的），只有道央道、札樽道；
    取数约每 1 小时一次，封闭的开始、解除只能卡在“上一次没看到”和“首次看到”之间、“最后看到”和“消失后首次没看到”之间。
  - 一般道（回程山路的道道 353、国道 237、道道 135、国道 452，旭川—美瑛—白金一段）仓库里没有封路数据：
    国交省道路情報提供システム不许转载，之前定了不写进仓库，所以这两段只记等级、不打分，要人工核对。

每个时段比三个版本：前一晚（前一天 22:30 以前最后一份存档）、当天早上（当天 07:30 以前最后一份）、
时段开始前（时段开始前最后一份）。另记“从哪一份存档起一直判🟠以上／🔴以上”，看提前了多久。

2026-12-16 加第四个版本“开始前＋实况重放”（只对一日游的去程、回程高速；其余各段、各格和“时段开始前”相同）。
存档约 3 小时一份，两份之间网页按 10 分钟一次的 AMeDAS 实况（R9）亮过又熄的🔴存档里看不到。重放用仓库里的
AMeDAS 10 分钟存档（data/obs/amedas），照网站 site/src/engine.js 的 obsCtx 和 R9 写法（门槛、测站从 engine.js 里读），
算出时段开始前 8 小时内每 10 分钟 R9 会不会触发、按现行规则（v6.5：离开始 3 小时以内🔴，3–8 小时🟠）判几级；
“开始前＋实况重放”的等级＝“时段开始前”那份存档去掉 R9 依据后的等级，和时段开始前 10 分钟那条观测的 R9 结果，取高的
（气象厅一般晚 10 分钟左右发布，开始那一刻网页能用到的就是这一条）。这是近似：其他依据仍是那份存档时的样子。

结果：判🔴或⬛并且这一段这一时段内有天气原因的封路＝中；判🔴⬛却没有＝空报；判🟠或🟢却封了＝漏报；
判🟠🟢也没封＝符合。封路的起止只能卡在两次取数之间时，只在“可能”的时间里重叠的，记“可能中”“可能漏报”。
事故、施工、作业等非天气原因的封路单独列出，不算进打分。

2026-12-30 v3（M：“做吧”，Fable 5.2 复核时提的三项）：
  - 封路另读 data/closures_nexco.csv：按 NEXCO 东日本北海道支社 X 帖核出的起止（一段一行，“开始”“解除”写准确时刻，
    卡不准时写“最早~最晚”，只知道还封着就写“某时~”）。这些时刻直接用，并把同一条路、区间重叠的 iHighway 记录卡不准的
    起止收窄到帖子的时刻；解除时刻算“封到那一刻为止”（21:00 解除＝21–24 时没封）。原来按帖子改定的格子只在临时脚本里，
    仓库的打分还写“可能”，和报给 M 的数对不上。
  - 空报分两类：同一段路在时段前后 12 小时内封过（“报早了或报晚了”），和前后 12 小时都没封（“白喊了”）。
  - 加“提前 2 天”一版：目标日两天前 12:00–22:30 的最后一份存档，就是提前两天打开网站看到的样子。
"""
import csv
import glob
import gzip
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, 'data', 'site_log')
IHW = os.path.join(ROOT, 'data', 'ihighway')
NEXCO = os.path.join(ROOT, 'data', 'closures_nexco.csv')
OUT = os.path.join(ROOT, 'data', 'score')
PREWIN = os.path.join(ROOT, 'data', 'latest', 'prewindow.json')
AMD = os.path.join(ROOT, 'data', 'obs', 'amedas')
ENGINE = os.path.join(ROOT, 'site', 'src', 'engine.js')
METHOD = 'route_score v4（2026-12-31：计划封闭单列不计分；2026-12-30：NEXCO 帖核定的封路、空报分两类、提前 2 天）'

RANK = {'black': 4, 'red': 3, 'orange': 2, 'green': 1, 'gray': 0}
EMOJI = {'black': '⬛', 'red': '🔴', 'orange': '🟠', 'green': '🟢', 'gray': '⬜'}

# 道央道的 IC、JCT，从南到北（NEXCO 的料金所顺序；苫小牧中央IC 在苫小牧西IC 和苫小牧东IC 之间，
# 札幌JCT 在北郷IC 和札幌IC 之间，深川JCT 在深川IC 北边）。不在表里的名字会被列为“对不上”，不会被当成不在路线上。
DOUO = ['大沼公園IC', '森IC', '落部IC', '八雲IC', '国縫IC', '長万部IC', '黒松内JCT', '豊浦IC', '虻田洞爺湖IC', '伊達IC',
        '室蘭IC', '登別室蘭IC', '登別東IC', '白老IC', '苫小牧西IC', '苫小牧中央IC', '苫小牧東IC', '新千歳空港IC', '千歳IC',
        '千歳恵庭JCT', '恵庭IC', '北広島IC', '輪厚スマートIC', '札幌南IC', '大谷地IC', '北郷IC', '札幌JCT', '札幌IC',
        '江別西IC', '江別東IC', '岩見沢IC', '三笠IC', '美唄IC', '奈井江砂川IC', '砂川SAスマートIC', '滝川IC', '深川IC',
        '深川JCT', '旭川鷹栖IC', '旭川北IC', '比布JCT', '和寒IC', '士別剣淵IC']
POS = {n: i for i, n in enumerate(DOUO)}

# 各段对应的高速区间。去程、回程只看行驶方向；机场线两个方向都走，都算。
SPEC = {
    'A|S1': {'road': '道央道', 'a': '札幌IC', 'b': '旭川北IC', 'dir': '下り', 'desc': '道央道 札幌IC→旭川北IC（往名寄方向）'},
    'A|S4': {'road': '道央道', 'a': '三笠IC', 'b': '札幌IC', 'dir': '上り', 'desc': '道央道 三笠IC→札幌IC（往函館方向）'},
    'B|B1': {'road': '札樽道', 'desc': '札樽道 小樽IC—札幌JCT（两个方向）'},
    'B|B2': {'road': '道央道', 'a': '新千歳空港IC', 'b': '札幌JCT', 'desc': '道央道 札幌JCT—新千歳空港IC（两个方向）'},
}
NO_DATA = {
    'A|S2': '旭川—美瑛—白金走一般道，仓库里没有一般道的封路数据',
    'A|S3': '回程山路走道道 353、国道 237、道道 135、国道 452，仓库里没有一般道的封路数据',
}
WEATHER_WORDS = ('雪', '吹雪', '風', '視界', '視程', '霧', '凍結', '雨', '冠水', '雪崩', '地吹雪')
VERS = [('d2', '提前 2 天'), ('eve', '前一晚'), ('morn', '当天早上'), ('pre', '时段开始前'), ('obs', '开始前＋实况重放')]
INV = {v: k for k, v in RANK.items()}


def jst(s):
    """'2026-12-14 09:15' → 带时区的时间；空串 → None"""
    s = (s or '').strip()
    if not s:
        return None
    return datetime.strptime(s[:16], '%Y-%m-%d %H:%M').replace(tzinfo=JST)


def fmt(t):
    return t.strftime('%m-%d %H:%M') if t else '—'


# ---------------- 存档 ----------------
_cache = {}


def archive_list():
    """[(运行时刻, 文件)]，按时间排序；时刻取路径里的年月日和文件名的时分（日本时间，和文件里的 run_jst 一致）"""
    out = []
    for f in glob.glob(os.path.join(LOG, '*', '*', '*', '*.json.gz')):
        p = f.split(os.sep)
        try:
            y, m, d, hm = int(p[-4]), int(p[-3]), int(p[-2]), os.path.basename(f)[:4]
            out.append((datetime(y, m, d, int(hm[:2]), int(hm[2:]), tzinfo=JST), f))
        except (ValueError, IndexError):
            continue
    return sorted(out)


def load(f):
    if f not in _cache:
        with gzip.open(f, 'rt', encoding='utf-8') as fh:
            _cache[f] = json.load(fh)
    return _cache[f]


def rules_of(x):
    """红、黑依据的规则号在前，其次橙"""
    rs = x.get('reasons') or []
    hi = [r.get('rule') for r in rs if r.get('level') in ('black', 'red') and r.get('rule')]
    mid = [r.get('rule') for r in rs if r.get('level') == 'orange' and r.get('rule')]
    seen, out = set(), []
    for r in hi + mid:
        if r not in seen:
            seen.add(r)
            out.append(r)
    return out


def level_wo_r9(x):
    """去掉 R9、R9o 依据后的等级（没有 R9 依据时就是原等级）；只剩绿色依据时为绿"""
    rs = x.get('reasons') or []
    if not any(r.get('rule') in ('R9', 'R9o') for r in rs):
        return x.get('level')
    return INV[max((RANK.get(r.get('level'), 0) for r in rs if r.get('rule') not in ('R9', 'R9o')), default=1) or 1]


def top_reason(x):
    rs = [r for r in (x.get('reasons') or []) if r.get('level') == x.get('level')] or (x.get('reasons') or [])
    if not rs:
        return ''
    t = re.sub(r'\s+', ' ', rs[0].get('text') or '').strip()
    return t if len(t) <= 160 else t[:159] + '…'


def items_of(arc, day):
    """一份存档里某一天的各段、各格：{键: {...}}；键是 A|S1 或 B|B1|06–09"""
    out = {}
    for r in arc.get('routes', []):
        for d in r.get('days', []):
            if d.get('date') != day:
                continue
            for s in d.get('segments') or []:
                out[f"{r['id']}|{s['id']}"] = {'route': r['id'], 'seg': s['id'], 'name': s.get('name', ''), 'time': s.get('time', ''),
                                              'level': s.get('level'), 'past': bool(s.get('past')),
                                              'rules': rules_of(s), 'reason': top_reason(s), 'level_wo_r9': level_wo_r9(s)}
            g = d.get('grid')
            if g:
                for ri, row in enumerate(g.get('rows') or []):
                    rid = row.split()[0] if isinstance(row, str) else row.get('id')
                    rname = row.split(None, 1)[1] if isinstance(row, str) and ' ' in row else (row.get('name', '') if isinstance(row, dict) else '')
                    for ci, col in enumerate(g.get('cols') or []):
                        c = g['cells'][ri][ci]
                        out[f"{r['id']}|{rid}|{col}"] = {'route': r['id'], 'seg': rid, 'name': rname, 'time': col,
                                                         'level': c.get('level'), 'past': bool(c.get('past')),
                                                         'rules': rules_of(c), 'reason': top_reason(c)}
    return out


def window(day, tstr):
    """'09:00–11:00' 或 '06–09' → (开始, 结束)"""
    m = re.match(r'\s*(\d{1,2})(?::(\d{2}))?\s*[–—-]\s*(\d{1,2})(?::(\d{2}))?', tstr or '')
    if not m:
        return None, None
    d0 = datetime.strptime(day, '%Y-%m-%d').replace(tzinfo=JST)
    a = d0 + timedelta(hours=int(m.group(1)), minutes=int(m.group(2) or 0))
    b = d0 + timedelta(hours=int(m.group(3)), minutes=int(m.group(4) or 0))
    return a, b


# ---------------- 封路 ----------------
def closures():
    out = []
    p = os.path.join(IHW, 'events.csv')
    if os.path.exists(p):
        with open(p, encoding='utf-8') as fh:
            for r in csv.DictReader(fh):
                out.append(mk_closure(r, ongoing=False))
    p = os.path.join(IHW, 'active.json')
    if os.path.exists(p):
        with open(p, encoding='utf-8') as fh:
            a = json.load(fh)
        for e in (a.get('events') or {}).values():
            out.append(mk_closure(e, ongoing=True))
    out = [c for c in out if c]
    nx = nexco_rows()
    for c in out:
        clamp(c, nx)
    return out + nx


def _span(s):
    """'2026-12-26 06:35' → (那一刻, 那一刻)；'最早~最晚' → (最早, 最晚)；'某时~' → (某时, None)；空 → (None, None)"""
    s = (s or '').strip()
    if not s:
        return None, None
    if '~' in s:
        a, b = s.split('~', 1)
        return jst(a), jst(b)
    t = jst(s)
    return t, t


def nexco_rows():
    """data/closures_nexco.csv → 和 iHighway 记录同样的字段。解除是准确时刻时，“最后看到”“消失后首次没看到”都记成前一分钟，
    这样 21:00 解除就不算进 21 时开始的时段；解除卡不准时，前者是“还封着”的时刻，后者是“已经没有”的时刻。"""
    out = []
    if not os.path.exists(NEXCO):
        return out
    one = timedelta(minutes=1)
    with open(NEXCO, encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            s0, s1 = _span(r.get('开始'))
            e0, e1 = _span(r.get('解除'))
            if not s1:
                continue
            if e0 and e1 and e0 == e1:
                last, nxt = e0 - one, e1 - one
            else:
                last, nxt = (e0 or s1), e1
            reason = r.get('原因', '')
            # 类别＝计划封闭：NEXCO 事先公告的封闭（例如 2026-12-29 起每晚 22–5 时的运搬排雪），不算天气封路（2026-12-31 加）
            planned = (r.get('类别') or '').strip() == '计划封闭'
            out.append({'kind': '通行止め', 'road': r.get('道路', ''), 'section': r.get('区间', ''), 'dir': r.get('方向', ''),
                        'reason': reason, 'weather': (not planned) and any(w in reason for w in WEATHER_WORDS), 'planned': planned,
                        'prev': s0 or s1, 'first': s1, 'last': last, 'next': nxt, 'ongoing': nxt is None,
                        'nexco': True, 'start_txt': r.get('开始', ''), 'end_txt': r.get('解除', '')})
    return out


def _dir_ok(row, c):
    return row['dir'] == '两个方向' or c['dir'] == '两个方向' or c['dir'].startswith(row['dir']) or row['dir'].startswith(c['dir'])


def _sec_overlap(x, y):
    if x['road'] != y['road']:
        return False
    if x['road'] != '道央道':
        return True          # 札樽道只有一段，机场线整段都算
    a1, b1 = ends(x['section'])
    a2, b2 = ends(y['section'])
    if not all(n in POS for n in (a1, b1, a2, b2)):
        return False
    lo1, hi1 = sorted((POS[a1], POS[b1]))
    lo2, hi2 = sorted((POS[a2], POS[b2]))
    return max(lo1, lo2) < min(hi1, hi2)


def clamp(c, rows):
    """iHighway 记录被 NEXCO 帖核定的某几段覆盖时（同一条路、方向相容、区间重叠、帖子的封闭期包住了 iHighway 看到它的时间），
    把它卡不准的开始、结束收窄到帖子的时刻"""
    R = [r for r in rows if _sec_overlap(r, c) and _dir_ok(r, c) and r['first'] <= c['first']
         and (r['next'] is None or r['last'] + timedelta(minutes=15) >= c['last'])]
    if not R:
        return
    c['prev'] = max(c['prev'], min(r['prev'] for r in R))
    if all(r.get('planned') for r in R):
        # 被计划封闭那几行核定的 iHighway 记录（iHighway 标“作業”）同样算计划封闭（2026-12-31 加）
        c['planned'] = True
        c['weather'] = False
    if all(r['next'] is not None for r in R):
        if c['next'] is not None:
            c['next'] = min(c['next'], max(r['next'] for r in R))
        else:
            # iHighway 最后一次轮询还在列、下一次轮询还没来，而帖子已经写明解除：以帖子的解除时刻为准（2026-12-30 加）
            c['next'] = max(r['next'] for r in R)
            c['ongoing'] = False
    c['clamped'] = True


def mk_closure(r, ongoing):
    first, last = jst(r.get('首次看到')), jst(r.get('最后看到'))
    if not first or not last:
        return None
    prev = jst(r.get('上一次没看到')) or first
    nxt = None if ongoing else (jst(r.get('消失后首次没看到')) or last)
    reason = r.get('原因', '')
    return {'kind': r.get('种类', ''), 'road': r.get('道路', ''), 'section': r.get('区间', ''), 'dir': r.get('方向', ''),
            'reason': reason, 'weather': any(w in reason for w in WEATHER_WORDS), 'planned': False,
            'prev': prev, 'first': first, 'last': last, 'next': nxt, 'ongoing': ongoing}


def ends(section):
    ps = [x.strip() for x in re.split(r'→|⇒|⇔|～|~|—', section) if x.strip()]
    return (ps[0], ps[-1]) if len(ps) >= 2 else (None, None)


def on_route(c, spec):
    """True／False；IC 名对不上时 None"""
    if c['road'] != spec['road']:
        return False
    if 'dir' in spec and c['dir'] != '两个方向' and not c['dir'].startswith(spec['dir']):
        return False
    if 'a' not in spec:
        return True
    a, b = ends(c['section'])
    if a not in POS or b not in POS:
        return None
    lo, hi = sorted((POS[a], POS[b]))
    r1, r2 = sorted((POS[spec['a']], POS[spec['b']]))
    return max(lo, r1) < min(hi, r2)


def overlap(c, a, b):
    """'确定'：两次都看到的时间和时段重叠；'可能'：只在卡不准的时间里重叠；''：不重叠"""
    if c['first'] < b and c['last'] >= a:
        return '确定'
    nxt = c['next'] or datetime.max.replace(tzinfo=JST)
    if c['prev'] < b and nxt > a:
        return '可能'
    return ''


def cl_text(c):
    if c.get('nexco'):
        def t(x, what):
            x = (x or '').strip()
            if not x:
                return f'{what}时刻没核到'
            if x.endswith('~'):
                return f'{x[5:-1]} 时还封着'
            if '~' in x:
                a, b = x.split('~', 1)
                return f'{a[5:]}–{b[5:]} 之间{what}'
            return f'{x[5:]} {what}'
        return f"{c['road']} {c['section']}（{c['dir']}）{c['kind']}，原因“{c['reason']}”：人工核定（data/closures_nexco.csv），{t(c['start_txt'], '开始')}，{t(c['end_txt'], '解除')}"
    tail = '还封着' if c['ongoing'] else f"{fmt(c['last'])} 最后看到，{fmt(c['next'])} 已没有"
    if c.get('clamped'):
        tail += '（起止按 NEXCO 帖收窄）'
    return (f"{c['road']} {c['section']}（{c['dir']}）{c['kind']}，原因“{c['reason']}”："
            f"{fmt(c['prev'])} 还没有，{fmt(c['first'])} 首次看到，{tail}")


# ---------------- 打分 ----------------
# 空报按同一段路在时段前后 12 小时内有没有天气封路分两类（2026-12-30 加）
FA_LABEL = {'确定': '空报（前后12小时内封过）', '可能': '空报（前后12小时内可能封过）', '': '空报（前后12小时都没封）'}
PLANNED_LABEL = '计划封闭（不计分）'


def result(level, w):
    """w：天气封路的重叠情况 '确定'／'可能'／''"""
    if level not in RANK or level == 'gray':
        return '无法判定'
    if RANK[level] >= 3:
        return {'确定': '中', '可能': '可能中', '': '空报'}[w]
    return {'确定': f'漏报（{EMOJI[level]}）', '可能': f'可能漏报（{EMOJI[level]}）', '': '符合'}[w]


# ---------------- 实况重放（R9；2026-12-16 加） ----------------
_rule, _amd = None, {}


def obs_rule():
    """从 engine.js 读 R9 的门槛和测站，保证和网站同一套"""
    global _rule
    if _rule is None:
        with open(ENGINE, encoding='utf-8') as fh:
            src = fh.read()
        m = re.search(r'const OBS_P3 = ([0-9.]+), OBS_S3 = ([0-9.]+), OBS_VIS = ([0-9.]+), OBS_AHEAD = ([0-9.]+);', src)
        r = re.search(r'const OBS_RED_AHEAD = ([0-9.]+);', src)
        t = re.search(r'const BAND_T = ([0-9.]+);', src)
        v = re.search(r"const vl = \[([^\]]*)\]\.map", src)
        o = re.search(r"const OBS_ST = \[(.*?)\];", src)
        segs = {sid: re.findall(r"'(\d+)'", ids) for sid, ids in re.findall(r"\{ id: '(S\d)'[^{}]*?obsSt: \[([^\]]*)\]", src)}
        if not (m and r and t and v and o and segs.get('S1') and segs.get('S4')):
            raise SystemExit('engine.js 里找不到 R9 的门槛或测站，重放停止')
        _rule = {'p3': float(m.group(1)), 's3': float(m.group(2)), 'vis': float(m.group(3)), 'ahead': float(m.group(4)),
                 'red_ahead': float(r.group(1)), 'cold': float(t.group(1)), 'vis_st': re.findall(r"'(\d+)'", v.group(1)),
                 'names': dict(re.findall(r"\['(\d+)', '([^']+)'\]", o.group(1))), 'st': segs}
    return _rule


def amd_day(d):
    """某天的 AMeDAS 存档：{站号: {时刻: {T, p3, s1, vis}}}，取值和网站 pickObs 一样（只取数值、不看质量码）；没有存档返回 {}"""
    if d not in _amd:
        f = os.path.join(AMD, d.strftime('%Y'), d.strftime('%m'), d.strftime('%Y-%m-%d') + '.json.gz')
        out = {}
        if os.path.exists(f):
            with gzip.open(f, 'rt', encoding='utf-8') as fh:
                doc = json.load(fh)

            def g(v, k):
                x = v.get(k)
                return x[0] if isinstance(x, list) and x and x[0] is not None else None
            for sid, stn in (doc.get('stations') or {}).items():
                recs = {}
                for k, v in (stn.get('records') or {}).items():
                    if not re.fullmatch(r'\d{14}', k) or not v:
                        continue
                    t = datetime(int(k[:4]), int(k[4:6]), int(k[6:8]), int(k[8:10]), int(k[10:12]), tzinfo=JST)
                    recs[t] = {'T': g(v, 'temp'), 'p3': g(v, 'precipitation3h'), 's1': g(v, 'snow1h'), 'vis': g(v, 'visibility')}
                out[sid] = recs
        _amd[d] = out
    return _amd[d]


def st_ctx(recs, tL, R):
    """照网站 obsCtx：最新一条的过去 3 小时降水；这 3 小时气温是否都 ≤0.5 ℃（至少 12 条）；最近 3 个整点的 1 小时降雪相加；
    最近 1 小时 10 分钟视程低于 500 m 的次数"""
    ts = [t for t in recs if t <= tL]
    if not ts:
        return None
    tl = max(ts)
    temps = [recs[t]['T'] for t in ts if t > tl - timedelta(hours=3) and recs[t]['T'] is not None]
    h0 = tl.replace(minute=0, second=0, microsecond=0)
    s1 = [recs[h0 - timedelta(hours=k)]['s1'] if (h0 - timedelta(hours=k)) in recs else None for k in range(3)]
    vis = [recs[t]['vis'] for t in ts if t > tl - timedelta(hours=1) and recs[t]['vis'] is not None]
    return {'t': tl, 'p3': recs[tl]['p3'], 'cold': len(temps) >= 12 and all(x <= R['cold'] for x in temps),
            's3': sum(s1) if all(x is not None for x in s1) else None,
            'visLow': sum(1 for x in vis if x < R['vis']), 'visMin': min(vis) if vis else None}


def r9_eval(seg, t, R, recs):
    """时刻 t 的 R9：('P' 降水支路 | 'SV' 降雪＋视程支路 | 'S' 只有降雪 | None, 说明)；实况超过 90 分钟没更新算没有"""
    ctx = {sid: st_ctx(recs.get(sid, {}), t, R) for sid in R['names']}
    latest = max((c['t'] for c in ctx.values() if c), default=None)
    if latest is None or t - latest > timedelta(minutes=90):
        return None, '实况缺'
    ms = [(sid, ctx[sid]) for sid in R['st'][seg] if ctx.get(sid)]
    nm = lambda sid: R['names'].get(sid, sid)
    pr = sorted([(sid, c) for sid, c in ms if c['p3'] is not None and c['p3'] >= R['p3'] and c['cold']], key=lambda x: -x[1]['p3'])
    sn = sorted([(sid, c) for sid, c in ms if c['s3'] is not None and c['s3'] >= R['s3']], key=lambda x: -x[1]['s3'])
    vl = [(sid, ctx[sid]) for sid in R['vis_st'] if ctx.get(sid) and ctx[sid]['visLow'] >= 2]
    if pr:
        return 'P', '、'.join(f"{nm(sid)} 3 小时降水 {c['p3']:g} mm" for sid, c in pr)
    if sn and vl:
        return 'SV', '、'.join(f"{nm(sid)} 3 小时降雪 {c['s3']:g} cm" for sid, c in sn) + '，' + '、'.join(f"{nm(sid)}最近 1 小时视程 {c['visLow']} 次不到 {R['vis']:g} m" for sid, c in vl)
    if sn:
        return 'S', '只有降雪：' + '、'.join(f"{nm(sid)} 3 小时降雪 {c['s3']:g} cm" for sid, c in sn)
    return None, ''


VIS_ST = (('15356', '岩见泽'), ('14163', '札幌'))


def vis_ref(a):
    """开始前 6 小时（a−6h 到 a−1h 的 6 个整点）岩见泽、札幌的 AMeDAS 实测视程：最低多少 km、不到 1 km 的整点几个。
    只作参考，不计分（2026-12-31 加，M 同意的第 6 条）。两冬回测：回程 19–20 时，岩见泽 13–18 时不到 1 km 的整点有 3 个以上的 5 天，
    5 天回程那段都封着；最低不到 0.5 km 的 10 天里封 7 天（scripts 外的试算，见 analysis/2026-12-31_年初暴雪监测.md）。"""
    out = {}
    for sid, nm in VIS_ST:
        vals = []
        for k in range(6, 0, -1):
            t = a - timedelta(hours=k)
            r = amd_day(t.date()).get(sid, {}).get(t)
            if r and r['vis'] is not None:
                vals.append(r['vis'] / 1000)
        out[nm] = None if not vals else {'n': len(vals), 'min_km': round(min(vals), 2), 'lt1': sum(1 for v in vals if v < 1.0)}
    return out


def replay(segkey, a):
    """一日游去程、回程高速：时段开始前 8 小时到开始前 10 分钟，每 10 分钟的 R9 等级（按现行规则）"""
    R = obs_rule()
    seg = segkey.split('|')[1]
    d = a.date()
    recs = {}
    for dd in (d - timedelta(days=1), d):
        for sid, rr in amd_day(dd).items():
            recs.setdefault(sid, {}).update(rr)
    if not recs:
        return None
    n = int(R['ahead'] * 6)
    seq = []
    for k in range(n, 0, -1):
        t = a - timedelta(minutes=10 * k)
        kind, why = r9_eval(seg, t, R, recs)
        if kind in ('P', 'SV'):
            lv = 'red' if (a - t) <= timedelta(hours=R['red_ahead']) else 'orange'
        elif kind == 'S':
            lv = 'orange'
        else:
            lv = None
        seq.append((t, lv, why, kind))
    runs = []
    for t, lv, why, kind in seq:
        if lv and runs and runs[-1]['level'] == lv and runs[-1]['_t'] == t - timedelta(minutes=10):
            runs[-1]['to'], runs[-1]['_t'] = t.strftime('%H:%M'), t
        elif lv:
            runs.append({'from': t.strftime('%H:%M'), 'to': t.strftime('%H:%M'), 'level': lv, 'why': why, '_t': t})
    for r in runs:
        r.pop('_t')
    last = seq[-1]
    return {'rule': f"R9：3 小时降水 ≥{R['p3']:g} mm 且气温都 ≤{R['cold']:g} ℃，或降雪 ≥{R['s3']:g} cm 且视程不到 {R['vis']:g} m 至少 2 次；"
                    f"离开始 {R['red_ahead']:g} 小时以内🔴，{R['red_ahead']:g}–{R['ahead']:g} 小时🟠；只有降雪 ≥{R['s3']:g} cm 判🟠",
            'at_start': last[1], 'at_start_obs': last[0].strftime('%H:%M'), 'at_start_why': last[2],
            'missing_steps': sum(1 for x in seq if x[2] == '实况缺'), 'runs': runs}


def score_day(day, arcs, cls):
    d0 = datetime.strptime(day, '%Y-%m-%d').replace(tzinfo=JST)
    eve_t, morn_t = d0 - timedelta(hours=1, minutes=30), d0 + timedelta(hours=7, minutes=30)
    # 结构取当天之前最后一份含这一天的存档
    base = None
    for t, f in arcs:
        if t < d0 + timedelta(days=1) and day in [x.get('date') for r in load(f).get('routes', []) for x in r.get('days', [])]:
            base = (t, f)
    if not base:
        return None
    skeleton = items_of(load(base[1]), day)
    hist = [(t, f) for t, f in arcs if d0 - timedelta(days=8) <= t < d0 + timedelta(days=1)]
    rows = []
    for key, sk in skeleton.items():
        a, b = window(day, sk['time'])
        if not a:
            continue
        segkey = '|'.join(key.split('|')[:2])
        vers = {}
        for vk, cut in (('eve', eve_t), ('morn', morn_t), ('pre', a)):
            pick = None
            for t, f in hist:
                if t <= cut and t < a:
                    it = items_of(load(f), day).get(key)
                    if it and not it['past']:
                        pick = (t, f, it)
            if vk == 'eve' and pick and pick[0] < d0 - timedelta(hours=12):
                pick = None   # 前一天中午以前的不算“前一晚”
            if vk == 'morn' and (morn_t >= a or (pick and pick[0] < d0)):
                pick = None   # 早上 07:30 以前就开始的时段，没有“当天早上”这一版；当天零点后没有存档也不算
            vers[vk] = None if not pick else {'run_jst': pick[0].strftime('%Y-%m-%d %H:%M'), 'level': pick[2]['level'],
                                              'rules': pick[2]['rules'], 'reason': pick[2]['reason'],
                                              'level_wo_r9': pick[2].get('level_wo_r9', pick[2]['level'])}
        # 提前 2 天（2026-12-30 加）：两天前 12:00–22:30 的最后一份存档
        lo2, hi2 = d0 - timedelta(days=2) + timedelta(hours=12), d0 - timedelta(days=2) + timedelta(hours=22, minutes=30)
        pick = None
        for t, f in hist:
            if lo2 <= t <= hi2:
                it = items_of(load(f), day).get(key)
                if it and not it['past']:
                    pick = (t, f, it)
        vers['d2'] = None if not pick else {'run_jst': pick[0].strftime('%Y-%m-%d %H:%M'), 'level': pick[2]['level'],
                                            'rules': pick[2]['rules'], 'reason': pick[2]['reason']}
        # 第四版：开始前＋实况重放（只有一日游去程、回程高速）
        rp = replay(segkey, a) if segkey in ('A|S1', 'A|S4') else None
        pre = vers.get('pre')
        if pre and rp is not None:
            lv0 = pre['level_wo_r9'] or pre['level']
            lv = lv0 if RANK.get(lv0, 0) >= RANK.get(rp['at_start'] or 'gray', 0) else rp['at_start']
            vers['obs'] = dict(pre, level=lv, replay_at=rp['at_start_obs'] if lv == rp['at_start'] and lv != lv0 else None,
                               r9_dropped=lv != pre['level'] and lv == lv0)
        else:
            vers['obs'] = pre
        # 从哪一份起一直判🟠以上、🔴以上（到时段开始前为止）
        seq = []
        for t, f in hist:
            if t < a:
                it = items_of(load(f), day).get(key)
                if it and not it['past']:
                    seq.append((t, it['level']))
        lead = {}
        for name, need in (('orange', 2), ('red', 3)):
            since = None
            for t, lvl in reversed(seq):
                if RANK.get(lvl, 0) >= need:
                    since = t
                else:
                    break
            lead[name] = None if not since else {'since': since.strftime('%Y-%m-%d %H:%M'),
                                                  'hours_before': round((a - since).total_seconds() / 3600, 1)}
        # 封路
        spec = SPEC.get(segkey)
        wx, other, unmatched, planned, w = [], [], [], [], ''
        if spec:
            for c in cls:
                if c['kind'] != '通行止め':
                    continue
                on = on_route(c, spec)
                if on is False:
                    continue
                ov = overlap(c, a, b)
                if not ov:
                    continue
                if c.get('planned') and on:
                    planned.append(cl_text(c) + f'〔重叠：{ov}〕')
                    continue
                if on is None:
                    unmatched.append(cl_text(c) + f'〔IC 名不在表里，重叠：{ov}〕')
                elif c['weather']:
                    wx.append(cl_text(c) + f'〔重叠：{ov}〕')
                    if ov == '确定' or not w:
                        w = '确定' if ov == '确定' else (w or '可能')
                else:
                    other.append(cl_text(c) + f'〔重叠：{ov}〕')
        near = ''
        if spec:
            a12, b12 = a - timedelta(hours=12), b + timedelta(hours=12)
            for c in cls:
                if c['kind'] != '通行止め' or not c['weather'] or not on_route(c, spec):
                    continue
                ov = overlap(c, a12, b12)
                if ov == '确定':
                    near = '确定'
                    break
                if ov == '可能':
                    near = '可能'
        res = {}
        for vk, _ in VERS:
            v = vers.get(vk)
            if not v:
                res[vk] = '—'
            elif not spec:
                res[vk] = '无自动封路数据'
            elif planned and not w:
                res[vk] = PLANNED_LABEL
            else:
                res[vk] = result(v['level'], w)
                if res[vk] == '空报':
                    res[vk] = FA_LABEL[near]
        rows.append({'key': key, 'route': sk['route'], 'seg': sk['seg'], 'name': sk['name'], 'time': sk['time'],
                     'window': [a.strftime('%Y-%m-%d %H:%M'), b.strftime('%Y-%m-%d %H:%M')],
                     'road': spec['desc'] if spec else NO_DATA.get(segkey, ''),
                     'versions': vers, 'lead': lead, 'weather_closure': w, 'near12': near, 'replay': rp,
                     'vis_ref': vis_ref(a) if spec else None,
                     'weather_closures': wx, 'other_closures': other, 'unmatched': unmatched, 'planned_closures': planned, 'result': res})
    # 当天路线上封过、但不在各段时段里的天气封路（例如去程时段以外的道央道封路）
    day_a, day_b = d0, d0 + timedelta(days=1)
    seen_in, outside = set(), []
    for row in rows:
        for s in row['weather_closures']:
            seen_in.add(s.split('〔')[0])
    for segkey, spec in SPEC.items():
        for c in cls:
            if c['kind'] == '通行止め' and c['weather'] and on_route(c, spec) and overlap(c, day_a, day_b):
                t = cl_text(c)
                if t not in seen_in and t not in outside:
                    outside.append(t)
    return {'date': day, 'method': METHOD, 'generated_jst': datetime.now(JST).strftime('%Y-%m-%d %H:%M'),
            'structure_from': base[0].strftime('%Y-%m-%d %H:%M'), 'rows': rows, 'weather_closures_outside_windows': outside}


def day_md(s):
    L = lambda v: '—' if not v else EMOJI.get(v['level'], '⬜') + ('（实况 ' + v['replay_at'] + '）' if v.get('replay_at') else
                                                                  '（' + v['run_jst'][5:] + ('，去掉 R9' if v.get('r9_dropped') else '') + '）')
    out = [f"# {s['date']} 网站判级和实际封路对照", '',
           f"自动生成（{s['method']}，{s['generated_jst']}）。版本：提前 2 天＝两天前 12:00–22:30 的最后一份存档；前一晚＝前一天 22:30 以前最后一份存档；当天早上＝07:30 以前最后一份；"
           "时段开始前＝时段开始前最后一份；开始前＋实况重放＝时段开始前那份去掉 R9 后的等级和开始前 10 分钟 AMeDAS 实况重放出的 R9 取高的"
           "（只有一日游的去程、回程高速，其余同“时段开始前”）。括号里是存档时刻，写“实况”的是那条观测的时刻。"
           "封路只有道央道、札樽道（iHighway，约每小时取一次；NEXCO 帖核定过的起止见 data/closures_nexco.csv，优先用）。"
           "空报分两类：同一段路前后 12 小时内封过，和前后 12 小时都没封。机场线判🔴而没封的，市区一般道拥堵、JR 停运本仓库没有数据。", '']
    for rid, title in (('A', '一日游'), ('B', '机场线')):
        rs = [r for r in s['rows'] if r['route'] == rid]
        if not rs:
            continue
        out += [f'## {title}', '', '| 段 | 时段 | 提前 2 天 | 前一晚 | 当天早上 | 时段开始前 | 开始前＋实况重放 | 实际（天气封路） | 结果（五版） | 一直🟠以上从 |', '|---|---|---|---|---|---|---|---|---|---|']
        for r in rs:
            segkey = '|'.join(r['key'].split('|')[:2])
            if segkey in SPEC:
                act = {'确定': '封了', '可能': '可能封了', '': '没封'}[r['weather_closure']]
                if not r['weather_closure'] and r.get('planned_closures'):
                    act = 'NEXCO 公告的计划封闭'
                if rid == 'B' and not r['weather_closure'] and any(v and RANK.get(v['level'], 0) >= 3 for v in r['versions'].values()):
                    act = '没封（市区拥堵没有数据）'
            else:
                act = '无数据'
            res = ' / '.join(r['result'].get(k, '—') for k, _ in VERS)
            lo = r['lead']['orange']
            since = '—' if not lo else '{}（提前 {} 小时）'.format(lo['since'][5:], lo['hours_before'])
            out.append(f"| {r['name']} | {r['time']} | {L(r['versions'].get('d2'))} | {L(r['versions']['eve'])} | {L(r['versions']['morn'])} | "
                       f"{L(r['versions']['pre'])} | {L(r['versions'].get('obs'))} | {act} | {res} | {since} |")
        out.append('')
    rps = [r for r in s['rows'] if r.get('replay')]
    if rps:
        out += ['## 实况重放（R9，一日游去程、回程高速）', '', f"规则：{rps[0]['replay']['rule']}。按 AMeDAS 10 分钟存档，从时段开始前 8 小时到前 10 分钟逐条算。", '']
        for r in rps:
            rp = r['replay']
            runs = '；'.join(f"{x['from']}–{x['to']} {EMOJI[x['level']]}（{x['why']}）" if x['from'] != x['to'] else f"{x['from']} {EMOJI[x['level']]}（{x['why']}）" for x in rp['runs']) or '没有触发'
            st = EMOJI[rp['at_start']] + '（' + rp['at_start_why'] + '）' if rp['at_start'] else '没有触发'
            miss = f"；其中 {rp['missing_steps']} 个时刻实况缺" if rp['missing_steps'] else ''
            out.append(f"- {r['name']} {r['time']}：开始前 10 分钟（{rp['at_start_obs']}）{st}。开始前 8 小时内：{runs}{miss}。")
        out.append('')
    vrs = [r for r in s['rows'] if r.get('vis_ref')]
    if vrs:
        out += ['## 岩见泽、札幌实测视程（开始前 6 小时的整点值，参考，不计分）', '',
                '2026-12-31 加。一日游回程高速另写网站规则 R10（2026-12-31 起上线，网站 v6.12）会不会亮：岩见泽开始前 6 小时里不到 1 km 的整点有 3 个以上就判🔴。两冬回测：这样的 5 天回程那段都封着，但只接住 9 个封路日里的 5 个。12-31 以前网站还没有这条，这里是按实测补算的。其余各段只列数值。', '']
        for r in vrs:
            parts = []
            for nm, v in r['vis_ref'].items():
                parts.append(f"{nm} 没有数据" if not v else f"{nm} 最低 {v['min_km']:g} km、不到 1 km 的整点 {v['lt1']} 个（共 {v['n']} 个整点）")
            act = {'确定': '封了', '可能': '可能封了', '': '没封'}[r['weather_closure']]
            if r['key'].startswith('A|S4'):   # 候选规则只在一日游回程高速上回测过
                iw = r['vis_ref'].get('岩见泽')
                verdict = '岩见泽没有数据，R10 判断不了' if not iw else f"R10 {'会' if iw['lt1'] >= 3 else '不会'}判🔴"
                out.append(f"- {r['name']} {r['time']}：{'；'.join(parts)}。{verdict}；实际{act}。")
            else:
                out.append(f"- {r['name']} {r['time']}：{'；'.join(parts)}。实际{act}。")
        out.append('')
    det = [r for r in s['rows'] if r['weather_closures'] or r['other_closures'] or r['unmatched'] or r.get('planned_closures')]
    if det:
        out += ['## 和时段重叠的封路', '']
        for r in det:
            for x in r['weather_closures']:
                out.append(f"- {r['name']} {r['time']}：天气 · {x}")
            for x in r.get('planned_closures') or []:
                shown = [n for k, n in VERS if r['versions'].get(k) and 'R6' in (r['versions'][k].get('rules') or [])]
                out.append(f"- {r['name']} {r['time']}：计划封闭（不计分） · {x}；网站{'在' + '、'.join(shown) + '版标出了' if shown else '各版都没有标出（v6.11 起标出）'}")
            for x in r['other_closures']:
                out.append(f"- {r['name']} {r['time']}：非天气（不计分） · {x}")
            for x in r['unmatched']:
                out.append(f"- {r['name']} {r['time']}：{x}")
        out.append('')
    if s['weather_closures_outside_windows']:
        out += ['## 当天路线上封过、但不在评分时段里的天气封路', ''] + [f'- {x}' for x in s['weather_closures_outside_windows']] + ['']
    return '\n'.join(out)


RES_ORDER = ['中', '可能中', '空报', '空报（前后12小时内封过）', '空报（前后12小时内可能封过）', '空报（前后12小时都没封）',
             '漏报（🟠）', '可能漏报（🟠）', '漏报（🟢）', '可能漏报（🟢）', '符合', PLANNED_LABEL, '无自动封路数据', '无法判定', '—']


def summary(all_days):
    out = ['# 网站判级和实际封路对照：汇总', '',
           f'自动生成（{METHOD}，{datetime.now(JST).strftime("%Y-%m-%d %H:%M")}），共 {len(all_days)} 天'
           f'（{all_days[0]["date"]} 到 {all_days[-1]["date"]}）。每天的明细在 days/ 里。', '',
           '- 中：判🔴⬛，这一段这一时段内有天气原因的封路；空报：判🔴⬛但没有（2026-12-30 起分两类：同一段路前后 12 小时内封过，和前后 12 小时都没封）；漏报：判🟠或🟢却封了；符合：判🟠🟢也没封。',
           '- 版本：提前 2 天（两天前 12:00–22:30 最后一份，2026-12-30 加）、前一晚、当天早上、时段开始前、开始前＋实况重放。',
           '- 封路的起止：iHighway 约每小时取一次，卡不准；NEXCO 帖核定过的（data/closures_nexco.csv）直接用帖子的时刻，并把重叠的 iHighway 记录收窄。解除时刻算封到那一刻为止。',
           '- “可能”：封路的开始或解除卡在两次取数之间，只在卡不准的那段时间里和时段重叠。',
           '- 封路数据只有道央道、札樽道（iHighway）。回程山路、旭川—美瑛—白金走一般道，没有自动数据，只记等级。',
           '- 事故、施工、作业等非天气原因的封路不算进打分，在每天的明细里单独列出。',
           '- NEXCO 事先公告的计划封闭（data/closures_nexco.csv 里类别写“计划封闭”的，例如 2026-12-29 起每晚 22 时到次日 5 时的运搬排雪）不算天气封路：'
           '和它重叠、又没有天气封路的时段记“计划封闭（不计分）”，不算中、空报、漏报；它也不算“前后 12 小时内封过”（2026-12-31 加）。',
           '- 开始前＋实况重放（2026-12-16 加）：只对一日游去程、回程高速。存档约 3 小时一份，两份之间网页按 10 分钟一次的 AMeDAS 实况（R9）'
           '亮过又熄的🔴存档里看不到；这一版用 AMeDAS 10 分钟存档照网站的写法重放 R9（按现行规则 v6.5），和“时段开始前”那份存档去掉 R9 后的等级取高的。'
           '其余各段、各格和“时段开始前”相同。2026-12-16 以前的日子，网站当时用的是 v6.4（离开始 8 小时以内的 R9 都判🔴）。',
           '- 机场线判🔴而没封的格子记空报，但市区一般道拥堵、JR 停运本仓库没有数据，空报不等于那天走得顺。', '']
    for vk, vn in VERS:
        cnt = {}
        for s in all_days:
            for r in s['rows']:
                k = r['result'].get(vk, '—')
                cnt[k] = cnt.get(k, 0) + 1
        out.append(f'**{vn}**：' + '，'.join(f'{k} {cnt[k]}' for k in RES_ORDER if cnt.get(k)))
        out.append('')
    out += ['## 有封路、空报或漏报的日子', '', '| 日期 | 段 | 时段 | 提前 2 天 | 前一晚 | 当天早上 | 时段开始前 | 开始前＋实况重放 |', '|---|---|---|---|---|---|---|---|']
    for s in all_days:
        for r in s['rows']:
            if any(r['result'].get(k, '—') not in ('符合', '—', '无自动封路数据', '无法判定', PLANNED_LABEL) for k, _ in VERS):
                out.append(f"| {s['date']} | {r['name']} | {r['time']} | " + ' | '.join(r['result'].get(k, '—') for k, _ in VERS) + ' |')
    out.append('')
    return '\n'.join(out)


def cmd_score(args):
    arcs = archive_list()
    cls = closures()
    today = datetime.now(JST).date()
    if not args:
        days = [today - timedelta(days=i) for i in (3, 2, 1)]
    elif len(args) == 1:
        days = [date.fromisoformat(args[0])]
    else:
        a, b = date.fromisoformat(args[0]), date.fromisoformat(args[1])
        days = [a + timedelta(days=i) for i in range((b - a).days + 1)]
    for d in days:
        if d >= today:
            continue
        s = score_day(d.isoformat(), arcs, cls)
        if not s:
            print(d, '没有含这一天的存档，跳过')
            continue
        p = os.path.join(OUT, 'days', d.strftime('%Y'), d.strftime('%m'))
        os.makedirs(p, exist_ok=True)
        with open(os.path.join(p, d.strftime('%d') + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(s, fh, ensure_ascii=False, indent=1)
        with open(os.path.join(p, d.strftime('%d') + '.md'), 'w', encoding='utf-8') as fh:
            fh.write(day_md(s))
        print(d, '已打分', sum(1 for r in s['rows'] if r['weather_closure']), '格有天气封路')
    alls = []
    for f in sorted(glob.glob(os.path.join(OUT, 'days', '*', '*', '*.json'))):
        with open(f, encoding='utf-8') as fh:
            alls.append(json.load(fh))
    if alls:
        with open(os.path.join(OUT, 'summary.md'), 'w', encoding='utf-8') as fh:
            fh.write(summary(alls))


def cmd_prewindow():
    """今天各段、各格：时段开始前最后一份存档的等级（还没开始的，先放到现在为止最新一份的）"""
    now = datetime.now(JST)
    day = now.strftime('%Y-%m-%d')
    d0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    arcs = [(t, f) for t, f in archive_list() if d0 - timedelta(days=1) <= t <= now]
    out = {'date': day, 'generated_jst': now.strftime('%Y-%m-%d %H:%M'), 'method': METHOD,
           'note': '各段、各格在时段开始前最后一份存档里的等级（网站同一套程序算的，存档约每 3 小时一份）', 'items': {}}
    if arcs:
        skeleton = items_of(load(arcs[-1][1]), day)
        for key, sk in skeleton.items():
            a, _ = window(day, sk['time'])
            if not a:
                continue
            pick = None
            for t, f in arcs:
                if t < a:
                    it = items_of(load(f), day).get(key)
                    if it and not it['past']:
                        pick = (t, it)
            if pick:
                out['items'][key] = {'level': pick[1]['level'], 'run_jst': pick[0].strftime('%Y-%m-%d %H:%M'),
                                     'rules': pick[1]['rules'], 'reason': pick[1]['reason'], 'started': a <= now}
    os.makedirs(os.path.dirname(PREWIN), exist_ok=True)
    with open(PREWIN, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print('prewindow', day, len(out['items']), '项')


if __name__ == '__main__':
    if len(sys.argv) >= 2 and sys.argv[1] == 'score':
        cmd_score(sys.argv[2:])
    elif len(sys.argv) >= 2 and sys.argv[1] == 'prewindow':
        cmd_prewindow()
    else:
        print(__doc__)
        sys.exit(2)
