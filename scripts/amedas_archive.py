#!/usr/bin/env python3
"""每天存一份两条路线沿线 AMeDAS（气象厅自动观测站）的 10 分钟值，用来复盘和冬天结束时打分。

为什么要存：气象厅网站上的单站 10 分钟值（bosai/amedas/data/point/站号/YYYYMMDD_HH.json）只留 9 天左右
（2026-12-01 实测：11-23 还在，11-22 已经 404）。更早的只能到“過去の気象データ検索”一站一站下载。

做法：检查最近 --days 个完整的日子（东京时间，不含今天），仓库里没有的、或上次没取全的，就去取；
一天每站 8 个文件（00、03 … 21 时，每个装 3 小时的 10 分钟记录），内容原样保存，
存成 data/obs/amedas/YYYY/MM/YYYY-MM-DD.json.gz。取不到的文件记在 missing 里，下次运行还在保留期内就再补。

字段说明（气象厅原样）：每个时刻一条，值是 [数值, 质量码]；temp 气温 ℃，precipitation10m/1h/3h/24h 降水 mm，
snow 积雪深 cm，snow1h/6h/12h/24h 降雪 cm，wind 平均风速 m/s，windDirection 风向（16 方位，0 为静稳），
gust 当天到这一时刻为止的最大瞬间风速，gustTime、maxTempTime、minTempTime 是世界时（加 9 小时为东京时间），
visibility 视程 m、weather 天气代码（只有部分站有）。站点名单见下面的 STATIONS。

用法：python3 scripts/amedas_archive.py [--days 8]
"""
import argparse, datetime as dt, gzip, json, pathlib, sys, time, urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'obs' / 'amedas'
JST = dt.timezone(dt.timedelta(hours=9))
BASE = 'https://www.jma.go.jp/bosai/amedas/data/point/{sid}/{ymd}_{hh}.json'

# 两条路线 7 公里以内的站（2026-12-01 按气象厅站表 amedastable.json 选出），站号：名称（标高 m）；2026-12-16 又加了六站，见名单末尾
STATIONS = {
    '14163': '札幌（17）', '14136': '江別（8）', '15356': '岩見沢（42）', '15321': '美唄（16）',
    '15241': '滝川（50）', '15161': '深川（55）', '12442': '旭川（120）', '12551': '美瑛（250）',
    '12607': '白金（658，只测降水）', '12596': '上富良野（220）', '12626': '富良野（174）', '15251': '芦別（91）',
    '16091': '小樽（25）', '14116': '山口（5，札幌市手稲区，近銭函）', '14157': '手稲山（568，只测降水）',
    '14206': '恵庭島松（30）', '14296': '千歳（22）',
    # 2026-12-16 加：离路线远一些、窄雪带可能先经过的六站（12-14 道央道封路回溯时 Claude Fable 5.2 审阅建议，
    # 见 analysis/2026-12-16_1214封路与R9提前量.md）。括号里是标高和到网站引擎取样点连线的距离
    '14101': '新篠津（9，道央道江别东IC—岩见泽段以西约 8 km）', '14121': '石狩（5，札樽道钱函—札幌段约 13 km）',
    '15311': '月形（50，道央道岩见泽—美呗IC段约 19 km）', '15431': '長沼（13，道央道北广岛—惠庭段以东约 11 km）',
    '15391': '栗沢（20，只测降水，道央道江别东IC—岩见泽段约 5 km）', '15276': '浦臼（25，只测降水，道央道美呗IC—砂川段约 8 km）',
}
HOURS = ['00', '03', '06', '09', '12', '15', '18', '21']


def fetch(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'hokkaido-winter-route amedas archive'})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, None
            err = e.code
        except Exception as e:  # 网络错误
            err = type(e).__name__
        time.sleep(2 + 3 * i)
    return err, None


def day_path(d):
    return OUT / f'{d:%Y}' / f'{d:%m}' / f'{d:%Y-%m-%d}.json.gz'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--days', type=int, default=8, help='检查最近几个完整的日子（默认 8，气象厅约保留 9 天）')
    a = ap.parse_args()
    today = dt.datetime.now(JST).date()
    changed = 0
    for back in range(a.days, 0, -1):
        d = today - dt.timedelta(days=back)
        p = day_path(d)
        old = json.load(gzip.open(p)) if p.exists() else None
        # 名单后来加的站（2026-12-16 加了六站）：已存的日子还在保留期内，就把新站补进去
        new_st = [] if not old else [s for s in STATIONS if s not in old['stations'] and not any(m.startswith(s + '_') for m in old.get('missing', []))]
        if old and not old.get('missing') and not new_st:
            continue
        doc = old or {'date': d.isoformat(), 'source': '気象庁ホームページ アメダス（10 分値）', 'stations': {}, 'missing': []}
        todo = [(s, h) for s in STATIONS for h in HOURS] if not old else [tuple(x.split('_')) for x in old['missing']] + [(s, h) for s in new_st for h in HOURS]
        missing, got = [], 0
        for sid, hh in todo:
            st, js = fetch(BASE.format(sid=sid, ymd=f'{d:%Y%m%d}', hh=hh))
            if js is None:
                missing.append(f'{sid}_{hh}')
                print(f'{d} {sid} {STATIONS[sid]} {hh} 时：取不到（{st}）', file=sys.stderr)
            else:
                doc['stations'].setdefault(sid, {'name': STATIONS[sid], 'records': {}})['records'].update(js)
                got += 1
            time.sleep(0.2)
        if got == 0 and not old:
            print(f'{d}：一个文件都没取到，跳过（可能已过保留期）', file=sys.stderr)
            continue
        doc['missing'] = sorted(missing)
        doc['fetched_jst'] = dt.datetime.now(JST).strftime('%Y-%m-%d %H:%M')
        for v in doc['stations'].values():
            v['records'] = dict(sorted(v['records'].items()))
        p.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(p, 'wt', encoding='utf-8') as f:
            json.dump(doc, f, ensure_ascii=False, separators=(',', ':'))
        changed += 1
        print(f'{d}：存了 {len(doc["stations"])} 站，缺 {len(missing)} 个文件 → {p.relative_to(ROOT)}')
    print(f'完成：写了 {changed} 天。')


if __name__ == '__main__':
    main()
