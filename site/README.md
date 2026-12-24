# 网站源码

公开网站 https://hokkaido-winter-route.netlify.app 的源码。纯静态单页：访客的浏览器直接向气象厅（JMA）和 Open-Meteo 取数，在浏览器里按固定规则算等级。

- `src/engine.js`：取数、解析和判定引擎；公开的规则说明在里面的 `RULES_TEXT`。
- `ui/ui.html`：界面。
- `src/bandmap.js`：“雪带地图”（2026-11-26 晚加，同晚加机场线）。每条路线的“气象厅发布的内容”上方一张：一日游读仓库里的 `data/latest/msm_grid.json`（道央道两侧），机场线读 `msm_grid_b.json`（小樽—札幌—新千岁机场两侧），都是 GitHub Actions 每 3 小时取的 MSM 网格，打开那一栏时才从 raw.githubusercontent.com 读。按气温把每小时降水换算成降雪厘米（0.9／1.3／1.5／1.7 倍）画色块，3 小时冷降水 ≥7 mm 的格子描红边，机场线那张另把“这一小时平均风 ≥8 m/s 并有雪”的格子描橙边（机场线网格带风速）；可拖动、播放。只看不判级。海岸线取自 Natural Earth（公有领域）。`build.py` 把它接在 `engine.js` 后面，CSP 的 connect-src 加了 raw.githubusercontent.com。
- 2026-11-28 晚 v6.1：`engine.js` 另取两家全球模式（`ecmwf_ifs025`、`jma_gsm`，沿线 9 个点，第 4～6 天的雪带 R8f、O9f 用）和仓库里的 `data/latest/band_history.json`（雪带最近几轮，由 `scripts/site-archive.js` 每 3 小时写），都在 CSP 已允许的 api.open-meteo.com、raw.githubusercontent.com 上。页脚的规则版本带代码提交号，由 `build.py` 填入。
- `build.py`：把两者合成 `dist/index.html`，并写 `dist/_headers`（安全头和 CSP）。`dist/` 不进仓库。
- 2026-12-14：过了的时段（一日游各段、机场线各格）另显示“开始前判几级”，读仓库的 `data/latest/prewindow.json`（存档后由 `scripts/route_score.py prewindow` 写），只看不判级，判级程序 `src/engine.js` 没有改；取不到就不显示。
- 2026-12-16：修两处，判级程序 `src/engine.js` 仍没有改。①“开始前判”原先只在打开网页和点“刷新”时取一次，网页一直开着、隔天再看就对不上日期、不显示；改成数据自动更新时一起重取（至少隔 10 分钟），回到网页时也重取。取的结果在“数据自检”里单列一行，取不到会写原因。一日游时间轴上过了的时段，右侧也像机场线格子一样标“前🟢”之类。②手机浏览器会把旧网页一直留在后台，发布新版后还在跑旧程序：`build.py` 另写 `dist/version.json`（提交号），网页回到前台或点“刷新”时比对，版本不同就重新载入一次（同一版本只载入一次，防止浏览器缓存造成反复载入）。为此 CSP 的 connect-src 加了 'self'。
- 2026-12-16 晚 v6.5：R9 实况按提前量分级——离时段开始 3 小时以内判🔴，3–8 小时判🟠；R9 依据文字改写回测比例；今天、明天的高速段因大雪或吹雪判🟠时加一条提醒（不影响等级）。门槛没动。理由和回测见 `rules/v6.md` 文首、`analysis/2026-12-16_1214封路与R9提前量.md`。
- 2026-12-24 v6.7：解说信息“警戒”（R5）和早期注意信息［高］（R7）不再单独判红，本段、本时段要另有独立依据（别的红色依据、实况，或模式的雪带橙线、12 小时降水、集合预报）才判红，没有判橙并写“可能升级”。K2(2) 只满足气象厅那一半时按规则原文判红并写“可能升到⬛”。97 份输入整包重放：等级变化的 488 格全是红→橙；12/17–12/23 有封路数据的格子里，开始前一版空报 30→8，真封的一格仍是红。规则原文见 `rules/v6.md` 文首。
- 2026-12-24 v6.6：改正气象解说信息的三处读法（「２６日は」原来读成“从发布时刻到 26 日 24 时”；一句里有两个要求时只认后一个；「…の陸上では」拆不开），并读“雪の予想”一段的 24 小时预想降雪，用于极端暴雪⬛（K2）。`test/bulletins.js` 加了这四项检查。用 12/16–12/24 的 97 份输入整包重放，等级有变化的只有 12/24 18:46 那一版的 19 格（12/24 晚上、12/25 全天被 R5 误判的红）。见 `analysis/2026-12-24_R5复核与读法修正.md`。
- 2026-12-03 傍晚：MSM 停更提示改措辞，写明停的是 Open-Meteo 转发的那一份、气象厅的预报和警报不受影响（判级不变，见 `rules/v6.md`）。
- 2026-12-02 晚 v6.4：署名 Mockingjay（当天结论卡片的日期行、雪带地图水印、页脚、分享卡片）。分享卡片的图是 `assets/og.png`，由 `assets/make_og.py` 生成（要 Pillow 和 Noto Sans CJK 字体），`build.py` 把它复制进 `dist/`，并在页头写 author、Open Graph 和 Twitter 卡片的标签。
- `test/`：开发时用的测试。`v4.js`、`synth.js`、`bulletins.js` 用内置样例数据；`live.js`、`live_v6.js` 读开发机上临时存下的实时数据（路径写死在脚本里），只能在那台机器上跑。

部署：这个仓库没有连到 Netlify，推送不会自动部署。改完先 `python3 build.py`，再用 Netlify 的部署工具上传 `dist/`。免费版每月 300 积分，一次正式部署扣 15。

制作：Mockingjay，许可见仓库根目录的 `LICENSE`（CC BY-NC 4.0）。数据出处：気象庁ホームページ；Weather data by Open-Meteo.com（CC BY 4.0）；海岸线 Natural Earth。
