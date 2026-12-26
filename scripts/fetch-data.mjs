// 由 GitHub Actions 定时运行（.github/workflows/fetch-data.yml）。
// 做三件事：
//   1. 向 Open-Meteo 取 MSM（日本气象厅中尺度模式）和 ECMWF IFS 的格点数值，写进 data/latest/，供网站和两个定时任务在自己取不到时读取；
//   2. 把这一轮的 MSM 存档（data/archive/），以后回测用；
//   2b. 道央道两侧 20 公里内的 MSM 网格（约 5 公里一格），写进 data/latest/msm_grid.json，供网站的雪带地图和日报的“两侧雪带”提醒用；
//       机场线两侧 20 公里的同样网格写进 data/latest/msm_grid_b.json，只给网站的机场线雪带地图用；
//   3. 气象厅的警报注意报、危险度时间序列、天气预报、早期注意信息、地域时序预报，内容有变化时存档。气象厅网站不保留这些产品的历史版本，不自己存就没有回测材料。
//   3b. 气象解说情报（気象解説情報，札幌管区気象台、旭川地方気象台发的北海道、石狩・空知・後志、上川・留萌三种）每份正文存一次；
//       新千歳空港的机场气象解说情报（飛行場気象解説情報，图片，定时版 ADJH01、临时版 ADJH02）内容有变化时存一份。用途同上：以后回测。
// 每次每个来源取没取到，都记进 data/fetch_log.csv。
// 只用 Node 20 自带的功能，不装任何依赖。

import { mkdir, writeFile, readFile, appendFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { gzipSync } from 'node:zlib';
import { createHash } from 'node:crypto';
import path from 'node:path';

const ROOT = process.cwd();
const UA = 'hokkaido-winter-route data fetcher (https://github.com/SHIELD-CAP/hokkaido-winter-route)';

// 取样点：和网站 engine.js 的 PTS 一致、同序；E1–E5 是道央道沿线新增的点，坐标取自各 IC 收费站的位置。
const POINTS = [
  ['A1', '札幌', 43.06, 141.35], ['A2', '岩见泽', 43.20, 141.76], ['A3', '砂川、泷川之间', 43.53, 141.91],
  ['A4', '深川', 43.72, 142.05], ['A5', '旭山动物园', 43.77, 142.48], ['A6', '美瑛', 43.59, 142.47],
  ['A7', '白金（青池）', 43.49, 142.61], ['A8', '富良野', 43.34, 142.38], ['A9', '道道 135 号富良野隧道一带', 43.344, 142.26],
  ['A10', '国道 452 号桂泽湖山口一带', 43.295, 142.09], ['B1', '小樽', 43.19, 141.00], ['B2', '钱函', 43.14, 141.21],
  ['B4', '北广岛', 42.98, 141.56], ['B5', '惠庭', 42.88, 141.58], ['B6', '新千岁机场', 42.78, 141.69],
  ['E1', '江别东 IC', 43.107, 141.598], ['E2', '江别东 IC—岩见泽 IC 之间', 43.142, 141.681], ['E3', '三笠 IC', 43.243, 141.827],
  ['E4', '美呗 IC', 43.334, 141.890], ['E5', '奈井江砂川 IC', 43.450, 141.915],
  // C1–C10：机场线沿高速补的点（2026-12-27，和网站 engine.js 一致；坐标出处见 engine.js：日文维基百科和 OpenStreetMap）
  ['C1', '手稻 IC', 43.1095, 141.2407], ['C2', '新川 IC', 43.1024, 141.3150], ['C3', '伏古 IC', 43.0982, 141.3918],
  ['C4', '札幌 JCT', 43.0770, 141.4206], ['C5', '大谷地 IC', 43.0416, 141.4378], ['C6', '札幌南 IC', 43.0150, 141.4642],
  ['C7', '北广岛 IC', 42.9767, 141.4785], ['C8', '轮厚停车区', 42.9511, 141.5118], ['C9', '惠庭 IC', 42.8713, 141.5546],
  ['C10', '千岁 IC', 42.8081, 141.6225]
];
const VARS = ['temperature_2m', 'precipitation', 'rain', 'snowfall', 'wind_speed_10m', 'wind_gusts_10m', 'wind_direction_10m'];

function omUrl(model, days, past) {
  const lat = POINTS.map(p => p[2]).join(','), lon = POINTS.map(p => p[3]).join(','), el = POINTS.map(() => 'nan').join(',');
  return `https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}&elevation=${el}&cell_selection=land&hourly=${VARS.join(',')}&models=${model}&wind_speed_unit=ms&timezone=Asia%2FTokyo&past_days=${past}&forecast_days=${days}`;
}

const JMA = 'https://www.jma.go.jp/bosai/';
const JMA_JOBS = [
  ['prob016', JMA + 'probability/data/probability/r8/016000.json'],
  ['prob012', JMA + 'probability/data/probability/r8/012000.json'],
  ['warn016', JMA + 'warning/data/r8/016000.json'],
  ['warn012', JMA + 'warning/data/r8/012000.json'],
  ['fc016', JMA + 'forecast/data/forecast/016000.json'],
  ['fc012', JMA + 'forecast/data/forecast/012000.json'],
  ['tl016', JMA + 'warning_timeline/data/016000.json'],
  ['tl012', JMA + 'warning_timeline/data/012000.json'],
  ['vp016010', JMA + 'jmatile/data/wdist/VPFD/016010.json'],
  ['vp016020', JMA + 'jmatile/data/wdist/VPFD/016020.json'],
  ['vp016030', JMA + 'jmatile/data/wdist/VPFD/016030.json'],
  ['vp012010', JMA + 'jmatile/data/wdist/VPFD/012010.json']
];

const now = new Date();
const iso = now.toISOString();
const stamp = iso.slice(0, 16).replace(/[-:]/g, '') + 'Z';            // 20261125T1340Z
const jst = new Date(now.getTime() + 9 * 3600e3).toISOString().slice(0, 16).replace('T', ' ') + ' JST';
const dayDir = path.join('data', 'archive', iso.slice(0, 4), iso.slice(5, 7), iso.slice(8, 10));
const logRows = [];

// 失败重试：间隔 20、40、80 秒（2026-11-28 第三轮审阅后由 3 次改为 4 次；11-28 16:55 那次 MSM 三次都是 fetch failed）
async function get(url, tries = 4) {
  let last = null;
  for (let i = 0; i < tries; i++) {
    try {
      const r = await fetch(url, { headers: { 'User-Agent': UA }, signal: AbortSignal.timeout(45000) });
      const text = await r.text();
      if (r.ok) return { ok: true, status: r.status, text };
      last = { ok: false, status: r.status, text };
      if (r.status !== 429 && r.status < 500) break;               // 4xx（429 以外）重试也没用
    } catch (e) { last = { ok: false, status: 0, text: String(e) }; }
    if (i < tries - 1) await new Promise(res => setTimeout(res, 20000 * 2 ** i));
  }
  return last;
}

async function getBin(url) {
  try {
    const r = await fetch(url, { headers: { 'User-Agent': UA }, signal: AbortSignal.timeout(45000) });
    const buf = Buffer.from(await r.arrayBuffer());
    return { ok: r.ok, status: r.status, buf, text: r.ok ? '' : buf.toString('utf8', 0, 200) };
  } catch (e) { return { ok: false, status: 0, buf: null, text: String(e) }; }
}

function log(source, res, note = '') {
  const reason = res.ok ? '' : (res.text || '').replace(/[\r\n,]+/g, ' ').slice(0, 120);
  logRows.push([iso, source, res.status, res.ok ? res.text.length : 0, (note || reason).replace(/,/g, ' ')].join(','));
}

async function write(file, data) {
  await mkdir(path.dirname(path.join(ROOT, file)), { recursive: true });
  await writeFile(path.join(ROOT, file), data);
}

// Open-Meteo 的多点返回是数组，按 POINTS 的顺序；整理成按点编号的对象，方便任务和网站读。
function normalize(model, url, arr, meta) {
  const list = Array.isArray(arr) ? arr : [arr];
  return {
    model, fetched_utc: iso, fetched_jst: jst,
    init_utc: meta && meta.last_run_initialisation_time ? new Date(meta.last_run_initialisation_time * 1000).toISOString() : null,
    source: 'Weather data by Open-Meteo.com (CC BY 4.0); original model: ' + (model === 'jma_msm' ? 'JMA MSM' : 'ECMWF IFS'),
    url,
    points: list.map((d, i) => ({
      id: POINTS[i][0], name: POINTS[i][1], lat: POINTS[i][2], lon: POINTS[i][3],
      grid_lat: d.latitude, grid_lon: d.longitude, elevation: d.elevation,
      hourly: d.hourly
    }))
  };
}

async function openMeteo(key, model, days, past, archive) {
  const url = omUrl(model, days, past);
  const metaRes = await get(`https://api.open-meteo.com/data/${model}/static/meta.json`, 2);
  let meta = null;
  try { meta = metaRes.ok ? JSON.parse(metaRes.text) : null; } catch { meta = null; }
  const res = await get(url);
  log('open-meteo:' + key, res);
  if (!res.ok) return false;
  let json;
  try { json = JSON.parse(res.text); } catch (e) { log('open-meteo:' + key, { ok: false, status: res.status, text: 'JSON 解析失败' }); return false; }
  const norm = normalize(model, url, json, meta);
  const body = JSON.stringify(norm);
  await write(`data/latest/${key}.json`, body);
  if (archive) await write(path.join(dayDir, `${key}_${stamp}.json.gz`), gzipSync(body));
  return norm.init_utc || true;
}

// 道央道两侧 20 公里内的 MSM 网格。网格和路线折线与 scripts/backtest_band_buffer.py 完全一致。
// 2026-11-29：去程从深川延到旭川北IC（深川—旭川鷹栖IC 之间取一个中点；旭川鷹栖IC、旭川北IC 用收费站坐标），原来只到深川
const OUT_LINE = [[43.06, 141.35], [43.107, 141.598], [43.142, 141.681], [43.20, 141.76], [43.243, 141.827],
  [43.334, 141.890], [43.450, 141.915], [43.53, 141.91], [43.72, 142.05], [43.775, 142.20], [43.802, 142.325], [43.835, 142.408]];
// 2026-11-29：一日游高速以外的一圈（旭川北IC—旭山动物园—美瑛—白金青池—上富良野—富良野—富良野隧道—芦别—桂泽湖—三笠IC），两侧 15 公里，只给网站的雪带地图看
const LOOP_LINE = [[43.835, 142.408], [43.77, 142.48], [43.59, 142.47], [43.49, 142.61], [43.455, 142.467], [43.34, 142.38],
  [43.344, 142.26], [43.52, 142.19], [43.295, 142.09], [43.243, 141.827]];
const RET_LINE = OUT_LINE.slice(0, 5);
function distSide(p, line) {
  const xy = q => [(q[1] - 141.6) * Math.cos(43.35 * Math.PI / 180) * 111.32, (q[0] - 43.35) * 110.57];
  const [px, py] = xy(p);
  let best = [1e9, ''];
  for (let i = 0; i + 1 < line.length; i++) {
    const [ax, ay] = xy(line[i]), [bx, by] = xy(line[i + 1]);
    const dx = bx - ax, dy = by - ay;
    const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)));
    const d = Math.hypot(px - ax - t * dx, py - ay - t * dy);
    if (d < best[0]) best = [d, dx * (py - ay) - dy * (px - ax) > 0 ? 'W' : 'E'];
  }
  return best;
}
function gridPoints() {
  const out = [];
  for (let i = 0; 42.90 + i * 0.05 <= 44.05 + 1e-9; i++) {
    const lat = Math.round((42.90 + i * 0.05) * 1000) / 1000;
    for (let j = 0; 141.05 + j * 0.0625 <= 142.80 + 1e-9; j++) {
      const lon = Math.round((141.05 + j * 0.0625) * 10000) / 10000;
      const [d, side] = distSide([lat, lon], OUT_LINE);
      const dl = distSide([lat, lon], LOOP_LINE)[0];
      if (d <= 20.5 || dl <= 15.5) out.push([lat, lon, Math.round(d * 10) / 10, Math.round(distSide([lat, lon], RET_LINE)[0] * 10) / 10, side, Math.round(dl * 10) / 10]);   // 第 6 项写文件时拆到 loop_km
    }
  }
  return out;
}

// 机场线（小樽—札幌—新千岁机场）两侧 20 公里内的 MSM 网格；格点与上面的网格对齐。
// 2026-12-27：折线原来是 6 个城市点的直线连线（从札幌中央区穿过去），改成沿札樽道、道央道的出入口（和网站雪带地图 site/src/bandmap.js 相同）
const LINE_B = [[43.1829, 141.0184], [43.1679, 141.0536], [43.1325, 141.1789], [43.1095, 141.2407], [43.0928, 141.2579], [43.1024, 141.3150],
  [43.1013, 141.3450], [43.0982, 141.3918], [43.0913, 141.4085], [43.0770, 141.4206], [43.0416, 141.4378], [43.0150, 141.4642],
  [42.9767, 141.4785], [42.9511, 141.5118], [42.8713, 141.5546], [42.8081, 141.6225], [42.7767, 141.6282], [42.785, 141.681]];
function distDir(p, line) {
  const xy = q => [(q[1] - 141.6) * Math.cos(43.35 * Math.PI / 180) * 111.32, (q[0] - 43.35) * 110.57];
  const [px, py] = xy(p);
  let best = [1e9, 0, 0];
  for (let i = 0; i + 1 < line.length; i++) {
    const [ax, ay] = xy(line[i]), [bx, by] = xy(line[i + 1]);
    const dx = bx - ax, dy = by - ay;
    const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)));
    const ex = px - ax - t * dx, ey = py - ay - t * dy, d = Math.hypot(ex, ey);
    if (d < best[0]) best = [d, ex, ey];
  }
  const dirs = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  const dir = best[0] < 2 ? '' : dirs[(Math.round(Math.atan2(best[1], best[2]) * 180 / Math.PI / 45) + 8) % 8];
  return [best[0], dir];
}
function gridPointsB() {
  const out = [];
  for (let i = -6; 42.90 + i * 0.05 <= 43.40 + 1e-9; i++) {
    const lat = Math.round((42.90 + i * 0.05) * 1000) / 1000;
    for (let j = -5; 141.05 + j * 0.0625 <= 141.99 + 1e-9; j++) {
      const lon = Math.round((141.05 + j * 0.0625) * 10000) / 10000;
      const [d, dir] = distDir([lat, lon], LINE_B);
      if (d <= 20.5) out.push([lat, lon, Math.round(d * 10) / 10, dir]);
    }
  }
  return out;
}

async function msmGrid(key, pts, note, wind = false) {
  // points 只写前 5 项（日报和别的脚本按 5 项读）；第 6 项（离那一圈的公里数）另写成 loop_km，和 points 同序
  const loopKm = pts.some(p => p.length > 5) ? pts.map(p => p[5]) : null;
  pts = pts.map(p => p.slice(0, 5));
  // 2026-11-29：格点多了（一日游网格约 400 个），一次请求的网址会太长，按 150 个点一批取，再按原顺序拼回来
  let arr = [];
  for (let k = 0; k < pts.length; k += 150) {
    const ps = pts.slice(k, k + 150);
    const url = 'https://api.open-meteo.com/v1/forecast?latitude=' + ps.map(p => p[0]).join(',') + '&longitude=' + ps.map(p => p[1]).join(',') +
      '&elevation=' + ps.map(() => 'nan').join(',') + '&cell_selection=nearest&hourly=temperature_2m,precipitation' + (wind ? ',wind_speed_10m&wind_speed_unit=ms' : '') +
      '&models=jma_msm&timezone=Asia%2FTokyo&past_days=1&forecast_days=3';
    const res = await get(url);
    log('open-meteo:' + key + (k ? '#' + (k / 150 + 1) : ''), res);
    if (!res.ok) return false;
    let a;
    try { a = JSON.parse(res.text); } catch { log('open-meteo:' + key, { ok: false, status: res.status, text: 'JSON 解析失败' }); return false; }
    arr = arr.concat(Array.isArray(a) ? a : [a]);
  }
  if (arr.length !== pts.length) { log('open-meteo:' + key, { ok: false, status: 0, text: `点数对不上：${arr.length}/${pts.length}` }); return false; }
  const time = arr[0].hourly.time;
  const q = v => (v === null || v === undefined ? null : Math.round(v * 10));
  const body = {
    fetched_utc: iso, fetched_jst: jst,
    source: 'Weather data by Open-Meteo.com (CC BY 4.0); original model: JMA MSM',
    note, time, points: pts, ...(loopKm ? { loop_km: loopKm } : {}),
    temp: arr.map(d => d.hourly.temperature_2m.map(q)),
    prec: arr.map(d => d.hourly.precipitation.map(q))
  };
  if (wind) body.wind = arr.map(d => d.hourly.wind_speed_10m.map(q));
  await write(`data/latest/${key}.json`, JSON.stringify(body));
  return true;
}

async function jma() {
  const hashFile = 'data/latest/jma_hashes.json';
  let hashes = {};
  if (existsSync(path.join(ROOT, hashFile))) { try { hashes = JSON.parse(await readFile(path.join(ROOT, hashFile), 'utf8')); } catch { hashes = {}; } }
  let ok = 0, changed = 0;
  for (const [key, url] of JMA_JOBS) {
    const res = await get(url, 2);
    if (!res.ok) { log('jma:' + key, res); continue; }
    ok++;
    const h = createHash('sha256').update(res.text).digest('hex').slice(0, 16);
    if (hashes[key] === h) continue;                                 // 内容没变，不重复存
    hashes[key] = h; changed++;
    await write(path.join(dayDir, 'jma', `${key}_${stamp}.json.gz`), gzipSync(res.text));
    log('jma:' + key, res, '有变化，已存档');
  }
  await write(hashFile, JSON.stringify(hashes, null, 1));
  return { ok, changed };
}

// 3b. 气象解说情报正文、机场气象解说情报图片
const INFO_OFFICES = ['札幌管区気象台', '旭川地方気象台'];
const INFO_TITLES = ['北海道地方気象解説情報', '石狩・空知・後志地方気象解説情報', '上川・留萌地方気象解説情報'];
const AERO_JOBS = [
  ['aero_ADJH01_RJCC', 'https://www.data.jma.go.jp/airinfo/data/pict/comment/ADJH01_RJCC.png'],   // 定时版
  ['aero_ADJH02_RJCC', 'https://www.data.jma.go.jp/airinfo/data/pict/comment/ADJH02_RJCC.png']    // 临时版，没发时 404
];
async function jmaExtra() {
  const seenFile = 'data/latest/jma_extra_seen.json';
  let seen = { info: [], aero: {} };
  if (existsSync(path.join(ROOT, seenFile))) { try { seen = JSON.parse(await readFile(path.join(ROOT, seenFile), 'utf8')); } catch { /* 重新开始 */ } }
  seen.info = seen.info || []; seen.aero = seen.aero || {};
  let info = 0, aero = 0;
  const list = await get(JMA + 'information/data/r8/information.json', 2);
  if (!list.ok) log('jma:info_list', list);
  else {
    let items = [];
    try { items = JSON.parse(list.text); } catch { items = []; }
    for (const it of items) {
      if (!INFO_OFFICES.includes(it.editorialOffice)) continue;
      if (!INFO_TITLES.some(t => (it.headTitle || '').startsWith(t))) continue;
      if (!it.jsonName || seen.info.includes(it.jsonName)) continue;
      const res = await get(JMA + 'information/data/r8/denbun/' + it.jsonName + '.json', 2);
      if (!res.ok) { log('jma:info', res, it.jsonName); continue; }
      await write(path.join(dayDir, 'jma', `info_${it.jsonName}.json.gz`), gzipSync(res.text));
      seen.info.push(it.jsonName); info++;
      log('jma:info', res, `${it.headTitle} 第${it.serial}号 已存档`);
    }
    seen.info = seen.info.slice(-300);
  }
  for (const [key, url] of AERO_JOBS) {
    const res = await getBin(url);
    if (!res.ok) { if (!(key.includes('ADJH02') && res.status === 404)) log('jma:' + key, res); continue; }
    const h = createHash('sha256').update(res.buf).digest('hex').slice(0, 16);
    if (seen.aero[key] === h) continue;
    seen.aero[key] = h; aero++;
    await write(path.join(dayDir, 'jma', `${key}_${stamp}.png`), res.buf);
    log('jma:' + key, { ok: true, status: res.status, text: { length: res.buf.length } }, '有变化，已存档');
  }
  await write(seenFile, JSON.stringify(seen, null, 1));
  return { info, aero };
}

const msmInit = await openMeteo('msm', 'jma_msm', 4, 2, true);
const ifsInit = await openMeteo('ifs', 'ecmwf_ifs', 8, 2, false);
const gridOk = await msmGrid('msm_grid', gridPoints(),
  '一日游全程的 MSM 网格（纬度 0.05°、经度 0.0625°）：道央道札幌—旭川北IC 两侧 20 公里，加上旭川北IC—旭山动物园—美瑛—白金—富良野—芦别—桂泽湖—三笠IC 这一圈两侧 15 公里（2026-11-29 起；原来只有道央道札幌—深川两侧 20 公里）。points 每项是 [纬度, 经度, 离去程路线公里数, 离回程路线公里数, W=西北侧/E=东南侧]，loop_km 与 points 同序，是离那一圈的公里数；“两侧雪带”提醒只用离去程或回程路线 20 公里以内的点；' +
  'temp、prec 与 points 同序，每行是逐时的 气温×10（°C）和 降水×10（mm，该时刻之前一小时的合计）；time 是东京时间。');
const gridBOk = await msmGrid('msm_grid_b', gridPointsB(),
  '机场线（2026-12-27 起沿札樽道、道央道：小樽 IC—札幌 JCT—新千岁机场 IC）两侧 20 公里内的 MSM 网格，格点与 msm_grid.json 对齐。points 每项是 [纬度, 经度, 离路线公里数, 在路线的哪个方向（N、NE、E、SE、S、SW、W、NW；离路线 2 公里以内为空）]；' +
  'temp、prec、wind 与 points 同序，每行是逐时的 气温×10（°C）、降水×10（mm，该时刻之前一小时的合计）和 10 m 平均风速×10（m/s）；time 是东京时间。', true);
const j = await jma();
const jx = await jmaExtra();

const status = {
  fetched_utc: iso, fetched_jst: jst,
  msm: msmInit ? { ok: true, init_utc: msmInit === true ? null : msmInit } : { ok: false },
  ifs: ifsInit ? { ok: true, init_utc: ifsInit === true ? null : ifsInit } : { ok: false },
  msm_grid: { ok: gridOk },
  msm_grid_b: { ok: gridBOk },
  jma: { ok: j.ok, of: JMA_JOBS.length, archived_changed: j.changed },
  jma_extra: { info_archived: jx.info, aero_archived: jx.aero },
  note: 'msm.json / ifs.json 取不到时保留上一次成功的版本；判断新旧请看 msm.json 里的 fetched_utc 和 init_utc。'
};
// status 只在至少一个来源成功时更新的字段，失败的来源在 fetch_log.csv 里有记录
await write('data/latest/status.json', JSON.stringify(status, null, 1));

const logFile = path.join(ROOT, 'data', 'fetch_log.csv');
if (!existsSync(logFile)) await write('data/fetch_log.csv', 'utc,source,http_status,bytes,note\n');
if (logRows.length) await appendFile(logFile, logRows.join('\n') + '\n');
console.log(JSON.stringify(status));
