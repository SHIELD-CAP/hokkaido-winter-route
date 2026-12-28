#!/usr/bin/env python3
"""把界面层 ui/ui.html 和取数判定层 src/engine.js 合成一个 dist/index.html。
生产版去掉样例数据，首屏显示“正在取数据”。"""
import re, pathlib, sys

root = pathlib.Path(__file__).parent

# 去掉 JS 注释（2026-12-28 加）：注释是写给改代码的人看的，不随网页发出去，网页也小一截。字符串、模板字符串、正则里的 // 和 /* 不动
WORD = re.compile(r'[A-Za-z0-9_$\u0080-\uffff]+')
BEFORE_REGEX = {'return', 'typeof', 'case', 'in', 'of', 'delete', 'void', 'throw', 'new', 'else', 'do', 'instanceof', 'await'}


def strip_js(src):
    out, i, n, depth, last = [], 0, len(src), [], ''   # depth：各层模板字符串 ${…} 里还没合上的花括号数；last：上一个有意义的记号

    def cut(j):   # 整行都是注释时，连缩进和换行一起去掉
        while out and out[-1] in (' ', '\t'):
            out.pop()
        if (not out or out[-1].endswith('\n')) and src[j:j + 1] == '\n':
            return j + 1
        out.append(' ')
        return j

    while i < n:
        c = src[i]
        if src.startswith('//', i):
            j = src.find('\n', i)
            i = cut(n if j < 0 else j)
        elif src.startswith('/*', i):
            i = cut(src.index('*/', i) + 2)
        elif c in '"\'':
            j = i + 1
            while src[j] != c:
                j += 2 if src[j] == '\\' else 1
            out.append(src[i:j + 1]); i = j + 1; last = 'x'
        elif c == '`' or (c == '}' and depth and depth[-1] == 0):
            if c == '}':
                depth.pop()
            j = i + 1
            while True:
                if src[j] == '\\':
                    j += 2
                elif src[j] == '`':
                    j += 1; last = 'x'; break
                elif src.startswith('${', j):
                    j += 2; depth.append(0); last = '('; break
                else:
                    j += 1
            out.append(src[i:j]); i = j
        elif c == '/' and (not last or last in BEFORE_REGEX or last in '(,=:[!&|?{};+-*%~^<>'):
            j, in_class = i + 1, False
            while src[j] != '/' or in_class:
                if src[j] == '\n':
                    sys.exit('strip_js：正则没有合上，在 ' + src[i:i + 60])
                if src[j] == '\\':
                    j += 1
                elif src[j] == '[':
                    in_class = True
                elif src[j] == ']':
                    in_class = False
                j += 1
            out.append(src[i:j + 1]); i = j + 1; last = 'x'
        else:
            m = WORD.match(src, i)
            if m:
                out.append(m.group()); last = m.group(); i = m.end()
                continue
            if depth and c in '{}':
                depth[-1] += 1 if c == '{' else -1
            if not c.isspace():
                last = c
            out.append(c); i += 1
    return ''.join(out)


ui = (root / 'ui' / 'ui.html').read_text(encoding='utf-8')
engine = (root / 'src' / 'engine.js').read_text(encoding='utf-8') + '\n' + (root / 'src' / 'bandmap.js').read_text(encoding='utf-8')
import subprocess
try:
    sha = subprocess.run(['git', 'rev-parse', '--short=7', 'HEAD'], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
    dirty = subprocess.run(['git', 'status', '--porcelain', '--', 'src', 'ui'], cwd=root, capture_output=True, text=True).stdout.strip()
    sha += '+改' if dirty else ''
except Exception:
    sha = '未知'

start = ui.index('/* =====================================================================\n * 样例数据')
end_marker = "render(window.VIEW || MOCK_VIEW);"
end = ui.index(end_marker) + len(end_marker)
ui = ui[:start] + "render(window.VIEW || { meta: { loading: true, freshness: '正在取数据…' } });" + ui[end:]
assert 'MOCK' not in ui, 'mock left'
assert "const PAGE_BUILD = '__PAGE_BUILD__';" in ui, 'PAGE_BUILD placeholder missing'
ui = ui.replace("const PAGE_BUILD = '__PAGE_BUILD__';", f"const PAGE_BUILD = '{sha}';", 1)   # 页面和 /version.json 比对，版本不同就重新载入（2026-12-16 加）

# 署名和分享卡片（2026-12-02 晚加，M 定：署名 Mockingjay，不附个人主页链接）：链接转发到社交软件时，卡片上的标题、说明和图片都带制作者
SITE = 'https://hokkaido-winter-route.netlify.app/'
TITLE = '北海道冬季路线出行参考 · Mockingjay 制作'
DESC = '札幌出发的一日游路线和小樽—札幌—新千岁机场路线，按气象厅公开数据和数值模式自动计算的冬季出行参考等级。制作：Mockingjay。'
head_extra = (f'<meta name="description" content="{DESC}">\n'
              '<meta name="author" content="Mockingjay">\n'
              '<meta name="referrer" content="no-referrer">\n'
              f'<link rel="canonical" href="{SITE}">\n'
              '<meta property="og:type" content="website">\n'
              '<meta property="og:site_name" content="北海道冬季路线出行参考">\n'
              f'<meta property="og:title" content="{TITLE}">\n'
              f'<meta property="og:description" content="{DESC}">\n'
              f'<meta property="og:url" content="{SITE}">\n'
              f'<meta property="og:image" content="{SITE}og.png">\n'
              '<meta property="og:image:width" content="1200">\n'
              '<meta property="og:image:height" content="630">\n'
              '<meta property="og:image:alt" content="北海道冬季路线出行参考，制作 Mockingjay，hokkaido-winter-route.netlify.app">\n'
              '<meta name="twitter:card" content="summary_large_image">\n')
ui = ui.replace('<meta name="color-scheme" content="light dark">\n', '<meta name="color-scheme" content="light dark">\n' + head_extra, 1)
assert '<title>北海道冬季路线出行参考</title>' in ui, 'title tag changed'
ui = ui.replace('<title>北海道冬季路线出行参考</title>', f'<title>{TITLE}</title>', 1)

ui = re.sub(r'(<style>)(.*?)(</style>)', lambda m: m[1] + re.sub(r'[ \t]*/\*.*?\*/\n?', '', m[2], flags=re.S) + m[3], ui, count=1, flags=re.S)
ui = re.sub(r'(<script>)(.*?)(</script>)', lambda m: m[1] + strip_js(m[2]) + m[3], ui, count=1, flags=re.S)
engine = strip_js(engine)
import shutil, tempfile
if shutil.which('node'):   # 去注释要是切坏了代码，在这里就停下，不会发出去
    for name, code in (('ui', re.search(r'<script>(.*?)</script>', ui, re.S)[1]), ('engine', engine)):
        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8') as f:
            f.write(code); f.flush()
            c = subprocess.run(['node', '--check', f.name], capture_output=True, text=True)
            if c.returncode:
                sys.exit(f'{name} 去掉注释后有语法错误：{c.stderr[:400]}')
if '</script>' in engine:
    sys.exit('engine contains </script>')
out = ui.replace('</body>', '<script>\n' + engine + '\n</script>\n</body>', 1)
dist = root / 'dist'
dist.mkdir(exist_ok=True)
(dist / 'index.html').write_text(out, encoding='utf-8')
shutil.copyfile(root / 'assets' / 'og.png', dist / 'og.png')   # 分享卡片图，由 assets/make_og.py 生成
(dist / 'version.json').write_text('{"build": "%s"}\n' % sha, encoding='utf-8')   # 开着的旧网页据此发现新版本（2026-12-16 加）
(dist / '_headers').write_text(
    "/*\n"
    "  X-Content-Type-Options: nosniff\n"
    "  Referrer-Policy: no-referrer\n"
    "  Cache-Control: public, max-age=300\n"
    "  Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self' https://www.jma.go.jp https://api.open-meteo.com https://ensemble-api.open-meteo.com https://raw.githubusercontent.com; base-uri 'none'; form-action 'none'; frame-ancestors 'none'\n",
    encoding='utf-8')
print('dist/index.html', len(out.encode('utf-8')), 'bytes')
