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
console.log('\n2026-12-24 加的四项检查都通过。');
