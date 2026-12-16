/* 机动性能页的客户端 SVG 渲染器：图1 机动过载包线（带可拖动的竖直截线）、图2 截线动压对应的（真空速, 马赫数）。
 *
 * 2026-12-06 用户口径：图1 用**一条竖直截线**代表指定动压（可点选、可拖动，X 轴下方另有滑块），
 * 与每条包线的交点就地标出入；图2 只画**这一条截线动压**的分解曲线（以前是 6 层等高线，
 * 与图1 的截线对不上号，已替换）。
 *
 * 写法与工具口径照 figs2d.js：同一套 —— 零第三方、无模块系统、挂一个全局、
 * 只摆几何、重画先清空。
 *
 * 三条硬口径：
 *
 * ① 数据只有一份：全部来自构建期注入的全局 window.__MANEUVER__
 *    （= results/maneuver_envelope.json，由 maneuver.build() 产出，口径见
 *    docs/MANEUVER-ENVELOPE.md §4）。本文件零网络请求：不 fetch、不碰 XHR、
 *    也不在浏览器里存任何状态（选择与开关都由壳管）；换弹池与重画全是纯本地工作。
 * ② 零颜色字面量：颜色只从 data.style 取（服务端那一侧的定义在 maneuver.style()），
 *    或借 window.FIGS2D.styleOf() 的既有默认值；同一支色相上的深浅与旋转是算出来的，
 *    不新增色值。判据：整份源码里色值模式（井号 + 六位十六进制）计数为 0 ——
 *    所以这里连注释都不写颜色值，井号本尊也走字符码。
 * ③ 只读数据、只画几何：图1 的过载逐点照抄 n_dry / n_m0，前端不重算上限公式
 *    （n_max = min(reqAccelMax, q·SL·CyMaxAoA/(m·g0)) 的唯一出处是 maneuver.py；
 *    前端重算一遍只会在内核升级时静默偏差）；图2 的 v(h) 与 M(h) 是文档 §2 指定的反解
 *    （ρ 与声速从 atmosphere 表线性插值，v = sqrt(2q/ρ)，M = v/a），那是这张图自己的算式，
 *    不涉及任何一型弹的上限。
 *
 * 冻结接口（壳照这个调用，形状别改）：
 *
 *     window.MANEUVER2D = {
 *       renderEnvelope(host, data, keys, baseKey),   // 图1 机动过载包线
 *       renderQAxis(host, data, keys, baseKey),      // 图2 动压与（真空速, 马赫数）
 *       ready: true
 *     };
 *
 * host 是页面上的空 div（#man1host / #man2host）；重复调用先清空再画，绝不叠加。
 * keys 是左栏的选中集合（弹池 key 数组），baseKey 是基准弹（画 base_color）。
 * 图2 与弹池无关（它只讲大气与动压），后两个参数收下但不用。
 *
 * 颜色与系列顺序：系列色按该型在 missiles 表里的固定名次染色（不是选中的第几个），
 * 所以左栏勾掉一枚时，其余型号的颜色不会跟着跳。
 */
(function (global) {
  'use strict';

  var M = {};

  /* SVG 逻辑画布（viewBox）：响应式缩放交给 CSS 与 style 里的 width:100%。 */
  // 右侧预留 96 px 给**曲线旁的型号标签**（用户 2026-11-25：标签放线旁便于对比）。
  // 预留在画区外面，所以标签不会盖住数据；引线跨过边框指向曲线端点。
  // 右侧预留 132 px 给**曲线旁的型号标签**（用户 2026-11-25：标签放线旁便于对比）。
  // 标签带在画区外，画布宽度同步加宽，否则最右边那一两个会被 SVG 视窗裁掉。
  M.VIEW = { w: 880, h: 432, pad: { l: 64, r: 132, t: 26, b: 54 } };
  M.QVIEW = { w: 760, h: 388, pad: { l: 58, r: 16, t: 28, b: 54 }, gap: 62 };

  /* 图2 的高度采样：表本身 250 m 一档，这里取 200 m
     （细一档曲线更平顺；ρ 与声速仍是表上的线性插值，不外推）。 */
  M.QLAYER_STEP_M = 200;

  M.NS = 'http://www.w3.org/2000/svg';
  M.HASH = String.fromCharCode(35);     /* 井号：本文件不写任何色值字面量，注释也不写 */
  M.GOLDEN = 0.6180339887498949;        /* 黄金角分数：系列色相彼此尽量拉开 */
  M.SHADE_L = [0.62, 0.30];             /* 图2 的深浅区间（浅 = 低动压，深 = 高动压） */
  M.TICK_TARGET = 6.5;
  M.NICE = [1.0, 2.0, 2.5, 5.0, 10.0];
  M.FONT = 9.5;

  // ============================================================ ① 颜色（零字面量）

  function clamp(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }

  /* 解析 data.style 给的颜色：只认井号开头的三位/六位写法，其余（rgb(...)、色名）原样透传。 */
  M.parseColor = function (src) {
    var s = String(src == null ? '' : src).replace(/^\s+|\s+$/g, '');
    if (s.charAt(0) !== M.HASH) { return null; }
    var body = s.slice(1);
    var i, v;
    if (/^[0-9a-fA-F]{3}$/.test(body)) {
      var out = [0, 0, 0];
      for (i = 0; i < 3; i++) { v = body.charAt(i); out[i] = parseInt(v + v, 16); }
      return { r: out[0], g: out[1], b: out[2] };
    }
    if (/^[0-9a-fA-F]{6}$/.test(body)) {
      return { r: parseInt(body.slice(0, 2), 16), g: parseInt(body.slice(2, 4), 16),
               b: parseInt(body.slice(4, 6), 16) };
    }
    return null;
  };

  function rgbToHsl(r, g, b) {
    var R = r / 255, G = g / 255, B = b / 255;
    var mx = Math.max(R, G, B), mn = Math.min(R, G, B), d = mx - mn;
    var l = (mx + mn) / 2, h = 0, s = 0;
    if (d > 0) {
      s = (l > 0.5) ? d / (2 - mx - mn) : d / (mx + mn);
      if (mx === R) { h = (G - B) / d + (G < B ? 6 : 0); }
      else if (mx === G) { h = (B - R) / d + 2; }
      else { h = (R - G) / d + 4; }
      h = h / 6;
    }
    return [h, s, l];
  }

  function hslToRgb(h, s, l) {
    if (!(s > 0)) {
      var g0 = Math.round(l * 255);
      return { r: g0, g: g0, b: g0 };
    }
    var q = (l < 0.5) ? l * (1 + s) : l + s - l * s;
    var p = 2 * l - q;
    function hue(t) {
      t = (t < 0) ? t + 1 : (t > 1 ? t - 1 : t);
      if (t < 1 / 6) { return p + (q - p) * 6 * t; }
      if (t < 1 / 2) { return q; }
      if (t < 2 / 3) { return p + (q - p) * (2 / 3 - t) * 6; }
      return p;
    }
    return { r: Math.round(hue(h + 1 / 3) * 255), g: Math.round(hue(h) * 255),
             b: Math.round(hue(h - 1 / 3) * 255) };
  }

  function hex2(v) {
    var s = clamp(Math.round(v), 0, 255).toString(16);
    return s.length < 2 ? '0' + s : s;
  }

  M.toHex = function (c) { return M.HASH + hex2(c.r) + hex2(c.g) + hex2(c.b); };

  /* 同一支色相上取一档深度：t=0 最浅、t=1 最深（图2 的动压层渐变用）。 */
  M.shade = function (src, t) {
    var c = M.parseColor(src);
    if (!c) { return String(src); }
    var hsl = rgbToHsl(c.r, c.g, c.b);
    var l = M.SHADE_L[0] + (M.SHADE_L[1] - M.SHADE_L[0]) * clamp(+t || 0, 0, 1);
    var rgb = hslToRgb(hsl[0], clamp(hsl[1], 0.45, 0.95), l);
    return M.toHex(rgb);
  };

  /* 一串选中型号的系列色：基准弹用 base_color，其余按黄金角在 point_color 的色相上转开，
     并让亮度在三个档位上轮转 —— 11 枚同时画时靠色相拉开，比贴近原色更重要。 */
  M.seriesColor = function (style, rank, isBase) {
    if (isBase) { return String(style.base_color); }
    if (!(rank > 0)) { return String(style.point_color); }
    var c = M.parseColor(style.point_color);
    if (!c) { return String(style.point_color); }
    var hsl = rgbToHsl(c.r, c.g, c.b);
    var h = (((hsl[0] + rank * M.GOLDEN) % 1) + 1) % 1;
    var l = clamp(hsl[2] + ((rank % 3) - 1) * 0.10, 0.24, 0.62);
    var rgb = hslToRgb(h, clamp(hsl[1], 0.55, 0.95), l);
    return M.toHex(rgb);
  };

  /* 图面样式：先要 data.style（服务端唯一出处），缺项才回落到 FIGS2D.styleOf 的既有默认。 */
  M.styleOf = function (data) {
    var F = global.FIGS2D;
    var s = (data && data.style) || {};
    var base = (F && typeof F.styleOf === 'function') ? F.styleOf(data) : {};
    function pick(key) { return s[key] || base[key] || 'currentColor'; }
    var alpha = +s.band_alpha;
    return {
      point_color: pick('point_color'),
      base_color: pick('base_color'),
      nstar_color: pick('nstar_color'),
      text: pick('text'),
      grid_major: pick('grid_major'),
      grid_minor: pick('grid_minor'),
      axis: pick('axis'),
      band_alpha: (isFinite(alpha) && alpha > 0) ? alpha : 0.12,
      font: M.FONT
    };
  };

  // ============================================================ ② 刻度 / 投影

  function decimalsOf(step) {
    if (!(step > 0)) { return 0; }
    return Math.max(0, Math.ceil(-Math.log10(step)) + 1);
  }

  M.fmt = function (v, step) {
    var d = decimalsOf(step);
    var s = (+v).toFixed(d);
    if (d > 0) { s = s.replace(/0+$/, '').replace(/\.$/, ''); }
    return s === '-0' ? '0' : s;
  };

  function localTicks(lo, hi, opt) {
    opt = opt || {};
    var span = hi - lo;
    if (!(span > 0)) { throw new Error('ticks 需要 hi > lo'); }
    var raw = span / Math.max(+opt.target || M.TICK_TARGET, 1e-9);
    var mag = Math.pow(10, Math.floor(Math.log10(raw)));
    var step = M.NICE[0] * mag, i;
    for (i = 0; i < M.NICE.length; i++) {
      step = M.NICE[i] * mag;
      if (step >= raw * (1 - 1e-12)) { break; }
    }
    var minor = step / 5;
    var ticks = [];
    for (var v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) {
      ticks.push({ v: Math.round(v * 1e9) / 1e9, label: M.fmt(v, step) });
    }
    return { lo: lo, hi: hi, step: step, minor: minor, ticks: ticks };
  }

  /* 刻度口径：页面里已经有 figs2d.js 就用它那套（两张图刻度风格一致），
     单独加载本文件时退回本地实现（同一档 nice 序列），形状一致。 */
  M.ticks = function (lo, hi, opt) {
    var F = global.FIGS2D;
    if (F && typeof F.ticks === 'function') {
      try { return F.ticks(lo, hi, opt); } catch (err) { /* 落到本地实现 */ }
    }
    return localTicks(lo, hi, opt);
  };

  /* 一条轴：范围 + 主/次刻度（标签在刻度对象里现成，画出时不用再算）。 */
  M.axisOf = function (xlim, ylim) {
    var tx = M.ticks(xlim[0], xlim[1]);
    var ty = M.ticks(ylim[0], ylim[1]);
    return {
      xlim: xlim, ylim: ylim,
      x_major: tx.step, x_minor: tx.minor, x_ticks: tx.ticks || [],
      y_major: ty.step, y_minor: ty.minor, y_ticks: ty.ticks || []
    };
  };

  M.rectOf = function (view) {
    view = view || M.VIEW;
    return { x: view.pad.l, y: view.pad.t,
             w: Math.max(80, view.w - view.pad.l - view.pad.r),
             h: Math.max(60, view.h - view.pad.t - view.pad.b) };
  };

  /* 图2 的两块画区（左真空速、右马赫数）。 */
  M.paneRects = function (view) {
    view = view || M.QVIEW;
    var rect = M.rectOf(view);
    var w = (rect.w - view.gap) / 2;
    return [{ x: rect.x, y: rect.y, w: w, h: rect.h },
            { x: rect.x + w + view.gap, y: rect.y, w: w, h: rect.h }];
  };

  M.project = function (rect, axis, x, y) {
    return {
      x: rect.x + (x - axis.xlim[0]) / (axis.xlim[1] - axis.xlim[0]) * rect.w,
      y: rect.y + rect.h - (y - axis.ylim[0]) / (axis.ylim[1] - axis.ylim[0]) * rect.h
    };
  };

  // ============================================================ ③ 数据 → 模型（纯函数，node 可测）

  function num(v) { return (typeof v === 'number' && isFinite(v)) ? v : null; }

  M.rankOf = function (data, key) {
    var rows = (data && data.missiles) || [], k = String(key);
    for (var i = 0; i < rows.length; i++) {
      if (rows[i] && String(rows[i].key) === k) { return i; }
    }
    return -1;
  };

  /* 选中集合 → 型号行。没给 keys（undefined / null）就全画；空数组就一个都不画。
     keys 可以是旧字符串 key，也可以是实例 {key, tag}（P2）：带 tag 的实例用壳塞进来的
     dataByTag[tag]（或 VERSIONSTORE.resolve 的结果）取对应版本的数据；加载中/失败/该版本没有这枚 ⇒ 跳过。 */
  function cloneRow(r) {
    var o = {};
    Object.keys(r).forEach(function (k) { o[k] = r[k]; });
    return o;
  }
  /* 某个归档版本的数据：优先问 VERSIONSTORE（还没加载 / 失败且不能回退 ⇒ null）。
     加载失败时 VERSIONSTORE.maneuverOf 给出本地数据的回退包装 {data, fallback:true, error}。 */
  function tagInfo(data, tag) {
    var V = global.VERSIONSTORE, got = null;
    if (typeof M.resolveData === 'function') {
      // 壳（node 探针 / app.js 每次渲染前）可以把版本数据直接挂进来；优先于加载器
      var r = M.resolveData(String(tag));
      if (r) { got = { data: r.maneuver || r.data || r, fallback: !!r.fallback, error: r.error || '' }; }
    }
    if (!got && V && typeof V.maneuverOf === 'function') {
      var w = V.maneuverOf(String(tag));
      if (w) { got = { data: w.data, fallback: !!w.fallback, error: w.error || '' }; }
    }
    if (!got && data && data.byTag && data.byTag[tag]) {
      got = { data: data.byTag[tag], fallback: false, error: '' };
    }
    return got;
  }
  M.tagInfo = tagInfo;
  /* 壳在每次渲染前把已加载的版本数据挂到 M._dataOf（tag → data），供带 tag 的实例取数。 */
  M._dataOf = {};
  M.resolveData = function (tag) { return M._dataOf[String(tag)] || null; };
  M.missilesOf = function (data, keys) {
    var rows = (data && data.missiles) || [];
    if (keys === undefined || keys === null) { return rows.slice(); }
    if (keys === undefined || keys === null) { return rows.slice(); }
    var out = [];
    (keys || []).forEach(function (k) {
      var it = (k && typeof k === 'object') ? k : { key: String(k), tag: null };
      var key = String(it.key), tag = it.tag ? String(it.tag) : null;
      var got = tag ? tagInfo(data, tag) : { data: data, fallback: false, error: '' };
      if (!got || !got.data) { return; }
      ((got.data.missiles) || []).forEach(function (r) {
        if (!r || String(r.key) !== key) { return; }
        if (!tag) { out.push(r); return; }             // 旧行为：本地数据直接给原行
        if (out.some(function (o) { return o.inst === (key + '@' + tag); })) { return; }
        var o = cloneRow(r);
        o.inst = key + '@' + tag; o.tag = tag;
        o.fallback = !!got.fallback; o.error = got.error || '';
        out.push(o);
      });
    });
    return out;
  };

  /* 沿折线线性取值；两端截到端点（不发明表外数据）。 */
  M.interpY = function (pts, x) {
    if (!pts || !pts.length) { return null; }
    if (!(x > pts[0][0])) { return pts[0][1]; }
    for (var i = 1; i < pts.length; i++) {
      var x0 = pts[i - 1][0], x1 = pts[i][0];
      if (x <= x1) {
        if (!(x1 > x0)) { return pts[i][1]; }
        return pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * (x - x0) / (x1 - x0);
      }
    }
    return pts[pts.length - 1][1];
  };

  /* 动压网格（q_kpa）→ 数字数组，只留有限正数。 */
  function qsOf(d) {
    return ((d && d.q_kpa) || []).map(function (q) { return +q; })
                                .filter(function (q) { return isFinite(q) && q > 0; });
  }
  M.qsOf = qsOf;

  /* ── 图1 的竖直截线 ────────────────────────────────────────────────────────
   * 用户 2026-12-06 口径：截线代表"一个动压值"，与每条包线相交并标出 n；
   * 图2 只画这一个动压的 v(h)/M(h)。值只有一份（M.qCut.value），
   * 图1 的线、X 轴下方的滑块、图2 的曲线都读它。
   * 交互：点击画区任意位置即定位；按住拖动即可连续改；滑块同值双向同步。
   */
  M.qCut = { value: null, lo: null, hi: null };

  function applyQ(q, data) {
    var qs = qsOf(data);
    if (qs.length) { M.qCut.lo = qs[0]; M.qCut.hi = qs[qs.length - 1]; }
    var v = +q;
    if (!isFinite(v)) { v = (M.qCut.value === null) ? M.qCut.lo : M.qCut.value; }
    if (M.qCut.lo !== null && M.qCut.lo !== undefined && v < M.qCut.lo) { v = M.qCut.lo; }
    if (M.qCut.hi !== null && M.qCut.hi !== undefined && v > M.qCut.hi) { v = M.qCut.hi; }
    var changed = (M.qCut.value !== v);
    M.qCut.value = v;
    if (changed && typeof M.onQChange === 'function') { M.onQChange(v); }
    return v;
  }

  /* 设定截线动压：夹到 q 网格端点之间；变了就通知壳（滑块由 onQChange 联动）。 */
  M.setQCut = function (q, data) { return applyQ(q, data); };

  /* 当前截线值：**第一次渲染时**取左栏参考工况的 q，之后不再跟着左栏动
     （2026-12-07 用户口径：圈/虚线要跟着左栏输入走，但截线是光标，不能被左栏拽着跑）。 */
  M.qCutValue = function (data) {
    if (M.qCut.value === null) {
      var qs = qsOf(data);
      var ref = num(M.refOf(data).q_kpa);
      var v0 = (ref !== null) ? ref : (qs.length ? qs[Math.floor(qs.length / 2)] : 0);
      applyQ(v0, data);
    }
    return applyQ(M.qCut.value, data);
  };

  /* ── 参考工况（左栏高度 + 初速）→ 动压 ────────────────────────────────────
   * 2026-12-06 用户口径「左栏联动」：图1 的灰色参考虚线 / 圆点、图2 的两个空心环、
   * 以及截线的初始值，都读这里；q = ½ ρ(h) v²，ρ 从产品的大气表线性插值（不外推）。
   * 壳在每次渲染前调 setRef；没设过就退回产物里的 reference（老产物也能画）。 */
  M.ref = { alt_m: null, speed_ms: null, q_kpa: null };

  M.clearRef = function () { M.ref = { alt_m: null, speed_ms: null, q_kpa: null }; };

  M.setRef = function (data, alt_m, speed_ms) {
    var a = num(alt_m), v = num(speed_ms);
    M.ref = { alt_m: null, speed_ms: null, q_kpa: null };
    if (a === null || v === null || !(v > 0)) { return M.ref; }
    var rho = M.interpCol(M.atmo(data), a, 1);
    if (rho === null || !(rho > 0)) { return M.ref; }
    M.ref = { alt_m: a, speed_ms: v, q_kpa: 0.5 * rho * v * v / 1000.0 };
    return M.ref;
  };

  M.refOf = function (data) {
    if (M.ref && M.ref.q_kpa !== null) { return M.ref; }
    var r = (data && data.reference) || {};
    return { alt_m: num(r.alt_m), speed_ms: num(r.speed_ms), q_kpa: num(r.q_kpa) };
  };

  /* 截线与每条包线的交点（纯计算，node 探针直接验）：按 n 从大到小。 */
  M.cutPoints = function (model, q) {
    var out = [];
    ((model && model.series) || []).forEach(function (s) {
      var y = M.interpY(s.dry, q);
      if (y === null || !isFinite(y)) { return; }
      out.push({ key: s.key, inst: s.inst || s.key, label: s.label, color: s.color,
                 is_base: !!s.is_base, n: +y, q: +q });
    });
    out.sort(function (a, b) { return b.n - a.n; });
    return out;
  };

  /* 一个动压值 → 沿高度的一条 v(h)（km/h）与 M(h) 折线（图2 只画这一条）。 */
  M.qCurve = function (data, qKpa, step) {
    var table = M.atmo(data);
    var out = { pts: [], mach: [] };
    var qPa = +qKpa * 1000.0;
    if (!(qPa > 0) || table.length < 2) { return out; }
    var h0 = table[0][0], h1 = table[table.length - 1][0];
    var st = step || M.QLAYER_STEP_M, hh;
    for (hh = h0; hh <= h1 + 1e-9; hh += st) {
      var rho = M.interpCol(table, hh, 1);
      var sound = M.interpCol(table, hh, 2);
      if (!(rho > 0)) { continue; }
      var v = Math.sqrt(2 * qPa / rho);
      out.pts.push([hh / 1000, v * 3.6]);
      out.mach.push([hh / 1000, (sound > 0) ? v / sound : null]);
    }
    return out;
  };

  /* 图1 的模型：每条曲线 = [q_kPa, n_G] 的折线，逐点来自记录，不做任何插值补齐。 */
  M.envelopeModel = function (data, keys, baseKey) {
    var d = data || {};
    var st = M.styleOf(d);
    var qs = ((d.q_kpa) || []).map(function (q) { return +q; })
                              .filter(function (q) { return isFinite(q); });
    if (qs.length < 2) {
      return { error: '数据里没有动压网格（q_kpa 少于两层）', series: [], style: st };
    }
    var rows = M.missilesOf(d, keys);
    if (!rows.length) {
      return { error: '左栏没有选中型号（或这份数据里没有它们）', series: [], style: st };
    }
    var base = (baseKey === undefined || baseKey === null) ? '' : String(baseKey);
    // 实例配色（P2）：按实例从 VERSIONSTORE.palette 取（同名不同版本不再同色）；没有 store 时退回旧口径。
    var V = global.VERSIONSTORE;
    // 带 tag 的实例从合并后的 d.byTag 取行（tagInfo 在 M.renderEnvelope 里已按 tag 挂好）；
    // 本地数据（无 tag）仍从 d.missiles 直接取行。
    var VV = global.VERSIONSTORE;
    if (typeof M.resolveData === 'function') {
      // 每个 tag 的数据就在 d.byTag 里；让 missilesOf 的 tagInfo 读得到（本模型作用域内的 d）
      d.byTag = d.byTag || {};
    }
    var insts = rows.map(function (r) { return { key: String(r.key), tag: r.tag || null }; });
    var pal = (V && typeof V.palette === 'function') ? V.palette(st, insts, base) : {};
    var series = [], ymax = 0, qmax = 0;
    qs.forEach(function (q) { if (q > qmax) { qmax = q; } });
    rows.forEach(function (r, rIdx) {
      var inst = r.inst || String(r.key);
      // 配色优先级：VERSIONSTORE.palette（按实例）→ 旧口径按目录名次 rankOf；
      // 两者都拿不到时按实例在本次选择里的次序转开色相（同名两实例也不许撞色）。
      var rank = pal[inst] ? M.rankOf(d, r.key) : rIdx;
      /* 只有一条曲线：**空重**口径（用户 2026-11-25 口径：统一用空重，不再区分两个质量）。
         旧记录里叫 n_dry；新记录叫 n_max；两个都认（读旧产物不致于白屏）。 */
      var dry = [];
      var vals = r.n_max || r.n_dry || [];
      qs.forEach(function (q, i) {
        var a = num(vals[i]);
        if (a !== null) { dry.push([q, a]); if (a > ymax) { ymax = a; } }
      });
      var nCmd = num(r.n_cmd);
      var note = (nCmd === null ? '指令上限未知' : nCmd.toFixed(0) + ' G 指令上限');
      var mDry = num(r.m_dry);
      if (mDry !== null) { note += ' · 空重 ' + M.fmt(mDry, 1) + ' kg'; }
      var dly = num(r.delay_s);
      if (dly !== null && dly > 0) { note += ' · 机动延迟 ' + M.fmt(dly, 2) + ' s'; }
      var lab = String(r.label || r.key);
      if (r.fallback) { lab = lab + '（本地回退）'; note = '版本 ' + r.tag + ' 加载失败'; }
      else if (V && typeof V.displayName === 'function' && r.tag) { lab = V.displayName(r.key, r.tag); }
      else if (r.tag) { lab = lab + ' (' + r.tag + ')'; }
      if (r.tag && !r.fallback) { note += ' · 归档版本 ' + r.tag; }
      series.push({
        key: String(r.key), inst: inst, tag: r.tag || null, label: lab, rank: rank,
        color: pal[inst] || M.seriesColor(st, rank, inst === base),   // rank<0（版本里排行取不到）退回 point_color
        is_base: inst === base,
        n_cmd: nCmd, q_cross_kpa: num(r.q_cross_kpa),
        dry: dry, note: note, ref_n: null
      });
    });
    if (!(ymax > 0)) {
      return { error: '选中的型号没有可画的过载值', series: [], style: st };
    }
    var qref = num(M.refOf(d).q_kpa);
    if (qref !== null) {
      series.forEach(function (s) { s.ref_n = M.interpY(s.dry, qref); });
    }
    return {
      error: null, style: st, series: series,
      q_kpa: qs, q_ref: qref,
      xlim: [0, qmax * 1.04], ylim: [0, ymax * 1.08],
      mass_text: '统一按空重绘制；型号标在曲线旁，引线指向曲线端点'
    };
  };

  /* atmosphere 表：[[alt_m, rho, sound], ...]，按高度升序。 */
  M.atmo = function (data) {
    var t = (data && data.atmosphere) || [];
    return t.filter(function (r) { return r && r.length >= 3 && isFinite(+r[0]); })
            .map(function (r) { return [+r[0], +r[1], +r[2]]; })
            .sort(function (a, b) { return a[0] - b[0]; });
  };

  /* 表列线性插值：col=1 是 ρ、col=2 是声速；表外取端点值（不外推）。 */
  M.interpCol = function (table, alt, col) {
    var n = (table || []).length;
    if (!n) { return null; }
    var a = +alt;
    if (!(a > table[0][0])) { return table[0][col]; }
    if (a >= table[n - 1][0]) { return table[n - 1][col]; }
    for (var i = 1; i < n; i++) {
      var x0 = table[i - 1][0], x1 = table[i][0];
      if (a <= x1) {
        if (!(x1 > x0)) { return table[i][col]; }
        return table[i - 1][col] + (table[i][col] - table[i - 1][col]) * (a - x0) / (x1 - x0);
      }
    }
    return table[n - 1][col];
  };

  /* 图2 的模型：只有**一条**截线动压的曲线（用户 2026-12-06 口径：不再是 6 层等高线）。
     坐标轴按 q 网格的最大值算，这样拖动截线时轴不跳。 */
  M.qAxisModel = function (data) {
    var d = data || {};
    var st = M.styleOf(d);
    var table = M.atmo(d);
    if (table.length < 2) {
      return { error: '数据里没有大气表（atmosphere 少于两行）', style: st };
    }
    var qs = qsOf(d);
    if (!qs.length) {
      return { error: '数据里没有动压网格（q_kpa 为空）', style: st };
    }
    var h0 = table[0][0], h1 = table[table.length - 1][0];
    if (!(h1 > h0)) {
      return { error: '大气表的高度不递增（画不出高度轴）', style: st };
    }
    var hi = M.qCurve(d, qs[qs.length - 1], M.QLAYER_STEP_M);
    var vmax = 0, mmax = 0;
    hi.pts.forEach(function (p) { if (p[1] > vmax) { vmax = p[1]; } });
    hi.mach.forEach(function (p) { if (p[1] !== null && p[1] > mmax) { mmax = p[1]; } });
    if (!(vmax > 0)) {
      return { error: '动压网格解不出速度（大气表异常）', style: st };
    }
    var ref = M.refOf(d);
    var refAlt = num(ref.alt_m), refSpeed = num(ref.speed_ms), refMach = num(ref.mach);
    if (refMach === null && refSpeed !== null) {
      var snd = M.interpCol(table, refAlt === null ? 0 : refAlt, 2);
      refMach = (snd > 0) ? refSpeed / snd : null;
    }
    /* 左栏输入点必须落在画区里（用户 2026-12-07：这个点是"左栏的固定位置"，不能因为
       截线停在低动压就被挤到框外）。所以轴范围取「截线最大 q 那条曲线」与「左栏点」的并集。 */
    var vRef = (refSpeed === null) ? null : refSpeed * 3.6;
    var hRefKm = (refAlt === null) ? null : refAlt / 1000;
    if (vRef !== null && vRef > vmax) { vmax = vRef; }
    if (refMach !== null && refMach > mmax) { mmax = refMach; }
    var yTop = h1 / 1000;
    if (hRefKm !== null && hRefKm > yTop) { yTop = hRefKm * 1.04; }
    return {
      error: null, style: st, qs: qs,
      ylim: [h0 / 1000, yTop],
      xlim_speed: [0, vmax * 1.03],
      xlim_mach: [0, mmax * 1.06],
      ref: {
        alt_km: (refAlt === null) ? null : refAlt / 1000,
        speed_kmh: (refSpeed === null) ? null : refSpeed * 3.6,
        mach: refMach,
        q_kpa: num(ref.q_kpa)
      }
    };
  };

  // ============================================================ ④ 落笔（只在有 DOM 时跑）

  function el(parent, tag, attrs, text) {
    var node = document.createElementNS(M.NS, tag);
    var k;
    for (k in (attrs || {})) {
      if (Object.prototype.hasOwnProperty.call(attrs, k)) { node.setAttribute(k, attrs[k]); }
    }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    parent.appendChild(node);
    return node;
  }

  function html(parent, tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) { node.className = cls; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    if (parent) { parent.appendChild(node); }
    return node;
  }

  function clear(node) { while (node && node.firstChild) { node.removeChild(node.firstChild); } }
  M.clear = clear;

  function svgRoot(host, view, cls) {
    var svg = document.createElementNS(M.NS, 'svg');
    svg.setAttribute('viewBox', '0 0 ' + view.w + ' ' + view.h);
    svg.setAttribute('class', cls);
    svg.setAttribute('role', 'img');
    svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
    /* 版面走 style 属性：本文件不新增样式表（静态站的资源清单是构建期白名单），
       所以尺寸不能指望外部 CSS，否则回落时 SVG 会塌成 300x150。 */
    svg.setAttribute('style', 'display:block;width:100%;height:auto');
    host.appendChild(svg);
    return svg;
  }

  function notice(svg, rect, st, msg) {
    el(svg, 'text', { x: rect.x + rect.w / 2, y: rect.y + rect.h / 2, 'text-anchor': 'middle',
                      fill: st.text, 'font-size': 12 }, msg);
  }

  /* 一块画区的骨架：次网格 / 主网格 / 刻度标签 / 两条轴线。 */
  function frame(svg, rect, axis, st, opt) {
    opt = opt || {};
    var v, p;
    if (!(axis.x_minor > 0)) { axis.x_minor = axis.x_major; }
    if (!(axis.y_minor > 0)) { axis.y_minor = axis.y_major; }
    for (v = Math.ceil(axis.xlim[0] / axis.x_minor - 1e-9) * axis.x_minor;
         v <= axis.xlim[1] + 1e-9; v += axis.x_minor) {
      p = M.project(rect, axis, v, axis.ylim[0]);
      el(svg, 'line', { x1: p.x, y1: rect.y, x2: p.x, y2: rect.y + rect.h,
                        stroke: st.grid_minor, 'stroke-width': 0.5 });
    }
    for (v = Math.ceil(axis.ylim[0] / axis.y_minor - 1e-9) * axis.y_minor;
         v <= axis.ylim[1] + 1e-9; v += axis.y_minor) {
      p = M.project(rect, axis, axis.xlim[0], v);
      el(svg, 'line', { x1: rect.x, y1: p.y, x2: rect.x + rect.w, y2: p.y,
                        stroke: st.grid_minor, 'stroke-width': 0.5 });
    }
    axis.x_ticks.forEach(function (t) {
      p = M.project(rect, axis, t.v, axis.ylim[0]);
      el(svg, 'line', { x1: p.x, y1: rect.y, x2: p.x, y2: rect.y + rect.h,
                        stroke: st.grid_major, 'stroke-width': 0.8 });
      el(svg, 'text', { x: p.x, y: rect.y + rect.h + 13, 'text-anchor': 'middle',
                        fill: st.text, 'font-size': 9 }, t.label);
    });
    if (opt.yLabels !== false) {
      axis.y_ticks.forEach(function (t) {
        p = M.project(rect, axis, axis.xlim[0], t.v);
        el(svg, 'line', { x1: rect.x, y1: p.y, x2: rect.x + rect.w, y2: p.y,
                          stroke: st.grid_major, 'stroke-width': 0.8 });
        el(svg, 'text', { x: rect.x - 6, y: p.y + 3, 'text-anchor': 'end',
                          fill: st.text, 'font-size': 9 }, t.label);
      });
    } else {
      axis.y_ticks.forEach(function (t) {
        p = M.project(rect, axis, axis.xlim[0], t.v);
        el(svg, 'line', { x1: rect.x, y1: p.y, x2: rect.x + rect.w, y2: p.y,
                          stroke: st.grid_major, 'stroke-width': 0.8 });
      });
    }
    el(svg, 'line', { x1: rect.x, y1: rect.y, x2: rect.x, y2: rect.y + rect.h,
                      stroke: st.axis, 'stroke-width': 1 });
    el(svg, 'line', { x1: rect.x, y1: rect.y + rect.h, x2: rect.x + rect.w,
                      y2: rect.y + rect.h, stroke: st.axis, 'stroke-width': 1 });
  }

  /* 轴标题：x 标题挂在下边、y 标题竖排在左边。y 标题的锚点 x 由这块画区决定
     （图2 有两块并排，统一写死 14 会让右块的字压到左块上）。 */
  function axisTitles(svg, rect, st, opt) {
    if (opt.xTitle) {
      el(svg, 'text', { x: rect.x + rect.w / 2, y: rect.y + rect.h + 34,
                        'text-anchor': 'middle', fill: st.text, 'font-size': 12 }, opt.xTitle);
    }
    if (opt.yTitle) {
      var cy = rect.y + rect.h / 2;
      var tx = opt.yTitleX || 14;
      el(svg, 'text', { x: tx, y: cy, 'text-anchor': 'middle', fill: st.text, 'font-size': 12,
                        transform: 'rotate(-90 ' + tx + ' ' + cy + ')' }, opt.yTitle);
    }
  }

  /* 折线 → SVG path。第四个参数是可选的投影（缩放/平移用），
     缺省就是本图的原始投影 —— 图2 不传它，行为与以前逐位相同。 */
  function polyD(pts, axis, rect, proj) {
    var f = proj || function (q, n) { return M.project(rect, axis, q, n); };
    var d = '', i, p;
    for (i = 0; i < pts.length; i++) {
      p = f(pts[i][0], pts[i][1]);
      d += (i ? 'L' : 'M') + p.x.toFixed(2) + ' ' + p.y.toFixed(2) + ' ';
    }
    return d;
  }

  /* 图例与脚注的版面一律走内联 style：本文件不新增 CSS 文件
     （静态站的资源清单是构建期白名单，加文件要动 sitebuild.py，那不归本文件管）。 */
  function style(node, map) {
    if (!node || !node.style) { return node; }
    Object.keys(map).forEach(function (k) { node.style[k] = map[k]; });
    return node;
  }

  function legend(host, items) {
    var box = html(host, 'div', 'm2d-legend', null);
    style(box, { display: 'flex', flexWrap: 'wrap', gap: '4px 14px', marginTop: '8px',
                 fontSize: '11.5px', lineHeight: '1.45' });
    items.forEach(function (it) {
      var row = html(box, 'div', 'm2d-key', null);
      style(row, { display: 'inline-flex', alignItems: 'center', gap: '5px' });
      var sw = html(row, 'i', 'm2d-sw', null);
      style(sw, { display: 'inline-block', width: '15px', height: '3px', flex: 'none',
                  borderRadius: '2px', background: it.color });
      html(row, 'span', 'm2d-nm', it.label);
      if (it.note) {
        style(html(row, 'span', 'm2d-note', it.note), { opacity: '0.72', fontSize: '10.5px' });
      }
    });
    return box;
  }

  /* 截线的指针交互（绑在宿主 div 上：重画只换 SVG，不动宿主，所以拖动不会断）。
     点击画区任意位置即定位；按住拖动连续改；指针事件缺省（老浏览器）就只保留滑块。 */
  function bindCut(host, svg, rect, axis, data) {
    M._cutCtx = { host: host, svg: svg, rect: rect, axis: axis, data: data, drag: false };
    if (host.__m2dCut) { return; }
    host.__m2dCut = true;
    host.style.cursor = 'ew-resize';
    host.style.touchAction = 'none';

    function qAt(ev) {
      var c = M._cutCtx;
      if (!c || !c.svg) { return null; }
      var box = c.svg.getBoundingClientRect();
      if (!(box.width > 0)) { return null; }
      var k = M.VIEW.w / box.width;
      var vx = (ev.clientX - box.left) * k;
      var vy = (ev.clientY - box.top) * k;
      if (vx < c.rect.x - 8 || vx > c.rect.x + c.rect.w + 8) { return null; }
      if (vy < c.rect.y - 12 || vy > c.rect.y + c.rect.h + 8) { return null; }
      var x = clamp(vx, c.rect.x, c.rect.x + c.rect.w);
      var xl = c.axis.xlim;
      return xl[0] + (x - c.rect.x) / c.rect.w * (xl[1] - xl[0]);
    }
    function down(ev) {
      var q = qAt(ev);
      if (q === null) { return; }
      M._cutCtx.drag = true;
      if (host.setPointerCapture) { try { host.setPointerCapture(ev.pointerId); } catch (e) { void e; } }
      if (ev.preventDefault) { ev.preventDefault(); }
      M.setQCut(q, M._cutCtx.data);
    }
    function move(ev) {
      if (!M._cutCtx || !M._cutCtx.drag) { return; }
      var q = qAt(ev);
      if (q !== null) { M.setQCut(q, M._cutCtx.data); }
    }
    function up(ev) {
      if (!M._cutCtx) { return; }
      M._cutCtx.drag = false;
      if (host.releasePointerCapture) { try { host.releasePointerCapture(ev.pointerId); } catch (e) { void e; } }
    }
    host.addEventListener('pointerdown', down);
    host.addEventListener('pointermove', move);
    host.addEventListener('pointerup', up);
    host.addEventListener('pointercancel', up);
  }

  /* 图1：机动过载包线。横 q [kPa]、纵 n_max [G]，每枚弹两条曲线 + 中间的质量阴影带。 */
  M.renderEnvelope = function (host, data, keys, baseKey) {
    if (!host || typeof document === 'undefined') { throw new Error('renderEnvelope 需要 DOM 宿主'); }
    clear(host);
    var tagKeys = (keys || []).filter(function (k) { return k && typeof k === 'object' && k.tag; });
    if (tagKeys.length) {
      // 带归档版本的实例：把加载好的版本数据汇成 byTag 交给模型（按需，未加载/失败不画，除非已回退）
      var byTag = {};
      tagKeys.forEach(function (k) { var g = tagInfo(data, k.tag); if (g) { byTag[k.tag] = g.data; } });
      var merged = {};
      Object.keys(data || {}).forEach(function (kk) { merged[kk] = data[kk]; });
      merged.byTag = byTag;
      data = merged;
    }
    var model = M.envelopeModel(data, keys, baseKey);
    var st = model.style || M.styleOf(data);
    var svg = svgRoot(host, M.VIEW, 'maneuver2d m2d-envelope');
    var rect = M.rectOf(M.VIEW);
    if (model.error) { notice(svg, rect, st, model.error); return model; }

    var axis = M.axisOf(model.xlim, model.ylim);
    /* 2026-12-04 用户口径：图1 不再缩放。
     * 滚轮命中的是整块卡片（含轴题、图例、留白）—— 想滚页面时指针落在卡片上就被它吃掉，
     * 一不留神就缩放，读图被打断。图2 本来就不缩放（对照图），所以本文件的缩放代码整块删掉，
     * 只留这一条默认投影。 */
    var proj = function (q, n) { return M.project(rect, axis, q, n); };
    frame(svg, rect, axis, st, { yLabels: true });

    /* 参考工况的竖虚线（画在曲线下面，别挡数据）。 */
    if (model.q_ref !== null) {
      var pr = M.project(rect, axis, model.q_ref, axis.ylim[0]);
      el(svg, 'line', { x1: pr.x, y1: rect.y, x2: pr.x, y2: rect.y + rect.h,
                        stroke: st.axis, 'stroke-width': 0.9, 'stroke-dasharray': '4 4' });
      var near = pr.x > rect.x + rect.w - 96;
      el(svg, 'text', { x: pr.x + (near ? -5 : 5), y: rect.y + 11,
                        'text-anchor': near ? 'end' : 'start', fill: st.text,
                        'font-size': 9 }, '参考 q=' + M.fmt(model.q_ref, 0.1) + ' kPa');
    }

    /* 标签放线旁：先画线，再统一排标签（扇形分布 + 引线，不管与线重合）。 */
    var tagItems = [];
    model.series.forEach(function (s) {
      var g = el(svg, 'g', { 'class': 'm2d-series', 'data-key': s.key, 'data-inst': s.inst || s.key });
      el(g, 'title', {}, s.label + '：' + s.note);
      if (s.dry.length >= 2) {
        el(g, 'path', { d: polyD(s.dry, axis, rect, proj), fill: 'none', stroke: s.color,
                        'stroke-width': s.is_base ? 2.4 : 1.7 });
      }
      /*
       * 拐点不再画。原来那个 q_cross_kpa 是**解析式**算的交叉点
       * （气动上限 = 指令上限），而现在曲线是实测的 —— 实测曲线在高动压段
       * 不但没有平台、反而会回落，解析拐点标上去只会误导。
       */
      if (false && s.q_cross_kpa !== null && s.n_cmd !== null &&
          s.q_cross_kpa >= axis.xlim[0] && s.q_cross_kpa <= axis.xlim[1]) {
        var pc = proj(s.q_cross_kpa, s.n_cmd);
        el(g, 'path', { d: 'M' + (pc.x).toFixed(2) + ' ' + (pc.y - 4.4).toFixed(2) +
                           'L' + (pc.x + 3.8).toFixed(2) + ' ' + (pc.y + 3.0).toFixed(2) +
                           'L' + (pc.x - 3.8).toFixed(2) + ' ' + (pc.y + 3.0).toFixed(2) + 'Z',
                        fill: s.color, 'fill-opacity': 0.95 });
      }
      /* 实测峰值：这条曲线在哪个动压下能拉到最大 G（再往高反而下降）。 */
      var pk = null;
      s.dry.forEach(function (pt) { if (pk === null || pt[1] > pk[1]) { pk = pt; } });
      if (pk) {
        var pp = proj(pk[0], pk[1]);
        el(g, 'path', { d: 'M' + pp.x.toFixed(2) + ' ' + (pp.y - 4.2).toFixed(2) +
                           'L' + (pp.x + 3.6).toFixed(2) + ' ' + (pp.y + 2.8).toFixed(2) +
                           'L' + (pp.x - 3.6).toFixed(2) + ' ' + (pp.y + 2.8).toFixed(2) + 'Z',
                        fill: s.color, 'fill-opacity': 0.9 });
      }
      /* 参考动压处这条曲线自己的 n_max（沿折线线性取值，端点截断）。 */
      if (s.ref_n !== null) {
        var pn = proj(model.q_ref, s.ref_n);
        el(g, 'circle', { cx: pn.x, cy: pn.y, r: 2.8, fill: s.color });
      }
      /* 标签锚点：取曲线右端（封顶后那一段），按 y 排序便于扇形分布。 */
      if (s.dry.length) {
        var tip = s.dry[s.dry.length - 1];
        var pt = proj(tip[0], tip[1]);
        tagItems.push({ key: s.inst || s.key, label: s.label, color: s.color,
                        is_base: s.is_base, ax: pt.x, ay: pt.y, tip: tip });
      }
    });

    /* 标签排布：在右侧预留区里按 y 顺序排，引线从曲线端点指过去。 */
    placeEnvelopeTags(svg, rect, st, tagItems);

    /* ── 竖直截线（2026-12-06 用户口径）─────────────────────────────────
     * 一条竖线代表选定的动压 q（默认取参考工况）；与每条可见包线的交点就地标出 n。
     * 交互：点击画区定位、按住拖动连续改；X 轴下方的滑块与它同值双向同步。
     * 重画不打断拖动：指针事件绑在宿主 div 上，坐标从 svg 的显示矩形反算。 */
    var qc = M.qCutValue(data);
    var gCut = el(svg, 'g', { 'class': 'm2d-cut' });
    var cutLine = el(gCut, 'line', { y1: rect.y, y2: rect.y + rect.h,
                                     stroke: st.point_color, 'stroke-width': 1.6 });
    var cutGrip = el(gCut, 'path', { fill: st.point_color });
    var cutTag = el(gCut, 'text', { 'font-size': 9.5, 'font-weight': 'bold',
                                    fill: st.point_color });
    var cutMarks = model.series.map(function (s) {
      var g = el(gCut, 'g', { 'class': 'm2d-cut-mark', 'data-key': s.key, 'data-inst': s.inst || s.key });
      el(g, 'title', {}, s.label + '：截线动压处的 n_max');
      return {
        s: s,
        dot: el(g, 'circle', { r: 2.8, fill: s.color }),
        lead: el(g, 'line', { stroke: s.color, 'stroke-width': 0.7,
                              'stroke-opacity': 0.7 }),
        txt: el(g, 'text', { 'font-size': 8.5, fill: s.color,
                             'font-weight': s.is_base ? 'bold' : 'normal' })
      };
    });

    function applyCut(q) {
      var px = M.project(rect, axis, q, axis.ylim[0]).x;
      cutLine.setAttribute('x1', px);
      cutLine.setAttribute('x2', px);
      var top = rect.y + 10;
      cutGrip.setAttribute('d', 'M' + (px - 5).toFixed(2) + ' ' + (top - 8).toFixed(2) +
                                'L' + (px + 5).toFixed(2) + ' ' + (top - 8).toFixed(2) +
                                'L' + px.toFixed(2) + ' ' + (top - 2).toFixed(2) + 'Z');
      var flip = px > rect.x + rect.w - 96;
      cutTag.setAttribute('x', px + (flip ? -7 : 7));
      cutTag.setAttribute('y', rect.y + 25);
      cutTag.setAttribute('text-anchor', flip ? 'end' : 'start');
      cutTag.textContent = '截线 q=' + M.fmt(q, 0.1) + ' kPa';

      var pts = M.cutPoints({ series: model.series }, q).map(function (p) {
        return { p: p, y: M.project(rect, axis, q, p.n).y };
      });
      var cols = { right: [], left: [] };
      pts.slice().sort(function (a, b) { return a.y - b.y; })
         .forEach(function (it, i) { cols[i % 2 ? 'left' : 'right'].push(it); });
      ['right', 'left'].forEach(function (side) {
        var items = cols[side], cursor = rect.y + 4;
        items.forEach(function (it) {
          it.ly = Math.max(it.y, cursor);
          cursor = it.ly + 11.5;
        });
        var over = (items.length ? items[items.length - 1].ly : 0) - (rect.y + rect.h - 4);
        if (over > 0) { items.forEach(function (it) { it.ly -= over; }); }
        if (items.length && items[0].ly < rect.y + 4) {
          var d0 = rect.y + 4 - items[0].ly;
          items.forEach(function (it) { it.ly += d0; });
        }
      });
      var byKey = {};
      pts.forEach(function (it) { byKey[it.p.inst || it.p.key] = it; });
      cutMarks.forEach(function (m) {
        var it = byKey[m.s.inst || m.s.key];
        if (!it) {
          m.dot.setAttribute('r', 0);
          m.lead.setAttribute('x1', 0); m.lead.setAttribute('x2', 0);
          m.txt.textContent = '';
          return;
        }
        m.dot.setAttribute('r', 2.8);
        m.dot.setAttribute('cx', px);
        m.dot.setAttribute('cy', it.y);
        var right = cols.right.indexOf(it) >= 0;
        var txt = m.s.label + ' ' + M.fmt(it.p.n, 0.1);
        var tx = px + (right ? 9 : -9);
        if (right && tx + 5.0 * txt.length > rect.x + rect.w - 2) {
          tx = px - 9;
          right = false;
        }
        m.txt.setAttribute('x', tx);
        m.txt.setAttribute('y', it.ly + 3);
        m.txt.setAttribute('text-anchor', right ? 'start' : 'end');
        m.txt.textContent = txt;
        m.lead.setAttribute('x1', px); m.lead.setAttribute('y1', it.y);
        m.lead.setAttribute('x2', px + (right ? 5 : -5)); m.lead.setAttribute('y2', it.ly);
      });
    }
    M._envApply = applyCut;
    applyCut(qc);
    bindCut(host, svg, rect, axis, data);

    axisTitles(svg, rect, st, { xTitle: '动压 q [kPa]', yTitle: '最大可用过载 n_max [G]' });

    legend(host, model.series.map(function (s) {
      return { color: s.color, label: s.label, note: s.note };
    }));
    style(html(host, 'p', 'm2d-foot',
               model.mass_text + '；竖直截线 = 选定动压（点击画区定位、拖动或滑杆调整），'
               + '交点旁的数字 = 该动压下的 n_max；圆点 = 参考动压处的值。'),
          { margin: '6px 0 0', fontSize: '11px', lineHeight: '1.5', opacity: '0.78' });
    return model;
  };

  /*
   * 标签排布（用户口径）：标签放在线旁便于对比；
   * **不用管与线的重合**，只要有引线指明就行。
   * 所以这里只做一件事：按 y 顺序把标签排开（不互相压住），
   * 每个标签从它的锚点拉一根引线过去。
   */
  /* 2026-12-04 用户口径：本文件不再提供缩放（图1 的滚轮/按钮/双击全部撤掉）。
   * 原来的 `zoomOf / zoomSet / zoomedProject / bindZoom` 四个出口一并删除，不是留着不调用 ——
   * 留着就总会有人再接回去，而这条口径的起因是误触：滚轮事件绑在整块卡片上，
   * 想滚页面的人一进图区就被吃掉滚动、图还跟着缩放。
   * 图2 一直是「对照图，不缩放」，现在两张一致。
   * 判据见 `tests/test_maneuver.py::test_envelope_has_no_zoom_handlers`（含反证）。 */

  function placeEnvelopeTags(svg, rect, st, items, proj) {
    if (!items.length) { return; }
    var sorted = items.slice().sort(function (a, b) { return a.ay - b.ay; });
    // 行高要大于字号，否则相邻两个标签在紧挨着的情况下仍会叠（实测 6 枚时 120C/AAM-4 就撞了）。
    var rowH = 17;
    // 标签在画区**右侧的预留带**里，不压在图面上；引线从曲线端点拉过去。
    var x0 = rect.x + rect.w + 12;      // 标签带的左边（紧贴画区右侧）
    var ys = [];
    var cursor = rect.y + 10;
    sorted.forEach(function (it) {
      var y = Math.max(it.ay, cursor);
      ys.push(y);
      cursor = y + rowH;
    });
    // 上下两边都要夹住：溢出哪边就往反方向整体推。
    var last = ys[ys.length - 1] || 0;
    var overflow = last - (rect.y + rect.h - 6);
    if (overflow > 0) { ys = ys.map(function (y) { return y - overflow; }); }
    var top = ys[0] || 0;
    if (top < rect.y + 6) { ys = ys.map(function (y) { return y + (rect.y + 6 - top); }); }
    sorted.forEach(function (it, i) {
      var y = ys[i];
      el(svg, 'path', { d: 'M' + it.ax.toFixed(2) + ' ' + it.ay.toFixed(2) +
                           'L' + (x0 - 8).toFixed(2) + ' ' + y.toFixed(2),
                        fill: 'none', stroke: it.color, 'stroke-width': 0.8,
                        'stroke-opacity': 0.75 });
      el(svg, 'circle', { cx: it.ax, cy: it.ay, r: 2.0, fill: it.color });
      el(svg, 'text', { x: x0, y: y + 3.4, 'text-anchor': 'end', fill: it.color,
                        'font-size': it.is_base ? 11 : 10.5,
                        'font-weight': it.is_base ? 'bold' : 'normal' },
         it.label);
    });
  }

  /* 图2：截线动压对应的（真空速, 马赫数）。左块 v [km/h]、右块 M，纵轴高度 [km]。
   * 2026-12-06 用户口径：只画图1 截线那一个动压（不再画 6 层等高线）；
   * 拖动截线时这里只换曲线，不重建坐标轴（轴按 q 网格最大值定，避免拖动时跳动）。 */
  M.renderQAxis = function (host, data, keys, baseKey) {     // keys / baseKey 收下不用（见文件头）
    if (!host || typeof document === 'undefined') { throw new Error('renderQAxis 需要 DOM 宿主'); }
    clear(host);
    var model = M.qAxisModel(data);
    var st = model.style || M.styleOf(data);
    var svg = svgRoot(host, M.QVIEW, 'maneuver2d m2d-qaxis');
    var panes = M.paneRects(M.QVIEW);
    if (model.error) { notice(svg, panes[0], st, model.error); return model; }

    var yaxis = M.axisOf(model.xlim_speed, model.ylim);
    var maxis = M.axisOf(model.xlim_mach, model.ylim);
    var aL = { xlim: yaxis.xlim, ylim: yaxis.ylim, x_major: yaxis.x_major,
               x_minor: yaxis.x_minor, x_ticks: yaxis.x_ticks,
               y_major: yaxis.y_major, y_minor: yaxis.y_minor, y_ticks: yaxis.y_ticks };
    frame(svg, panes[0], aL, st, { yLabels: true });
    var aR = { xlim: maxis.xlim, ylim: maxis.ylim, x_major: maxis.x_major,
               x_minor: maxis.x_minor, x_ticks: maxis.x_ticks,
               y_major: maxis.y_major, y_minor: maxis.y_minor, y_ticks: maxis.y_ticks };
    frame(svg, panes[1], aR, st, { yLabels: false });

    /* 模型里的点是 [高度, 值]，轴是「横 = 值、纵 = 高度」，落笔前换一次序。 */
    function toXY(pts) {
      return pts.map(function (p) { return [p[1], p[0]]; });
    }

    var gCur = el(svg, 'g', { 'class': 'm2d-qcut-curve' });
    var pathL = el(gCur, 'path', { fill: 'none', stroke: st.point_color, 'stroke-width': 2.4 });
    var pathR = el(gCur, 'path', { fill: 'none', stroke: st.point_color, 'stroke-width': 2.4 });
    var lblL = el(gCur, 'text', { 'font-size': 9, 'font-weight': 'bold', fill: st.point_color });
    var lblR = el(gCur, 'text', { 'font-size': 9, 'font-weight': 'bold', fill: st.point_color });

    /* 左栏输入点（用户 2026-12-07 口径）：位置只由左侧输入框的 (高度, 速度) 决定。 */
    var gRef = el(svg, 'g', { 'class': 'm2d-ref' });
    var refL = el(gRef, 'circle', { r: 0, fill: 'none',
                                    stroke: st.point_color, 'stroke-width': 1.4 });
    var refR = el(gRef, 'circle', { r: 0, fill: 'none',
                                    stroke: st.point_color, 'stroke-width': 1.4 });
    var refDotL = el(gRef, 'circle', { r: 0, fill: st.point_color });
    var refDotR = el(gRef, 'circle', { r: 0, fill: st.point_color });
    var refTagL = el(gRef, 'text', { 'font-size': 8.5, fill: st.point_color });
    var refTagR = el(gRef, 'text', { 'font-size': 8.5, fill: st.point_color });
    var refTitle = el(gRef, 'title', {}, '左栏输入的高度与速度（不随截线变化）');

    /* 图例只有一条（截图线），文字要随拖动更新，所以自己建、留个引用。 */
    var legBox = html(host, 'div', 'm2d-legend', null);
    style(legBox, { display: 'flex', flexWrap: 'wrap', gap: '4px 14px', marginTop: '8px',
                    fontSize: '11.5px', lineHeight: '1.45' });
    var legRow = html(legBox, 'div', 'm2d-key', null);
    style(legRow, { display: 'inline-flex', alignItems: 'center', gap: '5px' });
    var legSw = html(legRow, 'i', 'm2d-sw', null);
    style(legSw, { display: 'inline-block', width: '15px', height: '3px', flex: 'none',
                   borderRadius: '2px', background: st.point_color });
    var legTxt = html(legRow, 'span', 'm2d-nm', '截线动压');

    var foot = html(host, 'p', 'm2d-foot',
                    '本图只画图1 截线那一个动压：v(h) = sqrt(2q/ρ(h))，M(h) = v(h)/a(h)；'
                    + 'ρ 与 a 取大气表的线性插值。拖动图1 的截线或下面的滑块，这里跟着换。');
    style(foot, { margin: '6px 0 0', fontSize: '11px', lineHeight: '1.5', opacity: '0.78' });
    var footRef = html(foot, 'span', 'm2d-refnote', '');

    /* 给定动压 → 两条曲线 + 末端 q 标签（拖动时就地更新，不重画整张图）。 */
    function applyQ(q) {
      var cur = M.qCurve(data, q, M.QLAYER_STEP_M);
      var pL = cur.pts.filter(function (p) { return isFinite(p[1]); });
      var pR = cur.mach.filter(function (p) { return p[1] !== null && isFinite(p[1]); });
      pathL.setAttribute('d', pL.length >= 2 ? polyD(toXY(pL), aL, panes[0]) : '');
      pathR.setAttribute('d', pR.length >= 2 ? polyD(toXY(pR), aR, panes[1]) : '');

      function tag(node, pane, ax, pts) {
        if (!pts.length) { node.textContent = ''; return; }
        var e = pts[pts.length - 1];
        var pe = M.project(pane, ax, e[1], e[0]);
        var flip = pe.x > pane.x + pane.w - 30;
        node.setAttribute('x', pe.x + (flip ? -5 : 5));
        node.setAttribute('y', pe.y - 3);
        node.setAttribute('text-anchor', flip ? 'end' : 'start');
        node.textContent = M.fmt(q, 0.1) + ' kPa';
      }
      tag(lblL, panes[0], aL, pL);
      tag(lblR, panes[1], aR, pR);
      legTxt.textContent = 'q = ' + M.fmt(q, 0.1) + ' kPa（与图1 截线同一条）';

      /* 左栏输入点（用户 2026-12-07 口径）：位置**只由左侧输入框的高度与速度决定**，
       与截线那条曲线是两回事 —— 截线动压 q 与左栏 (h, v) 对应的 q = ½ρv² 通常是不同的两个值，
       所以这个点该落在 (v, h) 与 (M, h) 上，而不是被贴到曲线上。
       左栏一改就重画（app.js 的 sp-alt / sp-vm0 监听 → manRender → 这里重新落点）。 */
    function putRef(ring, dot, pane, ax, x, y) {
      if (x === null || y === null || !isFinite(x) || !isFinite(y)) {
        ring.setAttribute('r', 0); dot.setAttribute('r', 0);
        return null;
      }
      /* 左栏的速度/高度可能落在**本图画区之外**（画区按截线那条曲线定）。
         这时把点夹到边框上并留一个箭头，别让它悄悄消失 —— 消失比越界更误导。 */
      var xl = ax.xlim, yl = ax.ylim;
      var outX = (x < xl[0] || x > xl[1]);
      var outY = (y < yl[0] || y > yl[1]);
      var xs = clamp(x, xl[0], xl[1]), ys = clamp(y, yl[0], yl[1]);
      var p = M.project(pane, ax, xs, ys);
      ring.setAttribute('r', 4.6);
      ring.setAttribute('cx', p.x); ring.setAttribute('cy', p.y);
      dot.setAttribute('r', 1.5);
      dot.setAttribute('cx', p.x); dot.setAttribute('cy', p.y);
      var mark = el(gRef, 'text', { x: p.x, y: p.y + 3.4, 'text-anchor': 'middle',
                                    fill: st.point_color, 'font-size': 9 });
      mark.textContent = (outX || outY) ? ((outX ? (x > xl[1] ? '\u2192' : '\u2190') : '') +
                                           (outY ? (y > yl[1] ? '\u2191' : '\u2193') : '')) : '';
      if (outX || outY) { ring.setAttribute('r', 6.2); ring.setAttribute('stroke-dasharray', '3 2'); }
      return p;
    }
    var refAlt = model.ref ? model.ref.alt_km : null;
    var pRefL = putRef(refL, refDotL, panes[0], aL, model.ref ? model.ref.speed_kmh : null, refAlt);
    var pRefR = putRef(refR, refDotR, panes[1], aR, model.ref ? model.ref.mach : null, refAlt);
    [["L", pRefL], ["R", pRefR]].forEach(function (pair) {
      var tag = (pair[0] === "L") ? refTagL : refTagR;
      var p = pair[1];
      if (!p) { tag.textContent = ''; return; }
      var flip = p.x > (pair[0] === "L" ? panes[0] : panes[1]).x +
                 (pair[0] === "L" ? panes[0] : panes[1]).w - 74;
      tag.setAttribute('x', p.x + (flip ? -8 : 8));
      tag.setAttribute('y', p.y - 7);
      tag.setAttribute('text-anchor', flip ? 'end' : 'start');
      tag.textContent = (pair[0] === "L")
        ? ('左栏 ' + M.fmt(model.ref.speed_kmh, 0.1) + ' km/h')
        : ('左栏 M=' + M.fmt(model.ref.mach, 0.01));
    });
    if (pRefL || pRefR) {
      var refTxt = '圆环 = 左栏输入的高度 ' + M.fmt(refAlt, 1) + ' km';
      if (model.ref && model.ref.speed_kmh !== null) {
        refTxt += ' / ' + M.fmt(model.ref.speed_kmh, 0.1) + ' km/h';
      }
      refTxt += '（q≈' + M.fmt(model.ref ? model.ref.q_kpa : null, 0.1) + ' kPa）；'
              + '它不在截线曲线上是正常的 —— 截线动压与左栏动压是两个值。';
      footRef.textContent = refTxt;
    } else {
      footRef.textContent = '';
    }
    }
    M._qaxApply = applyQ;
    applyQ(M.qCutValue(data));

    axisTitles(svg, panes[0], st, { xTitle: '真空速 v [km/h]', yTitle: '高度 h [km]' });
    axisTitles(svg, panes[1], st, { xTitle: '马赫数 M' });

    return model;
  };

  M.ready = true;

  if (typeof module !== 'undefined' && module.exports) { module.exports = M; }
  global.MANEUVER2D = M;
})(typeof window !== 'undefined' ? window : globalThis);
