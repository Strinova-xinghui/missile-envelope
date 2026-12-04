/* 机动性能页的客户端 SVG 渲染器：图1 机动过载包线、图2 动压与（真空速, 马赫数）。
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

  /* 图2 画几层动压、高度上取多密：表本身 250 m 一档，这里取 200 m
     （细一档曲线更平顺；ρ 与声速仍是表上的线性插值，不外推）。 */
  M.QLAYERS = 6;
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

  /* 选中集合 → 型号行。没给 keys（undefined / null）就全画；空数组就一个都不画。 */
  M.missilesOf = function (data, keys) {
    var rows = (data && data.missiles) || [];
    if (keys === undefined || keys === null) { return rows.slice(); }
    var want = {};
    (keys || []).forEach(function (k) { want[String(k)] = 1; });
    return rows.filter(function (r) { return r && want[String(r.key)]; });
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
    var series = [], ymax = 0, qmax = 0;
    qs.forEach(function (q) { if (q > qmax) { qmax = q; } });
    rows.forEach(function (r) {
      var rank = M.rankOf(d, r.key);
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
      series.push({
        key: String(r.key), label: String(r.label || r.key), rank: rank,
        color: M.seriesColor(st, rank, String(r.key) === base),
        is_base: String(r.key) === base,
        n_cmd: nCmd, q_cross_kpa: num(r.q_cross_kpa),
        dry: dry, note: note, ref_n: null
      });
    });
    if (!(ymax > 0)) {
      return { error: '选中的型号没有可画的过载值', series: [], style: st };
    }
    var qref = num(d.reference && d.reference.q_kpa);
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

  /* 从 q 网格里均匀挑若干层，首尾必含、下标严格递增。 */
  M.pickLayers = function (qs, count) {
    var n = (qs || []).length, want = Math.max(2, count || M.QLAYERS), idx = [], i, k;
    if (!n) { return idx; }
    if (n <= want) {
      for (i = 0; i < n; i++) { idx.push(i); }
      return idx;
    }
    for (i = 0; i < want; i++) {
      k = Math.round(i * (n - 1) / (want - 1));
      if (idx[idx.length - 1] !== k) { idx.push(k); }
    }
    return idx;
  };

  /* 图2 的模型：每条动压层一条 h → v 与 h → M 的折线。 */
  M.qAxisModel = function (data) {
    var d = data || {};
    var st = M.styleOf(d);
    var table = M.atmo(d);
    if (table.length < 2) {
      return { error: '数据里没有大气表（atmosphere 少于两行）', layers: [], style: st };
    }
    var qs = ((d.q_kpa) || []).map(function (q) { return +q; })
                              .filter(function (q) { return isFinite(q) && q > 0; });
    if (!qs.length) {
      return { error: '数据里没有动压网格（q_kpa 为空）', layers: [], style: st };
    }
    var picks = M.pickLayers(qs, M.QLAYERS);
    var h0 = table[0][0], h1 = table[table.length - 1][0];
    if (!(h1 > h0)) {
      return { error: '大气表的高度不递增（画不出高度轴）', layers: [], style: st };
    }
    var step = M.QLAYER_STEP_M;
    var ascents = [], hh;
    for (hh = h0; hh <= h1 + 1e-9; hh += step) { ascents.push(hh); }
    var vmax = 0, mmax = 0;
    var layers = picks.map(function (i, k) {
      var qKpa = qs[i], qPa = qKpa * 1000.0;
      var pts = [], machs = [];
      ascents.forEach(function (alt) {
        var rho = M.interpCol(table, alt, 1);
        var sound = M.interpCol(table, alt, 2);
        if (!(rho > 0) || !(qPa > 0)) { return; }
        var v = Math.sqrt(2 * qPa / rho);
        pts.push([alt / 1000, v * 3.6]);
        machs.push([alt / 1000, (sound > 0) ? v / sound : null]);
        if (v * 3.6 > vmax) { vmax = v * 3.6; }
        if (sound > 0 && v / sound > mmax) { mmax = v / sound; }
      });
      return {
        q_kpa: qKpa,
        color: M.shade(st.point_color, (picks.length > 1) ? k / (picks.length - 1) : 0),
        pts: pts, mach: machs
      };
    });
    var ref = d.reference || {};
    var refAlt = num(ref.alt_m), refSpeed = num(ref.speed_ms), refMach = num(ref.mach);
    if (refMach === null && refSpeed !== null) {
      var snd = M.interpCol(table, refAlt === null ? 0 : refAlt, 2);
      refMach = (snd > 0) ? refSpeed / snd : null;
    }
    return {
      error: null, style: st, layers: layers,
      ylim: [h0 / 1000, h1 / 1000],
      xlim_speed: [0, vmax * 1.03],
      xlim_mach: [0, mmax * 1.06],
      ref: {
        alt_km: (refAlt === null) ? null : refAlt / 1000,
        speed_kmh: (refSpeed === null) ? null : refSpeed * 3.6,
        mach: refMach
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

  /* 图1：机动过载包线。横 q [kPa]、纵 n_max [G]，每枚弹两条曲线 + 中间的质量阴影带。 */
  M.renderEnvelope = function (host, data, keys, baseKey) {
    if (!host || typeof document === 'undefined') { throw new Error('renderEnvelope 需要 DOM 宿主'); }
    clear(host);
    var model = M.envelopeModel(data, keys, baseKey);
    var st = model.style || M.styleOf(data);
    var svg = svgRoot(host, M.VIEW, 'maneuver2d m2d-envelope');
    var rect = M.rectOf(M.VIEW);
    if (model.error) { notice(svg, rect, st, model.error); return model; }

    var axis = M.axisOf(model.xlim, model.ylim);
    var z = M.zoomOf(host, 'envelope');
    var proj = M.zoomedProject(rect, axis, z);
    frame(svg, rect, axis, st, { yLabels: true });
    bindZoom(host, 'envelope', function () { M.renderEnvelope(host, data, keys, baseKey); });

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
      var g = el(svg, 'g', { 'class': 'm2d-series', 'data-key': s.key });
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
        tagItems.push({ key: s.key, label: s.label, color: s.color,
                        is_base: s.is_base, ax: pt.x, ay: pt.y, tip: tip });
      }
    });

    /* 标签排布：在右侧预留区里按 y 顺序排，引线从曲线端点指过去。 */
    placeEnvelopeTags(svg, rect, st, tagItems);

    axisTitles(svg, rect, st, { xTitle: '动压 q [kPa]', yTitle: '最大可用过载 n_max [G]' });

    legend(host, model.series.map(function (s) {
      return { color: s.color, label: s.label, note: s.note };
    }));
    style(html(host, 'p', 'm2d-foot',
               model.mass_text + '；三角 = 气动上限与指令上限相等的动压，圆点 = 参考动压处的值。滚轮缩放、拖拽平移、双击复位。'),
          { margin: '6px 0 0', fontSize: '11px', lineHeight: '1.5', opacity: '0.78' });
    return model;
  };

  /*
   * 标签排布（用户口径）：标签放在线旁便于对比；
   * **不用管与线的重合**，只要有引线指明就行。
   * 所以这里只做一件事：按 y 顺序把标签排开（不互相压住），
   * 每个标签从它的锚点拉一根引线过去。
   */
  /* ---- 缩放 / 平移（图1 与 图2 都用；按宿主元素与图种各存一份）---- */
  var ZOOM = { min: 0.6, max: 30 };
  M.ZOOM = ZOOM;

  M.zoomOf = function (host, kind) {
    if (!host) { return { k: 1, x: 0, y: 0 }; }
    if (!host._m2dZoom) { host._m2dZoom = {}; }
    var key = String(kind || 'envelope');
    if (!host._m2dZoom[key]) { host._m2dZoom[key] = { k: 1, x: 0, y: 0 }; }
    return host._m2dZoom[key];
  };

  M.zoomSet = function (host, kind, k, x, y) {
    var z = M.zoomOf(host, kind);
    z.k = Math.min(ZOOM.max, Math.max(ZOOM.min, +k || 1));
    z.x = +x || 0;
    z.y = +y || 0;
    return z;
  };

  /*
   * 把射影带上缩放与平移。
   * ⚠ 只改屏幕坐标（px/py），不碰轴域：刻度值不变、线也不变形。
   * 这样放大以后标签仍紧贴曲线，不会脱开。
   */
  M.zoomedProject = function (rect, axis, z) {
    var cx = rect.x + rect.w / 2, cy = rect.y + rect.h / 2;
    var k = (z && z.k) || 1;
    return function (q, n) {
      var p = M.project(rect, axis, q, n);
      return { x: cx + (p.x - cx) * k + ((z && z.x) || 0),
               y: cy + (p.y - cy) * k + ((z && z.y) || 0) };
    };
  };

  function bindZoom(host, kind, redraw) {
    if (!host || host['_m2dZb' + kind]) { return; }
    host['_m2dZb' + kind] = true;
    var drag = null;
    host.addEventListener('wheel', function (ev) {
      ev.preventDefault();
      var z = M.zoomOf(host, kind);
      var factor = Math.pow(1.0015, -ev.deltaY);
      var k2 = Math.min(ZOOM.max, Math.max(ZOOM.min, z.k * factor));
      if (Math.abs(k2 - z.k) < 1e-6) { return; }
      // 以图心为锚：不需要屏幕→图内坐标换算，任何 CSS 尺寸下行为一致。
      M.zoomSet(host, kind, k2, z.x, z.y);
      redraw();
    }, { passive: false });
    // ⚠ 2026-11-25 用户口径：**去掉拖拽平移**（拖 1 结果动了 2）。
    //   根因是屏幕像素与 viewBox 单位不等（CSS 宽度 ≠ viewBox 宽度），一个 CSS 像素
    //   等于多个 viewBox 单位，于是每次拖动都被放大一倍。
    //   降级：只留滚轮（图心为锚）与按钮缩放，不再依赖坐标换算。
    host.addEventListener('dblclick', function () {
      M.zoomSet(host, kind, 1, 0, 0);
      redraw();
    });
  }
  M.bindZoom = bindZoom;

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

  /* 图2：动压对应的（真空速, 马赫数）。左块 v [km/h]、右块 M，纵轴高度 [km]。 */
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
    /*
     * ⚠ 2026-11-25 用户口径：**图2 不加缩放**。
     * 这张图的两块是（高度, 真空速）与（高度, 马赫）的**对照图**：每个值都要能一眼读出来，
     * 放大只会把刻度裁掉、反而读不出数。图1 的缩放保留（密集区在低动压小角落，确实需要放大）。
     */

    /* 左块：真空速。 */
    var aL = { xlim: yaxis.xlim, ylim: yaxis.ylim, x_major: yaxis.x_major,
               x_minor: yaxis.x_minor, x_ticks: yaxis.x_ticks,
               y_major: yaxis.y_major, y_minor: yaxis.y_minor, y_ticks: yaxis.y_ticks };
    frame(svg, panes[0], aL, st, { yLabels: true });
    /* 右块：马赫数（纵轴刻度不重复标）。 */
    var aR = { xlim: maxis.xlim, ylim: maxis.ylim, x_major: maxis.x_major,
               x_minor: maxis.x_minor, x_ticks: maxis.x_ticks,
               y_major: maxis.y_major, y_minor: maxis.y_minor, y_ticks: maxis.y_ticks };
    frame(svg, panes[1], aR, st, { yLabels: false });

    var projL = null;      // 图2 不缩放 ⇒ polyD 走默认投影
    var projR = null;

    /* 模型里的点是 [高度, 值]（照 atmosphere 表的列序），而轴是「横 = 值、纵 = 高度」，
       所以落笔前要换一次序 —— 不换就会把高度当速度画到框外去。 */
    function toXY(pts) {
      return pts.map(function (p) { return [p[1], p[0]]; });
    }

    model.layers.forEach(function (L) {
      var gL = el(svg, 'g', { 'class': 'm2d-layer', 'data-q': L.q_kpa });
      el(gL, 'title', {}, 'q=' + M.fmt(L.q_kpa, 0.1) + ' kPa');
      var pL = L.pts.filter(function (p) { return isFinite(p[1]); });
      if (pL.length >= 2) {
        el(gL, 'path', { d: polyD(toXY(pL), aL, panes[0], projL), fill: 'none',
                         stroke: L.color, 'stroke-width': 1.6 });
      }
      var pR = L.mach.filter(function (p) { return isFinite(p[1]); });
      if (pR.length >= 2) {
        el(gL, 'path', { d: polyD(toXY(pR), aR, panes[1], projR), fill: 'none',
                         stroke: L.color, 'stroke-width': 1.6 });
      }
      /* 曲线顶端的 q 值（高度最高处，标签朝右让一点、贴边就反过来）。 */
      if (pL.length) {
        var eL = M.project(panes[0], aL, pL[pL.length - 1][1], pL[pL.length - 1][0]);
        var flipL = eL.x > panes[0].x + panes[0].w - 26;
        el(gL, 'text', { x: eL.x + (flipL ? -4 : 4), y: eL.y - 2,
                         'text-anchor': flipL ? 'end' : 'start', fill: L.color,
                         'font-size': 8.5, 'class': 'm2d-qlbl' },
           M.fmt(L.q_kpa, 0.1));
      }
    });

    /* 参考工况点：左块给（速度, 高度）、右块给（马赫, 高度）。
       字不写在点上 —— 标记点落在曲线密集处时，任何一侧的文字都会压线；
       数值写进下面那行说明，图上只留两个空心环（形状本身就是标注）。 */
    if (model.ref && model.ref.alt_km !== null) {
      var gRef = el(svg, 'g', { 'class': 'm2d-ref' });
      if (model.ref.speed_kmh !== null) {
        var pv = M.project(panes[0], aL, model.ref.speed_kmh, model.ref.alt_km);
        el(gRef, 'circle', { cx: pv.x, cy: pv.y, r: 4.2, fill: 'none',
                             stroke: st.point_color, 'stroke-width': 1.4 });
        el(gRef, 'circle', { cx: pv.x, cy: pv.y, r: 1.3, fill: st.point_color });
      }
      if (model.ref.mach !== null) {
        var pm = M.project(panes[1], aR, model.ref.mach, model.ref.alt_km);
        el(gRef, 'circle', { cx: pm.x, cy: pm.y, r: 4.2, fill: 'none',
                             stroke: st.point_color, 'stroke-width': 1.4 });
        el(gRef, 'circle', { cx: pm.x, cy: pm.y, r: 1.3, fill: st.point_color });
      }
    }

    axisTitles(svg, panes[0], st, { xTitle: '真空速 v [km/h]', yTitle: '高度 h [km]' });
    axisTitles(svg, panes[1], st, { xTitle: '马赫数 M' });

    legend(host, model.layers.map(function (L) {
      return { color: L.color, label: 'q = ' + M.fmt(L.q_kpa, 0.1) + ' kPa' };
    }));
    var refText = '';
    if (model.ref && model.ref.alt_km !== null) {
      refText = '空心环 = 参考工况 ' + M.fmt(model.ref.alt_km, 1) + ' km';
      if (model.ref.speed_kmh !== null) { refText += ' / ' + M.fmt(model.ref.speed_kmh, 1) + ' km/h'; }
      if (model.ref.mach !== null) { refText += ' / M=' + M.fmt(model.ref.mach, 0.01); }
      refText += '。';
    }
    style(html(host, 'p', 'm2d-foot',
               '同一组 (高度, 速度) 的两种标注：v(h) = sqrt(2q/ρ(h))，M(h) = v(h)/a(h)；'
               + 'ρ 与 a 取大气表的线性插值。' + refText),
          { margin: '6px 0 0', fontSize: '11px', lineHeight: '1.5', opacity: '0.78' });
    return model;
  };

  M.ready = true;

  if (typeof module !== 'undefined' && module.exports) { module.exports = M; }
  global.MANEUVER2D = M;
})(typeof window !== 'undefined' ? window : globalThis);
