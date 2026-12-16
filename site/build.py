#!/usr/bin/env python3
"""把界面层 ui/ui.html 和取数判定层 src/engine.js 合成一个 dist/index.html。
生产版去掉样例数据，首屏显示“正在取数据”。"""
import re, pathlib, sys

root = pathlib.Path(__file__).parent
ui = (root / 'ui' / 'ui.html').read_text(encoding='utf-8')
engine = (root / 'src' / 'engine.js').read_text(encoding='utf-8') + '\n' + (root / 'src' / 'bandmap.js').read_text(encoding='utf-8')
import subprocess
try:
    sha = subprocess.run(['git', 'rev-parse', '--short=7', 'HEAD'], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
    dirty = subprocess.run(['git', 'status', '--porcelain', '--', 'src', 'ui'], cwd=root, capture_output=True, text=True).stdout.strip()
    sha += '+改' if dirty else ''
except Exception:
    sha = '未知'
assert "const BUILD = '__BUILD__';" in engine, 'BUILD placeholder missing'
engine = engine.replace("const BUILD = '__BUILD__';", f"const BUILD = '{sha}';", 1)   # 页脚显示规则版本和代码提交号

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
              '<meta name="robots" content="noindex">\n'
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

if '</script>' in engine:
    sys.exit('engine contains </script>')
out = ui.replace('</body>', '<script>\n' + engine + '\n</script>\n</body>', 1)
dist = root / 'dist'
dist.mkdir(exist_ok=True)
(dist / 'index.html').write_text(out, encoding='utf-8')
import shutil
shutil.copyfile(root / 'assets' / 'og.png', dist / 'og.png')   # 分享卡片图，由 assets/make_og.py 生成
(dist / 'version.json').write_text('{"build": "%s"}\n' % sha, encoding='utf-8')   # 开着的旧网页据此发现新版本（2026-12-16 加）
(dist / '_headers').write_text(
    "/*\n"
    "  X-Content-Type-Options: nosniff\n"
    "  Referrer-Policy: no-referrer\n"
    "  X-Robots-Tag: noindex\n"
    "  Cache-Control: public, max-age=300\n"
    "  Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self' https://www.jma.go.jp https://api.open-meteo.com https://ensemble-api.open-meteo.com https://raw.githubusercontent.com; base-uri 'none'; form-action 'none'; frame-ancestors 'none'\n",
    encoding='utf-8')
print('dist/index.html', len(out.encode('utf-8')), 'bytes')
