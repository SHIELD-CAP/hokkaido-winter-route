// 重放：R5OPT='{"dayFix":1,...}' [REPARSE=1] [GOLD=1] node replay.js <engine.js> <pack.json.gz> ...
'use strict';
global.HKR_NO_AUTOSTART = true;
if (process.env.R5OPT) globalThis.R5OPT = JSON.parse(process.env.R5OPT);
const fs = require('fs'), path = require('path'), zlib = require('zlib');
const HKR = require(path.resolve(process.argv[2]));
const reparse = process.env.REPARSE === '1' || process.env.GOLD === '1';
const GOLD = process.env.GOLD === '1' ? require('./gold.js') : null;
const ARCH = process.env.HWR_ARCHIVE || path.join(__dirname, '../../data/archive');
const rawIdx = {};
if (reparse) (function walk(d) { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); if (e.isDirectory()) walk(p); else if (/^info_.*\.json\.gz$/.test(e.name)) rawIdx[e.name.replace(/^info_|\.json\.gz$/g, '')] = p; } })(ARCH);
function slim(rs) { return (rs || []).map(r => ({ level: r.level, rule: r.rule || '', short: r.short || '', text: r.text, dk: r.dk || '', model: !!r.model })); }
for (const f of process.argv.slice(3)) {
  const pk = JSON.parse(zlib.gunzipSync(fs.readFileSync(f)));
  const RAW = pk.RAW;
  if (reparse) for (const k of Object.keys(RAW)) {
    if (!k.startsWith('bul_')) continue;
    const jn = k.slice(4), srcf = rawIdx[jn];
    if (!srcf) continue;
    try {
      const data = HKR.parseBulletin(JSON.parse(zlib.gunzipSync(fs.readFileSync(srcf))));
      if (GOLD && GOLD[jn]) { data.sentences = GOLD[jn](data.rd); data.parsedAll = true; }
      RAW[k] = { ok: true, data, fetchedAt: RAW[k].fetchedAt };
    } catch (e) { RAW[k] = { ok: false, err: String(e.message) }; }
  }
  const V = HKR.buildView(RAW, pk.now);
  const out = { file: f.split('site-inputs/')[1] || f, now: pk.now, rules: V.meta.rulesVersion, cells: [] };
  for (const rt of V.routes) for (const d of rt.days) {
    if (d.segments) d.segments.forEach(s => out.cells.push({ route: rt.id, date: d.date, seg: s.name, time: s.time, level: s.level, past: !!s.past, reasons: slim(s.reasons) }));
    if (d.grid) d.grid.cells.forEach((row, ri) => row.forEach((c, ci) => out.cells.push({ route: rt.id, date: d.date, seg: d.grid.rows[ri].id + ' ' + d.grid.rows[ri].name, time: d.grid.cols[ci], level: c.level, past: !!c.past, reasons: slim(c.reasons) })));
  }
  process.stdout.write(JSON.stringify(out) + '\n');
}
