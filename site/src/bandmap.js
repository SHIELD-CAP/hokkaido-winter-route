/* 雪带地图：路线两侧 20 公里内的 MSM 网格，逐小时播放。一日游看道央道两侧，机场线看小樽—札幌—新千岁两侧。
 * 数据是 GitHub Actions 每 3 小时取一次、存在仓库里的 data/latest/msm_grid.json 和 msm_grid_b.json（scripts/fetch-data.mjs），
 * 第一次展开那张卡片时才去读。只用于看，不参与判级（一日游判级仍只看沿线 9 个格点，见规则说明）。
 * 海岸线：Natural Earth 1:10m 陆地（公有领域），裁到各图范围；画的是海面。 */
(function () {
  const RAW = 'https://raw.githubusercontent.com/SHIELD-CAP/hokkaido-winter-route/main/data/latest/';
  const SEA_A = [[[140.85,43.192],[140.913,43.204],[140.988,43.227],[141.011,43.229],[141.022,43.224],[141.012,43.211],[141.004,43.193],[141.022,43.175],[141.033,43.172],[141.07,43.169],[141.111,43.156],[141.136,43.152],[141.157,43.143],[141.169,43.141],[141.187,43.142],[141.201,43.144],[141.228,43.154],[141.304,43.197],[141.371,43.251],[141.397,43.28],[141.423,43.318],[141.44,43.362],[141.44,43.408],[141.427,43.435],[141.371,43.497],[141.36,43.524],[141.362,43.543],[141.375,43.561],[141.391,43.579],[141.373,43.618],[141.364,43.628],[141.367,43.646],[141.344,43.69],[141.337,43.713],[141.344,43.732],[141.358,43.756],[141.385,43.791],[141.402,43.804],[141.425,43.815],[141.448,43.822],[141.491,43.827],[141.51,43.833],[141.528,43.841],[141.585,43.875],[141.616,43.903],[141.641,43.938],[141.659,43.984],[141.667,44.025],[141.67,44.067],[141.655,44.1]]];
  const SEA_B = [[[140.72,43.42],[141.434,43.42],[141.44,43.408],[141.44,43.362],[141.423,43.318],[141.397,43.28],[141.371,43.251],[141.304,43.197],[141.228,43.154],[141.201,43.144],[141.169,43.141],[141.157,43.143],[141.136,43.152],[141.111,43.156],[141.07,43.169],[141.022,43.175],[141.004,43.193],[141.012,43.211],[141.022,43.224],[141.011,43.229],[140.988,43.227],[140.913,43.204],[140.81,43.192],[140.796,43.196],[140.786,43.201],[140.761,43.223],[140.72,43.238],[140.72,43.42]],
    [[141.403,42.55],[141.428,42.564],[141.55,42.601],[141.636,42.616],[141.726,42.617],[141.817,42.6],[141.888,42.57],[141.909,42.565],[141.926,42.559],[141.936,42.55],[141.403,42.55]]];
  const DIR_ZH = { N: '北', NE: '东北', E: '东', SE: '东南', S: '南', SW: '西南', W: '西', NW: '西北' };
  // 路线点：[名称, 纬度, 经度, 标注横偏, 标注竖偏, 对齐]；名称为空的点只画不标
  const CFG = {
    A: {
      key: 'bandmap', file: 'msm_grid.json', title: '雪带地图（MSM，一日游全程）', aria: '一日游全程雪带地图',
      // 2026-11-29：原来只画道央道札幌—深川两侧 20 公里；延到旭川北IC，并加上下午和回程山路那一圈（虚线，两侧 15 公里）
      lon0: 141.05, lon1: 142.8, lat0: 42.9, lat1: 43.95, sea: SEA_A,   // 北界仍是 43.95：海岸线多边形是按这个范围裁的，往北扩会在留萌一带露出一条没上色的海
      route: [['札幌', 43.06, 141.35, 7, 4, 'start'], ['', 43.107, 141.598], ['', 43.142, 141.681], ['岩见泽', 43.20, 141.76, -7, -6, 'end'], ['', 43.243, 141.827],
        ['', 43.334, 141.890], ['', 43.450, 141.915], ['砂川・泷川', 43.53, 141.91, -7, 4, 'end'], ['深川', 43.72, 142.05, -7, 4, 'end'], ['', 43.775, 142.20],
        ['旭川鹰栖', 43.802, 142.325, -6, -7, 'end'], ['旭川北', 43.835, 142.408, 0, -9, 'middle']],
      loop: [['', 43.835, 142.408], ['旭山', 43.77, 142.48, 7, 4, 'start'], ['美瑛', 43.59, 142.47, -7, 4, 'end'], ['白金', 43.49, 142.61, 0, -9, 'middle'],
        ['上富良野', 43.455, 142.467, 7, 4, 'start'], ['富良野', 43.34, 142.38, 7, 12, 'start'], ['', 43.344, 142.26], ['芦别', 43.52, 142.19, -7, 4, 'end'],
        ['桂泽湖', 43.295, 142.09, -7, 12, 'end'], ['三笠', 43.243, 141.827, 7, 12, 'start']],
      seaLabels: [['石狩湾', 43.32, 141.22]],
      where: (pt, lk) => (pt[2] <= 20.5 || lk == null) ? `离道央道约 ${Math.round(pt[2])} 公里，${pt[4] === 'W' ? '西北侧' : '东南侧'}` : `离下午和回程山路那一圈约 ${Math.round(lk)} 公里`
    },
    B: {
      key: 'bandmap-b', file: 'msm_grid_b.json', title: '雪带地图（MSM，机场线两侧 20 公里）', aria: '机场线两侧雪带地图', windSnow: true,
      lon0: 140.8, lon1: 141.925, lat0: 42.6, lat1: 43.35, sea: SEA_B,
      // 2026-12-27（v6.9）：原来是小樽—钱函—札幌中央区—北广岛市区—惠庭—机场的直线连线，从市中心穿过去，北广岛一带离高速 6 公里多。
      // 改成沿札樽道、道央道的出入口画：小樽 IC—朝里—钱函—手稻—札幌西—新川—札幌北—伏古—雁来—札幌 JCT—大谷地—札幌南—北广岛—轮厚—惠庭—千岁—新千岁机场 IC，
      // 再接到机场。坐标取自 OpenStreetMap 的出入口节点和日文维基百科。scripts/fetch-data.mjs 的 LINE_B（地图上“离机场线几公里”按它算）同步改
      route: [['小樽', 43.1829, 141.0184, 0, -9, 'middle'], ['', 43.1679, 141.0536], ['钱函', 43.1325, 141.1789, 2, -9, 'middle'], ['', 43.1095, 141.2407],
        ['', 43.0928, 141.2579], ['', 43.1024, 141.3150], ['札幌北', 43.1013, 141.3450, 0, -9, 'middle'], ['', 43.0982, 141.3918], ['', 43.0913, 141.4085],
        ['札幌 JCT', 43.0770, 141.4206, 8, 0, 'start'], ['', 43.0416, 141.4378], ['', 43.0150, 141.4642], ['北广岛', 42.9767, 141.4785, -8, 4, 'end'],
        ['', 42.9511, 141.5118], ['惠庭', 42.8713, 141.5546, -8, 4, 'end'], ['千岁', 42.8081, 141.6225, -8, 4, 'end'], ['', 42.7767, 141.6282],
        ['新千岁机场', 42.785, 141.681, 8, 4, 'start']],
      seaLabels: [['石狩湾', 43.29, 141.17], ['太平洋', 42.585, 141.72]],
      where: pt => (pt[3] ? `离机场线约 ${Math.round(pt[2])} 公里，在路线${DIR_ZH[pt[3]] || ''}侧` : '就在机场线上')
    }
  };
  const SNOW_BR = [0.5, 1, 2, 3, 4, 6], SNOW_C = ['#dbe9fb', '#b5d4f4', '#85b7eb', '#378add', '#185fa5', '#0c447c', '#26215c'];
  const RAIN_C = ['#c8e6c9', '#81c784'];
  // 降水换算降雪（cm/mm），岩见泽、札幌 2025–26 冬季实测：3 小时降水 2 mm 以上、气温 0.5 ℃ 以下时，降雪厘米数与降水毫米数之比的中位数
  const ratio = T => (T > 0 ? 0.9 : T > -2 ? 1.3 : T > -4 ? 1.5 : 1.7);
  const f1 = v => (Math.round(v * 10) / 10).toFixed(1);
  const W = 360, PAD = 8;

  function el(tag, attrs, html) { const e = document.createElement(tag); for (const k in attrs || {}) e.setAttribute(k, attrs[k]); if (html != null) e.innerHTML = html; return e; }

  function makeMap(cfg) {
    const KX = Math.cos((cfg.lat0 + cfg.lat1) / 2 * Math.PI / 180);
    const SX = (W - 2 * PAD) / ((cfg.lon1 - cfg.lon0 + 0.0625) * KX), H = Math.round((cfg.lat1 - cfg.lat0 + 0.05) * SX + 2 * PAD);
    const X = lon => PAD + (lon - cfg.lon0 + 0.03125) * KX * SX, Y = lat => PAD + (cfg.lat1 + 0.025 - lat) * SX;
    let root = null, data = null, idx = 0, timer = null, loading = false, sel = -1;
    const q = s => root.querySelector(s);

    function build() {
      root = el('details', { class: 'card', 'data-k': cfg.key, id: cfg.key });
      root.innerHTML = `<summary>${cfg.title}<span class="muted bm-sum">点开看</span></summary>` +
        '<div class="dbody"><p class="muted small" style="margin-bottom:8px">用来看雪下在哪里、往哪边移，不影响等级。颜色是按气温把降水换算成的降雪量，红框是 3 小时 0.5 ℃ 以下的降水到了雪带红线（7 mm）' + (cfg.windSnow ? '，橙框是这一小时平均风 8 m/s 以上并有雪（札樽道封路主要看这个）' : '') + '。</p>' +
        '<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px"><button type="button" class="btn bm-play" style="min-width:56px">播放</button>' +
        '<input type="range" class="bm-sl" min="0" max="1" step="1" value="0" style="flex:1" aria-label="选择时间"></div>' +
        '<div class="bm-time" style="font-weight:700;font-size:15px;margin-bottom:4px">正在读取…</div>' +
        '<div class="bm-svg"></div><div class="small bm-leg" style="display:flex;flex-wrap:wrap;gap:6px 10px;margin-top:6px;color:var(--ink2)"></div>' +
        '<p class="small bm-info" style="margin-top:8px;min-height:20px;color:var(--ink2)">点任意方块看那一格的数</p>' +
        '<p class="muted small bm-foot" style="margin-top:6px"></p></div>';
      root.addEventListener('toggle', () => { if (root.open) load(); else stop(); });
      q('.bm-play').addEventListener('click', () => (timer ? stop() : play()));
      q('.bm-sl').addEventListener('input', e => { stop(); idx = +e.target.value; draw(); });
      q('.bm-svg').addEventListener('click', e => { const c = e.target.closest('[data-i]'); if (c) { sel = +c.dataset.i; info(); } });
      q('.bm-leg').innerHTML = ['0.5–1', '1–2', '2–3', '3–4', '4–6', '6+'].map((t, i) => `<span style="display:flex;align-items:center;gap:4px"><span style="width:11px;height:11px;border-radius:2px;background:${SNOW_C[i + 1]}"></span>${t}</span>`).join('') +
        '<span>cm/时（雪）</span>' +
        `<span style="display:flex;align-items:center;gap:4px"><span style="width:11px;height:11px;border-radius:2px;background:${RAIN_C[1]}"></span>雨</span>` +
        '<span style="display:flex;align-items:center;gap:4px"><span style="width:11px;height:11px;border:2px solid #e24b4a"></span>3 小时 ≥7 mm（约 9 cm 雪）</span>' +
        (cfg.windSnow ? '<span style="display:flex;align-items:center;gap:4px"><span style="width:11px;height:11px;border:2px solid #ef9f27"></span>风 ≥8 m/s 并有雪</span>' : '');
    }

    function load() {
      if (data || loading) return;
      loading = true;
      fetch(RAW + cfg.file + '?cb=' + Date.now(), { cache: 'no-store' }).then(r => (r.ok ? r.json() : Promise.reject(r.status))).then(j => {
        data = j; loading = false; prep(); draw(); play();
      }).catch(e => { loading = false; q('.bm-time').textContent = '数据没读到（' + e + '），稍后再点开试试'; });
    }

    function prep() {
      const n = data.time.length;
      data.cold3 = data.points.map((_, i) => {
        const c = data.prec[i].map((p, k) => (p != null && data.temp[i][k] != null && data.temp[i][k] <= 5 ? p / 10 : 0));
        return c.map((_, k) => (k >= 2 ? c[k] + c[k - 1] + c[k - 2] : null));
      });
      let last = n - 1;
      while (last > 0 && data.prec.every(r => r[last] == null)) last--;
      const now = Date.now();
      let start = data.time.findIndex(t => new Date(t + ':00+09:00').getTime() >= now - 3600e3);
      if (start < 0) start = 0;
      data.i0 = Math.max(0, start - 6); data.i1 = last;
      idx = start;
      const sl = q('.bm-sl'); sl.min = data.i0; sl.max = data.i1; sl.value = idx;
      const ft = new Date(data.fetched_utc);
      q('.bm-foot').textContent = `数据：${data.source}，取于 ${ft.toLocaleString('zh-CN', { timeZone: 'Asia/Tokyo', hour12: false })}（东京时间）。` +
        '降雪按气温换算：0 ℃ 以上 0.9 倍，−2～0 ℃ 1.3 倍，−4～−2 ℃ 1.5 倍，−4 ℃ 以下 1.7 倍（岩见泽、札幌去冬实测的中位数）。海岸线：Natural Earth。';
      q('.bm-sum').textContent = `MSM 到 ${label(data.i1, true)}`;
      // 静态部分：海面、格子、路线、地名
      const cw = 0.0625 * KX * SX, ch = 0.05 * SX;
      let s = `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="${cfg.aria}" style="display:block;touch-action:manipulation">`;
      s += cfg.sea.map(r => `<polygon points="${r.map(p => X(p[0]).toFixed(1) + ',' + Y(p[1]).toFixed(1)).join(' ')}" fill="var(--card2)" stroke="var(--line)" stroke-width="1"/>`).join('');
      s += '<g class="bm-cells">' + data.points.map((p, i) => `<rect data-i="${i}" x="${(X(p[1]) - cw / 2).toFixed(1)}" y="${(Y(p[0]) - ch / 2).toFixed(1)}" width="${cw.toFixed(1)}" height="${ch.toFixed(1)}" fill="transparent" stroke="none"/>`).join('') + '</g>';
      if (cfg.loop) {   // 下午和回程山路那一圈：虚线
        s += `<polyline points="${cfg.loop.map(p => X(p[2]).toFixed(1) + ',' + Y(p[1]).toFixed(1)).join(' ')}" fill="none" stroke="var(--ink)" stroke-width="1.5" stroke-dasharray="5 4" stroke-linejoin="round"/>`;
        s += cfg.loop.filter(p => p[0]).map(p => `<circle cx="${X(p[2]).toFixed(1)}" cy="${Y(p[1]).toFixed(1)}" r="3" fill="var(--card)" stroke="var(--ink)" stroke-width="1.2"/>`).join('');
        s += cfg.loop.filter(p => p[0]).map(p => `<text x="${(X(p[2]) + p[3]).toFixed(1)}" y="${(Y(p[1]) + p[4]).toFixed(1)}" text-anchor="${p[5]}" font-size="12" fill="var(--ink2)" stroke="var(--card)" stroke-width="3" paint-order="stroke">${p[0]}</text>`).join('');
      }
      s += `<polyline points="${cfg.route.map(p => X(p[2]).toFixed(1) + ',' + Y(p[1]).toFixed(1)).join(' ')}" fill="none" stroke="var(--ink)" stroke-width="2" stroke-linejoin="round"/>`;
      s += cfg.route.map(p => `<circle cx="${X(p[2]).toFixed(1)}" cy="${Y(p[1]).toFixed(1)}" r="3.5" fill="var(--card)" stroke="var(--ink)" stroke-width="1.5"/>`).join('');
      s += cfg.route.filter(p => p[0]).map(p => `<text x="${(X(p[2]) + p[3]).toFixed(1)}" y="${(Y(p[1]) + p[4]).toFixed(1)}" text-anchor="${p[5]}" font-size="12" fill="var(--ink2)" stroke="var(--card)" stroke-width="3" paint-order="stroke">${p[0]}</text>`).join('');
      s += cfg.seaLabels.map(l => `<text x="${X(l[2]).toFixed(1)}" y="${Y(l[1]).toFixed(1)}" font-size="12" fill="var(--ink3)" text-anchor="middle">${l[0]}</text>`).join('');
      // 左下角写上这一格是几点（2026-12-28 加）：只截地图转发时，看的人也知道说的是哪一小时
      s += `<text class="bm-tt" x="${PAD + 2}" y="${H - PAD - 4}" font-size="12" font-weight="700" fill="var(--ink2)" stroke="var(--card)" stroke-width="3" paint-order="stroke" pointer-events="none"></text>`;
      // 署名水印（2026-12-02 晚加）：截图、转发这张图时带着制作者和网址；半透明、不接收点击，点格子照常看数
      s += `<g opacity="0.08" pointer-events="none" fill="var(--ink)" text-anchor="middle"><text x="${W / 2}" y="${(H / 2 - 4).toFixed(1)}" font-size="24" font-weight="700">Mockingjay</text>` +
        `<text x="${W / 2}" y="${(H / 2 + 14).toFixed(1)}" font-size="12">hokkaido-winter-route.netlify.app</text></g>`;
      s += '</svg>';
      q('.bm-svg').innerHTML = s;
    }

    // 一律按东京时间写：data.time 是东京时间，先加 9 小时再用 getUTC*，不受访客浏览器所在时区影响
    // （2026-11-28 发现：原来用 getHours()，在 UTC 时区的浏览器里时刻会早 9 小时，在中国早 1 小时）
    function label(k, short) {
      const t = new Date(new Date(data.time[k] + ':00+09:00').getTime() + 9 * 3600e3), p = new Date(t.getTime() - 3600e3);
      const hh = d => String(d.getUTCHours()).padStart(2, '0');
      return short ? `${t.getUTCMonth() + 1}/${t.getUTCDate()} ${hh(t)} 时` : `${p.getUTCMonth() + 1}/${p.getUTCDate()} ${hh(p)}–${hh(t)} 时`;
    }

    function cellColor(p, T) {
      if (p == null || T == null || p < 0.2) return 'transparent';
      if (T > 0.5) return p >= 2 ? RAIN_C[1] : RAIN_C[0];
      const cm = p * ratio(T);
      if (cm < 0.5) return SNOW_C[0];
      let i = 0; while (i < SNOW_BR.length && cm >= SNOW_BR[i]) i++;
      return SNOW_C[i];
    }

    // 风 ≥8 m/s 并有雪（这一小时 0.5 ℃ 以下的降水 ≥0.5 mm）：札樽道的吹雪（O1）在格点上的样子，只机场线那张画
    function windSnowAt(i, k) {
      if (!cfg.windSnow || !data.wind) return false;
      const w = data.wind[i][k], p = data.prec[i][k], T = data.temp[i][k];
      return w != null && p != null && T != null && w >= 80 && p >= 5 && T <= 5;
    }

    function draw() {
      if (!data || !q('.bm-cells')) return;
      q('.bm-cells').querySelectorAll('rect').forEach((r, i) => {
        const p = data.prec[i][idx], T = data.temp[i][idx];
        r.setAttribute('fill', cellColor(p == null ? null : p / 10, T == null ? null : T / 10));
        const c3 = data.cold3[i][idx];
        const ws = windSnowAt(i, idx);
        r.setAttribute('stroke', c3 != null && c3 >= 7 ? '#e24b4a' : ws ? '#ef9f27' : 'none');
        r.setAttribute('stroke-width', '1.4');
      });
      q('.bm-sl').value = idx;
      const past = new Date(data.time[idx] + ':00+09:00').getTime() <= Date.now();
      q('.bm-time').textContent = label(idx) + (past ? '（已过去，MSM 前几轮的预报值）' : '');
      const tt = q('.bm-tt'); if (tt) tt.textContent = label(idx);
      if (sel >= 0) info();
    }

    function info() {
      if (!data || sel < 0) return;
      const pt = data.points[sel], p = data.prec[sel][idx], T = data.temp[sel][idx], c3 = data.cold3[sel][idx];
      let t = `北纬 ${pt[0].toFixed(2)}、东经 ${pt[1].toFixed(2)}（${cfg.where(pt, data.loop_km ? data.loop_km[sel] : null)}）：`;
      if (p == null || T == null) t += '这一小时没有数';
      else {
        const mm = p / 10, tc = T / 10;
        t += mm < 0.1 ? `这一小时没有降水（${f1(tc)} ℃）` : tc <= 0.5 ? `约 ${f1(mm * ratio(tc))} cm 雪（降水 ${f1(mm)} mm，${f1(tc)} ℃）` : `雨 ${f1(mm)} mm（${f1(tc)} ℃）`;
        if (c3 != null && c3 > 0) t += `；3 小时 0.5 ℃ 以下的降水 ${f1(c3)} mm`;
        const w = data.wind && data.wind[sel] ? data.wind[sel][idx] : null;
        if (w != null) t += `；平均风 ${f1(w / 10)} m/s` + (windSnowAt(sel, idx) ? '（风 8 m/s 以上并有雪）' : '');
      }
      q('.bm-info').textContent = t;
    }

    function play() { stop(); if (!data) return; q('.bm-play').textContent = '暂停'; timer = setInterval(() => { idx = idx >= data.i1 ? data.i0 : idx + 1; draw(); }, 700); }
    function stop() { if (timer) clearInterval(timer); timer = null; if (root) q('.bm-play').textContent = '播放'; }

    return {
      mount(slot) { if (!root) build(); slot.replaceWith(root); },
      hide() { stop(); }
    };
  }

  const maps = {};
  // 主界面每次重画都会换掉里面的节点，地图卡片单独保留，重画后挂回占位处；切到另一条路线时停掉没显示的那张
  window.mountBandMap = function (slot) {
    if (!slot) return;
    const id = CFG[slot.dataset.route] ? slot.dataset.route : 'A';
    for (const k in maps) if (k !== id) maps[k].hide();
    if (!maps[id]) maps[id] = makeMap(CFG[id]);
    maps[id].mount(slot);
  };
})();
