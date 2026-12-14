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

结果：判🔴或⬛并且这一段这一时段内有天气原因的封路＝中；判🔴⬛却没有＝空报；判🟠或🟢却封了＝漏报；
判🟠🟢也没封＝符合。封路的起止只能卡在两次取数之间时，只在“可能”的时间里重叠的，记“可能中”“可能漏报”。
事故、施工、作业等非天气原因的封路单独列出，不算进打分。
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
OUT = os.path.join(ROOT, 'data', 'score')
PREWIN = os.path.join(ROOT, 'data', 'latest', 'prewindow.json')
METHOD = 'route_score v1（2026-12-14）'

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
VERS = [('eve', '前一晚'), ('morn', '当天早上'), ('pre', '时段开始前')]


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
                                              'rules': rules_of(s), 'reason': top_reason(s)}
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
    return [c for c in out if c]


def mk_closure(r, ongoing):
    first, last = jst(r.get('首次看到')), jst(r.get('最后看到'))
    if not first or not last:
        return None
    prev = jst(r.get('上一次没看到')) or first
    nxt = None if ongoing else (jst(r.get('消失后首次没看到')) or last)
    reason = r.get('原因', '')
    return {'kind': r.get('种类', ''), 'road': r.get('道路', ''), 'section': r.get('区间', ''), 'dir': r.get('方向', ''),
            'reason': reason, 'weather': any(w in reason for w in WEATHER_WORDS),
            'prev': prev, 'first': first, 'last': last, 'next': nxt, 'ongoing': ongoing}


def ends(section):
    ps = [x.strip() for x in re.split(r'→|⇒|⇔|～|~|—', section) if x.strip()]
    return (ps[0], ps[-1]) if len(ps) >= 2 else (None, None)


def on_route(c, spec):
    """True／False；IC 名对不上时 None"""
    if c['road'] != spec['road']:
        return False
    if 'dir' in spec and not c['dir'].startswith(spec['dir']):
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
    tail = '还封着' if c['ongoing'] else f"{fmt(c['last'])} 最后看到，{fmt(c['next'])} 已没有"
    return (f"{c['road']} {c['section']}（{c['dir']}）{c['kind']}，原因“{c['reason']}”："
            f"{fmt(c['prev'])} 还没有，{fmt(c['first'])} 首次看到，{tail}")


# ---------------- 打分 ----------------
def result(level, w):
    """w：天气封路的重叠情况 '确定'／'可能'／''"""
    if level not in RANK or level == 'gray':
        return '无法判定'
    if RANK[level] >= 3:
        return {'确定': '中', '可能': '可能中', '': '空报'}[w]
    return {'确定': f'漏报（{EMOJI[level]}）', '可能': f'可能漏报（{EMOJI[level]}）', '': '符合'}[w]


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
                                              'rules': pick[2]['rules'], 'reason': pick[2]['reason']}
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
        wx, other, unmatched, w = [], [], [], ''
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
                if on is None:
                    unmatched.append(cl_text(c) + f'〔IC 名不在表里，重叠：{ov}〕')
                elif c['weather']:
                    wx.append(cl_text(c) + f'〔重叠：{ov}〕')
                    if ov == '确定' or not w:
                        w = '确定' if ov == '确定' else (w or '可能')
                else:
                    other.append(cl_text(c) + f'〔重叠：{ov}〕')
        res = {}
        for vk, _ in VERS:
            v = vers.get(vk)
            if not v:
                res[vk] = '—'
            elif not spec:
                res[vk] = '无自动封路数据'
            else:
                res[vk] = result(v['level'], w)
        rows.append({'key': key, 'route': sk['route'], 'seg': sk['seg'], 'name': sk['name'], 'time': sk['time'],
                     'window': [a.strftime('%Y-%m-%d %H:%M'), b.strftime('%Y-%m-%d %H:%M')],
                     'road': spec['desc'] if spec else NO_DATA.get(segkey, ''),
                     'versions': vers, 'lead': lead, 'weather_closure': w,
                     'weather_closures': wx, 'other_closures': other, 'unmatched': unmatched, 'result': res})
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
    L = lambda v: '—' if not v else EMOJI.get(v['level'], '⬜') + '（' + v['run_jst'][5:] + '）'
    out = [f"# {s['date']} 网站判级和实际封路对照", '',
           f"自动生成（{s['method']}，{s['generated_jst']}）。版本：前一晚＝前一天 22:30 以前最后一份存档；当天早上＝07:30 以前最后一份；"
           "时段开始前＝时段开始前最后一份。括号里是存档时刻。封路只有道央道、札樽道（iHighway，约每小时取一次）。", '']
    for rid, title in (('A', '一日游'), ('B', '机场线')):
        rs = [r for r in s['rows'] if r['route'] == rid]
        if not rs:
            continue
        out += [f'## {title}', '', '| 段 | 时段 | 前一晚 | 当天早上 | 时段开始前 | 实际（天气封路） | 结果（三版） | 一直🟠以上从 |', '|---|---|---|---|---|---|---|---|']
        for r in rs:
            segkey = '|'.join(r['key'].split('|')[:2])
            if segkey in SPEC:
                act = {'确定': '封了', '可能': '可能封了', '': '没封'}[r['weather_closure']]
            else:
                act = '无数据'
            res = ' / '.join(r['result'][k] for k, _ in VERS)
            lo = r['lead']['orange']
            since = '—' if not lo else '{}（提前 {} 小时）'.format(lo['since'][5:], lo['hours_before'])
            out.append(f"| {r['name']} | {r['time']} | {L(r['versions']['eve'])} | {L(r['versions']['morn'])} | "
                       f"{L(r['versions']['pre'])} | {act} | {res} | {since} |")
        out.append('')
    det = [r for r in s['rows'] if r['weather_closures'] or r['other_closures'] or r['unmatched']]
    if det:
        out += ['## 和时段重叠的封路', '']
        for r in det:
            for x in r['weather_closures']:
                out.append(f"- {r['name']} {r['time']}：天气 · {x}")
            for x in r['other_closures']:
                out.append(f"- {r['name']} {r['time']}：非天气（不计分） · {x}")
            for x in r['unmatched']:
                out.append(f"- {r['name']} {r['time']}：{x}")
        out.append('')
    if s['weather_closures_outside_windows']:
        out += ['## 当天路线上封过、但不在评分时段里的天气封路', ''] + [f'- {x}' for x in s['weather_closures_outside_windows']] + ['']
    return '\n'.join(out)


RES_ORDER = ['中', '可能中', '空报', '漏报（🟠）', '可能漏报（🟠）', '漏报（🟢）', '可能漏报（🟢）', '符合', '无自动封路数据', '无法判定', '—']


def summary(all_days):
    out = ['# 网站判级和实际封路对照：汇总', '',
           f'自动生成（{METHOD}，{datetime.now(JST).strftime("%Y-%m-%d %H:%M")}），共 {len(all_days)} 天'
           f'（{all_days[0]["date"]} 到 {all_days[-1]["date"]}）。每天的明细在 days/ 里。', '',
           '- 中：判🔴⬛，这一段这一时段内有天气原因的封路；空报：判🔴⬛但没有；漏报：判🟠或🟢却封了；符合：判🟠🟢也没封。',
           '- “可能”：封路的开始或解除卡在两次取数之间，只在卡不准的那段时间里和时段重叠。',
           '- 封路数据只有道央道、札樽道（iHighway）。回程山路、旭川—美瑛—白金走一般道，没有自动数据，只记等级。',
           '- 事故、施工、作业等非天气原因的封路不算进打分，在每天的明细里单独列出。', '']
    for vk, vn in VERS:
        cnt = {}
        for s in all_days:
            for r in s['rows']:
                k = r['result'][vk]
                cnt[k] = cnt.get(k, 0) + 1
        out.append(f'**{vn}**：' + '，'.join(f'{k} {cnt[k]}' for k in RES_ORDER if cnt.get(k)))
        out.append('')
    out += ['## 有封路、空报或漏报的日子', '', '| 日期 | 段 | 时段 | 前一晚 | 当天早上 | 时段开始前 |', '|---|---|---|---|---|---|']
    for s in all_days:
        for r in s['rows']:
            if any(r['result'][k] not in ('符合', '—', '无自动封路数据', '无法判定') for k, _ in VERS):
                out.append(f"| {s['date']} | {r['name']} | {r['time']} | " + ' | '.join(r['result'][k] for k, _ in VERS) + ' |')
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
