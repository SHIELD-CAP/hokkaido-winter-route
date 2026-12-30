global.HKR_NO_AUTOSTART = true;
const HKR = require('../src/engine.js');
const T = [
 ['2026-11-23T05:18:00+09:00', ['016010','016020','016030'], '石狩・空知・後志地方では、２４日未明から昼前にかけて、竜巻などの激しい突風や落雷、ひょう、急な強い雨に注意してください。'],
 ['2026-11-23T05:00:00+09:00', ['010100'], '日本海側と太平洋側西部では、２３日昼過ぎから２４日昼前にかけて竜巻などの激しい突風や落雷、ひょう、急な強い雨に注意してください。'],
 ['2026-11-21T05:31:00+09:00', ['016010','016020','016030'], '石狩・空知・後志地方では、２１日昼前まで大雪やふぶきによる交通障害、強風に、２１日夕方にかけて高波に、２２日にかけてなだれに注意してください。'],
 ['2026-11-21T04:58:00+09:00', ['010100'], '北海道地方では、２１日昼前まで大雪やふぶきによる交通障害、強風に、２２日明け方にかけて高波に注意してください。'],
 ['2026-11-20T16:31:00+09:00', ['016010','016020','016030'], '石狩地方と後志地方では、２１日未明から朝にかけて大雪に、２０日夜遅くから２１日未明はふぶきによる交通障害や強風に、２０日夕方から２１日明け方まで高波に十分注意してください。'],
 ['2026-11-20T16:29:00+09:00', ['012010','012020'], '留萌地方では、引き続き２１日明け方にかけて高波に十分注意してください。'],
 ['2026-11-20T16:04:00+09:00', ['010100'], '日本海側南部では、２０日夜のはじめ頃まで暴風に警戒してください。北海道地方では２１日明け方にかけてふぶきによる交通障害、強風や高波に、日本海側南部では２１日未明から朝にかけて大雪による交通障害に十分注意してください。'],
 ['2026-11-20T05:29:00+09:00', ['012010','012020'], '留萌地方では、引き続き２０日昼前にかけて強風、高波に十分注意してください。上川地方では、２０日昼過ぎにかけて大雪による交通障害に十分注意してください。'],
 ['2026-11-20T05:01:00+09:00', ['010100'], '日本海側南部では、２０日夕方にかけて暴風に警戒してください。また、北海道地方では２１日にかけて強風や高波に十分注意してください。']
];
const fmt = ms => ms == null ? '—' : new Date(ms + 9*3600e3).toISOString().slice(5,16).replace('T',' ');
for (const [rd, codes, head] of T) {
  const b = HKR.parseBulletin({ reportDatetime: rd, headlineText: head, headlineInfo: [{ areas: [{ area: codes.map(c => ({ code: c })) }] }] });
  console.log('\n# ' + head);
  console.log('  ZH: ' + b.zh + (b.parsedAll ? '' : '  [部分未解析]'));
  b.sentences.forEach(sn => sn.ok && console.log(`  [${sn.verb}] area=${sn.areaJa || '(全部)'} codes=${sn.codes ? sn.codes.join(',') : '-'} broad=${sn.broad} :: ` + sn.groups.map(g => `${fmt(g.s)}→${fmt(g.e)} {${g.hz.map(h=>h.ja).join(',')}}`).join(' | ')));
}

// 2026-12-24 加：以前读错的三种写法，以及 24 小时预想降雪。读错就报错退出。
const assert = require('assert');
const at = (rd, codes, head, comment) => HKR.parseBulletin({ reportDatetime: rd, headlineText: head, headlineInfo: [{ areas: [{ area: codes.map(c => ({ code: c })) }] }], commentText: comment });
{ // “26日は”是 26 日这一天，不是“从现在到 26 日”
  const b = at('2026-12-24T16:18:00+09:00', ['016010','016020','016030'], '石狩地方では、２６日は大雪による交通障害に警戒してください。');
  const g = b.sentences[0].groups[0];
  assert.strictEqual(b.sentences[0].verb, '警戒');
  assert.strictEqual(fmt(g.s), '12-26 00:00'); assert.strictEqual(fmt(g.e), '12-27 00:00');
}
{ // 一句里两个要求：“…に警戒し、…に十分注意してください”
  const b = at('2026-12-19T16:27:00+09:00', ['012010','012020'], '留萌地方では、１９日夜遅くにかけて、猛ふぶきや吹きだまりによる交通障害、暴風に警戒し、２０日未明にかけて高波に十分注意してください。');
  const ok = b.sentences.filter(sn => sn.ok);
  assert.strictEqual(ok.length, 2);
  assert.strictEqual(ok[0].verb, '警戒'); assert.deepStrictEqual(ok[0].codes, ['012020']); assert.strictEqual(fmt(ok[0].groups[0].e), '12-20 00:00');
  assert.strictEqual(ok[1].verb, '十分注意'); assert.deepStrictEqual(ok[1].codes, ['012020']);
}
{ // “日本海側南部の陸上では”
  const b = at('2026-12-20T04:55:00+09:00', ['010100'], '日本海側南部の陸上では、２０日朝にかけて猛ふぶきや吹きだまりによる交通障害に警戒してください。');
  const sn = b.sentences[0];
  assert.ok(sn.ok); assert.strictEqual(sn.verb, '警戒'); assert.strictEqual(sn.broad, true); assert.strictEqual(sn.sea, false);
  assert.strictEqual(fmt(sn.groups[0].e), '12-20 09:00');
}
{ // 24 小时预想降雪（12/24 16:18《石狩・空知・後志地方気象解説情報》的写法）
  const ct = '［気象概況］<br>（略）<br><br>［雪の予想］<br>２５日１８時から２６日１８時までに予想される２４時間降雪量は多い所で、<br>\u3000\u3000石狩地方\u3000５０センチ<br>\u3000\u3000空知地方\u3000３０センチ<br>\u3000\u3000後志地方\u3000５０センチ<br><br>［防災事項］<br>（略）';
  const b = at('2026-12-24T16:18:00+09:00', ['016010','016020','016030'], '石狩地方では、２６日は大雪による交通障害に警戒してください。', ct);
  assert.strictEqual(b.snow24.length, 1);
  assert.deepStrictEqual(b.snow24[0].by, { '石狩地方': 50, '空知地方': 30, '後志地方': 50 });
  assert.strictEqual(fmt(b.snow24[0].s), '12-25 18:00'); assert.strictEqual(fmt(b.snow24[0].e), '12-26 18:00');
}
{ // 按细分地区写、并有“その後”第二个时段（12/25 06:27 第 2 号的写法，2026-12-26 加）
  const L = (n, v) => '\u3000\u3000' + n + '\u3000' + v + 'センチ<br>';
  const ct = '［雪の予想］<br>２５日６時から２６日６時までに予想される２４時間降雪量は多い所で、<br>' + L('石狩北部','４０') + L('石狩中部','５０') + L('石狩南部','４０') + L('後志北部','５０') + L('羊蹄山麓','５０') +
    'その後、２６日６時から２７日６時までに予想される２４時間降雪量は多い所で、<br>' + L('石狩中部','４０') + L('後志北部','４０') + '<br>［風の予想］<br>（略）';
  const b = at('2026-12-25T06:27:00+09:00', ['016010','016020','016030'], '石狩中部では、２６日昼前にかけて、大雪による交通障害に警戒してください。', ct);
  assert.strictEqual(b.snow24.length, 2);
  assert.deepStrictEqual(b.snow24[0].by, { '石狩北部': 40, '石狩中部': 50, '石狩南部': 40, '後志北部': 50, '羊蹄山麓': 50 });
  assert.strictEqual(fmt(b.snow24[1].s), '12-26 06:00'); assert.deepStrictEqual(b.snow24[1].by, { '石狩中部': 40, '後志北部': 40 });
  // “いずれも多い所で”的写法（存档里没见过，预防性地认）
  const b2 = at('2026-12-27T16:15:00+09:00', ['016010','016020','016030'], '石狩中部では、２８日は大雪による交通障害に警戒してください。', '［雪の予想］<br>２８日６時から２９日６時までに予想される２４時間降雪量は、いずれも多い所で、<br>' + L('石狩中部','５０'));
  assert.deepStrictEqual(b2.snow24.map(w => w.by), [{ '石狩中部': 50 }]);
}
{ // 极端暴雪（K2）拿哪个地区的数：只认本段经过的地区（2026-12-26 加；上面那一项只查读出来的字，改前的程序也能过，这一项查的才是判定用的数）
  const on = HKR._test.snow24OnSeg, seg = id => HKR.ROUTES.flatMap(r => r.segments || r.rows).find(s => s.id === id);
  const B1 = seg('B1'), B2 = seg('B2'), S1 = seg('S1'), S4 = seg('S4');   // 札樽道段、道央道段、一日游去程高速、回程高速
  // 12/25 16:15 第 3 号的数
  const n3 = { '石狩北部': 40, '石狩中部': 50, '石狩南部': 50, '北空知': 40, '中空知': 40, '南空知': 40, '後志北部': 60, '羊蹄山麓': 50, '後志西部': 40 };
  assert.deepStrictEqual(on(n3, B1).mine, { v: 60, name: '後志北部' });
  assert.strictEqual(on(n3, B2).mine.v, 50); assert.ok(['石狩中部', '石狩南部'].includes(on(n3, B2).mine.name));
  assert.deepStrictEqual(on(n3, S1).mine, { v: 50, name: '石狩中部' }); assert.deepStrictEqual(on(n3, S4).mine, { v: 50, name: '石狩中部' });
  // 只有本段不经过的地区到 50 cm：不算本段的，放在 other 里
  const far = { '石狩北部': 50, '石狩中部': 40, '石狩南部': 30, '後志北部': 30, '羊蹄山麓': 60, '後志西部': 50 };
  assert.deepStrictEqual(on(far, B1), { mine: { v: 40, name: '石狩中部' }, other: { v: 60, name: '羊蹄山麓' } });
  assert.deepStrictEqual(on(far, B2), { mine: { v: 40, name: '石狩中部' }, other: { v: 60, name: '羊蹄山麓' } });
  // 千岁一带多、小樽和札幌不多：札樽道段不算，道央道段算
  const south = { '石狩北部': 20, '石狩中部': 30, '石狩南部': 50, '後志北部': 20 };
  assert.strictEqual(on(south, B1).mine.v, 30); assert.deepStrictEqual(on(south, B1).other, { v: 50, name: '石狩南部' });
  assert.deepStrictEqual(on(south, B2).mine, { v: 50, name: '石狩南部' });
  // 只按地方写（12/24 16:18 第 1 号的写法）：认本段所在的地方；道央道段、一日游高速不在后志
  const big = { '石狩地方': 30, '空知地方': 30, '後志地方': 50 };
  assert.deepStrictEqual(on(big, B1).mine, { v: 50, name: '後志地方' });
  assert.deepStrictEqual(on(big, B2), { mine: { v: 30, name: '石狩地方' }, other: { v: 50, name: '後志地方' } });
  assert.deepStrictEqual(on(big, S1).mine, { v: 30, name: '石狩地方' });
  // 北海道地方那一份（“日本海側南部”）和只写空知的：都不是石狩、后志的数
  assert.deepStrictEqual(on({ '日本海側南部': 60, '太平洋側西部': 40 }, B1), { mine: null, other: null });
  assert.deepStrictEqual(on({ '南空知': 50 }, S1), { mine: null, other: null });
}

// 2026-12-27 加：12/26 傍晚那两份读错的写法
{ // 转折句：“警報級の…のおそれはなくなりましたが、”前半句说的是“已经没有了”，里面的大雪、暴风雪不能当成要注意的现象，后面的时段要认出来
  const b = at('2026-12-26T16:18:00+09:00', ['016010','016020','016030'], '石狩・後志地方では、警報級の大雪や暴風雪のおそれはなくなりましたが、２６日夜のはじめ頃まで大雪による交通障害に、２７日にかけてふぶきや吹きだまりによる交通障害、なだれに注意してください。');
  assert.strictEqual(b.parsedAll, true);
  const g = b.sentences[0].groups;
  assert.strictEqual(fmt(g[0].e), '12-26 21:00');
  assert.deepStrictEqual(g[0].hz.map(h => h.ja), ['大雪', '交通障害']);   // 没有“暴風雪”
  assert.ok(/^警报级的大雪、暴风雪的可能性已经没有了，但到26日21时为止/.test(g[0].zh), g[0].zh);
  assert.strictEqual(fmt(g[1].e), '12-28 00:00');
  console.log('\n# 转折句 OK：' + b.zh);
}
{ // “引き続き、”后面带逗号
  const b = at('2026-12-26T16:22:00+09:00', ['012010','012020'], '留萌地方では引き続き、２６日夜のはじめ頃にかけて大雪による交通障害に、２７日夕方にかけてふぶきや吹きだまりによる交通障害、強風に、２７日夜のはじめ頃にかけて、高波に注意してください。');
  assert.strictEqual(b.parsedAll, true);
  assert.strictEqual(fmt(b.sentences[0].groups[0].e), '12-26 21:00');
  console.log('# 引き続き、 OK：' + b.zh);
}
{ // 带月份的日期（2026-12-31 加）：12/30 的几份解说信息写“１月１日から２日にかけて”，原来认不出“月”，整句时段读成空、不计等级
  const yr = ms => new Date(ms + 9 * 3600e3).getUTCFullYear();
  const b = at('2026-12-30T16:04:00+09:00', ['010100'], '北海道地方では、１月１日から２日にかけて、猛ふぶきや車両が埋まるほどの大きな吹きだまりによる立ち往生の発生、車の運転が困難になるなどの交通障害に厳重に警戒してください。また、暴風や高波にも警戒が必要です。');
  const g = b.sentences[0].groups[0];
  assert.ok(b.sentences[0].ok, b.zh);
  assert.strictEqual(fmt(g.s), '01-01 00:00'); assert.strictEqual(fmt(g.e), '01-03 00:00'); assert.strictEqual(yr(g.s), 2027);
  // 前一个日期不带月份、后一个带：“31日から1月1日にかけて”
  const b2 = at('2026-12-30T16:00:00+09:00', ['016010','016020','016030'], '石狩地方では、３１日から１月１日にかけて、大雪による交通障害に警戒してください。');
  const g2 = b2.sentences[0].groups[0];
  assert.strictEqual(fmt(g2.s), '12-31 00:00'); assert.strictEqual(fmt(g2.e), '01-02 00:00'); assert.strictEqual(yr(g2.e), 2027);
  // “1月1日は”＝那一天
  const b3 = at('2026-12-31T05:00:00+09:00', ['016010','016020','016030'], '石狩地方では、１月１日は大雪による交通障害に警戒してください。');
  const g3 = b3.sentences[0].groups[0];
  assert.strictEqual(fmt(g3.s), '01-01 00:00'); assert.strictEqual(fmt(g3.e), '01-02 00:00');
  // 不带月份的写法照旧：“２日にかけて”（12/31 发布）
  const b4 = at('2026-12-31T05:00:00+09:00', ['016010','016020','016030'], '石狩地方では、２日にかけて、猛ふぶきや吹きだまりによる交通障害に警戒してください。');
  assert.strictEqual(fmt(b4.sentences[0].groups[0].e), '01-03 00:00');
  console.log('# 带月份的日期 OK：' + b.zh);
}
console.log('\n解说信息的读法检查都通过（含 12/26 加的细分地区两项、12/27 加的转折句和“引き続き、”两项、12/31 加的带月份日期）。');
