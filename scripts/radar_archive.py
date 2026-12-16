#!/usr/bin/env python3
"""每天存一份两条路线沿线的气象厅雷达降水强度（每 10 分钟）和解析降雪量（每小时）的取样值。

为什么要存：2026-12-14 道央道因吹雪封路，事前的模式和注意报都没有信号，事后回看雷达才看到那条窄雪带
（见 analysis/2026-12-16_1214封路与R9提前量.md）。雷达、解析降雪量能不能当判级的输入，要攒够一冬的数据才能回测，
可气象厅的瓦片只在服务器上留几天：雷达（雨雲の動き，nowc/hrpns）约 5 天（2026-12-16 实测能取到 12-11 21:00），
网页的时间滑杆只给现在和预报；解析降雪量（今後の雪，snow/snowf03h）的保留期没测过（12-16 能取到 12-11）。

存什么：不存图片，只存沿线取样点所在像素的颜色档（下面的 LEGEND）。取样点按网站引擎 site/src/engine.js 的 PTS
连成折线，每 1 km 一点（不是道路的精确走向）；每点取周围 ±2 像素（缩放级 8，一像素约 450 m）里最高的一档。
一般道（A5–A10）只取各点本身。每个时刻、每个路段存一个字符串，一个字符一个取样点：
'0'–'8' 是颜色档，'?' 是图例里没有的颜色。取不到的时刻记在 missing 里、序列里是 null，下次运行还在保留期内就再补。

瓦片取法和图例出处：https://www.jma.go.jp/bosai/jmatile/data/{产品}/{时刻}/none/{时刻}/surf/{要素}/{z}/{x}/{y}.png ，
时刻是世界时 YYYYMMDDHHMMSS；整张瓦片 404 表示这一片没有着色（2026-12-16 核对过：同一时刻邻近瓦片是 200）。
一个时刻沿线瓦片全是 404 时，再取覆盖日本北部的缩放级 4 瓦片：也是 404，就当这个时刻取不到。
图例取自气象厅网页的配置（bosai/nowc/images/legend_jp_normal_hrpns.svg、bosai/snow/table/snow.properties__*.xml），
颜色和 2026-12 取到的瓦片实测一致（雷达图例 SVG 的黄色写作 255,245,0，瓦片上是 250,245,0，两种都认）。

出处：気象庁ホームページ（雨雲の動き、今後の雪）。按气象厅网站的利用规约加工（取样、分档统计）后保存。

用法：python3 scripts/radar_archive.py [--days 3]
"""
import argparse, datetime as dt, gzip, json, math, pathlib, re, struct, sys, time, urllib.error, urllib.request, zlib
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'obs' / 'radar'
ENGINE = ROOT / 'site' / 'src' / 'engine.js'
JST = dt.timezone(dt.timedelta(hours=9))
URL = 'https://www.jma.go.jp/bosai/jmatile/data/{prod}/{t}/none/{t}/surf/{elem}/{z}/{x}/{y}.png'
Z, WIN, STEP_KM = 8, 2, 1.0
WORKERS = 6   # 同时处理几个时刻（每个时刻 4 张左右瓦片）
PROBE = [(4, 14, 5), (4, 14, 6)]   # 缩放级 4：日本北部和本州的两张

PRODUCTS = {
    'radar': {'prod': 'nowc', 'elem': 'hrpns', 'step_min': 10, 'name': '雨雲の動き（降水强度解析值）'},
    'snow': {'prod': 'snow', 'elem': 'snowf03h', 'step_min': 60, 'name': '今後の雪（解析降雪量，到该时刻为止的 3 小时）'},
}
COLORS = {(242, 242, 255): 1, (160, 210, 255): 2, (33, 140, 255): 3, (0, 65, 255): 4, (250, 245, 0): 5, (255, 245, 0): 5,
          (255, 153, 0): 6, (255, 40, 0): 7, (180, 0, 104): 8}
LEGEND = {
    'radar': ['0 无回波', '1 不到 1 mm/h', '2 1–5 mm/h', '3 5–10 mm/h', '4 10–20 mm/h', '5 20–30 mm/h', '6 30–50 mm/h', '7 50–80 mm/h', '8 80 mm/h 以上'],
    'snow': ['0 无着色', '1 不到 3 cm', '2 3–5 cm', '3 5–10 cm', '4 10–15 cm', '5 15–20 cm', '6 20–25 cm', '7 25–30 cm', '8 30 cm 以上'],
}
# 路段：网站引擎 PTS 的点号连成折线
SECTIONS = {
    '道央道 札幌—江别东IC': ['A1', 'E1'],
    '道央道 江别东IC—岩见泽': ['E1', 'E2', 'A2'],
    '道央道 岩见泽—美呗IC': ['A2', 'E3', 'E4'],
    '道央道 美呗IC—砂川、泷川之间': ['E4', 'E5', 'A3'],
    '道央道 砂川、泷川之间—深川': ['A3', 'A4'],
    '札樽道 小樽—钱函': ['B1', 'B2'],
    '札樽道 钱函—札幌': ['B2', 'A1'],
    '道央道 札幌—北广岛': ['A1', 'B4'],
    '道央道 北广岛—惠庭': ['B4', 'B5'],
    '道央道 惠庭—新千岁机场': ['B5', 'B6'],
}
POINTS = ['A5', 'A6', 'A7', 'A8', 'A9', 'A10']   # 一般道，只取点


def engine_pts():
    s = ENGINE.read_text(encoding='utf-8')
    block = s[s.index('const PTS = ['):]
    block = block[:block.index('].map(')]
    pts = {m.group(1): (m.group(2), float(m.group(3)), float(m.group(4)))
           for m in re.finditer(r"\['(\w+)',\s*'([^']+)',\s*([0-9.]+),\s*([0-9.]+)\]", block)}
    need = {p for ch in SECTIONS.values() for p in ch} | set(POINTS)
    lack = need - set(pts)
    if lack:
        raise SystemExit(f'engine.js 的 PTS 里找不到 {sorted(lack)}')
    return pts


def chain_samples(pts, chain):
    out = []
    for a, b in zip(chain, chain[1:]):
        (_, la1, lo1), (_, la2, lo2) = pts[a], pts[b]
        d = math.hypot((la2 - la1) * 110.6, (lo2 - lo1) * 81.0)
        n = max(1, int(d / STEP_KM))
        out += [(la1 + (la2 - la1) * i / n, lo1 + (lo2 - lo1) * i / n) for i in range(n)]
    _, la, lo = pts[chain[-1]]
    return out + [(la, lo)]


def gpix(lat, lon, z=Z):
    n = 2 ** z * 256
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return int(x), int(y)


# ---- PNG 解码（只用标准库；气象厅瓦片是不隔行的调色板 PNG 或 8 位 RGBA） ----
def png_decode(data):
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('不是 PNG')
    pos, idat, plte, trns = 8, [], None, None
    while pos < len(data):
        n = struct.unpack('>I', data[pos:pos + 4])[0]
        typ, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if typ == b'IHDR':
            w, h, bd, ct, _, _, il = struct.unpack('>IIBBBBB', body)
        elif typ == b'PLTE':
            plte = [tuple(body[i:i + 3]) for i in range(0, len(body), 3)]
        elif typ == b'tRNS':
            trns = body
        elif typ == b'IDAT':
            idat.append(body)
        elif typ == b'IEND':
            break
    if il:
        raise ValueError('隔行 PNG 不支持')
    chans = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ct]
    if ct in (2, 4, 6) and bd != 8:
        raise ValueError(f'不支持 {bd} 位的颜色类型 {ct}')
    bpp = max(1, chans * bd // 8)
    stride = (w * chans * bd + 7) // 8
    raw = zlib.decompress(b''.join(idat))
    rows, prev, p = [], bytearray(stride), 0
    for _ in range(h):
        f, line = raw[p], bytearray(raw[p + 1:p + 1 + stride])
        p += 1 + stride
        if f == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 255
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif f == 3:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 255
        elif f == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b, c = prev[i], (prev[i - bpp] if i >= bpp else 0)
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        elif f != 0:
            raise ValueError(f'未知的过滤类型 {f}')
        rows.append(line)
        prev = line

    def rgba(x, y):
        r = rows[y]
        if ct == 3:
            k = x * bd
            idx = (r[k // 8] >> (8 - bd - k % 8)) & ((1 << bd) - 1)
            a = trns[idx] if trns is not None and idx < len(trns) else 255
            return plte[idx] + (a,)
        if ct == 6:
            return tuple(r[4 * x:4 * x + 4])
        if ct == 2:
            c = tuple(r[3 * x:3 * x + 3])
            a = 0 if trns is not None and len(trns) == 6 and c == (trns[1], trns[3], trns[5]) else 255
            return c + (a,)
        g = r[x] if ct == 0 else r[2 * x]
        return (g, g, g, 255 if ct == 0 else r[2 * x + 1])
    return w, h, rgba


def cls_of(px):
    if px[3] == 0:
        return 0
    return COLORS.get(px[:3], -1)


def fetch(url, tries=3):
    """返回 (状态, 字节)。404 是“这一片没有着色”。"""
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'hokkaido-winter-route radar archive'})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, None
            err = e.code
        except Exception as e:
            err = type(e).__name__
        time.sleep(2 + 3 * i)
    return err, None


def sample_time(spec, t_utc, geo):
    """一个时刻：返回 (路段字符串 dict, 点字符串)，取不到返回 None 和原因。"""
    ts = t_utc.strftime('%Y%m%d%H%M%S')
    tiles, n200, errs = {}, 0, []

    def tile(tx, ty):
        nonlocal n200
        if (tx, ty) not in tiles:
            st, body = fetch(URL.format(prod=spec['prod'], t=ts, elem=spec['elem'], z=Z, x=tx, y=ty))
            if st == 200:
                n200 += 1
                tiles[(tx, ty)] = png_decode(body)
            elif st == 404:
                tiles[(tx, ty)] = None
            else:
                errs.append(f'{tx}/{ty}:{st}')
                tiles[(tx, ty)] = 'err'
            time.sleep(0.05)
        return tiles[(tx, ty)]

    def cls_at(gx, gy):
        best, unk = 0, False
        for dx in range(-WIN, WIN + 1):
            for dy in range(-WIN, WIN + 1):
                x, y = gx + dx, gy + dy
                tl = tile(x // 256, y // 256)
                if tl == 'err':
                    return 'E'
                if tl is None:
                    continue
                c = cls_of(tl[2](x % 256, y % 256))
                if c < 0:
                    unk = True
                else:
                    best = max(best, c)
        return '?' if unk and best == 0 else str(best)

    secs = {name: ''.join(cls_at(*gp) for gp in gps) for name, gps in geo['sec_gpix'].items()}
    pts = ''.join(cls_at(*gp) for gp in geo['pt_gpix'])
    if errs or any('E' in v for v in secs.values()) or 'E' in pts:
        return None, '取数出错 ' + ','.join(errs[:4])
    if n200 == 0:
        ok = False
        for z, x, y in PROBE:
            st, _ = fetch(URL.format(prod=spec['prod'], t=ts, elem=spec['elem'], z=z, x=x, y=y))
            if st == 200:
                ok = True
                break
        if not ok:
            return None, '沿线和缩放级 4 的瓦片都是 404（可能已过保留期）'
    return (secs, pts), ''


def day_path(d):
    return OUT / f'{d:%Y}' / f'{d:%m}' / f'{d:%Y-%m-%d}.json.gz'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--days', type=int, default=3, help='检查最近几个完整的日子（默认 3；雷达约保留 5 天）')
    a = ap.parse_args()
    pts = engine_pts()
    secs = {name: chain_samples(pts, ch) for name, ch in SECTIONS.items()}
    geo = {'sec_gpix': {k: [gpix(la, lo) for la, lo in v] for k, v in secs.items()},
           'pt_gpix': [gpix(pts[p][1], pts[p][2]) for p in POINTS]}
    today = dt.datetime.now(JST).date()
    changed = 0
    for back in range(a.days, 0, -1):
        d = today - dt.timedelta(days=back)
        p = day_path(d)
        old = json.load(gzip.open(p)) if p.exists() else None
        if old and not old['radar']['missing'] and not old['snow']['missing']:
            continue
        doc = old or {
            'date': d.isoformat(),
            'source': '気象庁ホームページ（雨雲の動き、今後の雪）の瓦片，沿线取样后保存；说明见 scripts/radar_archive.py',
            'legend': LEGEND,
            'geometry': {'zoom': Z, 'window_px': WIN, 'step_km': STEP_KM,
                         'points': {k: list(v) for k, v in pts.items()},
                         'sections': {k: {'chain': SECTIONS[k], 'n': len(v)} for k, v in secs.items()},
                         'point_order': POINTS},
        }
        for key, spec in PRODUCTS.items():
            blk = doc.get(key)
            times = [f'{m // 60:02d}:{m % 60:02d}' for m in range(0, 1440, spec['step_min'])]
            if blk is None:
                blk = doc[key] = {'product': f"{spec['prod']}/{spec['elem']}", 'name': spec['name'], 'times': times,
                                  'sections': {k: [None] * len(times) for k in SECTIONS}, 'points': [None] * len(times),
                                  'missing': list(times)}
            todo, still = list(blk['missing']), []

            def one(hm):
                t_jst = dt.datetime.combine(d, dt.time(int(hm[:2]), int(hm[3:])), JST)
                return sample_time(spec, t_jst.astimezone(dt.timezone.utc), geo)
            with ThreadPoolExecutor(max_workers=WORKERS) as ex:
                results = list(ex.map(one, todo))
            for hm, (res, why) in zip(todo, results):
                i = blk['times'].index(hm)
                if res is None:
                    still.append(hm)
                    print(f'{d} {key} {hm}：{why}', file=sys.stderr)
                    continue
                for k, v in res[0].items():
                    blk['sections'][k][i] = v
                blk['points'][i] = res[1]
            blk['missing'] = still
            print(f'{d} {key}：补了 {len(todo) - len(still)} 个时刻，还缺 {len(still)} 个')
        if old is None and len(doc['radar']['missing']) == len(doc['radar']['times']) and len(doc['snow']['missing']) == len(doc['snow']['times']):
            print(f'{d}：一个时刻都没取到，跳过（可能已过保留期）', file=sys.stderr)
            continue
        doc['fetched_jst'] = dt.datetime.now(JST).strftime('%Y-%m-%d %H:%M')
        p.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(p, 'wt', encoding='utf-8') as f:
            json.dump(doc, f, ensure_ascii=False, separators=(',', ':'))
        changed += 1
        print(f'{d}：写入 {p.relative_to(ROOT)}')
    print(f'完成：写了 {changed} 天。')


if __name__ == '__main__':
    main()
