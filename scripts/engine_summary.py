#!/usr/bin/env python3
"""定时任务（做法 B，2026-11-28 晚起）用：让 GitHub 用网站同一个程序（site/src/engine.js）取数、判级，再把结果摘要打印出来。

做法：
1. 触发 GitHub Actions 的“网站判级存档”（site-archive.yml），等它跑完（默认最多等 90 秒，一般 40–60 秒就完；--wait 秒数 可改），
   再把本仓库更新到最新；GitHub 上取 Open-Meteo 不受云端额度限制，算出的等级和网站当时显示的一样。
   定时任务里 bash 默认 2 分钟超时，提示词要求这条命令把超时设成 5 分钟。
2. 触发不了或等不到，就用仓库里最新的一份存档，并写明它是几点算的。
3. 仓库里 12 小时内一份存档都没有，或加了 --local，就在临时目录里自己跑一次 scripts/site-archive.js
   （Open-Meteo 取不到时它改用仓库副本）。
4. 核对是不是“这一轮”的结果（2026-11-29 按第三轮审阅加）：存档距现在 40 分钟以内，并且用的气象厅天气预报
   是最近一次定时发布（05、11、17 时）的那一版。不是就在摘要第一行写“⚠ 不是这一轮的结果”，退出码 3。
输出：
- 屏幕上的摘要：每条路线、每天、每段（格）的等级和依据短句，以及提醒和缺的数据；
- /tmp/engine_state.json：按 state/*.json 的格式写好的“程序”一栏（a_engine、b_engine），定时任务写回仓库时照抄；
  其中 current 为 false 时不是这一轮的结果，不能照抄。
- /tmp/engine_summary.txt：和屏幕上一样的摘要（屏幕输出被截断时读它）。
两个文件都在打印摘要之前写好，输出被管道截断也不受影响。进度（触发、等待、更新仓库）即时写到 stderr，
进程中途被杀也留得下前面几步。
退出码：0 拿到这一轮的结果；3 拿到了，但不是这一轮的；2 一份都没拿到，或脚本出错（错误写在摘要里）。
用法：python3 scripts/engine_summary.py --run evening   （晚间日报：明天起 7 天）
      python3 scripts/engine_summary.py --run morning   （晨间复查：今天、明天）
      加 --no-dispatch 只读仓库里已有的存档；加 --local 不触发 GitHub，直接在云端跑一次网站程序。
"""
import argparse, contextlib, datetime as dt, glob, gzip, io, json, os, re, shutil, subprocess, sys, time

REPO = 'SHIELD-CAP/hokkaido-winter-route'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JST = dt.timezone(dt.timedelta(hours=9))
LV = {'black': '⬛', 'red': '🔴', 'orange': '🟠', 'green': '🟢', 'gray': '⬜'}
RANK = {'black': 4, 'red': 3, 'orange': 2, 'gray': 1, 'green': 0}
DOW = '一二三四五六日'


def sh(cmd, cwd=None):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=cwd)


def last_line(r):
    t = (r.stderr or r.stdout or '').strip().splitlines()
    return t[-1][:200] if t else f'退出码 {r.returncode}'


def log(msg):
    """进度即时写到 stderr（摘要本身缓冲到最后才写，进程中途被杀时至少留下这些）。"""
    try:
        sys.stderr.write(msg + '\n')
        sys.stderr.flush()
    except Exception:
        pass


def dispatch_and_wait(timeout=90):
    t0 = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=10)
    log('触发 GitHub 上的“网站判级存档”……')
    r = sh(f'gh api -X POST repos/{REPO}/actions/workflows/site-archive.yml/dispatches -f ref=main')
    if r.returncode:
        log('  触发失败：' + last_line(r))
        return False, '触发 GitHub 上的“网站判级存档”失败：' + last_line(r)
    start = time.time()
    end = start + timeout
    status = '已触发'
    while True:
        left = end - time.time()
        if left <= 0:
            break
        time.sleep(min(10, left))
        q = sh(f"gh api 'repos/{REPO}/actions/workflows/site-archive.yml/runs?per_page=5'")
        if q.returncode:
            log(f'  等了 {time.time() - start:.0f} 秒：查运行状态失败（{last_line(q)}）')
            continue
        try:
            runs = json.loads(q.stdout).get('workflow_runs', [])
        except Exception:
            continue
        mine = [x for x in runs if dt.datetime.fromisoformat(x['created_at'].replace('Z', '+00:00')) >= t0]
        status = mine[0]['status'] if mine else '还没排上'
        log(f'  等了 {time.time() - start:.0f} 秒：{status}')
        if mine and mine[0]['status'] == 'completed':
            return mine[0]['conclusion'] == 'success', f"GitHub 上的“网站判级存档”运行结束：{mine[0]['conclusion']}"
    return False, f'触发了 GitHub 上的“网站判级存档”，等了 {timeout} 秒还没跑完（{status}），改用仓库里已有的最新一份'


def update_repo():
    log('把仓库更新到最新……')
    r = sh('git fetch --depth 1 origin main && git reset --hard origin/main', cwd=ROOT)
    return r.returncode == 0, last_line(r)


def newest_log(root):
    fs = sorted(glob.glob(os.path.join(root, 'data/site_log/*/*/*/*.json.gz')))
    return fs[-1] if fs else None


def run_local():
    log('在云端自己跑一次网站程序……')
    tmp = '/tmp/hwr_engine'
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(ROOT, tmp, ignore=shutil.ignore_patterns('.git'))
    before = newest_log(tmp)
    head = sh('git rev-parse HEAD', cwd=ROOT)
    sha = head.stdout.strip() if head.returncode == 0 else ''
    r = sh(f'GITHUB_SHA={sha} node scripts/site-archive.js' if sha else 'node scripts/site-archive.js', cwd=tmp)
    f = newest_log(tmp)
    if r.returncode or f == before:
        # 没写出新文件：不要把仓库里原有的旧存档当成这次跑出来的
        return None, '在云端自己跑网站程序失败：' + last_line(r)
    return f, '在云端自己跑了一次网站程序'


def report_dt(text, now):
    """'11/29 17:00 发布' → 东京时间 datetime；读不出返回 None（跨年时按前一年算）"""
    m = re.search(r'(\d{1,2})/(\d{1,2}) (\d{1,2}):(\d\d)', text or '')
    if not m:
        return None
    mo, d, h, mi = map(int, m.groups())
    y = now.year - (1 if mo > now.month + 1 else 0)
    try:
        return dt.datetime(y, mo, d, h, mi, tzinfo=JST)
    except ValueError:
        return None


def expected_issue(now):
    """最近一次已经发出（留 30 分钟余量）的气象厅天气预报定时发布时刻：05、11、17 时"""
    cands = []
    for back in (0, 1):
        day = (now - dt.timedelta(days=back)).date()
        for h in (5, 11, 17):
            t = dt.datetime(day.year, day.month, day.day, h, 0, tzinfo=JST)
            if t <= now - dt.timedelta(minutes=30):
                cands.append(t)
    return max(cands)


def rt_of(text):
    m = re.match(r'［([^］]+)］', text or '')
    return m.group(1) if m else ''


def item(level, reasons, span, past=False, missing=None):
    if past:
        return ['已过']
    if level == 'green':
        return ['🟢']
    if level == 'gray':
        return ['⬜', '缺' + '、'.join(missing or []) if missing else '缺数据']
    top = next((r for r in reasons or [] if r.get('level') == level), {})
    return [LV.get(level, level), rt_of(top.get('text', '')) or '其他', top.get('rule', ''), span]


def afternoon_return(date, grid):
    """（2026-11-29 回程雪带改看 15–20 时后不再调用，留作对照）回程高速判红只来自雪带时用：两侧网格里离回程路线 5 公里内的格点，当天 13–20 时（每小时值的结束时刻）0.5 ℃ 以下的降水。"""
    if not grid:
        return '两侧网格取不到，下午的雪量没法核对'
    tt = grid.get('time') or []
    idx = [i for i, t in enumerate(tt) if t.startswith(date) and 13 <= int(t[11:13]) <= 20]
    if len(idx) < 8:
        return '两侧网格没有这一天 13–20 时的数据（MSM 只算到两三天后）'
    pts = [k for k, p in enumerate(grid['points']) if p[3] is not None and p[3] <= 5]
    best3 = tot = 0.0
    for k in pts:
        v = []
        for i in idx:
            pr, te = grid['prec'][k][i], grid['temp'][k][i]
            v.append((pr or 0) / 10 if te is not None and te <= 5 else 0.0)
        tot = max(tot, sum(v))
        best3 = max(best3, max(sum(v[j:j + 3]) for j in range(len(v) - 2)))
    return (f"两侧网格（{grid.get('fetched_jst', '')} 取数）离回程路线 5 公里内 {len(pts)} 个格点，当天 13–20 时 0.5 ℃ 以下降水："
            f"3 小时最大 {best3:.1f} mm，8 小时合计最多 {tot:.1f} mm")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', choices=['evening', 'morning'], required=True)
    ap.add_argument('--no-dispatch', action='store_true')
    ap.add_argument('--local', action='store_true', help='不触发 GitHub，直接在云端跑一次网站程序')
    ap.add_argument('--wait', type=int, default=90, help='触发后最多等几秒（默认 90）')
    a = ap.parse_args()
    sh('git config core.hooksPath .githooks', cwd=ROOT)   # 启用 .githooks/commit-msg：提交说明里的 Claude 对话链接自动去掉（仓库是公开的）
    buf = io.StringIO()
    out = None
    err = None
    with contextlib.redirect_stdout(buf):
        try:
            out = body(a)
        except SystemExit:
            pass
        except Exception as e:  # 任何意外都把已经得到的摘要和错误写出来，不留空白
            import traceback
            tb = traceback.format_exc().strip().splitlines()
            where = ' '.join(x.strip() for x in tb[-3:-1]) if len(tb) >= 3 else ''
            err = f'摘要脚本出错：{type(e).__name__}: {e}（{where}）'
            out = None
    text = buf.getvalue()
    if err:
        text = '⚠ ' + err + '\n' + text
        log(err)
    try:
        with open('/tmp/engine_summary.txt', 'w', encoding='utf-8') as fh:
            fh.write(text)
        if out is not None:
            with open('/tmp/engine_state.json', 'w', encoding='utf-8') as fh:
                json.dump(out, fh, ensure_ascii=False, indent=1)
            text += '\n已写 /tmp/engine_state.json（state 里“程序”一栏 a_engine、b_engine 照抄它）；摘要全文另存在 /tmp/engine_summary.txt\n'
    except OSError as e:
        text += f'\n写文件失败：{e}\n'
    try:
        sys.stdout.write(text)
        sys.stdout.flush()
    except BrokenPipeError:
        pass
    if out is None:
        sys.exit(2)
    if not out.get('current'):
        sys.exit(3)


def log_age(f, now):
    m = re.search(r'site_log/(\d{4})/(\d\d)/(\d\d)/(\d\d)(\d\d)\.json\.gz$', f or '')
    if not m:
        return None
    t = dt.datetime(*map(int, m.groups()), tzinfo=JST)
    return (now - t).total_seconds() / 3600


def body(a):
    notes = []
    now = dt.datetime.now(JST)
    if a.local:
        f, msg = run_local()
        notes.append(msg)
    else:
        if not a.no_dispatch:
            ok, msg = dispatch_and_wait(a.wait)
            notes.append(msg)
            u, umsg = update_repo()
            if not u:
                notes.append('更新仓库失败：' + umsg)
        f = newest_log(ROOT)
        now = dt.datetime.now(JST)
        if not f or log_age(f, now) > 12:
            f, msg = run_local()
            notes.append(msg)
    now = dt.datetime.now(JST)
    age_h = log_age(f, now) if f else None
    if not f:
        print('⚠ 程序的等级：一份都没拿到。' + '；'.join(notes))
        return None
    J = json.load(gzip.open(f))
    # --local 的结果在 /tmp/hwr_engine 一类目录里，它也以 /tmp/hwr 开头，所以要带上分隔符比（第四轮审阅建议改第 18 条）
    rel = os.path.relpath(f, ROOT) if f.startswith(ROOT + os.sep) else f + '（云端本地运行的结果，没有存进仓库）'

    # 是不是这一轮的结果：存档距现在 40 分钟以内，并且用的是最近一次定时发布的气象厅天气预报
    src = {s.get('name', ''): s for s in J.get('sources', [])}
    def rt_of_src(prefix):
        s = next((v for k, v in src.items() if k.startswith(prefix)), None)
        return (s or {}).get('reportTime') or ''
    fc_txt = rt_of_src('气象厅 天气预报与一周预报（石狩')
    fc_dt = report_dt(fc_txt, now)
    want = expected_issue(now)
    stale = []
    if age_h is None or age_h > 40 / 60:
        stale.append(f"这份是 {J.get('run_jst')} 算的，距现在约 {(age_h or 0) * 60:.0f} 分钟（要 40 分钟以内）")
    if not fc_dt:
        stale.append('读不出它用的气象厅天气预报是几点发布的')
    elif fc_dt < want:
        stale.append(f'它用的气象厅天气预报是 {fc_dt:%m/%d %H:%M} 发布的，最近一次定时发布是 {want:%m/%d %H:%M}')
    current = not stale
    if not current:
        print('⚠ 不是这一轮的结果：' + '；'.join(stale) + '。按提示词第三节的办法重跑；仍拿不到时，等级写⬜“程序结果没拿到”，下面的内容只能当参考。')
    print(f"程序（网站同一个程序）的结果：{rel}，{J.get('run_jst')} 算的（距现在约 {(age_h or 0):.1f} 小时），代码提交 {str(J.get('commit') or '')[:7] or '未知'}，规则 {J.get('rules')}")
    for n in notes:
        print('  取得过程：' + n)
    inp = J.get('inputs', {})
    msm = inp.get('msm', {})
    msm_init = ''
    if msm.get('init'):
        try:
            msm_init = dt.datetime.fromisoformat(msm['init'].replace('Z', '+00:00')).astimezone(JST).strftime('%m/%d %H:%M')
        except ValueError:
            msm_init = msm['init']
    print('  它用的气象厅产品（日本时间）：天气预报 ' + (fc_txt or '未知')
          + '；早期注意情報 ' + (rt_of_src('气象厅 早期注意信息（石狩') or '未知')
          + '；危险度时间序列 ' + (rt_of_src('气象厅 危险度时间序列（石狩') or '未知')
          + '；警报、注意报 ' + (rt_of_src('气象厅 警报、注意报（石狩') or '未知') + '（石狩、空知、后志）、'
          + (rt_of_src('气象厅 警报、注意报（上川') or '未知') + '（上川、留萌）')
    msm_src = {'live': '直接取', 'repo': '仓库副本（直接取失败）',
               'inputs': f"直接取失败，改用本程序 {msm.get('inputs_file', '')} 那次直接取到的数据（比仓库副本新）"}.get(msm.get('source'), msm.get('source'))
    print(f"  MSM：{msm_src}，起算 {msm_init or '未知'}")
    # MSM 用了回退或起算超过 14 小时：雪带（去程封路几乎全靠它接住）是按旧一轮算的，要让写报告的人看得到（第四轮审阅建议改第 13 条）
    try:
        msm_age = (now - dt.datetime.fromisoformat(msm['init'].replace('Z', '+00:00')).astimezone(JST)).total_seconds() / 3600 if msm.get('init') else None
    except ValueError:
        msm_age = None
    if msm.get('source') != 'live' or msm_age is None or msm_age > 14:
        print(f"⚠ MSM 不是新的一轮：{msm_src}，起算 {msm_init or '未知'}" + (f'，距现在约 {msm_age:.0f} 小时' if msm_age is not None else '') + '。雪带（去程封路几乎都靠它接住）是按这一轮算的。')
    bad = [f"{k}（{v.get('source')}{'：' + str(v.get('err'))[:80] if v.get('err') else ''}）" for k, v in inp.items() if v.get('source') in ('error', 'missing')]
    if bad:
        print('  程序没取到的输入：' + '；'.join(bad))
    for s in J.get('sources', []):
        if s.get('status') in ('error', 'stale'):
            print(f"  数据自检 {s['status']}：{s['name']}｜{s.get('note', '')[:150]}")
    for b in J.get('banners', []):
        print(f"  页面提示：{b.get('text', '')[:200]}")

    try:
        grid = json.load(open(os.path.join(ROOT, 'data', 'latest', 'msm_grid.json'), encoding='utf-8'))
    except Exception:
        grid = None
    today = now.date()
    rng = (1, 8) if a.run == 'evening' else (0, 2)
    state_days = []
    for rt in J['routes']:
        print(f"\n== {rt['short']}")
        for d in rt['days']:
            ds = dt.date.fromisoformat(d['date'])
            k = (ds - today).days
            if not (rng[0] <= k < rng[1]):
                continue
            print(f"\n{ds.month}/{ds.day}({DOW[ds.weekday()]}) D+{k} {LV.get(d['level'], d['level'])} {d.get('headline', '')}" + (f"（缺：{'、'.join(d['missing'])}）" if d.get('missing') else ''))
            jm = d.get('jma') or {}
            for fc in (jm.get('forecast') or [])[:4]:
                print(f"  气象厅预报 {fc.get('area', '')}：{fc.get('zh', '')}" + (f"；{fc['windZh']}" if fc.get('windZh') else ''))
            for e in (jm.get('early') or [])[:6]:
                print(f"  早期注意情報 {e.get('area', '')}：{e.get('item', '')}［{e.get('level', '')}］{e.get('period', '')}")
            if jm.get('earlyNote'):
                print(f"  早期注意情報：{jm['earlyNote']}")
            sd = next((x for x in state_days if x['date'] == d['date']), None)
            if not sd:
                sd = {'date': d['date']}
                state_days.append(sd)
            if d.get('segments'):
                sd['a_engine'] = {}
                for s in d['segments']:
                    sd['a_engine'][s['name'].split('（')[0]] = item(s['level'], s.get('reasons'), s.get('time', '').replace(':00', ''), s.get('past'), d.get('missing'))
                    if s.get('past'):
                        print(f"  {s['name']} {s['time']}：已过")
                        continue
                    rs = [r for r in s.get('reasons', []) if RANK.get(r.get('level'), 0) >= 2]
                    print(f"  {s['name']} {s['time']} {LV.get(s['level'], s['level'])}" + ('' if rs else '（没有触发规则）'))
                    for r in rs[:6]:
                        print(f"    - {LV.get(r['level'])} {r.get('rule', '')}：{r.get('short', '')}")
                        if RANK.get(r.get('level'), 0) >= 3 and r.get('text'):
                            print(f"      全文：{r['text'][:400]}")
            if d.get('grid'):
                g = d['grid']
                sd['b_engine'] = {}
                for ci, col in enumerate(g['cols']):
                    cells = [(g['rows'][ri], row[ci]) for ri, row in enumerate(g['cells'])]
                    if all(c.get('past') for _, c in cells):
                        sd['b_engine'][col] = ['已过']
                        continue
                    live = [(rn, c) for rn, c in cells if not c.get('past')]
                    rn, worst = max(live, key=lambda x: RANK.get(x[1]['level'], 0))
                    sd['b_engine'][col] = item(worst['level'], worst.get('reasons'), rn.split(' ', 1)[-1], False, d.get('missing'))
                    for rn2, c in live:
                        rs = [r for r in c.get('reasons', []) if RANK.get(r.get('level'), 0) >= 2]
                        if rs:
                            print(f"  {col} {rn2.split(' ', 1)[-1]} {LV.get(c['level'])}：" + '；'.join(f"{r.get('rule', '')} {r.get('short', '')}" for r in rs[:4]))
                if all(v == ['🟢'] for v in sd['b_engine'].values()):
                    print('  六个时段两段路都没有触发规则')
            for n in d.get('notes', [])[:8]:
                print(f"  提醒：{n}")
    return {'file': rel, 'run_jst': J.get('run_jst'), 'commit': str(J.get('commit') or '')[:7], 'rules': J.get('rules'),
            'msm': msm, 'age_hours': round(age_h or 0, 1), 'current': current, 'stale': stale,
            'forecast_issued': fc_txt, 'notes': notes, 'days': state_days}


if __name__ == '__main__':
    main()
