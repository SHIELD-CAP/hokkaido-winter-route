# 用存档重算网站程序（2026-12-24 Fable 复核时写的工具）

改 `site/src/engine.js` 之前，用这几样东西把过去的存档按新旧两版程序各算一遍，再和封路记录对照。

- `replay.js`：读 `site-inputs` 分支里每次存档时传给程序的全部输入（`YYYY/MM/DD/HHMM.json.gz`），用指定的 engine.js 重算，每份输入输出一行 JSON。`REPARSE=1` 时用原始电文（`data/archive/**/info_*.json.gz`）按这版程序重新读气象解说信息；`GOLD=1` 时改用 `gold.js` 里人工逐句读出的结果。`R5OPT='{"…":1}'` 只对 `mkvariant.js` 生成的试验版有用。原始电文目录默认是仓库的 `data/archive`，可用环境变量 `HWR_ARCHIVE` 改。
- `mkvariant.js`：从一份 engine.js 生成带开关的试验版（Fable 复核里各种写法都是这样试的；v6.7 之前的 engine.js 才能套上）。
- `gold.js`：12/16–12/24 几份解说信息正文的人工拆解。
- `evalv.py`：把几份重算结果和 `data/score/days/` 的封路结果对照，按前一晚、当天早上、开始前三个版本数“中、空报、漏报”。

用法（在仓库根目录）：

```
git clone --single-branch -b site-inputs https://github.com/SHIELD-CAP/hokkaido-winter-route.git /tmp/site-inputs
git show HEAD~1:site/src/engine.js > /tmp/engine_old.js
FILES=$(find /tmp/site-inputs/2026/12 -name "*.json.gz" | sort)
REPARSE=1 node scripts/replay/replay.js /tmp/engine_old.js $FILES > /tmp/out_OLD.jsonl
REPARSE=1 node scripts/replay/replay.js site/src/engine.js $FILES > /tmp/out_NEW.jsonl
OUT_DIR=/tmp python3 scripts/replay/evalv.py OLD,NEW 17,18,19,20,21,22,23      # 加 -c 列出两版不同的格子
```

`evalv.py` 里的日期参数只是日（2026 年 12 月），换月份要改脚本里的路径。
