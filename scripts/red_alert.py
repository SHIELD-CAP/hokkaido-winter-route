#!/usr/bin/env python3
"""网站判出明天或后天有🔴（或⬛）时，在仓库里开一条提醒（issue），@仓库主人并指派给他，GitHub 会发通知邮件。

2026-12-16 M 同意做：他的 GitHub 两步验证手机不在身边，登不了 GitHub App，所以靠 GitHub 的通知邮件收。
不花 Claude 额度；内容只有网站的等级和依据（和网站同一套规则、同一份存档），没有个人信息。

做法（site-archive.yml 每次存档后跑一次，约每 3 小时）：
- 读最新一份 data/site_log/年/月/日/时分.json.gz，看存档日期的明天、后天，两条路线有没有🔴、⬛。
- 有、而且还没有开着的提醒：新开一条（标签“红色提醒”），正文末尾用 HTML 注释记下日期和各路线等级。
- 已经开着：等级有变（比如🔴变⬛、多了一条路线）才在下面追加一条评论，不变就不吵。
- 不再是🔴（明确降到🟠或🟢；缺数据判不了时不算）：追加说明并关闭；之后再变回🔴会重新开一条。
- 日期已过：直接关闭。
- 2026-12-18 M 定（后天的提醒 2–3 小时里开了又关，邮件太多）：后天的🔴要连续两份存档（约 3 小时）都红才开；
  开着时，降到🟠以下也要连续两份才关，等级变化要连续两份一样才追加。明天的照旧，一判就发。
出错只打警告、不让工作流失败（失败也会发邮件，反而更吵）。只用标准库，GitHub Actions 自带 python3。

用法：python3 scripts/red_alert.py            （需要环境变量 GH_TOKEN、GITHUB_REPOSITORY）
      python3 scripts/red_alert.py --dry-run  （本地看会做什么，不连 GitHub）
"""
import glob
import gzip
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
LABEL = '红色提醒'
SITE = 'https://hokkaido-winter-route.netlify.app/'
LV = {'black': '⬛ 交通瘫痪', 'red': '🔴 不宜出行', 'orange': '🟠 要注意', 'green': '🟢 没有触发规则', 'gray': '⬜ 无法判定'}
RED = ('black', 'red')
DOW = '一二三四五六日'
DRY = '--dry-run' in sys.argv
REPO = os.environ.get('GITHUB_REPOSITORY', 'SHIELD-CAP/hokkaido-winter-route')
OWNER = os.environ.get('GITHUB_REPOSITORY_OWNER') or REPO.split('/')[0]
TOKEN = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN') or ''


def warn(msg):
    print(f'::warning::{msg}')


def api(method, path, body=None):
    if DRY:
        print(f'[dry-run] {method} {path}' + (f'\n{json.dumps(body, ensure_ascii=False, indent=1)}' if body else ''))
        return [] if method == 'GET' else {}
    req = urllib.request.Request(f'https://api.github.com/repos/{REPO}{path}', method=method,
                                 data=json.dumps(body).encode('utf-8') if body is not None else None,
                                 headers={'Authorization': f'Bearer {TOKEN}', 'Accept': 'application/vnd.github+json',
                                          'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'hokkaido-winter-route-red-alert'})
    with urllib.request.urlopen(req, timeout=30) as r:
        txt = r.read().decode('utf-8')
        return json.loads(txt) if txt else {}


def recent_archives(n=2):
    """最新的 n 份存档，新的在前：[(路径, 内容), ...]"""
    files = sorted(glob.glob(os.path.join(ROOT, 'data', 'site_log', '*', '*', '*', '*.json.gz')))[-n:]
    out = []
    for f in reversed(files):
        with gzip.open(f, 'rt', encoding='utf-8') as fh:
            out.append((f, json.load(fh)))
    return out


def levels_for(arc, ds):
    """一份存档里某天各路线的等级：{路线号: 等级}"""
    out = {}
    for r in (arc or {}).get('routes') or []:
        day = day_of(r, ds)
        if day:
            out[r.get('id', '?')] = day.get('level') or 'gray'
    return out


def md(d):
    return f'{d.month}/{d.day}（周{DOW[d.weekday()]}）'


def day_of(route, ds):
    for day in route.get('days') or []:
        if day and day.get('date') == ds:
            return day
    return None


def reasons_text(day, n=4):
    rs = [r for r in (day.get('reasons') or []) if r and r.get('text')]
    rs.sort(key=lambda r: {'black': 0, 'red': 1, 'orange': 2}.get(r.get('level'), 3))
    return [f"- {r['text'].strip()}" for r in rs[:n]]


def state_str(st):
    return ';'.join(f'{k}={v}' for k, v in sorted(st.items()))


def parse_marker(text, key):
    m = re.search(r'<!-- ' + key + r': ([^>]*?) -->', text or '')
    return m.group(1).strip() if m else None


def main():
    arcs = recent_archives(2)
    if not arcs:
        warn('没有找到网站判级存档，跳过')
        return
    path, arc = arcs[0]
    prev_arc = arcs[1][1] if len(arcs) > 1 else None
    run_jst = str(arc.get('run_jst') or '')
    today = date.fromisoformat(run_jst[:10])
    stamp = run_jst[5:16].replace('-', '/')          # 12/16 15:47
    routes = arc.get('routes') or []
    print('存档', os.path.relpath(path, ROOT), run_jst)

    # 开着的提醒：日期 -> issue
    issues = api('GET', f'/issues?state=open&labels={urllib.parse.quote(LABEL)}&per_page=100') or []
    open_by_date = {}
    for it in issues:
        ds = parse_marker(it.get('body'), 'alert-date')
        if ds:
            open_by_date[ds] = it

    # 日期已过：关闭
    for ds, it in open_by_date.items():
        if ds < today.isoformat():
            print('关闭过期提醒', ds, it.get('number'))
            api('PATCH', f"/issues/{it['number']}", {'state': 'closed', 'state_reason': 'completed'})

    label_ready = False
    for k in (1, 2):
        d = today + timedelta(days=k)
        ds = d.isoformat()
        levels, parts, red_names = {}, [], []
        for r in routes:
            day = day_of(r, ds)
            if not day:
                continue
            lv = day.get('level') or 'gray'
            levels[r.get('id', '?')] = lv
            name = r.get('short') or r.get('id', '?')
            if lv in RED:
                red_names.append(name)
            parts.append((name, lv, day))
        if not levels:
            continue
        has_red = any(v in RED for v in levels.values())
        top = '⬛' if 'black' in levels.values() else '🔴'
        it = open_by_date.get(ds)
        # 后天：开、关、追加都要上一份存档也一样（明天的照旧马上发）
        steady = k == 1
        pl = levels_for(prev_arc, ds)
        prev_red = any(v in RED for v in pl.values())

        if has_red:
            st = state_str(levels)
            detail = []
            for name, lv, day in parts:
                detail.append(f"**{name}**：{LV.get(lv, lv)}")
                if lv in RED or lv == 'orange':
                    if day.get('headline'):
                        detail.append(str(day['headline']).strip())
                    detail.extend(reasons_text(day))
                detail.append('')
            if not it and not steady and not prev_red:
                print('后天第一次判🔴，等下一份存档也红再开', ds, state_str(levels))
                continue
            if not it:
                if not label_ready:
                    try:
                        api('POST', '/labels', {'name': LABEL, 'color': 'B60205', 'description': '网站判明天或后天有🔴、⬛时自动开的提醒'})
                    except urllib.error.HTTPError as e:
                        if e.code != 422:     # 422＝已经有这个标签
                            raise
                    label_ready = True
                title = f"{top} {md(d)}{'、'.join(red_names)}{'交通瘫痪' if top == '⬛' else '不宜出行'}（网站判级）"
                body = '\n'.join([
                    f'@{OWNER} 网站 {stamp} 的判级存档里，**{md(d)}** 有{top}：', '',
                    *detail,
                    f'网站：{SITE} （打开时按最新数据重算，可能和这里不同）', '',
                    '这条提醒由 GitHub Actions 在每次网站判级存档（约每 3 小时）后自动检查明天、后天：等级有变会在下面追加，'
                    '降到🟠以下会说明并关闭，日期过了自动关闭。只看天气，看不到封路和封路预告；出发前请再看 NEXCO 和气象厅的发布。',
                    f'<!-- alert-date: {ds} -->', f'<!-- alert-state: {st} -->'])
                print('新开提醒', ds, st)
                api('POST', '/issues', {'title': title, 'body': body, 'labels': [LABEL], 'assignees': [OWNER]})
            else:
                prev = parse_marker(it.get('body'), 'alert-state')
                comments = api('GET', f"/issues/{it['number']}/comments?per_page=100") or []
                for c in comments:
                    v = parse_marker(c.get('body'), 'alert-state')
                    if v:
                        prev = v
                if prev != st and not steady and state_str(pl) != st:
                    print('后天的等级有变，等下一份存档一样再追加', ds, prev, '->', st)
                elif prev != st:
                    pmap = dict(x.split('=', 1) for x in (prev or '').split(';') if '=' in x)
                    lines = [f'@{OWNER} 网站 {stamp} 的存档里，{md(d)}的判级有变化：', '']
                    for name, lv, day in parts:
                        rid = next((r.get('id') for r in routes if (r.get('short') or r.get('id')) == name), None)
                        old = pmap.get(rid)
                        lines.append(f"- **{name}**：{LV.get(old, old) + ' → ' if old and old != lv else '仍是 ' if old == lv else ''}{LV.get(lv, lv)}")
                    lines.append('')
                    for name, lv, day in parts:
                        if lv in RED:
                            lines.append(f'{name}的主要依据：')
                            lines.extend(reasons_text(day, 3))
                            lines.append('')
                    lines.append(f'<!-- alert-state: {st} -->')
                    print('追加变化', ds, prev, '->', st)
                    api('POST', f"/issues/{it['number']}/comments", {'body': '\n'.join(lines)})
                else:
                    print('没有变化', ds, st)
        elif it:
            if any(v == 'gray' for v in levels.values()):
                print('有路线判不了（缺数据），先不关', ds, levels)
                continue
            if not steady and (not pl or prev_red or any(v == 'gray' for v in pl.values())):
                print('后天降到🟠以下，等下一份存档也是这样再关', ds, levels, '上一份', pl)
                continue
            now = '，'.join(f'{name} {LV.get(lv, lv)}' for name, lv, _ in parts)
            body = f'@{OWNER} 网站 {stamp} 的存档里，{md(d)}已经不是🔴了：{now}。这条提醒关闭；之后再变回🔴会重新开一条。\n<!-- alert-state: cleared -->'
            print('降级关闭', ds, levels)
            api('POST', f"/issues/{it['number']}/comments", {'body': body})
            api('PATCH', f"/issues/{it['number']}", {'state': 'closed', 'state_reason': 'completed'})


if __name__ == '__main__':
    try:
        main()
    except Exception as e:  # noqa: BLE001  出错不让存档工作流失败
        warn(f'红色提醒没做成：{type(e).__name__}: {e}')
