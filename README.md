# hokkaido-winter-route

北海道冬季两条路线的出行风险判定：判定规则、高速封路日志，以及每天两次判定的记录。

制作：Mockingjay。本仓库和公开网站里 Mockingjay 制作的内容按 CC BY-NC 4.0 许可：转载、引用、改编请署名 Mockingjay 并附链接，不得用于商业用途；气象厅、Open-Meteo 等第三方的数据按各自的条款。详见 `LICENSE`。

- 路线甲：札幌—旭山動物園—美瑛—白金（青い池）一日游，回程走道道353、国道237、道道135、国道452 到三笠IC 上道央道。
- 路线乙：小樽⇔札幌⇔新千歳空港（札樽道、道央道）。
- 公开网站：https://hokkaido-winter-route.netlify.app （2026-11-25 23:16 起按 v6 的网站版规则计算，11-26 下午按修订后的 v6 重新发布：只看天气，含雪带规则和当天 AMeDAS 实况（实况雪量一条；预报报雪、实况是雨时按实况判），不含封路实况和预告、JR 停运、tenki.jp；在看网页的那台设备上直接向气象厅和 Open-Meteo 取数）。11-26 晚加了“雪带地图”：一日游画道央道两侧、机场线画小樽—札幌—新千岁机场两侧 20 公里的 MSM 降雪（按气温换算成厘米）逐时动画，放在每条路线“气象厅发布的内容”上方，读仓库里的 `data/latest/msm_grid.json` 和 `msm_grid_b.json`，只看不判级。网站没有封路实况，原因见 `analysis/2026-11-26_封路数据来源核查.md`。源码在 `site/`，说明见 `site/README.md`。

## 目录

- `rules/v6.md`：现行判定规则（2026-11-25 晚起，11-26 下午按 M 的决定修订），晚间日报（20:20，看未来 7 天）和晨间复查（07:05，看当天和第二天）共用。`rules/v4.md` 是上一版，留作对照。
- `analysis/`：复盘和审阅记录。`2026-11-25_漏报与雪带规则.md` 说明 v6 为什么加雪带规则、依据哪些数据。
- `data/closures.csv`：高速封路日志，从 2025–26 年冬季开始，每条写开始、解除、区间、原因、出处和核对程度，用来回测规则。
- `data/labels.csv`：逐日标签（哪天一日游高速段、机场线高速段封了路，哪些日子逐日核对过）。
- `data/obs/`：岩見沢、札幌两站 2025–26 冬季和本季的逐时实测。
- `data/backtest/`、`scripts/backtest_snowband.py`：雪带规则回测，改了脚本或标签，GitHub Actions 会自动重跑（`.github/workflows/backtest.yml`）。
- `data/latest/`、`data/archive/`：GitHub Actions 定时向 Open-Meteo 取的 MSM、ECMWF 数值，以及气象厅产品的存档；说明见 `data/README.md`。两个定时任务取 Open-Meteo 被拒时读这里。
- `data/site_log/`：网站判级存档，GitHub Actions 约每 3 小时用网站同一套程序算一次存下（`.github/workflows/site-archive.yml`）。`data/ihighway/`：道央道、札樽道的封路记录，约每小时取一次 iHighway。
- `data/score/`（2026-12-14 起）：网站判级和实际封路的逐日对照，每天日本时间 05:20 自动重算前 3 天（`.github/workflows/daily-score.yml`，脚本 `scripts/route_score.py`）；`days/` 里每天一份明细，`summary.md` 是汇总。只读存档、不改判级程序。一般道（回程山路等）仓库里没有封路数据，只记等级不打分。
- `data/latest/prewindow.json`（2026-12-14 起）：今天各时段开始前最后一份存档的等级，网站上过了的时段显示“开始前判几级”，不参与判级。
- 红色提醒（2026-12-16 起，`scripts/red_alert.py`，网站判级存档后跑）：明天、后天有🔴或⬛，就在本仓库开一条标“红色提醒”的 issue，@仓库主人并指派给他，靠 GitHub 的通知邮件送到；等级有变追加评论，降到🟠以下或日期过了自动关闭。内容只有网站的等级和依据。
- `state/`：两个定时任务每次运行结束时写进来的结论（2026-11-26 晚起），下一次运行读上一次的结论做对比。原来的两个每日任务建于本仓库之前，11-26 晚实测推不上来，当晚已从接入本仓库的会话照原样重建。格式和写入测试经过见 `state/README.md`。

## 这里不放什么

仓库是公开的，任何人都能看。行程日期、住址、联系方式这类个人信息一律不放进来。
