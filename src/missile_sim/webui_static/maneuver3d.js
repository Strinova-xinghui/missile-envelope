/* 图3 机动沙盒（俯视）的客户端 SVG 渲染器 —— 零第三方、无模块系统，只挂一个全局。
 *
 * 三条硬口径（别凭记忆改）：
 *
 * ① 只画不算：轨迹点全部来自壳给的 payload（= results/maneuver_envelope.json 的 tracks），
 *    本文件不跑物理、不推轨迹、不猜半径；唯一的算式是纯几何的「等比例适配 + 投影」。
 * ② 等比例是硬要求：x 与 z 共用一个像素/米比例（fitPoints 只产出一个 s）。
 *    各算一个比例时，"始终最大过载转弯"的圆弧会被画成椭圆，而图上看起来仍然很正常。
 * ③ 零颜色字面量：色值一律来自 payload.style（配色只在 Python 侧定义，见 maneuver.style()），
 *    多弹之间的区分靠把 style.point_color 的色相等间隔旋转（与 traj3d.js 同一条规则）。
 *
 * 壳按这个冻结接口调用（形状别改，要改先报 Lead）：
 *
 *     window.MANEUVER3D = {
 *       render(host, data, keys, baseKey, altM),   // 重复调用先清空
 *       ready: true
 *     };
 *
 * host 是空 div；data 是整份 payload（缺省取全局 window.__MANEUVER__）；
 * keys 是左栏选中的弹 key 数组（空数组 = 一枚都不画，null/undefined = 全画）；
 * baseKey 是基准弹（画粗、用 style.base_color、压在最上层）；altM 是发射高度档。
 * 另附 setAlt(altM)：拿上一次 render 的入参换档重画。
 */
(function (global) {
  'use strict';

  var M = {};

  //: SVG 逻辑画布（viewBox）。CSS 负责响应式缩放，这里只定坐标。
  // 只画左转一半 ⇒ 取景只占左侧，图宽收一点、右边留给末端标签。
  M.VIEW = { w: 720, h: 560, pad: { l: 52, r: 96, t: 34, b: 52 } };
  //: 等比例适配后数据占矩形的比例（留一点边，末端标签才不会贴框）。
  M.FIT = 0.90;
  //: 右转轨迹的虚线样式（左转是实线；两者同色，只靠线型分左右）。
  M.DASH = '7 4';
  M.EPS = 1e-9;

  var NS = 'http://www.w3.org/2000/svg';

  // ============================================================ ① 通用小工具
  function clear(node) { while (node && node.firstChild) { node.removeChild(node.firstChild); } }
  M.clear = clear;

  function el(parent, tag, attrs, text) {
    var node = document.createElementNS(NS, tag);
    var ks = Object.keys(attrs || {});
    for (var i = 0; i < ks.length; i++) {
      var v = attrs[ks[i]];
      if (v === undefined || v === null) { continue; }
      node.setAttribute(ks[i], String(v));
    }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    parent.appendChild(node);
    return node;
  }
  M.el = el;

  /* 定点数就位：去尾零（图表里 12.30 要写成 12.3，12.00 写成 12）。 */
  function fmt(v, digits) {
    var d = (digits === undefined) ? 1 : digits;
    var s = (+v).toFixed(d);
    if (d > 0) { s = s.replace(/0+$/, '').replace(/\.$/, ''); }
    return (s === '-0') ? '0' : s;
  }
  M.fmt = fmt;

  /* 米 → 带单位的短标签（>=1 km 用 km）。 */
  M.kmLabel = function (m) {
    var v = +m;
    if (!isFinite(v)) { return '—'; }
    var a = Math.abs(v);
    if (a >= 1000) { return fmt(v / 1000, (Math.abs(v % 1000) < 1e-6) ? 0 : 2) + ' km'; }
    return fmt(v, 0) + ' m';
  };

  /* 1 / 2 / 2.5 / 5 台阶里挑一个，让跨度大约分成 target 格。 */
  M.NICE = [1, 2, 2.5, 5, 10];
  M.niceStep = function (span, target) {
    var t = Math.max(1, +target || 5);
    var raw = Math.max(+span, M.EPS) / t;
    var mag = Math.pow(10, Math.floor(Math.log10(raw)));
    var best = M.NICE[0] * mag;
    for (var i = 1; i < M.NICE.length; i++) {
      var s = M.NICE[i] * mag;
      if (Math.abs(s - raw) < Math.abs(best - raw) - 1e-12) { best = s; }
    }
    return best;
  };

  /* 绘图区像素矩形（viewBox 坐标）。 */
  M.rectOf = function (view) {
    view = view || M.VIEW;
    return { x: view.pad.l, y: view.pad.t,
             w: Math.max(120, view.w - view.pad.l - view.pad.r),
             h: Math.max(120, view.h - view.pad.t - view.pad.b) };
  };

  // ============================================================ ② 等比例适配（唯一投影）
  /*
   * 把数据点（米）装进矩形，返回唯一一个像素/米比例 s 与中心偏移。
   *
   * 这里只允许一个 s：横向、纵向各算一个比例，圆就会被画成椭圆；
   * 而这种错在图上看起来"很正常"（单条轨迹时根本看不出来），所以它必须是纯函数、
   * 由 node 探针逐值钉住（见交付说明里的等比例断言）。
   *
   * 返回 {s, cx, cy, rect, minX, maxX, minZ, maxZ, spanX, spanZ}；
   * 投影恒为 px = cx + s*x、py = cy - s*z（SVG 的 y 向下，z 向上）
   * —— 两个方向共用 s 就是等比例的全部内容。
   */
  M.fitPoints = function (points, rect, opt) {
    opt = opt || {};
    var fitK = (opt.fit === undefined) ? M.FIT : +opt.fit;
    var minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity, i, x, z;
    var pts = points || [];
    for (i = 0; i < pts.length; i++) {
      if (!pts[i]) { continue; }
      x = +pts[i][0]; z = +pts[i][1];
      if (!isFinite(x) || !isFinite(z)) { continue; }
      if (x < minX) { minX = x; }
      if (x > maxX) { maxX = x; }
      if (z < minZ) { minZ = z; }
      if (z > maxZ) { maxZ = z; }
    }
    if (!isFinite(minX)) { minX = 0; maxX = 0; minZ = 0; maxZ = 0; }
    // 发射点（原点）必须落在框里：沙盒的几何起点就是它。
    minX = Math.min(minX, 0); maxX = Math.max(maxX, 0);
    minZ = Math.min(minZ, 0); maxZ = Math.max(maxZ, 0);
    var spanX = maxX - minX, spanZ = maxZ - minZ;
    var sx = (spanX > 1e-6) ? rect.w / spanX : Infinity;
    var sz = (spanZ > 1e-6) ? rect.h / spanZ : Infinity;
    var s = Math.min(sx, sz);                     // ← 唯一比例（等比例就靠这一行）
    if (!isFinite(s) || s <= 0) { s = 1; }        // 两个方向都退化成一点
    s *= fitK;
    return { s: s,
             cx: rect.x + rect.w / 2 - s * (minX + maxX) / 2,
             cy: rect.y + rect.h / 2 + s * (minZ + maxZ) / 2,
             rect: rect,
             minX: minX, maxX: maxX, minZ: minZ, maxZ: maxZ,
             spanX: spanX, spanZ: spanZ };
  };

  /* 数据点 → 屏幕点（x 向右、z 向上；同一比例）。
     视口（缩放/平移）在 viewFit() 里已经折算进 cx/cy 与唯一比例 s —— 这里只做纯投影，
     所以任何缩放/拖动都不会把圆拉成椭圆。 */
  M.projectPoint = function (fit, x, z) {
    return { x: fit.cx + fit.s * (+x), y: fit.cy - fit.s * (+z) };
  };

  // ============================================================ ②-2 视口：缩放 + 拖动平移（2026-12-31 从零重建）
  /*
   * 旧实现（中心锚点滚轮 + 只缩不放拖 + 已弃用的拖拽）整块删除；这里是不沿用旧状态的视口模型。
   *
   * 状态存放在宿主上：host._m3dViewport = { k, dx, dy }
   *   k  — 相对「适配视图」（fitPoints）的倍数，1 = 适配，范围 VIEW_ZOOM.min..max；
   *   dx — 视口相对画区中心的平移（viewBox 像素）；dy 同理。
   * 屏幕坐标 = 画区中心 + k * (适配视图的屏幕坐标 - 画区中心) + (dx, dy)。
   *
   * 三条约定（都是纯函数，node 可直接测）：
   *   1. 等比例：只乘同一个 s，x/z 不分开缩放（放大后圆还是圆）。
   *   2. 指针锚定：以指针为锚放大/缩小时，指针底下的画面位置保持不动。
   *   3. 平移夹取：|dx| ≤ (k-1)·rect.w/2、|dy| ≤ (k-1)·rect.h/2
   *      —— 放大后的原画区永远盖满框线，拖不出空白，也不会把图拖丢。
   */
  M.VIEW_ZOOM = { min: 1, max: 40 };

  function viewIdentity() { return { k: 1, dx: 0, dy: 0 }; }

  /* 约束到合法范围；返回新对象（不改入参）。 */
  M.viewClamp = function (view, rect) {
    var R = rect || M.rectOf(M.VIEW);
    view = view || {};
    var k = +view.k;
    if (!isFinite(k) || k < M.VIEW_ZOOM.min) { k = M.VIEW_ZOOM.min; }
    if (k > M.VIEW_ZOOM.max) { k = M.VIEW_ZOOM.max; }
    var mx = (k - 1) * R.w / 2, my = (k - 1) * R.h / 2;
    var dx = +view.dx || 0, dy = +view.dy || 0;
    return { k: k,
             dx: dx < -mx ? -mx : (dx > mx ? mx : dx),
             dy: dy < -my ? -my : (dy > my ? my : dy) };
  };

  /* 从宿主读当前视口（无则建立单位视口）；永不返回 null。 */
  M.viewStateOf = function (host) {
    if (!host) { return viewIdentity(); }
    if (!host._m3dViewport) { host._m3dViewport = viewIdentity(); }
    return host._m3dViewport;
  };

  /* 写回当前视口（先夹取）。返回夹取后的值。 */
  M.viewStateSet = function (host, view) {
    var v = M.viewClamp(view, M.rectOf(M.VIEW));
    if (host) { host._m3dViewport = v; }
    return v;
  };

  /* 适配结果 → 带视口的投影（仍只有唯一 s）。 */
  M.viewFit = function (fit, view, rect) {
    var R = rect || fit.rect;
    var v = M.viewClamp(view, R);
    var out = {}, key;
    for (key in fit) {
      if (Object.prototype.hasOwnProperty.call(fit, key)) { out[key] = fit[key]; }
    }
    var cx = R.x + R.w / 2, cy = R.y + R.h / 2;
    out.s = fit.s * v.k;
    out.cx = cx + v.k * (fit.cx - cx) + v.dx;
    out.cy = cy + v.k * (fit.cy - cy) + v.dy;
    out.view = v;
    return out;
  };

  /* 视口从当前 k 改到 kNew，并保持「指针锚点」下的画面不动（返回新视口）。 */
  M.viewZoomedAt = function (view, rect, kNew, ax, ay) {
    var R = rect || M.rectOf(M.VIEW);
    var v = M.viewClamp(view, R);
    var k = +kNew;
    if (!isFinite(k)) { k = v.k; }
    if (k < M.VIEW_ZOOM.min) { k = M.VIEW_ZOOM.min; }
    if (k > M.VIEW_ZOOM.max) { k = M.VIEW_ZOOM.max; }
    var r = k / v.k;
    var cx = R.x + R.w / 2, cy = R.y + R.h / 2;
    var axn = isFinite(+ax) ? +ax : cx;
    var ayn = isFinite(+ay) ? +ay : cy;
    return M.viewClamp({ k: k,
                         dx: (1 - r) * (axn - cx) + r * v.dx,
                         dy: (1 - r) * (ayn - cy) + r * v.dy }, R);
  };

  /* 拖动：在当前视口上叠加 (ddx, ddy) 的屏幕位移（viewBox 像素，1:1 跟手），再夹取。 */
  M.viewPanned = function (view, rect, ddx, ddy) {
    var R = rect || M.rectOf(M.VIEW);
    var v = M.viewClamp(view, R);
    return M.viewClamp({ k: v.k, dx: v.dx + (+ddx || 0), dy: v.dy + (+ddy || 0) }, R);
  };

  /* 高度档：取 track_alt_m 里最近的一档（宿主给的 altM 可能不在表里）。 */
  M.pickAlt = function (alts, altM) {
    var list = [], i, a;
    var raw = alts || [];
    for (i = 0; i < raw.length; i++) { if (isFinite(+raw[i])) { list.push(+raw[i]); } }
    if (!list.length) { return isFinite(+altM) ? +altM : null; }
    if (!isFinite(+altM)) { return list[0]; }
    var best = list[0], bestD = Math.abs(list[0] - +altM);
    for (i = 1; i < list.length; i++) {
      var d = Math.abs(list[i] - +altM);
      if (d < bestD - 1e-9) { best = list[i]; bestD = d; }
    }
    return best;
  };

  // ============================================================ ③ 配色（只从 style 派生）
  function clamp01(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }
  M.clamp = clamp01;

  M.parseHex = function (text) {
    var s = String(text === undefined || text === null ? '' : text).replace('#', '');
    if (s.length === 3) { s = s[0] + s[0] + s[1] + s[1] + s[2] + s[2]; }
    if (s.length !== 6 || /[^0-9a-fA-F]/.test(s)) { return null; }
    return [parseInt(s.substr(0, 2), 16) / 255,
            parseInt(s.substr(2, 2), 16) / 255,
            parseInt(s.substr(4, 2), 16) / 255];
  };

  function rgb2hsl(c) {
    var r = c[0], g = c[1], b = c[2];
    var mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    var l = (mx + mn) / 2, h = 0, s = 0, d = mx - mn;
    if (d > 1e-9) {
      s = (l > 0.5) ? d / (2 - mx - mn) : d / (mx + mn);
      if (mx === r) { h = ((g - b) / d + (g < b ? 6 : 0)); }
      else if (mx === g) { h = (b - r) / d + 2; }
      else { h = (r - g) / d + 4; }
      h = h / 6;
    }
    return [h, s, l];
  }

  function hsl2rgb(h, s, l) {
    h = ((h % 1) + 1) % 1;
    if (s <= 1e-9) { return [l, l, l]; }
    function hue2rgb(p, q, t) {
      if (t < 0) { t += 1; }
      if (t > 1) { t -= 1; }
      if (t < 1 / 6) { return p + (q - p) * 6 * t; }
      if (t < 1 / 2) { return q; }
      if (t < 2 / 3) { return p + (q - p) * (2 / 3 - t) * 6; }
      return p;
    }
    var q = (l < 0.5) ? l * (1 + s) : l + s - l * s;
    var p = 2 * l - q;
    return [hue2rgb(p, q, h + 1 / 3), hue2rgb(p, q, h), hue2rgb(p, q, h - 1 / 3)];
  }

  /* rgb(0..1) → #rrggbb。前缀是运行时拼出来的，源码里没有任何色值字面量。 */
  M.toHex = function (c) {
    var out = '#', i, v;
    for (i = 0; i < 3; i++) {
      v = Math.round(clamp01(c[i], 0, 1) * 255);
      out += ('0' + v.toString(16)).slice(-2);
    }
    return out;
  };

  /*
   * 第 i 条（共 n 条）的线色：把 style.point_color 的色相旋转 i/n 圈（0.82 圈不闭环，
   * 首尾更好分），明度按奇偶错一档 —— 相邻两条既不同色相也不同明度。
   * 种子缺失 / 不是 hex（例如 style 没下发）⇒ 原样回 currentColor（跟随 CSS，不发明颜色）。
   */
  M.seriesColor = function (baseText, i, n) {
    var c = M.parseHex(baseText);
    if (!c) { return String(baseText || 'currentColor'); }
    if (!(n > 1)) { return M.toHex(c); }
    var hsl = rgb2hsl(c);
    // 全色相绕一圈（不是 0.82）：同一张图上并排的轨迹越多，
    // 全色相刚好把相邻两条拉开（0.82 圈会让最后一条贴着第一条）。
    var h = hsl[0] + (i / n);
    var l = clamp01(hsl[2] + ((i % 2) ? -0.10 : 0.04), 0.22, 0.72);
    return M.toHex(hsl2rgb(h, clamp01(hsl[1], 0.45, 0.92), l));
  };

  /*
   * 稳定色序：一枚弹的颜色只由「它在整份产物里的位置」定，
   * 不随选了几枚而变。否则同一枚 PL-12 在选 2 枚与选 11 枚时
   * 两个颜色，横向对比就失真了（用户要的正是“不同弹不同颜色以方便对比”）。
   */
  function stableIndex(data, key) {
    var all = ((data && data.tracks) || []).map(function (t) { return String(t.key); });
    var uniq = [];
    all.forEach(function (k) { if (uniq.indexOf(k) < 0) { uniq.push(k); } });
    var at = uniq.indexOf(String(key));
    return { index: at < 0 ? 0 : at, count: Math.max(1, uniq.length) };
  }
  M.stableIndex = stableIndex;

  /*
   * 按左栏实际的 (高度, 初速) 从预算网格里取一条轨迹（双线性插值）。
   *
   * 静态站没有求解器，不能现场解任意输入；所以 (高度, 初速) 二维网格是事先算好的，
   * 这里按实际输入取四个角点做双线性插值。实测残差：高度步长 1000 m + 初速档 200..600 下，
   * 与真解的最大偏差 ≤ 3.6% 半径（图上 1~5 像素）。参数与实测见 docs/MANEUVER-ENVELOPE.md §8。
   */
  /* 每枚弹的机动延迟 delay_s（来自同一份产物的 missiles[]；缺字段/旧产物按 0 处理，不猜）。 */
  M.delayFor = function (data, key) {
    var list = (data && data.missiles) || [];
    var want = String(key);
    for (var i = 0; i < list.length; i++) {
      var m = list[i];
      if (m && String(m.key) === want) {
        var v = +m.delay_s;
        return (isFinite(v) && v > 0) ? v : 0;
      }
    }
    return 0;
  };
  M.trackFor = function (data, key, altM, speedMs) {
    var d = data || {};
    var alts = (d.track_alt_m || []).map(Number).filter(function (a) { return isFinite(a); })
      .sort(function (a, b) { return a - b; });
    var vs = (d.track_speed_ms || []).map(Number).filter(function (v) { return isFinite(v); })
      .sort(function (a, b) { return a - b; });
    if (!alts.length || !vs.length) { return null; }

    function bracket(list, want) {
      var v = +want;
      if (!isFinite(v)) { return { lo: list[0], hi: list[0], t: 0, clamped: true }; }
      var clamped = (v < list[0] - 1e-9 || v > list[list.length - 1] + 1e-9);
      v = Math.min(Math.max(v, list[0]), list[list.length - 1]);
      var i = 0;
      while (i < list.length - 1 && list[i + 1] <= v + 1e-9) { i++; }
      var hi = Math.min(i + 1, list.length - 1);
      var span = list[hi] - list[i];
      return { lo: list[i], hi: list[hi],
               t: span > 1e-9 ? (v - list[i]) / span : 0, clamped: clamped };
    }
    var ab = bracket(alts, altM);
    var vb = bracket(vs, speedMs);

    var idx = {};
    (d.tracks || []).forEach(function (t) {
      if (!t || String(t.key) !== String(key)) { return; }
      idx[Math.round(+t.alt_m) + "|" + Math.round(+t.speed_ms)] = t;
    });
    function at(a, v) { return idx[Math.round(a) + "|" + Math.round(v)] || null; }
    var c00 = at(ab.lo, vb.lo);
    if (!c00) { return null; }
    var c10 = at(ab.lo, vb.hi) || c00;
    var c01 = at(ab.hi, vb.lo) || c00;
    var c11 = at(ab.hi, vb.hi) || c10 || c01 || c00;

    var fx = vb.t, fy = ab.t;
    var n = Math.min((c00.left || []).length, (c10.left || []).length,
                     (c01.left || []).length, (c11.left || []).length);
    if (!n) { return null; }
    var left = [], i, a0, a1, b0, b1, ax, az, bx, bz;
    for (i = 0; i < n; i++) {
      a0 = c00.left[i]; a1 = c10.left[i]; b0 = c01.left[i]; b1 = c11.left[i];
      ax = a0[0] + (a1[0] - a0[0]) * fx; az = a0[1] + (a1[1] - a0[1]) * fx;
      bx = b0[0] + (b1[0] - b0[0]) * fx; bz = b0[1] + (b1[1] - b0[1]) * fx;
      left.push([ax + (bx - ax) * fy, az + (bz - az) * fy]);
    }
    function lerpNum(p, q, t2) {
      if (!isFinite(+p)) { return +q; }
      if (!isFinite(+q)) { return +p; }
      return (+p) + ((+q) - (+p)) * t2;
    }
    var peak = lerpNum(lerpNum(c00.peak_n_g, c10.peak_n_g, fx),
                       lerpNum(c01.peak_n_g, c11.peak_n_g, fx), fy);
    var zmax = 0;
    left.forEach(function (p) { if (Math.abs(p[1]) > zmax) { zmax = Math.abs(p[1]); } });
    return {
      key: String(key), label: c00.label || String(key),
      alt_m: ab.lo + (ab.hi - ab.lo) * fy,
      speed_ms: vb.lo + (vb.hi - vb.lo) * fx,
      n_cmd: c00.n_cmd,
      peak_n_g: isFinite(peak) ? peak : null,
      radius_m: zmax, left: left,
      delay_s: M.delayFor(d, key),
      t_end_s: (isFinite(+c00.t_end_s) ? +c00.t_end_s
                : (isFinite(+d.track_duration_s) ? +d.track_duration_s : null)),
      interpolated: (Math.abs(fx) > 1e-9 || Math.abs(fy) > 1e-9),
      clamped: (ab.clamped || vb.clamped)
    };
  };

  /* ============================================================ ③b 开始机动（延迟结束）标点
   * 用户口径（2026-12-27）：「添加标点展示开始机动也就是考虑机动延迟后的时间和位置」。
   * 沙盒里的延迟 = 内核 blk 的 warmUpTime（+ timeOut）；延迟期间 guide() 回零、只靠引擎/气动/积分直飞。
   * t = delay_s 是「满过载指令开始」的时刻（不另造经验值），位置由该弹的俯视轨迹按时间线性插值得到。
   *
   * 这两条是纯几何（node 探针可测）；不跑物理、不改轨迹数据。
   */
  M.startPoint = function (track) {
    if (!track || !track.left || track.left.length < 2) { return null; }
    var pts = track.left, last = pts.length - 1;
    var dur = +track.t_end_s;
    if (!isFinite(dur) || dur <= 0) { dur = last; }
    var delay = +track.delay_s;
    if (!isFinite(delay) || delay < 0) { delay = 0; }
    var u = Math.min(1, Math.max(0, delay / dur)) * last;
    // 0.45/0.6*4 这类浮点会得到 2.9999999999999996：靠近整数采样点的先吸附，避免无缘无故取前一段末端。
    if (Math.abs(u - Math.round(u)) < 1e-9) { u = Math.round(u); }
    var i = Math.floor(u), f = u - i;
    var a = pts[i], b = pts[Math.min(last, i + 1)];
    if (!a || !b) { return null; }
    var x = (+a[0]) + ((+b[0]) - (+a[0])) * f;
    var z = (+a[1]) + ((+b[1]) - (+a[1])) * f;
    if (!isFinite(x) || !isFinite(z)) { return null; }
    // 距发射点（原点）的直线距离；延迟期间直飞 z=0，所以数值上就是前向距离 x。
    var dist = Math.sqrt(x * x + z * z);
    return { t_s: delay, x: x, z: z, dist_m: dist, index: u, duration_s: dur };
  };
  /* 从起点截到 tEnd（含端点线性插值）；局部放大图用它画「发射→开始机动→刚转弯」这一段。 */
  M.trackSlice = function (track, tEnd, durationS) {
    if (!track || !track.left || !track.left.length) { return []; }
    var pts = track.left, last = pts.length - 1;
    var dur = +track.t_end_s;
    if (!isFinite(dur) || dur <= 0) { dur = +(durationS); }
    if (!isFinite(dur) || dur <= 0) { dur = last; }
    var t = +tEnd;
    if (!isFinite(t) || t <= 0) { return [pts[0]]; }
    var u = Math.min(1, t / dur) * last;
    if (Math.abs(u - Math.round(u)) < 1e-9) { u = Math.round(u); }
    if (u >= last) { return pts.slice(); }
    var i = Math.floor(u), f = u - i, out = [];
    for (var j = 0; j <= i; j++) { out.push(pts[j]); }
    if (f > 1e-9) {
      var a = pts[i], b = pts[i + 1];
      out.push([(+a[0]) + ((+b[0]) - (+a[0])) * f,
                (+a[1]) + ((+b[1]) - (+a[1])) * f]);
    }
    return out;
  };

  /* 局部放大图的布局（2026-12-31 用户紧急口径：从右下角改到左下角，并在左下角加隐藏/显示开关）。
   * 默认固定在主画区左下角、不随主图缩放漂移；下方留一行给开关按钮（始终在左下角）。
   * 2027-01-01 起可拖边框/四角改尺寸（状态 host._m3dInsetBox，见下方 insetClamp/insetResized）。
   * inset 背景是不透明卡片色。 */
  M.INSET = { w: 270, h: 184, margin: 12, left: 30, right: 8, top: 22, bottom: 24 };
  M.TOGGLE = { w: 118, h: 21, gap: 6, margin: 12 };
  M.insetToggleRectOf = function (rect) {
    var r = rect || M.rectOf(M.VIEW), t = M.TOGGLE;
    return { x: r.x + t.margin, y: r.y + r.h - t.margin - t.h, w: t.w, h: t.h };
  };
  M.insetRectOf = function (rect, opt) {
    var r = rect || M.rectOf(M.VIEW);
    var w = Math.min((opt && opt.w) || M.INSET.w, Math.max(140, r.w - 24));
    var h = Math.min((opt && opt.h) || M.INSET.h, Math.max(120, r.h - 24));
    var bottom = r.y + r.h - M.TOGGLE.margin - M.TOGGLE.h - M.TOGGLE.gap;
    return { x: r.x + M.TOGGLE.margin, y: bottom - h, w: w, h: h };
  };

  /* ---- 局部放大图改尺寸（2027-01-01）：像图片对象一样，四边 + 四角都能拖 ----
   * 尺寸状态按宿主记：host._m3dInsetBox = {x, y, w, h}（viewBox 坐标；重画/主图缩放/切弹不丢）。
   * 不存状态时 = M.insetRectOf(rect) 的默认左下角小窗。
   * 约束：最小 180×120；不超出主画区；底边不超过开关上方 6px（开关始终可点）。
   * 命中与缩放都是纯几何（node 可测），事件层只负责把 client 坐标换算成 viewBox。 */
  M.INSET_MIN = { w: 180, h: 120 };
  M.INSET_HANDLE = 8;                 // 手柄方块边长（viewBox px）
  M.INSET_HIT = 8;                    // 四边/四角的抓取半宽（viewBox px）
  function insetBottomLimit(rect) {
    var r = rect || M.rectOf(M.VIEW);
    var t = M.insetToggleRectOf(r);
    return t.y - M.TOGGLE.gap;
  }
  M.insetClamp = function (box, rect) {
    var r = rect || M.rectOf(M.VIEW);
    var mn = M.INSET_MIN, bottom = insetBottomLimit(r), b = box || {};
    var w = +b.w, h = +b.h;
    if (!isFinite(w) || w <= 0) { w = M.INSET.w; }
    if (!isFinite(h) || h <= 0) { h = M.INSET.h; }
    w = Math.min(Math.max(w, mn.w), r.w);
    h = Math.min(Math.max(h, mn.h), Math.max(mn.h, bottom - r.y));
    var x = +b.x, y = +b.y;
    if (!isFinite(x)) { x = r.x + M.TOGGLE.margin; }
    if (!isFinite(y)) { y = bottom - h; }
    x = Math.min(Math.max(x, r.x), r.x + r.w - w);
    y = Math.min(Math.max(y, r.y), bottom - h);
    return { x: x, y: y, w: w, h: h };
  };
  M.insetBoxOf = function (host, rect) {
    var r = rect || M.rectOf(M.VIEW);
    var b = host && host._m3dInsetBox;
    return M.insetClamp(b || M.insetRectOf(r), r);
  };
  M.insetBoxSet = function (host, box, rect) {
    var b = M.insetClamp(box, rect);
    if (host) { host._m3dInsetBox = b; }
    return b;
  };
  /* 八向缩放：dir 由 n/s/e/w 组合（nw/ne/sw/se/n/s/e/w）。dx/dy 是 viewBox 位移；
     拖哪条边就改哪条边、对边固定；到最小/边界就停（不会翻面）。 */
  M.insetResized = function (box, rect, dir, dx, dy) {
    var r = rect || M.rectOf(M.VIEW);
    var b = M.insetClamp(box, r);
    var mn = M.INSET_MIN, bottom = insetBottomLimit(r);
    var d = String(dir || '');
    var x = b.x, y = b.y, w = b.w, h = b.h;
    var right = x + w, base = y + h;
    var ddx = +dx || 0, ddy = +dy || 0;
    if (d.indexOf('w') >= 0) {
      var nx = Math.min(Math.max(x + ddx, r.x), right - mn.w);
      w = right - nx; x = nx;
    } else if (d.indexOf('e') >= 0) {
      var nr = Math.min(Math.max(right + ddx, x + mn.w), r.x + r.w);
      w = nr - x;
    }
    if (d.indexOf('n') >= 0) {
      var ny = Math.min(Math.max(y + ddy, r.y), base - mn.h);
      h = base - ny; y = ny;
    } else if (d.indexOf('s') >= 0) {
      var nb = Math.min(Math.max(base + ddy, y + mn.h), bottom);
      h = nb - y;
    }
    return M.insetClamp({ x: x, y: y, w: w, h: h }, r);
  };
  /* 指针在 inset 的哪条边/哪个角：四边整圈都能抓，四角优先；不在边框带里返回 null。 */
  M.insetDirAt = function (box, x, y, hit) {
    var H = +hit || M.INSET_HIT;
    var xi = +x, yi = +y;
    if (!box || !isFinite(xi) || !isFinite(yi)) { return null; }
    if (xi < box.x - H || xi > box.x + box.w + H ||
        yi < box.y - H || yi > box.y + box.h + H) { return null; }
    var nearW = Math.abs(xi - box.x) <= H;
    var nearE = Math.abs(xi - (box.x + box.w)) <= H;
    var nearN = Math.abs(yi - box.y) <= H;
    var nearS = Math.abs(yi - (box.y + box.h)) <= H;
    if (nearW && nearN) { return 'nw'; }
    if (nearE && nearN) { return 'ne'; }
    if (nearW && nearS) { return 'sw'; }
    if (nearE && nearS) { return 'se'; }
    if (nearN) { return 'n'; }
    if (nearS) { return 's'; }
    if (nearW) { return 'w'; }
    if (nearE) { return 'e'; }
    return null;
  };
  M.insetCursorOf = function (dir) {
    var d = String(dir || '');
    if (d === 'n' || d === 's') { return 'ns-resize'; }
    if (d === 'e' || d === 'w') { return 'ew-resize'; }
    if (d === 'nw' || d === 'se') { return 'nwse-resize'; }
    if (d === 'ne' || d === 'sw') { return 'nesw-resize'; }
    return '';
  };
  /* 隐藏/显示状态按宿主记（和缩放一样，重画/切导弹不丢）。默认显示。 */
  M.insetHiddenOf = function (host) { return !!(host && host._m3dInsetHidden); };
  M.setInsetHidden = function (host, hidden) {
    if (host) { host._m3dInsetHidden = !!hidden; }
    return M.insetHiddenOf(host);
  };
  M.toggleInset = function (host) {
    return M.setInsetHidden(host, !M.insetHiddenOf(host));
  };
  M.insetInnerOf = function (box) {
    var s = M.INSET;
    return { x: box.x + s.left, y: box.y + s.top,
             w: Math.max(60, box.w - s.left - s.right),
             h: Math.max(50, box.h - s.top - s.bottom) };
  };

  /* 右侧轨迹 = 左侧关于 x 轴的镜像 (x, -z)。
     左右两次解算只差向量的 z 符号，所以镜像与真解逐点相等（实测 |Δz| = 0.000 m）。 */
  M.mirror = function (pts) {
    return (pts || []).map(function (p) { return [p[0], -p[1]]; });
  };
  /* 配色全部从 payload.style 取；缺项用 currentColor 兜（不写任何色值）。 */
  M.styleOf = function (payload) {
    var s = (payload && payload.style) || {};
    return {
      text: s.text || 'currentColor',
      grid_major: s.grid_major || 'currentColor',
      grid_minor: s.grid_minor || 'currentColor',
      axis: s.axis || 'currentColor',
      series_base: s.point_color || s.base_color || 'currentColor',
      base_color: s.base_color || s.point_color || 'currentColor'
    };
  };

  // ============================================================ ④ 落笔
  function clipDefs(svg, rect) {
    var defs = el(svg, 'defs', {});
    var cp = el(defs, 'clipPath', { id: 'm3d-clip' });
    el(cp, 'rect', { x: rect.x, y: rect.y, width: rect.w, height: rect.h });
  }

  /* 半径环：以发射点为心。等比例下它必然是正圆 —— 这就是"没被画成椭圆"的现场证据。 */
  function drawRings(layer, fit, rect, st) {
    var reach = Math.max(Math.abs(fit.minX), Math.abs(fit.maxX),
                         Math.abs(fit.minZ), Math.abs(fit.maxZ));
    if (!(reach > 0)) { return 0; }
    var step = M.niceStep(reach * 2, 6);
    var o = M.projectPoint(fit, 0, 0);
    var n = 0, i, p;
    for (i = 1; i <= 24 && step * i <= reach * 1.05; i++) {
      el(layer, 'circle', { cx: o.x, cy: o.y, r: step * i * fit.s, fill: 'none',
                            stroke: st.grid_minor, 'stroke-width': 0.6,
                            'stroke-dasharray': '2 4' });
      p = M.projectPoint(fit, step * i, 0);
      if (p.x > rect.x + 14 && p.x < rect.x + rect.w - 14 &&
          p.y > rect.y + 8 && p.y < rect.y + rect.h - 8) {
        el(layer, 'text', { x: p.x, y: p.y - 5, 'text-anchor': 'middle',
                            fill: st.text, 'font-size': 9 }, M.kmLabel(step * i));
      }
      n += 1;
    }
    return n;
  }

  /* 过原点的两条轴 + z 正方向（上方）箭头。 */
  function drawAxes(layer, fit, rect, st) {
    var o = M.projectPoint(fit, 0, 0);
    el(layer, 'line', { x1: rect.x, y1: o.y, x2: rect.x + rect.w, y2: o.y,
                        stroke: st.axis, 'stroke-width': 0.8 });
    el(layer, 'line', { x1: o.x, y1: rect.y, x2: o.x, y2: rect.y + rect.h,
                        stroke: st.axis, 'stroke-width': 0.8 });
    var tip = rect.y + 9;
    el(layer, 'polygon', { points: fmt(o.x, 1) + ',' + fmt(tip - 7, 1) +
                                      ' ' + fmt(o.x - 4, 1) + ',' + fmt(tip, 1) +
                                      ' ' + fmt(o.x + 4, 1) + ',' + fmt(tip, 1),
                           fill: st.axis, stroke: 'none' });
    el(layer, 'text', { x: o.x + 7, y: tip + 3, 'text-anchor': 'start',
                        fill: st.text, 'font-size': 10, 'font-weight': 'bold' }, '+z（左转）');
    el(layer, 'text', { x: rect.x + rect.w - 4, y: o.y - 6, 'text-anchor': 'end',
                        fill: st.text, 'font-size': 10, 'font-weight': 'bold' }, '+x（前向）');
  }

  /* 一条轨迹 → 折线 path。等比例：x 用 fit.s、z 也用 fit.s（只是方向相反）。 */
  M.pathOf = function (fit, pts) {
    var d = '', i, p;
    for (i = 0; i < (pts || []).length; i++) {
      if (!pts[i] || !isFinite(+pts[i][0]) || !isFinite(+pts[i][1])) { continue; }
      p = M.projectPoint(fit, pts[i][0], pts[i][1]);
      d += (d ? ' L ' : 'M ') + fmt(p.x, 2) + ' ' + fmt(p.y, 2);
    }
    return d || 'M 0 0';
  };

  function pathAttrs(fit, pts, color, width, dashed) {
    var a = { d: M.pathOf(fit, pts), fill: 'none', stroke: color, 'stroke-width': width,
              'stroke-linejoin': 'round', 'stroke-linecap': 'round' };
    if (dashed) { a['stroke-dasharray'] = M.DASH; }
    return a;
  }

  function lastPoint(pts) {
    var out = null, i;
    for (i = 0; i < (pts || []).length; i++) {
      if (pts[i] && isFinite(+pts[i][0]) && isFinite(+pts[i][1])) {
        out = [+pts[i][0], +pts[i][1]];
      }
    }
    return out;
  }

  /* 标签盒估算（不量 DOM，node 里也能量）：等宽粗体近似 + 内边距。 */
  M.estimateBox = function (text, fontPx) {
    var f = fontPx || 10;
    return { w: 0.62 * f * String(text).length + 4, h: f * 1.35 };
  };

  /*
   * 末端标注的候选位（纯函数，node 可测）。
   *
   * items = [{key, label, px, py, color}]（末端点的屏幕坐标）；
   * 只做两件事：① 每个候选位算一个盒子；② 按「先来先占 + 逐位下移找空位」挑不重叠的那个。
   *
   * 为什么必须避让：11 枚全画时 11 个末端点挤在一小片区域（实测末端 key 标签互相压 7 对），
   * 光靠上下交错只能把重叠从"全叠"降到"叠一半"。这里的规则是只保位、不丢标签。
   * 返回与 items 等长的数组，每项 {x, y, box, kept}。
   */
  M.labelLayout = function (items, rect, opt) {
    opt = opt || {};
    var font = opt.font || 10;
    var placed = [];
    // 候选位顺序 = 由近及远（先原地、再上下半行、再整行…），最后才横移一档。
    // 顺序很关键：由远及近会让标签莫名其妙飞到很远的地方，图看着像连错了线。
    var DYS = [0], DXS = [0, 0.5, 1.0];
    for (var n = 1; n <= 12; n++) { DYS.push(n); DYS.push(-n); }
    return (items || []).map(function (it) {
      var box = M.estimateBox(it.label, font);
      var best = null, k, tx, ty, r, d, dx;
      outer:
      for (k = 0; k < DYS.length * DXS.length; k++) {
        d = DYS[Math.floor(k / DXS.length)];
        dx = DXS[k % DXS.length] * box.w;
        tx = it.px + 7 + dx;
        ty = it.py + d * box.h * 0.62;
        tx = Math.min(Math.max(tx, rect.x + 2), rect.x + rect.w - box.w - 2);
        ty = Math.min(Math.max(ty, rect.y + box.h / 2 + 2), rect.y + rect.h - box.h / 2 - 2);
        // 盒子外扩 1.5 px 再判重叠：估算盒本身就不精确，留一点气口比"贴着边"好看
        r = { x0: tx - 1.5, x1: tx + box.w + 1.5,
              y0: ty - box.h / 2 - 1.5, y1: ty + box.h / 2 + 1.5 };
        var clash = false;
        for (var j = 0; j < placed.length; j++) {
          var b = placed[j];
          if (!(r.x1 <= b.x0 || b.x1 <= r.x0 || r.y1 <= b.y0 || b.y1 <= r.y0)) { clash = true; break; }
        }
        if (!clash) { best = { x: tx, y: ty, box: r, kept: true }; break outer; }
        if (!best) { best = { x: tx, y: ty, box: r, kept: false }; }
      }
      placed.push(best.box);
      return best;
    });
  };

  /* 末端标注：key（基准弹加粗）+ 峰值过载 / 半径；位置由 labelLayout 避让。
     只给调用方送进来的（仍在框内的）items 画；isBase 随 item 走，不再靠下标。 */
  function drawEnd(layer, fit, rect, items, st) {
    var spots = M.labelLayout(items.map(function (it) {
      return { key: it.key, label: it.label, px: it.px, py: it.py };
    }), rect, { font: 10 });
    var tail = [];
    items.forEach(function (it, i) {
      var s = spots[i];
      el(layer, 'circle', { cx: it.px, cy: it.py, r: 2.2, fill: it.color, stroke: 'none' });
      var isBase = !!it.isBase;
      // 让过位的标签拉一根细引线回末端点：不然读者不知道这行字说的是哪条轨迹
      if (Math.abs(s.y - it.py) > 0.6 || Math.abs(s.x - it.px) > 10) {
        el(layer, 'line', { x1: it.px, y1: it.py, x2: s.x - 1, y2: s.y,
                            stroke: it.color, 'stroke-width': 0.5, 'stroke-opacity': 0.7 });
      }
      el(layer, 'text', { x: s.x, y: s.y + 3, 'text-anchor': 'start', fill: it.color,
                          'font-size': isBase ? 10.5 : 10,
                          'font-weight': isBase ? 'bold' : 'normal' }, it.label);
      tail.push({ x: s.x, y: s.y + 3, isBase: isBase, text: it.sub });
    });
    // 第二行（峰值/半径）再走一次避让，压到别人的时候就干脆不写 —— 少一行比叠成一团强
    var used = spots.map(function (s) { return s.box; });
    tail.forEach(function (t) {
      if (!t.text) { return; }
      var b = M.estimateBox(t.text, 9);
      var box = { x0: t.x, x1: t.x + b.w, y0: t.y + 11 - b.h / 2, y1: t.y + 11 + b.h / 2 };
      var clash = false;
      used.forEach(function (q) {
        if (!(box.x1 <= q.x0 || q.x1 <= box.x0 || box.y1 <= q.y0 || q.y1 <= box.y0)) { clash = true; }
      });
      if (clash) { return; }
      used.push(box);
      el(layer, 'text', { x: t.x, y: t.y + 11, 'text-anchor': 'start', fill: st.text,
                          'font-size': 9 }, t.text);
    });
  }

  function drawLaunch(svg, fit, st) {
    var o = M.projectPoint(fit, 0, 0);
    el(svg, 'circle', { cx: o.x, cy: o.y, r: 3.6, fill: 'none', stroke: st.axis,
                        'stroke-width': 1.2 });
    el(svg, 'circle', { cx: o.x, cy: o.y, r: 1.2, fill: st.axis, stroke: 'none' });
    el(svg, 'text', { x: o.x + 8, y: o.y + 14, 'text-anchor': 'start', fill: st.text,
                      'font-size': 9.5 }, '发射点 (0, 0)');
  }

  function drawLegend(svg, rect, st) {
    var x = rect.x + 10, y = rect.y + 18;
    var g = el(svg, 'g', { 'class': 'm3d-legend' });
    el(g, 'line', { x1: x, y1: y - 3.5, x2: x + 24, y2: y - 3.5, stroke: st.text,
                    'stroke-width': 1.6 });
    el(g, 'text', { x: x + 30, y: y, fill: st.text, 'font-size': 10 },
       '左转轨迹（右转与它对称，未画）');
    el(g, 'text', { x: x + 30, y: y + 16, fill: st.text, 'font-size': 9 },
       '多弹多色，末端标 key 与峰值过载；基准弹加粗');
    el(g, 'text', { x: x + 30, y: y + 31, fill: st.text, 'font-size': 9 },
       '◇ 开始机动 = 延迟结束；左下局部放大（可隐藏）标时间/距离，颜色同曲线');
    return g;
  }

  /* 左下角隐藏/显示开关（2026-12-31）：点击切换 inset 是否绘制；按钮永远固定在主画区左下角。
   * 用 SVG 内的 g[role=button]，不写色值（CSS 变量）；键盘 Enter/Space 也能切。 */
  function drawInsetToggle(svg, rect, st, hidden) {
    var tr = M.insetToggleRectOf(rect);
    var g = el(svg, 'g', {
      'class': 'm3d-inset-toggle', 'data-hidden': hidden ? '1' : '0',
      role: 'button', tabindex: '0', 'aria-pressed': hidden ? 'false' : 'true',
      'aria-label': hidden ? '显示局部放大图' : '隐藏局部放大图'
    });
    el(g, 'rect', { x: tr.x, y: tr.y, width: tr.w, height: tr.h, rx: 4, 'class': 'm3d-toggle-bg' });
    var bx = tr.x + 8, by = tr.y + tr.h / 2 - 4.5;
    el(g, 'rect', { x: bx, y: by, width: 9, height: 9, rx: 1.2, fill: 'none',
                    stroke: st.text, 'stroke-width': 1 });
    if (!hidden) {
      el(g, 'path', { d: 'M ' + fmt(bx + 1.8, 1) + ' ' + fmt(by + 4.5, 1) + ' L ' +
                          fmt(bx + 4.0, 1) + ' ' + fmt(by + 6.8, 1) + ' L ' +
                          fmt(bx + 7.4, 1) + ' ' + fmt(by + 2.2, 1),
                      fill: 'none', stroke: st.text, 'stroke-width': 1.25,
                      'stroke-linecap': 'round', 'stroke-linejoin': 'round' });
    }
    el(g, 'text', { x: tr.x + 23, y: tr.y + 14.2, fill: st.text, 'font-size': 9.2 },
       hidden ? '显示局部放大' : '隐藏局部放大');
    return g;
  }

  /* 开始机动标点的实际落笔：空心菱形（基准弹加粗）+ 小实心圆心。
   * 整个 g 带 <title>，悬停即可看到该弹的 t 与 (x, z)；同时给 node 探针提供 data-start-*。 */
  function drawStartMark(parent, p, color, isBase, t, sp, where) {
    var h = isBase ? 4.4 : 3.3;
    var g = el(parent, 'g', {
      'class': 'm3d-startmark', 'data-where': where,
      'data-key': String(t.key), 'data-inst': String(t.inst || t.key),
      'data-start-t': fmt(sp.t_s, 4), 'data-start-d': fmt(sp.dist_m, 2),
      'data-start-x': fmt(sp.x, 2), 'data-start-z': fmt(sp.z, 2)
    });
    el(g, 'title', {},
       String(t.label || t.inst || t.key) + ' · 开始机动：t = ' + fmt(sp.t_s, 2) +
       ' s · 距发射点 d = ' + fmt(Math.round(sp.dist_m), 0) + ' m（x = ' +
       fmt(Math.round(sp.x), 0) + ' m，z = ' + fmt(Math.round(sp.z), 0) + ' m）');
    el(g, 'polygon', {
      points: fmt(p.x, 2) + ',' + fmt(p.y - h, 2) + ' ' +
              fmt(p.x + h, 2) + ',' + fmt(p.y, 2) + ' ' +
              fmt(p.x, 2) + ',' + fmt(p.y + h, 2) + ' ' +
              fmt(p.x - h, 2) + ',' + fmt(p.y, 2),
      fill: 'none', stroke: color, 'stroke-width': isBase ? 1.9 : 1.35,
      'stroke-linejoin': 'round'
    });
    el(g, 'circle', { cx: fmt(p.x, 2), cy: fmt(p.y, 2), r: isBase ? 1.25 : 0.9,
                      fill: color, stroke: 'none' });
    return g;
  }
  M.drawStartMark = drawStartMark;

  function drawStartMarks(layer, fit, picked, colorOf, baseIdx, where) {
    var n = 0;
    picked.forEach(function (t, i) {
      var sp = t.start || (t.start = M.startPoint(t));
      if (!sp) { return; }
      var p = M.projectPoint(fit, sp.x, sp.z);
      drawStartMark(layer, p, colorOf(t, i), i === baseIdx, t, sp, where);
      n += 1;
    });
    return n;
  }

  function secLabel(v) {
    var s = fmt(v, 2);
    if (s.indexOf('.') < 0) { s += '.0'; }
    return s;
  }

  /* 数据标签排版（2026-12-28 用户：标点可见，但要可见的「时间、距离」标签）：
   * 把标签在 inset 里按行排成整齐的表格状，而不是一堆互压的悬停文字。
   * 每个标签（「1.0s · 369m」）用最近空位放置；同一行内按 x 方向避让，由细引线连回自己的菱形。
   * bands 里的矩形按顺序使用（先零点线下方、再上方），每个 band 内自动分行。 */
  M.packStartLabels = function (items, bands, opt) {
    opt = opt || {};
    var font = +(opt.font) || 7.0;
    var gap = (opt.gap === undefined) ? 3 : +opt.gap;
    var rowGap = (opt.rowGap === undefined) ? 1.2 : +opt.rowGap;
    var eb0 = M.estimateBox('0.0s · 000m', font);
    var pitch = eb0.h + rowGap;
    var rows = [];
    (bands || []).forEach(function (band) {
      if (!(band && band.w > 20 && band.h > eb0.h)) { return; }
      var n = Math.max(1, Math.floor((band.h + 0.01) / pitch));
      for (var r = 0; r < n; r++) {
        rows.push({ x: band.x, y: band.y + r * pitch, w: band.w, h: eb0.h, boxes: [] });
      }
    });
    function nearestX(row, pref, w) {
      var lo = row.x, hi = row.x + row.w - w;
      if (hi < lo) { return null; }
      // 禁止的是「新标签的起点 x」区间：旧标签框左右外扩 gap 后，再往左让出新标签自身宽度 w。
      var blocks = row.boxes.map(function (b) { return [b.x0 - gap - w, b.x1 + gap]; })
        .sort(function (a, b) { return a[0] - b[0]; });
      var cursor = lo, ivs = [];
      blocks.forEach(function (bl) {
        if (bl[1] <= cursor) { return; }
        if (bl[0] > cursor) { ivs.push([cursor, Math.min(bl[0], hi)]); }
        cursor = Math.max(cursor, bl[1]);
      });
      if (cursor <= hi) { ivs.push([cursor, hi]); }
      var best = null, bestD = Infinity;
      ivs.forEach(function (iv) {
        if (iv[1] < iv[0]) { return; }
        var x = Math.min(Math.max(pref, iv[0]), iv[1]);
        var d = Math.abs(x - pref);
        if (d < bestD) { bestD = d; best = x; }
      });
      return best;
    }
    var out = new Array((items || []).length);
    var order = (items || []).map(function (it, i) { return { it: it, i: i }; })
      .sort(function (a, b) { return (a.it.px - b.it.px) || (a.i - b.i); });
    order.forEach(function (o) {
      var it = o.it, eb = M.estimateBox(it.text, font), w = eb.w, h = eb.h;
      var pref = it.px - w / 2;
      var found = null, kept = true;
      for (var r = 0; r < rows.length; r++) {
        var x = nearestX(rows[r], pref, w);
        if (x !== null) { found = { row: rows[r], x: x }; break; }
      }
      if (!found && rows.length) {
        var row = rows[0];
        found = { row: row, x: Math.min(Math.max(pref, row.x), row.x + row.w - w) };
        kept = false;
      }
      if (!found) { return; }
      var baseline = found.row.y + h * 0.78;
      var box = { x0: found.x - 1, x1: found.x + w + 1,
                  y0: found.row.y, y1: found.row.y + h };
      found.row.boxes.push(box);
      out[o.i] = { x: found.x, y: baseline, box: box, text: it.text, kept: kept };
    });
    return out;
  };

  /* inset 内给每个开始机动菱形画可见的数据标签（不是只有悬停才有）。 */
  function drawStartLabels(layer, fit, picked, colorOf, baseIdx, st, inner, origin) {
    var markers = [];
    picked.forEach(function (t, i) {
      var sp = t.start || (t.start = M.startPoint(t));
      if (!sp) { return; }
      var p = M.projectPoint(fit, sp.x, sp.z);
      markers.push({
        key: String(t.key), inst: String(t.inst || t.key), px: p.x, py: p.y,
        t_s: sp.t_s, dist_m: sp.dist_m, color: colorOf(t, i), isBase: (i === baseIdx),
        text: secLabel(sp.t_s) + 's · ' + fmt(Math.round(sp.dist_m), 0) + 'm'
      });
    });
    // 先排零点线下方（没有轨迹），排不下再用上方；x 方向每行最多 4 个标签（270 宽 inset）。
    var pad = 3;
    var bands = [
      { x: inner.x + pad, y: origin.y + 4, w: inner.w - pad * 2,
        h: inner.y + inner.h - (origin.y + 4) - 1 },
      { x: inner.x + pad, y: inner.y + 1, w: inner.w - pad * 2,
        h: (origin.y - 4) - (inner.y + 1) }
    ];
    var spots = M.packStartLabels(markers, bands, { font: 7.0, gap: 3, rowGap: 1.2 });
    if (!spots) { return 0; }
    markers.forEach(function (it, i) {
      var sp = spots[i];
      if (!sp) { return; }
      var b = sp.box;
      var lx = Math.max(b.x0, Math.min(it.px, b.x1));
      var ly = Math.max(b.y0, Math.min(it.py, b.y1));
      if (Math.sqrt(Math.pow(lx - it.px, 2) + Math.pow(ly - it.py, 2)) > 6) {
        el(layer, 'line', { x1: fmt(it.px, 2), y1: fmt(it.py, 2), x2: fmt(lx, 2), y2: fmt(ly, 2),
                            stroke: it.color, 'stroke-width': 0.55, 'stroke-opacity': 0.65 });
      }
    });
    markers.forEach(function (it, i) {
      var sp = spots[i];
      if (!sp) { return; }
      el(layer, 'text', {
        'class': 'm3d-startlabel', 'data-key': it.key, 'data-inst': it.inst,
        'data-start-t': fmt(it.t_s, 4), 'data-start-d': fmt(it.dist_m, 2),
        'data-kept': sp.kept ? '1' : '0',
        x: fmt(sp.x, 2), y: fmt(sp.y, 2), fill: it.color, 'font-size': 7.0,
        'font-weight': it.isBase ? 'bold' : 'normal'
      }, it.text);
    });
    return markers.length;
  }

  /* 局部放大图的缩放手柄：四边中点 + 四角 8 个可见小方块，另配四条透明边框命中带（给 cursor）。
   * 真正的命中在 M.insetDirAt（整圈边框带都能抓）；这里只画提示。CURSOR 全在 CSS 里（本文件零色值）。 */
  function drawInsetHandles(svg, box) {
    var g = el(svg, 'g', { 'class': 'm3d-inset-resize' });
    el(g, 'title', {}, '拖动边框或四角改变局部放大图大小');
    var t = 6;
    var edges = [
      ['n', box.x + 6, box.y - t / 2, box.w - 12, t],
      ['s', box.x + 6, box.y + box.h - t / 2, box.w - 12, t],
      ['w', box.x - t / 2, box.y + 6, t, box.h - 12],
      ['e', box.x + box.w - t / 2, box.y + 6, t, box.h - 12]
    ];
    edges.forEach(function (e) {
      if (e[3] > 0 && e[4] > 0) {
        el(g, 'rect', { 'class': 'm3d-inset-edge', 'data-inset-dir': e[0],
                        x: e[1], y: e[2], width: e[3], height: e[4] });
      }
    });
    var hh = M.INSET_HANDLE / 2;
    var pts = [
      ['nw', box.x, box.y], ['n', box.x + box.w / 2, box.y], ['ne', box.x + box.w, box.y],
      ['e', box.x + box.w, box.y + box.h / 2], ['se', box.x + box.w, box.y + box.h],
      ['s', box.x + box.w / 2, box.y + box.h], ['sw', box.x, box.y + box.h],
      ['w', box.x, box.y + box.h / 2]
    ];
    pts.forEach(function (pq) {
      el(g, 'rect', { 'class': 'm3d-inset-handle', 'data-inset-dir': pq[0],
                      x: pq[1] - hh, y: pq[2] - hh, width: M.INSET_HANDLE, height: M.INSET_HANDLE, rx: 1 });
    });
    return g;
  }

  /* 左下角局部放大：把「发射点 → 开始机动 → 之后一小段」单独等比例放大。
   * 主图等比缩放，局部窗仍 x/z 共用一个比例（不把圆弧拉歪）。
   * 窗口默认在图框内左下角（上方留一行开关），可拖边框/四角改尺寸（状态见 host._m3dInsetBox）。 */
  function drawInset(svg, rect, picked, colorOf, baseIdx, st, payload, box) {
    if (!picked.length) { return null; }
    box = box || M.insetRectOf(rect);
    var inner = M.insetInnerOf(box);
    var dur = +(payload && payload.track_duration_s);
    if (!isFinite(dur) || dur <= 0) {
      dur = 0;
      picked.forEach(function (t) { var e = +t.t_end_s; if (isFinite(e) && e > dur) { dur = e; } });
    }
    if (!isFinite(dur) || dur <= 0) { dur = 9.0; }
    var dmax = 0;
    picked.forEach(function (t) { var sp = t.start || (t.start = M.startPoint(t)); if (sp && sp.t_s > dmax) { dmax = sp.t_s; } });
    var tCut = Math.min(dur, dmax + 1.35);
    var slices = [], items = [];
    picked.forEach(function (t, i) {
      var sl = M.trackSlice(t, tCut, dur);
      if (!sl.length) { return; }
      slices.push({ t: t, i: i, pts: sl });
      sl.forEach(function (p) { items.push(p); });
    });
    if (!items.length) { return null; }
    var ifit = M.fitPoints(items, inner, { fit: 0.90 });
    var defs = el(svg, 'defs', {});
    var cp = el(defs, 'clipPath', { id: 'm3d-inset-clip' });
    el(cp, 'rect', { x: inner.x, y: inner.y, width: inner.w, height: inner.h });
    var g = el(svg, 'g', { 'class': 'm3d-inset' });
    el(g, 'rect', { 'class': 'm3d-inset-bg', x: box.x, y: box.y, width: box.w, height: box.h, rx: 4 });
    el(g, 'text', { x: box.x + 8, y: box.y + 15, fill: st.text, 'font-size': 10.5, 'font-weight': 'bold' },
       '开始机动位置（局部放大）');
    el(g, 'rect', { x: inner.x, y: inner.y, width: inner.w, height: inner.h, fill: 'none',
                    stroke: st.grid_major, 'stroke-width': 0.8 });
    var ig = el(g, 'g', { 'clip-path': 'url(#m3d-inset-clip)' });
    var oo = M.projectPoint(ifit, 0, 0);
    el(ig, 'line', { x1: inner.x, y1: oo.y, x2: inner.x + inner.w, y2: oo.y,
                     stroke: st.grid_minor, 'stroke-width': 0.7, 'stroke-dasharray': '2 3' });
    el(ig, 'circle', { cx: oo.x, cy: oo.y, r: 2.2, fill: 'none', stroke: st.axis, 'stroke-width': 0.9 });
    slices.forEach(function (s) {
      var color = colorOf(s.t, s.i);
      el(ig, 'path', {
        d: M.pathOf(ifit, s.pts), fill: 'none', stroke: color,
        'stroke-width': s.i === baseIdx ? 1.9 : 1.25,
        'stroke-linejoin': 'round', 'stroke-linecap': 'round'
      });
    });
    drawStartMarks(ig, ifit, picked, colorOf, baseIdx, 'inset');
    drawStartLabels(ig, ifit, picked, colorOf, baseIdx, st, inner, oo);
    var maxX = ifit.maxX;
    var stepX = M.niceStep(maxX, Math.max(2, Math.min(6, Math.floor(inner.w / 55))));
    for (var v = 0; v <= maxX + 1e-6; v += stepX) {
      var pp = M.projectPoint(ifit, v, 0);
      if (pp.x < inner.x - 0.01 || pp.x > inner.x + inner.w + 0.01) { continue; }
      el(g, 'line', { x1: pp.x, y1: inner.y + inner.h, x2: pp.x, y2: inner.y + inner.h + 3,
                      stroke: st.axis, 'stroke-width': 0.7 });
      el(g, 'text', { x: pp.x, y: inner.y + inner.h + 11.5, 'text-anchor': 'middle',
                      fill: st.text, 'font-size': 8.4 }, M.kmLabel(v));
    }
    el(g, 'text', { x: box.x + 6, y: inner.y + 10, fill: st.text, 'font-size': 8.0 }, 'z↑');
    var foots = [
      '标签：时间(s) · 距发射点(m) · 文字颜色同曲线 · x/z 同比例',
      '标签：时间(s) · 距发射点(m) · 颜色同曲线',
      '时间(s) · 距离(m) · 颜色同曲线',
      '时间(s) · 距离(m)'
    ];
    for (var fi = 0; fi < foots.length; fi++) {
      if (M.estimateBox(foots[fi], 8.0).w <= Math.max(60, box.w - 16)) {
        el(g, 'text', { x: box.x + 8, y: box.y + box.h - 3, fill: st.text, 'font-size': 8.0 }, foots[fi]);
        break;
      }
    }
    drawInsetHandles(svg, box);
    return { rect: box, inner: inner, t_cut_s: tCut, fit: ifit };
  }

  function drawHint(svg, rect, st, lines, centre) {
    var x = centre ? rect.x + rect.w / 2 : rect.x + 12;
    var y = centre ? rect.y + rect.h / 2 - 8 : rect.y + rect.h - 12 - (lines.length - 1) * 16;
    for (var i = 0; i < lines.length; i++) {
      el(svg, 'text', { x: x, y: y + i * 16, 'text-anchor': centre ? 'middle' : 'start',
                        fill: st.text, 'font-size': 11 }, String(lines[i]));
    }
  }

  // ============================================================ ⑤ 门面（冻结接口）
  var last = null;   // 只有 setAlt 用得上

  M.render = function (host, data, keys, baseKey, altM, speedMs) {
    if (!host || typeof document === 'undefined') { throw new Error('render 需要 DOM 宿主'); }
    var payload = (data && typeof data === 'object')
      ? data : (((global && global.__MANEUVER__) || {}));
    var st = M.styleOf(payload);
    var view = M.VIEW;
    var rect = M.rectOf(view);

    clear(host);                                  // 重复调用先清空 —— 不许翻倍
    var svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 ' + view.w + ' ' + view.h);
    svg.setAttribute('class', 'maneuver3d');
    svg.setAttribute('role', 'img');
    svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
    host.appendChild(svg);
    last = { host: host, data: data, keys: keys, baseKey: baseKey, altM: altM,
             speedMs: speedMs };
    bindViewport(host);

    // 左栏给什么值就用什么值（不再取“最近一档”），轨迹由网格插值得到。
    var wantAlt = isFinite(+altM) ? +altM : NaN;
    var wantSpd = isFinite(+speedMs) ? +speedMs : NaN;
    var alts = (payload.track_alt_m || []).map(function (a) { return M.kmLabel(a); }).join(' / ');
    var spds = (payload.track_speed_ms || []).map(function (v) { return M.fmt(v, 0); }).join(' / ');

    var hasKeys = (keys !== undefined && keys !== null);
    var V = global.VERSIONSTORE;
    // 实例化（P2）：keys 可以是字符串 key，也可以是 {key, tag}；tag=null 用 payload（本地数据）。
    // 带 tag 的实例从 VERSIONSTORE 已加载的该版本数据里取轨迹；还没加载/失败/该版本没有 ⇒ 记进 missing。
    var rawKeys = hasKeys ? (keys || []).map(function (k) {
      if (k && typeof k === 'object') { return { key: String(k.key), tag: (k.tag ? String(k.tag) : null) }; }
      return { key: String(k), tag: null };
    }) : ((payload.tracks || []).map(function (t) { return { key: String(t.key), tag: null }; }));
    var insts = rawKeys.map(function (it) { return { key: it.key, tag: it.tag }; });
    var pal = {};
    if (V && typeof V.palette === 'function') {
      pal = V.palette({ point_color: st.series_base, base_color: st.base_color }, insts, baseKey);
    }
    function instIdOf(it) { return it.tag ? (it.key + '@' + it.tag) : it.key; }
    /* 归档版本的数据包装：{data, fallback, error}；未加载/加载中 ⇒ null。
       加载失败时 VERSIONSTORE.maneuverOf 回退到本地数据并标 fallback=true。 */
    function tagDataOf(tag) {
      var got = null;
      if (V && typeof V.maneuverOf === 'function') {
        var w = V.maneuverOf(String(tag));
        if (w) { got = { data: w.data, fallback: !!w.fallback, error: w.error || '' }; }
      }
      if (!got && typeof M.resolveData === 'function') {
        try { var r = M.resolveData(String(tag)); if (r) { got = { data: r.maneuver || r.data || r, fallback: !!r.fallback, error: r.error || '' }; } } catch (e) { got = null; }
      }
      if (!got && payload && payload.byTag && payload.byTag[tag]) {
        got = { data: payload.byTag[tag], fallback: false, error: '' };
      }
      if (!got || !got.data) { return null; }
      return got;
    }

    var picked = [], missing = [], seen = {}, anyClamped = false, anyInterp = false;
    var order = rawKeys.map(function (it) { return instIdOf(it); });
    rawKeys.forEach(function (it) {
      var k = instIdOf(it);
      if (seen[k]) { return; }
      seen[k] = 1;
      var got = it.tag ? tagDataOf(it.tag) : { data: payload, fallback: false, error: '' };
      if (!got || !got.data) { missing.push(k); return; }
      var t = M.trackFor(got.data, it.key, wantAlt, wantSpd);
      if (t) {
        if (t.clamped) { anyClamped = true; }
        if (t.interpolated) { anyInterp = true; }
        t = (function (src) { var o = {}; Object.keys(src).forEach(function (kk) { o[kk] = src[kk]; }); return o; })(t);
        t.inst = k; t.tag = it.tag;
        t.fallback = !!got.fallback; t.error = got.error || '';
        var baseLabel = String(t.label || it.key);
        if (got.fallback) { t.label = baseLabel + '（本地回退）'; }
        else { t.label = (V && typeof V.displayName === 'function') ? V.displayName(baseLabel, it.tag) : baseLabel; }
        picked.push(t);
      } else {
        missing.push(k);
      }
    });

    // 只有左转一半 ⇒ 取景也只看左半边，否则右侧会留下一大片空白。
    var pts = [];
    picked.forEach(function (t) {
      (t.left || []).forEach(function (p) { pts.push(p); });
    });
    var baseFit = M.fitPoints(pts, rect);
    // 视口（缩放 + 拖动平移）：先读宿主上的状态并夹取 —— 重画不丢、切弹不丢；
    // 屏幕坐标把 k 同时乘到唯一比例 s 上（等比例不动），dx/dy 只平移。
    var view = M.viewClamp(M.viewStateOf(host), rect);
    host._m3dViewport = view;
    var fit = M.viewFit(baseFit, view, rect);
    var out = { alt: wantAlt, speed: wantSpd, drawn: picked.length, missing: missing,
                pixelsPerMeter: fit.s, zoom: view.k, view: view, interpolated: anyInterp,
                clamped: anyClamped, fit: fit, error: null };

    try {
      clipDefs(svg, rect);
      var layer = el(svg, 'g', { 'class': 'm3d-layer', 'clip-path': 'url(#m3d-clip)' });
      drawRings(layer, fit, rect, st);
      drawAxes(layer, fit, rect, st);

      var baseKeyS = (baseKey === undefined || baseKey === null) ? '' : String(baseKey);
      // 基准判定（P2）：基准可以是实例 id（"PL-12@2.58.0.35" 或 "PL-12 (2.58.0.35)"）；
      // 旧调用只给裸 key ⇒ 该 key 的本地实例算基准。
      function isBaseOf(t) {
        if (!baseKeyS) { return false; }
        // 只按实例 id 判；裸 key 只命中本地实例。⚠ 不能按 label 判：最新归档版本的标签
        // 按用户口径是原名（如 "PL-12"），会与本地同名实例的标签一模一样 ⇒ 两枚都染绿。
        var id = String(t.inst || t.key);
        if (id === baseKeyS) { return true; }
        return (!t.tag && String(t.key) === baseKeyS);
      }
      function colorOf(t, i) {
        return isBaseOf(t) ? st.base_color : (pal[t.inst] || M.seriesColor(st.series_base, i, picked.length));
      }
      var baseIdx = -1;
      picked.forEach(function (t, i) {
        if (isBaseOf(t)) { baseIdx = i; }
        t.start = M.startPoint(t);       // 延迟结束的时刻 / 位置（插值到采样点之间）
      });
      picked.forEach(function (t, i) {
        if (isBaseOf(t)) { return; }          // 基准弹压最上层，第二轮画
        var color = colorOf(t, i);
        var g = el(layer, 'g', { 'class': 'm3d-track', 'data-key': String(t.key), 'data-inst': String(t.inst || t.key) });
        // ⚠ 2026-11-25 用户口径：**只留左转一半**。右转那条与它严格对称，
        //   画出来只是把图拉宽一倍、反而看不清。对称性仍在数据层保留（tab_test 盯着）。
        el(g, 'path', pathAttrs(fit, t.left, color, 1.9, false));
      });
      picked.forEach(function (t, i) {
        if (!isBaseOf(t)) { return; }
        var g2 = el(layer, 'g', { 'class': 'm3d-track m3d-base', 'data-key': String(t.key), 'data-inst': String(t.inst || t.key) });
        el(g2, 'path', pathAttrs(fit, t.left, st.base_color, 3.1, false));
      });
      drawStartMarks(layer, fit, picked, colorOf, baseIdx, 'main');
      drawLaunch(layer, fit, st);

      el(svg, 'rect', { x: rect.x, y: rect.y, width: rect.w, height: rect.h, fill: 'none',
                        stroke: st.axis, 'stroke-width': 1 });

      var labels = el(svg, 'g', { 'class': 'm3d-labels' });
      /* 轨迹末端标记 / 引线 / 型号标签属于「数据」：它们随缩放移动，必须夹在框线里。
         抬头、轴题、图例属于「版式」，本来就在框线外面（标题在上、轴题在下），不能一起裁。 */
      var plotted = el(svg, 'g', { 'class': 'm3d-labels-plot',
                                   'clip-path': 'url(#m3d-clip)' });
      var items = [];
      picked.forEach(function (t, i) {
        var isBase = isBaseOf(t);
        var color = colorOf(t, i);
        var e = lastPoint(t.left);
        var ex = e ? M.projectPoint(fit, e[0], e[1]) : { x: fit.cx, y: fit.cy };
        // 放大/平移后末端点可能已在框外；那就不画它的末端标签（否则所有标签都会挤到框角）。
        // 框内的照旧走 labelLayout 避让，基准加粗随 item 走。
        if (ex.x < rect.x || ex.x > rect.x + rect.w || ex.y < rect.y || ex.y > rect.y + rect.h) {
          return;
        }
        items.push({ key: String(t.inst || t.key),
                     label: String(t.label || t.key) + (isBase ? '（基准）' : ''),
                     sub: '峰值 ' + (isFinite(+t.peak_n_g) ? fmt(t.peak_n_g, 1) : '—') + ' G　半径 ' +
                          (isFinite(+t.radius_m) ? M.kmLabel(t.radius_m) : '—'),
                     px: ex.x, py: ex.y, color: color, isBase: isBase });
      });
      drawEnd(plotted, fit, rect, items, st);
      var insetHidden = M.insetHiddenOf(host);
      out.insetHidden = insetHidden;
      var insetBox = M.insetBoxOf(host, rect);
      out.insetBox = insetBox;
      var insetInfo = insetHidden ? null
        : drawInset(svg, rect, picked, colorOf, baseIdx, st, payload, insetBox);
      if (insetInfo) {
        out.inset = { rect: insetInfo.rect, inner: insetInfo.inner, t_cut_s: insetInfo.t_cut_s };
      }
      if (picked.length) {
        var toggleG = drawInsetToggle(svg, rect, st, insetHidden);
        var switchInset = function (ev) {
          if (ev && ev.stopPropagation) { ev.stopPropagation(); }
          if (ev && ev.preventDefault) { ev.preventDefault(); }
          M.toggleInset(host);
          M.redraw();
        };
        toggleG.onclick = switchInset;
        toggleG.onmousedown = function (ev) { if (ev && ev.stopPropagation) { ev.stopPropagation(); } };
        toggleG.ondblclick = function (ev) { if (ev && ev.stopPropagation) { ev.stopPropagation(); } };
        toggleG.onkeydown = function (ev) {
          var k = ev && ev.key;
          if (k === 'Enter' || k === ' ' || k === 'Spacebar') { switchInset(ev); }
        };
      }
      drawLegend(labels, rect, st);

      // 抬头 + 高度档
      el(labels, 'text', { x: rect.x, y: 20, fill: st.text, 'font-size': 12.5,
                           'font-weight': 'bold' }, '机动沙盒：始终按最大过载转弯（俯视）');
      el(labels, 'text', { x: rect.x + rect.w, y: 20, 'text-anchor': 'end', fill: st.text,
                           'font-size': 10 },
         '高度 ' + (isFinite(wantAlt) ? M.kmLabel(wantAlt) : '—') + ' · 初速 ' +
         (isFinite(wantSpd) ? fmt(wantSpd, 0) : '—') + ' m/s');

      // 轴题
      el(labels, 'text', { x: rect.x + rect.w / 2, y: rect.y + rect.h + 22,
                           'text-anchor': 'middle', fill: st.text, 'font-size': 11 },
         '前向距离 x（m）');
      el(labels, 'text', { x: 16, y: rect.y + rect.h / 2, 'text-anchor': 'middle',
                           fill: st.text, 'font-size': 11,
                           transform: 'rotate(-90 16 ' + fmt(rect.y + rect.h / 2, 1) + ')' },
         '横向 z（m），左转为正');

      /* 空态的三种情形要分清（2026-12-05 用户实测：选了 6 枚非标准弹，页面只说
         "该高度档没有可画的轨迹"，看着像坏了，其实是这些型号根本没有预计算轨迹）。 */
      var allMissing = hasKeys && missing.length > 0 && missing.length === order.length;
      if (!picked.length) {
        if (hasKeys && !Object.keys(want).length) {
          drawHint(svg, rect, st, ['尚未选择导弹。'], true);
        } else if (allMissing) {
          /* 全量覆盖之后，"没有轨迹"只剩两种可能：型号不在目录里，或内核明确算不出来。
             把后者（带内核原话）写在图上（用户 2026-12-06 反馈：别再只说"该高度档没有"）。 */
          var errs = {};
          ((payload && payload.unmeasurable_missiles) || []).forEach(function (u) {
            if (u && u.key) { errs[String(u.key)] = String(u.reason || ''); }
          });
          var lines = ['这些型号没有预计算轨迹。'];
          order.forEach(function (k) {
            if (lines.length >= 4) { return; }
            var why = errs[k];
            if (why) {
              lines.push(String(k) + '：' + why.replace(/^[A-Za-z]+Error: /, ''));
            }
          });
          if (lines.length === 1) {
            lines.push('型号不在当前目录里，或需要完整版（本地）现算。');
          }
          drawHint(svg, rect, st, lines, true);
        } else {
          drawHint(svg, rect, st,
                   ['该高度档没有可画的轨迹。', '可用档：' + (alts || '—')], true);
        }
      }
      if (missing.length && !allMissing) {
        drawHint(svg, rect, st,
                 ['本档无预计算轨迹：' + missing.join('、'),
                  '可用档：' + (alts || '—')], false);
      }
      out.labels = picked.length;
    } catch (err) {
      clear(svg);
      el(svg, 'text', { x: 12, y: 24, fill: st.text, 'font-size': 12 },
         String((err && err.message) || err));
      out.error = String((err && err.message) || err);
    }
    paintCursor(host);
    notifyView(host);
    return out;
  };

  /* ============================================================ ⑥ 视口交互（2026-12-31 从零重建）
   *
   * 指针坐标先统一映射到 viewBox（clientToView）：真浏览器优先用 getScreenCTM()（已含 CSS 缩放 /
   * 响应式），拿不到时退回 getBoundingClientRect() + preserveAspectRatio="xMidYMid meet" 的映射。
   * 这样滚轮锚点与拖动位移都和 CSS 尺寸无关 —— 屏幕拖 1 像素，画面就跟着走 1 像素。
   */
  M.clientToView = function (svgEl, clientX, clientY) {
    if (!svgEl || !isFinite(+clientX) || !isFinite(+clientY)) { return null; }
    var cx = +clientX, cy = +clientY;
    if (typeof svgEl.createSVGPoint === 'function' && typeof svgEl.getScreenCTM === 'function') {
      try {
        var ctm = svgEl.getScreenCTM();
        if (ctm && typeof ctm.inverse === 'function') {
          var pt = svgEl.createSVGPoint();
          pt.x = cx; pt.y = cy;
          var q = pt.matrixTransform(ctm.inverse());
          if (q && isFinite(q.x) && isFinite(q.y)) { return { x: +q.x, y: +q.y }; }
        }
      } catch (err) { /* 落到 bbox 兜底 */ }
    }
    if (typeof svgEl.getBoundingClientRect !== 'function') { return null; }
    var cr = svgEl.getBoundingClientRect();
    if (!cr || !(cr.width > 0) || !(cr.height > 0)) { return null; }
    var view = M.VIEW;
    var sc = Math.min(cr.width / view.w, cr.height / view.h);
    if (!(sc > 0)) { return null; }
    var ox = cr.left + (cr.width - view.w * sc) / 2;
    var oy = cr.top + (cr.height - view.h * sc) / 2;
    return { x: (cx - ox) / sc, y: (cy - oy) / sc };
  };

  /* 指针是否落在**画区（框线）**里 —— 用 viewBox 坐标判，不依赖 CSS 尺寸假设。
     2026-12-04 用户口径：滚轮只在框线内生效，框外直接放行给页面滚动。
     拿不到映射（无头/桩对象）时按「在框内」处理 —— 宁可能滚，也不要静默失灵。 */
  M.insidePlot = function (svgEl, ev) {
    var p = M.clientToView(svgEl, ev && ev.clientX, ev && ev.clientY);
    if (!p) { return true; }
    var r = M.rectOf(M.VIEW);
    return p.x >= r.x && p.x <= r.x + r.w && p.y >= r.y && p.y <= r.y + r.h;
  };

  /* 视口变化后通知壳（app.js 用它在卡片上显示「缩放 N×」）。没设回调就什么都不做。 */
  function notifyView(host) {
    if (typeof M.onViewChange === 'function') {
      try { M.onViewChange(host, M.viewStateOf(host)); } catch (err) { /* 壳的通知失败不影响画图 */ }
    }
  }

  function hostSvg(host) {
    if (!host || typeof host.querySelector !== 'function') { return null; }
    return host.querySelector('svg.maneuver3d');
  }

  /* 光标：放大后 = 可抓取（grab），拖动中 = 抓取中（grabbing）；适配视图恢复默认。
     inset 手柄/边框的 cursor 由 CSS（.m3d-inset-handle / .m3d-inset-edge）给；正在改尺寸时把
     根光标也顶成对应方向（指针移出手柄时不闪回 grab）。 */
  function paintCursor(host) {
    var svg = hostSvg(host);
    if (!svg || !svg.style) { return; }
    var k = +M.viewStateOf(host).k;
    var dragging = !!(host._m3dDrag && host._m3dDrag.active);
    var resizing = !!(host._m3dInsetDrag && host._m3dInsetDrag.active);
    svg.style.cursor = resizing ? M.insetCursorOf(host._m3dInsetDrag.dir)
                                : (dragging ? 'grabbing' : (k > 1 ? 'grab' : ''));
    svg.style.touchAction = (k > 1 || dragging || resizing) ? 'none' : '';
  }

  /* 拖动期间每帧重建 SVG：移动/松手挂 window（节点上的 pointer capture 会随节点一起丢）。
     主图平移与 inset 改尺寸共用；按 drag 对象归属清理，松手 / 取消 / 失焦都收尾。 */
  function followPointer(host, drag, onMove) {
    var win = (host.ownerDocument && host.ownerDocument.defaultView) || global;
    function mine() { return host._m3dDrag === drag || host._m3dInsetDrag === drag; }
    function move(e2) {
      if (!mine()) { return; }
      if (e2.pointerId !== undefined && drag.id !== undefined && e2.pointerId !== drag.id) { return; }
      onMove(e2);
    }
    function end() {
      if (!mine()) { return; }
      if (host._m3dDrag === drag) { host._m3dDrag = null; }
      if (host._m3dInsetDrag === drag) { host._m3dInsetDrag = null; }
      drag.active = false;
      if (drag.cleanup) { drag.cleanup(); drag.cleanup = null; }
      paintCursor(host);
    }
    if (win && typeof win.addEventListener === 'function') {
      win.addEventListener('pointermove', move);
      win.addEventListener('pointerup', end);
      win.addEventListener('pointercancel', end);
      win.addEventListener('blur', end);
      drag.cleanup = function () {
        if (typeof win.removeEventListener === 'function') {
          win.removeEventListener('pointermove', move);
          win.removeEventListener('pointerup', end);
          win.removeEventListener('pointercancel', end);
          win.removeEventListener('blur', end);
        }
      };
    }
  }

  /* 视口交互只绑一次（宿主重画不重复绑）：
   *   wheel     — 框线内、以指针为锚缩放；框外放行页面滚动；
   *   dblclick  — 框线内复位到适配视图；
   *   pointerdown — ① inset 边框/四角/四边（8 向）→ 改 inset 尺寸（任何主图缩放级别都可用）
   *                 ② inset 里面按下不拖主图（小窗是独立对象）
   *                 ③ 否则、已放大时按住拖动平移主图。
   * 移动/松手监听在 window（见 followPointer）。 */
  function bindViewport(host) {
    if (!host || host._m3dViewportBound) { return; }
    host._m3dViewportBound = true;

    host.addEventListener('wheel', function (ev) {
      if (!last || last.host !== host) { return; }
      var svg = hostSvg(host);
      if (!svg || !M.insidePlot(svg, ev)) { return; }
      ev.preventDefault();
      if ((host._m3dDrag && host._m3dDrag.active) ||
          (host._m3dInsetDrag && host._m3dInsetDrag.active)) { return; }
      var v = M.viewStateOf(host);
      var rect = M.rectOf(M.VIEW);
      var anchor = M.clientToView(svg, ev.clientX, ev.clientY) ||
                   { x: rect.x + rect.w / 2, y: rect.y + rect.h / 2 };
      var dy = +ev.deltaY || 0;
      if (ev.deltaMode === 1) { dy *= 16; } else if (ev.deltaMode === 2) { dy *= 400; }
      var factor = Math.pow(1.0015, -dy);
      if (!isFinite(factor) || factor <= 0) { return; }
      var next = M.viewZoomedAt(v, rect, v.k * factor, anchor.x, anchor.y);
      if (Math.abs(next.k - v.k) < 1e-9 && Math.abs(next.dx - v.dx) < 1e-9 &&
          Math.abs(next.dy - v.dy) < 1e-9) { return; }
      M.viewStateSet(host, next);
      M.redraw();
    }, { passive: false });

    host.addEventListener('dblclick', function (ev) {
      if (!last || last.host !== host) { return; }
      var svg = hostSvg(host);
      if (!svg || !M.insidePlot(svg, ev)) { return; }
      M.resetView(host);
    });

    host.addEventListener('pointerdown', function (ev) {
      if (!last || last.host !== host) { return; }
      if (host._m3dDrag && host._m3dDrag.active) { return; }
      if (host._m3dInsetDrag && host._m3dInsetDrag.active) { return; }
      if (ev.button !== undefined && ev.button !== 0) { return; }
      if (ev.isPrimary === false) { return; }
      var svg = hostSvg(host);
      if (!svg) { return; }
      var tg = ev.target;
      if (tg && typeof tg.closest === 'function' && tg.closest('.m3d-inset-toggle')) { return; }
      var p = M.clientToView(svg, ev.clientX, ev.clientY);
      var rect = M.rectOf(M.VIEW);
      if (!p || p.x < rect.x || p.x > rect.x + rect.w || p.y < rect.y || p.y > rect.y + rect.h) { return; }

      // ① inset 改尺寸：八向手柄 + 整圈边框命中带（几何判定，不依赖 SVG 节点）
      if (!M.insetHiddenOf(host)) {
        var box = M.insetBoxOf(host, rect);
        var dir = M.insetDirAt(box, p.x, p.y);
        if (dir) {
          if (ev.preventDefault) { ev.preventDefault(); }
          var bdrag = { id: ev.pointerId, active: true, dir: dir,
                        x0: p.x, y0: p.y, box0: box };
          host._m3dInsetDrag = bdrag;
          followPointer(host, bdrag, function (e2) {
            if (host._m3dInsetDrag !== bdrag) { return; }
            var s2 = hostSvg(host);
            if (!s2) { return; }
            var p2 = M.clientToView(s2, e2.clientX, e2.clientY);
            if (!p2) { return; }
            var r2 = M.rectOf(M.VIEW);
            var next = M.insetResized(bdrag.box0, r2, bdrag.dir,
                                      p2.x - bdrag.x0, p2.y - bdrag.y0);
            var cur = M.insetBoxOf(host, r2);
            if (Math.abs(next.x - cur.x) < 1e-9 && Math.abs(next.y - cur.y) < 1e-9 &&
                Math.abs(next.w - cur.w) < 1e-9 && Math.abs(next.h - cur.h) < 1e-9) { return; }
            if (e2.preventDefault) { e2.preventDefault(); }
            M.insetBoxSet(host, next, r2);
            M.redraw();
          });
          paintCursor(host);
          return;
        }
        if (p.x >= box.x && p.x <= box.x + box.w && p.y >= box.y && p.y <= box.y + box.h) {
          return;                                  // inset 小窗内部：不拖主图
        }
      }

      // ② 主图平移：只在已放大时（适配视图没有可平移的空间）
      var v = M.viewStateOf(host);
      if (!(v.k > 1.0001)) { return; }
      if (ev.preventDefault) { ev.preventDefault(); }
      var drag = { id: ev.pointerId, active: true, x0: p.x, y0: p.y, dx0: v.dx, dy0: v.dy };
      host._m3dDrag = drag;
      followPointer(host, drag, function (e2) {
        if (host._m3dDrag !== drag) { return; }
        var s2 = hostSvg(host);
        if (!s2) { return; }
        var p2 = M.clientToView(s2, e2.clientX, e2.clientY);
        if (!p2) { return; }
        var r2 = M.rectOf(M.VIEW);
        var cur = M.viewStateOf(host);
        var next = M.viewPanned({ k: cur.k, dx: drag.dx0, dy: drag.dy0 }, r2,
                                p2.x - drag.x0, p2.y - drag.y0);
        if (Math.abs(next.dx - cur.dx) < 1e-9 && Math.abs(next.dy - cur.dy) < 1e-9) { return; }
        if (e2.preventDefault) { e2.preventDefault(); }
        M.viewStateSet(host, next);
        M.redraw();
      });
      paintCursor(host);
    });
  }

  /* 按钮用：以给定锚点（缺省 = 画区中心）缩放并重画。 */
  M.zoomBy = function (host, factor, anchor) {
    if (!host) { return null; }
    var rect = M.rectOf(M.VIEW);
    var v = M.viewStateOf(host);
    var ax = anchor && isFinite(+anchor.x) ? +anchor.x : rect.x + rect.w / 2;
    var ay = anchor && isFinite(+anchor.y) ? +anchor.y : rect.y + rect.h / 2;
    var next = M.viewZoomedAt(v, rect, v.k * (+factor || 1), ax, ay);
    M.viewStateSet(host, next);
    return M.redraw();
  };

  /* 复位到适配视图（缩放 1×、平移 0）。 */
  M.resetView = function (host) {
    if (!host) { return null; }
    host._m3dViewport = viewIdentity();
    return M.redraw();
  };

  /* 按缓存的缩放/平移重画（不重新解析数据）。 */
  M.redraw = function () {
    if (!last) { return null; }
    return M.render(last.host, last.data, last.keys, last.baseKey, last.altM,
                    last.speedMs);
  };

  /* 换参数重画（用上一次 render 的入参；还没 render 过就返回 null）。 */
  M.setView = function (altM, speedMs) {
    if (!last) { return null; }
    return M.render(last.host, last.data, last.keys, last.baseKey, altM, speedMs);
  };

  M.ready = true;

  if (typeof module !== 'undefined' && module.exports) { module.exports = M; }
  global.MANEUVER3D = M;
})(typeof window !== 'undefined' ? window : globalThis);
