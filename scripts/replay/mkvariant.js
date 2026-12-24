// 从未改动的 engine.js 生成带开关的试验版（只在本目录用，不进仓库）。每处替换必须恰好命中一次。
'use strict';
const fs = require('fs');
let src = fs.readFileSync(process.argv[2], 'utf8');
function rep(from, to, label) {
  const n = src.split(from).length - 1;
  if (n !== 1) throw new Error(`patch ${label}: 命中 ${n} 次`);
  src = src.replace(from, () => to);
}
// 0. 开关
rep(`const PRIO = ['K4'`, `const OPT = (typeof globalThis !== 'undefined' && globalThis.R5OPT) || {};\nconst PRIO = ['K4'`, 'opt');
// 1. “N日は”：那一天本身，不是“从现在到那天为止”
rep(`    if (!d1) return null;
    s = rdMs;
    e = dayMs(rdMs, +d1, t1 ? TW[t1][1] : 24);`,
`    if (!d1) return null;
    const sfx = m[6] || '';
    s = (OPT.dayFix && (sfx === 'は' || sfx === 'の間' || sfx === '')) ? dayMs(rdMs, +d1, t1 ? TW[t1][0] : 0) : rdMs;
    e = dayMs(rdMs, +d1, t1 ? TW[t1][1] : 24);`, 'dayFix');
// 2. 解说信息一节：细分到二次细分区域（sn.fine）、地方台优先（officeFirst）、R5 先挂起（r5evid）
rep(`  let bulGap = !ctx.infoOk && offset <= 2;
  for (const b of ctx.bulletins) {
    if (!b.routes.includes(route.id)) continue;`,
`  let bulGap = !ctx.infoOk && offset <= 2;
  const r5pend = [];
  // 地方台优先：本段所在预报区的气象台自己发了讲雪的解说信息（还没过期）时，北海道地方那一份对这个预报区的细分地区不算
  const localOffices = new Set();
  if (OPT.officeFirst) for (const b of ctx.bulletins) { if (b.areaCode !== '010100' && b.body && !b.expired && b.body.sentences.some(sn => sn.ok && sn.groups.some(g => g.hz.some(h => h.kind === 'snow' || h.kind === 'traffic')))) localOffices.add(b.areaCode); }
  for (const b of ctx.bulletins) {
    if (!b.routes.includes(route.id)) continue;`, 'bul-head');
rep(`      const mine = (sn.codes || []).filter(c => seg.subs.includes(c));
      sn.groups.forEach((g, gi) => {`,
`      let mine = (sn.codes || []).filter(c => seg.subs.includes(c));
      if (OPT.officeFirst && b.areaCode === '010100') mine = mine.filter(c => !localOffices.has(officeOf(c)));
      if (OPT.fineArea && sn.fine) { const sub15 = n => /^石狩/.test(n) ? '016010' : /空知$/.test(n) ? '016020' : /^後志|羊蹄/.test(n) ? '016030' : /^上川/.test(n) ? '012010' : /^留萌/.test(n) ? '012020' : ''; mine = mine.filter(c => seg.areas15.some(a => sub15(a) === c && sn.fine.includes(a))); }
      sn.groups.forEach((g, gi) => {`, 'bul-mine');
rep(`          add(mkReason(red ? 'red' : 'orange', red ? 'R5' : 'O6', \`气象厅气象解说信息（\${fmtMD(b.rd)} 发布）：\${head}。\`, src, \`气象解说信息提醒\${areaZh}\${VERB_SHORT[sn.verb] || '注意'}\${hzs}\`, { dk: 'bul|' + k, rt }));
          addOff('气象解说信息'); ev.snowJma = true;`,
`          const coarse = b.areaCode === '010100';   // 北海道地方那一份（写的是“日本海側”“日本海側南部”这样跨几个地区的大范围）
          if (red && OPT.r5evid) r5pend.push({ txt: \`气象厅气象解说信息（\${fmtMD(b.rd)} 发布）：\${head}。\`, src, short: \`气象解说信息提醒\${areaZh}\${VERB_SHORT[sn.verb] || '注意'}\${hzs}\`, dk: 'bul|' + k, rt, coarse });
          else add(mkReason(red ? 'red' : 'orange', red ? 'R5' : 'O6', \`气象厅气象解说信息（\${fmtMD(b.rd)} 发布）：\${head}。\`, src, \`气象解说信息提醒\${areaZh}\${VERB_SHORT[sn.verb] || '注意'}\${hzs}\`, { dk: 'bul|' + k, rt }));
          if (!OPT.noOff) addOff('气象解说信息'); ev.snowJma = true;`, 'bul-add');
// 3. R7 与挂起的 R5：按开关算佐证
rep(`  if (highs.length) {
    const EVID = new Set(['O1', 'O2', 'W2', 'K1', 'K4', 'R1', 'R2', 'R3', 'R4', 'R4m', 'R5', 'R8', 'O9', 'R9', 'R9o']);
    const evid = R.filter(r => RANK[r.level] >= RANK.orange && EVID.has(r.rule));`,
`  // 佐证的几种算法（试验）
  const EV_FN = {
    // 现行 R7 的清单去掉 R5（注意报、预报文字、危险度时间序列注意报级、模式风＋雪都算）
    r7: r => ['O1', 'O2', 'W2', 'K1', 'K4', 'R1', 'R2', 'R3', 'R4', 'R4m', 'R8', 'O9', 'R9', 'R9o'].includes(r.rule),
    // 警报级的气象厅本段数值、实况、模式（含模式的风＋雪和推定视程）；注意报和注意报级的气象厅数值不算
    model: r => ['K1', 'K4', 'R1', 'R2', 'R3', 'R4', 'R4m', 'R8', 'R9', 'R9o'].includes(r.rule) || (r.model && ['O1', 'O2', 'O7', 'O9', 'O8'].includes(r.rule)),
    // 同上，但模式的“风 8 m/s 以上并有雪”不算（推定视程 <500 m 仍算）
    strict: r => ['K1', 'K4', 'R1', 'R2', 'R3', 'R4', 'R4m', 'R8', 'R9', 'R9o'].includes(r.rule) || (r.model && ['O2', 'O7', 'O9', 'O8'].includes(r.rule)) || (r.model && r.rule === 'O1' && r.dk === 'model|vis'),
    // strict2 再加上模式推定视程 <500 m（山路冷加雪 O7、模式风＋雪仍不算）
    strict3: r => ['K1', 'K4', 'R1', 'R2', 'R3', 'R4', 'R4m', 'R8', 'R9', 'R9o'].includes(r.rule) || (r.model && ['O2', 'O9', 'O8'].includes(r.rule)) || (r.model && r.rule === 'O1' && r.dk === 'model|vis'),
    // 只有别的红色依据才算（等于 R5、R7 自己不再能把橙抬成红）
    redonly: r => ['K1', 'K4', 'R1', 'R2', 'R3', 'R4', 'R4m', 'R8', 'R9'].includes(r.rule) && r.level !== 'orange',
    // 模式的 O1 一律不算（风＋雪、推定视程都不算）
    strict2: r => ['K1', 'K4', 'R1', 'R2', 'R3', 'R4', 'R4m', 'R8', 'R9', 'R9o'].includes(r.rule) || (r.model && ['O2', 'O9', 'O8'].includes(r.rule)),
  };
  const evFn = EV_FN[OPT.evid || 'r7'];
  if (r5pend.length) {
    const evs = R.filter(r => RANK[r.level] >= RANK.orange && evFn(r) && r.rule !== 'R5');
    r5pend.forEach(p => {
      if (evs.length && !(OPT.coarseOrange && p.coarse)) add(mkReason('red', 'R5', p.txt + \`本段也有佐证（\${evs[0].short}）。\`, p.src, p.short + '，本段有佐证', { dk: p.dk, rt: p.rt }));
      else add(mkReason('orange', 'R5o', p.txt + (p.coarse && OPT.coarseOrange ? '这句说的是一大片地区，不是专指本段，本页最多判橙。' : '但本段、本时段没有别的依据，所以判橙，可能升级。'), p.src, p.short + (p.coarse && OPT.coarseOrange ? '（大范围）' : '（本段没有佐证）'), { dk: p.dk, rt: p.rt }));
    });
  }
  if (highs.length) {
    const EVID = new Set(['O1', 'O2', 'W2', 'K1', 'K4', 'R1', 'R2', 'R3', 'R4', 'R4m', 'R5', 'R8', 'O9', 'R9', 'R9o']);
    const evid = OPT.r7 === 'same' ? R.filter(r => RANK[r.level] >= RANK.orange && evFn(r) && r.rule !== 'R5' && r.rule !== 'R5o')
      : OPT.r7 === 'noR5' ? R.filter(r => RANK[r.level] >= RANK.orange && EVID.has(r.rule) && r.rule !== 'R5')
      : R.filter(r => RANK[r.level] >= RANK.orange && EVID.has(r.rule));`, 'r7');
// 4. （另案试算）R2 的预报文字一款：本段市町在危险度时间序列里这个时段的最大风速不到红线时，只判橙
rep(`  if (tlGap) missing.push('危险度时间序列');`,
`  if (tlGap) missing.push('危险度时间序列');
  if (OPT.r2a7) {
    let mx = null;
    for (const tlk of offices) { const tl = ctx.tl[tlk]; if (!tl || !tl.ok) continue; tl.blocks.forEach((b, i) => { if (!(b.s < we && b.e > ws)) return; for (const mc of seg.munis) { if (MUNI[mc][1] !== tlk) continue; const A = tl.areas[mc]; const w = A && (A.wind || [])[i]; if (w != null) mx = mx == null ? w : Math.max(mx, w); } }); }
    if (mx != null && mx < W_RED) R.forEach(r => { if (r.dk === 'fc|R2w' && r.level === 'red') { r.level = 'orange'; r.rule = 'O1'; r.text += \`不过气象厅危险度时间序列给本段市町这个时段的最大风速是 \${mx} m/s，不到 \${W_RED} m/s，所以只判橙。\`; r.short += '（本段市町的数值不到红线）'; r.tpl = null; r.areas = null; } });
  }`, 'r2a7');
fs.writeFileSync(process.argv[3], src);
console.log('ok', process.argv[3]);
