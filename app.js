"use strict";
// ============================================================================
// 静态托管版首页的壳（GitHub Pages / Cloudflare 直接丢上去就能跑）。
//
// 三条硬口径：
//   1. **零后端**：数据只有两条来路，都是**同目录**的静态件 ——
//      ① 脚本标签载入的全局：`./catalog.js`（`window.__CATALOG__`，全弹池派生目录 + 图面样式）
//         与 `./notes.js`（`window.__NOTES__`，图注文本，单一出处）；
//      ② 托管退路：`fetch("./catalog.json")` / `fetch("./notes.json")`，**只在对应全局缺失时**才发。
//      `file://` 双击打开时浏览器按跨源拦掉 `fetch()` 读本地文件，所以 ① 是那条路上的唯一来路。
//      除此之外没有相对服务器发起的任何调用，也没有轮询。
//   2. **渐进增强**：目录/渲染器缺任何一件 ⇒ 卡片保持 HTML 里那份静态图（`img.static`）+
//      一行提示；不隐藏、不删、不改名。
//   3. **选择由壳管**：静态层（`window.FIGS2D` / `window.FIG3STATIC`）不落状态、不发请求，
//      只接受 `setSelection(keys)`；key 就是目录里的 `key`。
//
// 这一节里的类名与 `app.css` / `figs2d.css` 是同一套设计语言（亮色、圆角、chip）。
// ============================================================================

var $ = function (s) { return document.querySelector(s); };

// 一行提示（页面顶部那条）。静态站没有服务端，所有异常都在这里如实说。
function msg(text, cls) {
  var el = $("#msg");
  if (!el) { return; }
  el.textContent = text || "";
  el.className = cls ? ("msg " + cls) : "";
  el.hidden = !text;
}

// `textContent` 赋值（目录里的名字来自数据，一律不当 HTML 用）。
function setText(el, text) {
  if (el) { el.textContent = text === null || text === undefined ? "" : String(text); }
}

// ---------------------------------------------------------------- 左栏折叠

var RAIL_KEY = "missile-sim:rail";
function applyRail(collapsed) {
  var shell = $("#shell");
  if (!shell) { return; }
  shell.classList.toggle("rail-collapsed", !!collapsed);
  var b = $("#railtoggle");
  if (b) { b.textContent = collapsed ? "›" : "‹"; b.setAttribute("aria-expanded", collapsed ? "false" : "true"); }
}
function railStartCollapsed() {
  var v;
  try { v = localStorage.getItem(RAIL_KEY); } catch (e) { v = null; }
  if (v === "1") { return true; }
  if (v === "0") { return false; }
  return (window.innerWidth || 1200) < 980;
}
if ($("#railtoggle")) {
  applyRail(railStartCollapsed());
  $("#railtoggle").onclick = function () {
    var next = !($("#shell") && $("#shell").classList.contains("rail-collapsed"));
    applyRail(next);
    try { localStorage.setItem(RAIL_KEY, next ? "1" : "0"); } catch (e) {}
  };
}

// ---------------------------------------------------------------- 对比弹池

var POOL_KEY = "missile-sim:pool";
var POOL = {catalog: null, notes: null, sel: [], current: null, menu: false, restoredOnce: false,
            standard: '', views: {}};   // standard = 基准弹（绿标），用户可在左栏换一枚

function poolEntries() {
  // 候选列表 = 可算且默认要显示的那些：目录里 `duplicate_of` 的另一半是孪生（`*_default`）
  return ((POOL.catalog || {}).missiles || []).filter(function (m) {
    return m && m.key && !m.duplicate_of && !m.default_hidden;
  });
}
function poolUnsupported() { return ((POOL.catalog || {}).unsupported || []); }
function poolLabel(m) { return String((m && (m.label || m.key)) || ""); }
function poolDefault() {
  // 用户 2026-10-24 口径：**首次打开是 0 弹**。这里就是"默认选择"的唯一定义处，
  // 别退回"预选 in_pool11 那 11 枚"——那会让下面「已恢复」的判据跟着错。
  return [];
}
function poolSave(keys) {
  try { localStorage.setItem(POOL_KEY, JSON.stringify(keys)); } catch (e) {}
}
// 两组 key 是不是同一套（无序比较）。
function poolSameSet(a, b) {
  var x = (a || []).map(String), y = (b || []).map(String);
  if (x.length !== y.length) { return false; }
  var want = {};
  y.forEach(function (k) { want[k] = 1; });
  for (var i = 0; i < x.length; i++) { if (!want[x[i]]) { return false; } }
  return true;
}
// 「已恢复你上次的弹池 N 枚」——**只在页面打开那一下**算一次：存过、且存的不是默认 11 弹才亮。
// 此后**再也不重算**（用户 2026-10-05 口径：它不该老是挂着 —— 加了弹之后"已恢复"就不成立了）。
function poolRestoredOnce() {
  var box = $("#poolrestored");
  var saved = poolStored();
  // 用户 2026-10-05 口径：**存的为空数组**（用户点过「清空」）视同"没存过" ——
  // 别在首帧写「已恢复你上次的弹池 0 枚」，那读着像个 bug。
  // 默认池现在是**空**（用户 2026-10-24 口径）⇒ "存的和默认一样"只剩"存的也是空"这一种，
  // 而那种又被下面的 saved.length > 0 挡掉了。所以这里只判"存过、且不是空"就够。
  var show = (saved !== null) && (saved.length > 0);
  POOL.restoredOnce = show;
  if (box) { box.hidden = !show; }      // 两个分支都显式写，别靠 DOM 的初始值
  if (show) { setText($("#poolrestoredtext"), "已恢复你上次的弹池 " + saved.length + " 枚"); }
}
// 用户一动手（任何改变选择的操作）⇒ 立刻收掉，本次会话内不再出现。
function poolHideRestored() {
  if (!POOL.restoredOnce) { return; }
  POOL.restoredOnce = false;
  var box = $("#poolrestored");
  if (box) { box.hidden = true; }
}
function poolStored() {
  var raw;
  try { raw = localStorage.getItem(POOL_KEY); } catch (e) { return null; }
  if (!raw) { return null; }
  var arr;
  try { arr = JSON.parse(raw); } catch (e) { return null; }
  if (!Array.isArray(arr)) { return null; }
  var known = {};
  poolEntries().forEach(function (m) { known[String(m.key)] = 1; });
  return arr.map(String).filter(function (k) { return known[k]; });
}
function poolStat(text) {
  var el = $("#poolstat");
  if (!el) { return; }
  el.hidden = !text;
  setText(el, text || "");
}
// 候选列表（StatShark 式）：**左对齐**一列，一条一行；点某条 ⇒ 它成为"当前选中"（高亮），
// 再点搜索框右侧的 ＋ 才把它加进下方「已选导弹」。不可算的那几条照样列出、置灰、悬停给原因。
function poolRowName(m) {
  // 名字用 `full_name`；与 `native` 相同时就用 `native`（目录里两栏都可能缺）
  var full = String((m && m.full_name) || "").trim();
  var native = String((m && (m.native || m.key)) || "").trim();
  if (full && native && full !== native) { return full; }
  return full || native || String((m && m.key) || "");
}
function poolMakeRow(m, off) {
  var row = document.createElement("div");
  row.className = off ? "pool-row off" : "pool-row";
  row.setAttribute("data-key", String(m.key));
  var nm = document.createElement("span");
  nm.className = "nm";
  setText(nm, poolRowName(m));
  row.appendChild(nm);
  var tag = document.createElement("span");
  tag.className = "tag";
  setText(tag, m.seeker);
  row.appendChild(tag);
  if (off) {
    var why = document.createElement("span");
    why.className = "why";
    setText(why, m.reason || "不可算");
    row.appendChild(why);
    row.title = String(m.reason || "") + (m.kernel_reason ? "　原因：" + m.kernel_reason : "");
  } else {
    var label = poolRowName(m);
    row.title = label === String(m.key) ? label : (label + "（" + String(m.key) + "）");
    row.onclick = function () { poolPickCurrent(String(m.key)); };
  }
  return row;
}
// 候选面板：**只在下拉打开时**渲染（StatShark 同款：搜索框 -> 弹出 -> 选定 -> 加入）。
// 常驻长列表已经去掉：104 条铺开会把左栏挤满，而用户 90% 的时间只用搜索。
function poolBuildRows() {
  var list = $("#poolcands");
  if (!list) { return; }
  list.textContent = "";
  poolEntries().forEach(function (m) { list.appendChild(poolMakeRow(m, false)); });
  poolUnsupported().forEach(function (m) { list.appendChild(poolMakeRow(m, true)); });
  poolShowCurrent();
}
// 候选面板的开关（StatShark 的下拉）：打开才显示，选完/点外面收起。
function poolMenuOpen(open) {
  var wrap = $("#poolwrap"), list = $("#poolcands");
  if (!wrap || !list) { return; }
  POOL.menu = (open === undefined) ? !POOL.menu : !!open;
  wrap.className = POOL.menu ? "pool-wrap open" : "pool-wrap";
  list.hidden = !POOL.menu;
  var none = $("#poolnone");
  if (none && !POOL.menu) { none.hidden = true; }
}

// 点候选 = **直接加入已选导弹**（StatShark 那种「选定即生效」），并收起候选面板。
// 不再需要「先选中、再点 ＋」两步：多一步就多一次误操作的机会。
function poolPickCurrent(key) {
  var k = String(key || "");
  if (!k) { return; }
  POOL.current = k;
  poolShowCurrent();
  poolAddCurrent();
}
function poolShowCurrent() {
  var btn = $("#pooladd");
  document.querySelectorAll("#poolcands .pool-row").forEach(function (row) {
    var k = String(row.getAttribute("data-key"));
    var on = (!!POOL.current && k === POOL.current);
    row.className = row.className.replace(/\s*\bon\b/, "") + (on ? " on" : "");
  });
  if (btn) { btn.disabled = !POOL.current; }
}
// ＋：把当前选中加入「已选导弹」，加完清空选中、收起面板、清空搜索框。
function poolAddCurrent() {
  var k = POOL.current;
  if (!k) { return; }
  if (POOL.sel.indexOf(k) >= 0) { poolStat(poolRowName(poolEntryOf(k)) + " 已经在已选导弹里了。"); }
  else { poolAdd(k); }
  POOL.current = null;
  poolShowCurrent();
  var s2 = $("#poolsearch");
  if (s2) { s2.value = ""; }
  poolFilter("");
  poolMenuOpen(false);
}

function poolEntryOf(key) {
  var hit = null;
  poolEntries().forEach(function (m) { if (String(m.key) === String(key)) { hit = m; } });
  return hit;
}
// 折叠 `-` / `_` / 空白：目录 key 是 `us_aim_120a` 这种名，用户会打 "aim-120"。
function poolFold(text) {
  return String(text || "").toLowerCase().replace(/[\s_-]+/g, "");
}
// 搜索：**键入即筛**；有关键词就展开候选面板（StatShark 的输入即弹出），空关键词只显示前若干条。
// 匹配顺序：名字从头命中 > 名字任意位置命中 > 其它字段命中 —— 用户打 "pl12" 要最先看到 PL-12。
function poolFilter(text) {
  var q = poolFold(text);
  var list = $("#poolcands");
  if (!list) { return; }
  var rows = [];
  document.querySelectorAll("#poolcands .pool-row").forEach(function (row) { rows.push(row); });
  var scored = [];
  var shown = 0;
  rows.forEach(function (row, idx) {
    var nmEl = row.querySelector(".nm");
    var nm = poolFold(nmEl ? nmEl.textContent : "");
    var hay = poolFold(String(row.getAttribute("data-key") || "") + " "
                       + (nmEl ? nmEl.textContent : "") + " " + (row.title || ""));
    var rank = -1;
    if (!q) { rank = 9; }
    else if (nm.indexOf(q) === 0) { rank = 0; }
    else if (nm.indexOf(q) > 0) { rank = 1; }
    else if (hay.indexOf(q) >= 0) { rank = 2; }
    row.hidden = (rank < 0);
    if (rank >= 0) { shown += 1; scored.push({row: row, rank: rank, idx: idx}); }
  });
  // 命中的按 rank 重排（稳定的第二键 = 原序），这样最相关的排最上面
  scored.sort(function (a, b) { return (a.rank - b.rank) || (a.idx - b.idx); });
  scored.forEach(function (it) { list.appendChild(it.row); });
  var none = $("#poolnone");
  if (none) { none.hidden = shown > 0; }
  if (q) { poolMenuOpen(true); }
  if (q) { poolStat(""); }
}

// 「已选导弹」：**左对齐一列**，每枚右侧一个红色 ✕（删除单枚 = `poolRemove`）；空列表给一行提示。
// 照 statshark 实测（2026-10-24 截图对比）：每条是**一整块 Material filled 卡片** ——
// 上面一行 11px 灰标签「已选导弹」，下面 16px 深色弹名，名字右侧一颗圆形 ⓘ，
// 卡片右缘外面**骑着一颗红色圆形 ✕**（删除单枚 = poolRemove）。基准弹那颗换成绿色左边框 +「基准」。
function poolPicked() {
  var box = $("#poolpicked");
  if (!box) { return; }
  box.textContent = "";
  var byKey = {};
  poolEntries().forEach(function (m) { byKey[String(m.key)] = m; });
  var base = poolStandard();
  if (!POOL.sel.length) {
    var none = document.createElement("span");
    none.className = "none";
    setText(none, "还没选，点上面 ＋ 添加。");
    box.appendChild(none);
    return;
  }
  POOL.sel.forEach(function (k) {
    var m = byKey[k];
    var pick = document.createElement("div");
    pick.className = "pick" + (k === base ? " base" : "");
    var card = document.createElement("div");
    card.className = "card";
    var tag = document.createElement("span");
    tag.className = "tag";
    setText(tag, "已选导弹");
    card.appendChild(tag);
    var line = document.createElement("div");
    line.className = "line";
    var nm = document.createElement("b");
    setText(nm, m ? poolRowName(m) : k);
    line.appendChild(nm);
    if (k === base) {
      var mark = document.createElement("span");
      mark.className = "base";
      setText(mark, "基准");
      line.appendChild(mark);
    }
    // ⓘ：与 statshark 同位置的小圆标（这里给的是目录里的出处/可算性，不弹窗）
    var info = document.createElement("span");
    info.className = "info";
    setText(info, "i");
    info.title = m ? (poolRowName(m) + "（" + String(m.key) + "）"
                     + (m.seeker ? "　导引头：" + String(m.seeker) : ""))
                   : String(k);
    line.appendChild(info);
    card.appendChild(line);
    pick.appendChild(card);
    var x = document.createElement("button");
    x.type = "button";
    x.className = "x";
    x.setAttribute("data-remove", k);
    x.title = "从已选导弹里去掉 " + (m ? poolRowName(m) : k);
    setText(x, "✕");
    x.onclick = function () { poolRemove(k); };
    pick.appendChild(x);
    box.appendChild(pick);
  });
}
function poolMark() {
  var want = {};
  POOL.sel.forEach(function (k) { want[k] = 1; });
  // 已在已选里的候选：淡一点（`in`）——它不是"当前选中"（`on`，那个由 poolShowCurrent 管）
  document.querySelectorAll("#poolcands .pool-row").forEach(function (row) {
    var k = String(row.getAttribute("data-key"));
    var has = row.className.indexOf("in") >= 0;
    if (!!want[k] && !has) { row.className += " in"; }
    if (!want[k] && has) { row.className = row.className.replace(/\s*\bin\b/, ""); }
  });
  // 用户 2026-10-24 口径：预设（仅主动弹）与「全选可算 / 清空」三个按钮全部删掉，
  // 计数那一行也一起收掉（它本来就挂在那一排上）。已选数量改由「已选导弹」小标题右边那枚角标显示。
  poolPicked();
  poolShowCurrent();
  poolSync();
  poolSyncBase();
  poolBaseOptions();
}
// ---- 基准弹（2026-10-23 用户口径：基准弹与它的绿标要回来）--------------------
// 目录里的 standard 是默认基准弹（DEFAULT_MISSILE）；用户可以在左栏换一枚，三张图一起跟着变。
// 渲染器的 style.base 就是这一枚：figs2d / fig3 据此把它画成 base_color（绿）+ 标注「基准」。
var STD_KEY = "missile-sim:standard";
function poolStandardDefault() {
  return String(((POOL.catalog || {}).standard) || "");
}
function poolStandard() {
  var known = {};
  poolEntries().forEach(function (m) { known[String(m.key)] = 1; });
  if (POOL.standard && known[POOL.standard]) { return POOL.standard; }
  var d = poolStandardDefault();
  return known[d] ? d : "";
}
function poolSetStandard(key, user) {
  POOL.standard = String(key || "");
  if (user) { try { localStorage.setItem(STD_KEY, POOL.standard); } catch (e) {} }
  poolSyncBase();
  poolPicked();
  if (APPBACKEND.invalidate) { APPBACKEND.invalidate("基准弹变了"); }
}
function poolSyncBase() {
  var key = poolStandard();
  ["plane", "bg"].forEach(function (k) {
    var v = POOL.views[k];
    if (v && typeof v.setBase === "function") { try { v.setBase(key); } catch (e) {} }
  });
  var v3 = POOL.views.fig3;
  if (v3 && typeof v3.setBase === "function") { try { v3.setBase(key); } catch (e) {} }
}
// 基准弹下拉：选项 = 已选导弹（基准弹必须在池里，否则它根本不会画出来）。
function poolBaseOptions() {
  var sel = $('#poolbase');
  if (!sel) { return; }
  var cur = poolStandard();
  var byKey = {};
  poolEntries().forEach(function (m) { byKey[String(m.key)] = m; });
  sel.textContent = '';
  POOL.sel.forEach(function (k) {
    var o = document.createElement('option');
    o.value = String(k);
    setText(o, byKey[k] ? poolRowName(byKey[k]) : String(k));
    if (String(k) === cur) { o.selected = true; }
    sel.appendChild(o);
  });
  if (!POOL.sel.length) {
    var o2 = document.createElement('option');
    o2.value = '';
    setText(o2, '先选导弹');
    sel.appendChild(o2);
  }
  sel.value = cur;
}

// 唯一的"改选择"入口：存档 → 同步四处状态 → 交给三张图。
function poolSet(keys, user) {
  var known = {};
  poolEntries().forEach(function (m) { known[String(m.key)] = 1; });
  POOL.sel = (keys || []).map(String).filter(function (k) { return known[k]; });
  if (user) { poolHideRestored(); }     // 用户一动手（加/删/预设/全选/清空）⇒ 那条提示立刻收掉
  if (user) { poolSave(POOL.sel); }
  poolMark();
  if (APPBACKEND.invalidate) { APPBACKEND.invalidate("已选导弹变了"); }   // 已画的层是旧清单的 ⇒ 收掉
}
function poolRemove(key) {
  poolSet(POOL.sel.filter(function (k) { return k !== String(key); }), true);
}
function poolAdd(key) {
  var want = POOL.sel.slice();
  if (want.indexOf(String(key)) < 0) { want.push(String(key)); }
  poolSet(want, true);
}

// ---------------------------------------------------------------- 三张图的挂载

// 图注：文本来自 `./notes.json`（单一出处）。壳只负责摆位置、不写文案。
function notesFor(kind) {
  var n = POOL.notes || {};
  var title = String(n.title || "");
  var lines = (kind === "bg" ? n.fig2 : n.fig1) || [];
  var out = [];
  if (title) { out.push(title); }
  (lines || []).forEach(function (t) { out.push(String(t)); });
  return out;
}
function notesInto(kind) {
  var isBg = (kind === "bg");
  var ul = $(isBg ? "#fig2notes" : "#fig1notes");
  var sum = $(isBg ? "#fig2notestitle" : "#fig1notestitle");
  var n = POOL.notes || {};
  if (sum) { setText(sum, n.title || "图注"); }
  if (!ul) { return; }
  ul.textContent = "";
  var lines = (isBg ? n.fig2 : n.fig1) || [];
  if (!lines.length) {
    var li = document.createElement("li");
    setText(li, (POOL.notes === null) ? "图注读不到（notes.json 不在同目录）。" : "这一版没带图注文本。");
    ul.appendChild(li);
    return;
  }
  lines.forEach(function (t) {
    var li = document.createElement("li");
    setText(li, t);
    ul.appendChild(li);
  });
}
function poolHostList() {
  return [{kind: "plane", box: $("#fig1box"), host: $("#fig1host")},
          {kind: "bg", box: $("#fig2box"), host: $("#fig2host")}];
}
function poolMount() {
  var F = window.FIGS2D;
  var bad = [];
  if (!F || typeof F.mount !== "function") {
    return ["画平面图的脚本（figs2d.js）没加载"];
  }
  poolHostList().forEach(function (h) {
    if (!h.host || !h.box) { return; }
    try {
      POOL.views[h.kind] = F.mount(h.host, {kind: h.kind, catalog: POOL.catalog, notes: notesFor(h.kind), base: poolStandard()});
      var st = h.box.querySelector("img.static");
      if (st) { st.hidden = true; }         // 有实时形态了，静态回落那份让位（元素留着，不删）
    } catch (e) {
      POOL.views[h.kind] = null;
      bad.push(h.kind + "：" + ((e && e.message) || e));
    }
  });
  return bad;
}
// 图3：同一套选择喂给三维层。接口是冻结的 `mount(host, {catalog, style})`。
function poolMount3d() {
  var host = $("#fig3host"), fb = $("#fig3fallback");
  var G = window.FIG3STATIC;
  if (!host) { return "这一版没有图3 的宿主容器"; }
  if (!G || typeof G.mount !== "function") {
    if (fb) { fb.hidden = false; }
    return "fig3.js 里没有 FIG3STATIC（卡片里留了一行说明）";
  }
  try {
    POOL.views.fig3 = G.mount(host, {catalog: POOL.catalog, style: (POOL.catalog || {}).style, base: poolStandard()});
    if (fb) { fb.hidden = true; }     // 三维视图起来了 ⇒ 那行说明让位（元素留着，不删）
    return null;
  } catch (e) {
    POOL.views.fig3 = null;
    if (fb) { fb.hidden = false; }
    return "图3 的三维视图没起来：" + ((e && e.message) || e);
  }
}
// 选择变了 ⇒ 一次性同步给三张图（静态层只认 key）。
function poolSync() {
  var keys = POOL.sel.slice();
  ["plane", "bg", "fig3"].forEach(function (k) {
    var v = POOL.views[k];
    if (v && typeof v.setSelection === "function") {
      try { v.setSelection(keys); } catch (e) {}
    }
  });
  // 机动性能三块：同一套选择的另一个消费者（切到那页时才重画，不白刷）
  if (typeof PAGE !== "undefined" && PAGE.cur === "maneuver" && typeof manRender === "function") {
    try { manRender(); } catch (e) {}
  }
  // 它依赖"当前基准弹 + 左栏工况 + 当前轴域"，所以选择一变就得重画一次。
}

// ---------------------------------------------------------------- 目录/图注 → 页面

// 目录/图注的两条来路：
//   ① **脚本标签载入的全局**（`./catalog.js` / `./notes.js`，由组装方生成）—— `file://` 双击打开时
//      浏览器按跨源把 `fetch()` 本地文件拦掉，**只有这条路能走**；
//   ② `fetch("./catalog.json")` / `fetch("./notes.json")` —— 托管环境可能只发 JSON，或想省一个请求时走这条。
// 先看全局；缺哪一半才为那一半发一次 fetch；两条都没拿到才回落到静态图 + 一行提示（不静默白屏）。
/* 本文件是 lite 档（纯静态站）的产物：源码里 `#region-net` 那段已被构建期剥除（见 src/missile_sim/sitebuild.py 的 PROFILES.region_strip）。 */
function poolLoadData() {
  var cat = window.__CATALOG__ || null;
  var notes = window.__NOTES__ || null;
  var catReq = Promise.resolve(cat);          // 纯静态站：零网络请求，只认构建期全局
  var notesReq = Promise.resolve(notes);      // 同上（数据在 catalog.js / notes.js 里）
  return Promise.all([catReq, notesReq]);
}
function poolBoot() {
  // 左栏的接线：搜索框 + 右侧 ＋（预设/全选/清空 2026-10-24 按用户口径删掉了）
  if ($("#pooladd")) { $("#pooladd").onclick = poolAddCurrent; }
  if ($("#poolsearch")) { $("#poolsearch").oninput = function () { poolFilter(this.value); }; }
  // 候选面板的开关（2026-10-23）：聚焦即展开（StatShark 输入即弹出），Esc / 点外面收起。
  if ($("#poolsearch")) {
    $("#poolsearch").onfocus = function () { poolMenuOpen(true); poolFilter(this.value); };
    $("#poolsearch").onkeydown = function (e) {
      if (e && e.key === "Escape") { poolMenuOpen(false); if (e.preventDefault) { e.preventDefault(); } }
    };
  }
  if ($("#pooltoggle")) {
    $("#pooltoggle").onclick = function () { poolMenuOpen(); poolFilter($("#poolsearch") ? $("#poolsearch").value : ""); };
  }
  if (typeof document !== "undefined" && document.addEventListener) {
    document.addEventListener("click", function (e) {
      var wrap = $("#poolwrap");
      if (!wrap || !POOL.menu) { return; }
      var t = e && e.target;
      while (t) { if (t === wrap) { return; } t = t.parentNode; }
      poolMenuOpen(false);
    });
  }

  poolLoadData().then(function (got) {
    var cat = got[0], notes = got[1];
    POOL.notes = notes;
    notesInto("plane");
    notesInto("bg");
    if (!cat || cat.ok === false) {
      // 目录拿不到：整页回落到 HTML 里那份静态图，只报一行；**不去任何服务器找数据**
      msg("目录读不到（`catalog.js` 的全局与 `./catalog.json` 都没有）—— 页面回落到静态图；"
          + "双击 `file://` 打开时请用脚本载入的数据（`./catalog.js`），或起个本地 http 服务。", "err");
      poolStat("目录不可用 —— 把 catalog.js / notes.js（或 catalog.json / notes.json）"
               + "与 figures/ 放在页面同一个目录下。");
      return;
    }
    POOL.catalog = cat;
    poolBuildRows();
    var bad2d = poolMount();
    var bad3 = poolMount3d();
    var saved = poolStored();
    try { POOL.standard = localStorage.getItem(STD_KEY) || ''; } catch (e) { POOL.standard = ''; }
    // 用户 2026-10-24 口径：**首次打开时是 0 弹**（不再预选 11 弹）；存过什么就恢复什么。
    poolSet(saved === null ? [] : saved, false);
    if ($('#poolbase')) {
      $('#poolbase').onchange = function () { poolSetStandard(this.value, true); };
    }
    // 提示行只在这一下亮/不亮，之后由用户操作决定（本次会话不再重算）
    poolRestoredOnce();
    var hints = [];
    if (bad2d.length) { hints.push("图1/图2 的实时形态没装上（" + bad2d.join("；") + "）—— 卡片上是静态图"); }
    if (bad3) { hints.push("图3 的三维层还没加载（" + bad3 + "）—— 图1/图2 不受影响"); }
    poolStat(hints.join("；"));
    // datamine 现拉 + 当场推导（用户 2026-11-26）：首次要许可，同意了才发请求。
    // 放在 pageBoot() 之前 —— 机动性能页读的就是目录里的坐标，现拉值要先并回去。
    deBoot(cat);
    // 机动性能页签：目录到位再挂（渲染器要读已选弹池）
    pageBoot();
  }).catch(function (e) {
    msg("读目录时出错：" + ((e && e.message) || e), "err");
  });
}
poolBoot();

// ============================================================================ 外接后端（可选 · 构建期注入）
// 机制（Lead 2026-10-05 定稿）：`sitebuild.build_static_app()` **只在配置了后端时**生成一份
// 一份构建期生成的后端配置文件（`window.<后端配置全局> = {api_base, enabled}`）并在 index.html 里以**相对路径**引入；
// **没配置就完全不引用** ⇒ 下面这一节整段不执行：不建 DOM、不发请求，页面与今天逐字节等价。
// 纪律：URL 只许由那份配置里的 `api_base` 在**运行时**拼；本文件不出现同源后端路径、不出现硬编码域名。
var APPBACKEND = { configured: false, apiBase: "" };

/* 本文件是 lite 档（纯静态站）的产物：源码里 `#region-backend` 那段已被构建期剥除（见 src/missile_sim/sitebuild.py 的 PROFILES.region_strip）。 */

// ============================================================================ 只读档位的降级层
// 口径（用户 2026-11-26）：静态站是**只读版本** —— 三张平面图、机动性能页完整可用；
// 等时线、等时面、任意工况轨迹都算不了。**算不了就必须说清楚**，不许让「点一下没反应」
// 蒙混过去（那种沉默会被读成"页面坏了"）。
//
// 触发条件全部来自**构建期**：index.html 的 `<html data-mode="lite">`（sitebuild.PROFILES 写的）。
// 运行期不探测 —— 探测"后端在不在"必然发一次请求，静态站要零请求。
//
// ⚠ 为什么不做成"先藏后显"：`backendBoot()` 在**没有**后端配置文件时整段不执行，
//   于是静态页上没有任何东西告诉用户"轨迹得用本地版"。这一节补的就是那块。
var LITEMODE = (function liteModeBoot() {
  var html = null;
  try { html = (typeof document !== "undefined") ? document.documentElement : null; } catch (e) { html = null; }
  var mode = "";
  try { mode = String((html && html.getAttribute) ? (html.getAttribute("data-mode") || "") : ""); } catch (e) { mode = ""; }
  if (mode !== "lite") { return { lite: false, note: function () { return ""; } }; }

  // 三样算不了的东西，**并列**说清楚（缺的是这三样，不是"什么都缺"）。
  var NEED = "等时线、等时面与任意工况轨迹都需要本地版（完整版）现算";
  var HOW = "本页是只读版本，不含求解器：三张平面图与「机动性能」页的数值都在浏览器本地算，完整可用；"
            + NEED + "。";

  function $(sel) { return (typeof document !== "undefined" && document.querySelector) ? document.querySelector(sel) : null; }
  function text(id, s) { var el = $("#" + id); if (el) { el.textContent = s; } }

  // ① 顶栏状态：静态站不会"连上"任何东西，这里只说清它是什么。
  text("tierpill", "纯静态");
  text("viewhint", "纯本地渲染 · 零后端");

  // ② 沙盒卡整块摘掉：它是一个"算轨迹"的入口，静态站上永远算不出来
  //    （`#sandbox` 在页面里本来就是 hidden，这里连壳带内容一起移除，免得留个空卡片）。
  var card = $("#sandbox");
  if (card && card.parentNode) { card.parentNode.removeChild(card); }

  // ③ 图1/图2/图3 的"静态 · 标称点"照留（那是准确描述），但抬头要写明这一版缺什么。
  var sub = $("#viewsub");
  if (sub) {
    sub.textContent = "11 枚主动弹的标称能力对比：左栏选定导弹，右侧三张平面图与「机动性能」页立即跟着变；"
                     + "全部数值在浏览器本地渲染，零后端。" + NEED + "。";
  }

  // ④ 一句话提示条：插在展示区标题之下（静态站上 `backendBoot()` 没跑，那里是空的）。
  var bar = document.createElement("div");
  bar.className = "lite-notice";
  bar.id = "litenotice";
  bar.textContent = HOW;
  var head = $("#workbench");
  var host = $("body");
  if (head && head.parentNode) { head.parentNode.insertBefore(bar, head.nextSibling); }
  else if (host) { host.insertBefore(bar, host.firstChild); }

  if (typeof window !== "undefined") { window.LITEMODE = { lite: true }; }
  return {
    lite: true,
    note: function () { return HOW; },
    // 任何"本该发起计算"的地方都调它：返回 false = 这一版算不了，并且**已经把话说出去了**。
    refuse: function (what) {
      var s = (what ? (what + "：") : "") + NEED;
      var el = $("#litenotice");
      if (el) { el.textContent = s; }
      try { if (typeof console !== "undefined" && console.info) { console.info(s); } } catch (e) {}
      return false;
    },
  };
})();

// ============================================================================ Datamine 现拉 + 当场推导
// 口径（用户 2026-11-26）：
//   「我们不能分发（游戏数据），应在页面打开时检测用户有无同意，若有则静默直接拉，
//     无则弹窗说明并请求许可。」
//
// 分工：拉取 / 解析 / 推导全在 derive.js；本节只做**壳**的三件事：同意门、弹窗、把结果并回目录。
//
// ⚠ 2026-12-04 用户口径「立刻启用链接」：lite 产物**也**保留真实的现拉实现
//   （sitebuild 只剥 app.js 自己那处 fetch 兜底，不再剥 derive.js）—— 但**必须先过同意门**：
//   没点过同意 ⇒ 一个请求都不发（判据 test_backend_injection 钉着这一条）。
//   derive.js 的两个桩仍在（返回 net:false），那是"这一档没有联网实现"的如实回答；
//   壳靠 `net === false` 区分它，**不能**靠 `!res.ok` 猜（"不联网"与"拉失败"都是 ok:false）。
var DERIVEPOOL = { state: "idle", rows: null, errors: null };

function deCandidates() {
  // 候选清单由组装期注入（configs/aam_candidates.json → window.__AAMCANDIDATES__）。
  // 没有它 = 这一版没打进候选清单 ⇒ 没有现拉能力，不是错误，什么都不做、也不弹窗。
  var c = (typeof window !== "undefined") ? window.__AAMCANDIDATES__ : null;
  return (c && c.candidates && c.candidates.length) ? c : null;
}

function deSimpleText(tag, cls, text) {
  var el = document.createElement(tag);
  if (cls) { el.className = cls; }
  el.textContent = text;
  return el;
}

/** 许可弹窗：说明三件事，给「允许 / 拒绝」。不自动关闭（这是用户的决定）。 */
function deAskConsent(cands, onDecide) {
  var D = window.DERIVE;
  var wrap = deSimpleText("div", "de-modal");
  var card = deSimpleText("div", "de-card");
  card.appendChild(deSimpleText("h3", "de-title", "需要从第三方站点拉取导弹数据"));
  var lines = D.consent.text({ count: cands.candidates.length });
  lines.forEach(function (t) { card.appendChild(deSimpleText("p", "de-line", t)); });
  var row = deSimpleText("div", "de-actions");
  var yes = deSimpleText("button", "de-yes", "允许并继续");
  yes.type = "button";
  var no = deSimpleText("button", "de-no", "不用了");
  no.type = "button";
  yes.onclick = function () {
    D.consent.grant();
    if (wrap.parentNode) { wrap.parentNode.removeChild(wrap); }
    onDecide(true);
  };
  no.onclick = function () {
    if (wrap.parentNode) { wrap.parentNode.removeChild(wrap); }
    onDecide(false);
  };
  row.appendChild(yes);
  row.appendChild(no);
  card.appendChild(row);
  wrap.appendChild(card);
  document.body.appendChild(wrap);
  return wrap;
}

/** 把现拉推导出来的坐标并回目录（**只加不删**；同一枚弹以现拉值为准）。 */
function deApply(catalog, pool) {
  var byNative = {};
  (pool.rows || []).forEach(function (r) { byNative[String(r.native)] = r; });
  var out = {};
  Object.keys(catalog || {}).forEach(function (k) { out[k] = catalog[k]; });
  var seen = {};
  out.missiles = (catalog.missiles || []).map(function (m) {
    seen[String(m.native)] = true;
    var hit = byNative[String(m.native)];
    if (!hit) { return m; }
    var copy = {};
    Object.keys(m).forEach(function (k) { copy[k] = m[k]; });
    copy.dv = hit.dv; copy.bc = hit.bc; copy.beta = hit.beta;
    copy.gamma = hit.gamma; copy.ginv = hit.ginv;
    copy.derived = true;
    return copy;
  });
  /* 上游新弹（2.62 起会不断冒出来）：目录里没有的，**现拉算出来的就补一行**。
     不补的话「AAM 默认放行」算完了却看不见、也选不了 —— 那正是白名单时代的同一个毛病。
     这些行只活在本页内存里（不写回 catalog.js），in_pool11=false，孪生标记为空。 */
  var added = 0;
  Object.keys(byNative).forEach(function (native) {
    if (seen[native]) { return; }
    var r = byNative[native];
    var name = String(r.key || native);
    out.missiles.push({
      key: name, native: native, label: name, full_name: name,
      seeker: r.seeker || null, in_pool11: false, duplicate_of: null,
      default_hidden: false, derived: true,
      dv: r.dv, bc: r.bc, beta: r.beta, gamma: r.gamma, ginv: r.ginv,
    });
    added += 1;
  });
  if (added) {
    out.missiles.sort(function (a, b) {
      return String(a.label || a.key).localeCompare(String(b.label || b.key), "zh");
    });
  }
  out.derived_added = added;
  return out;
}

function deStatus(text, bad) {
  var el = $("#derivever");
  if (!el) { return; }
  el.textContent = text || "";
  el.className = "derive-ver" + (bad ? " derive-ver-bad" : "");
  el.hidden = !text;
}

/** 现拉一趟并按结果重画；失败**如实说**，不静默退回旧值。 */
function deRun(cands, catalog) {
  var D = window.DERIVE;
  DERIVEPOOL.state = "loading";
  deStatus("正在从 datamine 拉取 " + cands.candidates.length + " 枚导弹的数据…", false);
  return D.loadPool(cands, {}).then(function (res) {
    DERIVEPOOL.rows = res.rows;
    DERIVEPOOL.errors = res.errors;
    if (res.net === false) {
      // 这一档没有联网实现（桩返回 net:false）：不是失败，是设计 —— 如实说一句就走。
      // ⚠ 必须严格相等：真实现的 net 是 true，而"忘了带 net 字段"的第三态绝不能被读成"不联网"。
      DERIVEPOOL.state = "offline";
      deStatus("本页为纯静态版：不联网，坐标取自随页发布的构建期数据。", false);
      return false;
    }
    if (!res.ok) {
      DERIVEPOOL.state = "failed";
      var why = (res.errors && res.errors.length) ? res.errors[0].reason : "未知原因";
      deStatus("现拉失败：" + why + "（三张图仍显示构建期数值）", true);
      return false;
    }
    DERIVEPOOL.state = "ok";
    var merged = deApply(catalog, res);
    POOL.catalog = merged;
    poolBuildRows();
    poolMount();
    poolMount3d();
    poolSet(POOL.sel, false);
    var bad = (res.errors || []).length;
    var added = merged.derived_added || 0;
    deStatus(D.versionLine({ source: "datamine 现拉" }) +
             " · 已按现拉值重算 " + res.rows.length + " 枚" +
             (added ? ("（其中 " + added + " 枚构建期目录里没有，已加入弹池）") : "") +
             (bad ? ("（" + bad + " 枚拉取失败，保持构建期值）") : ""), false);
    return true;
  }).catch(function (e) {
    DERIVEPOOL.state = "failed";
    deStatus("现拉出错：" + ((e && e.message) || e), true);
    return false;
  });
}

function deBoot(catalog) {
  var D = (typeof window !== "undefined") ? window.DERIVE : null;
  var cands = deCandidates();
  if (!D || !cands) { return; }                 // 没有能力：不提示、不请求
  // 纯静态站（lite）也能现拉 —— 但**必须用户点过同意**才发请求（用户 2026-12-04 口径：
  // 「立刻启用」，同时保留「仓库不放 blk、只引用上游」这条红线）。
  //
  // 三态，别混：
  //   · 没同意 ⇒ **一个请求都不发**（零网络这条对"没人点过的页面"仍然成立，判据也钉它）；
  //   · 同意了 ⇒ 现拉并逐枚标 `derived`，页面显示「已按 datamine 现拉值重算 N 枚」；
  //   · 拉不到 ⇒ 如实报错，坐标仍用随页发布的构建值（不白屏、不假装）。
  //
  // ⚠ 所以 `region_strip` 的 `net` 那一项对 `derive.js` **已经撤掉**（见 sitebuild.PROFILES）：
  //   真实现在 lite 产物里也在，只是被这道同意门挡着。`test_lite_release_issues_zero_network_requests`
  //   现在改成「有 `fetch(` 必须只在 derive.js 里、且被 consent 门控住」——见该用例。
  if (D.consent.granted()) { deRun(cands, catalog); return; }
  deAskConsent(cands, function (yes) {
    if (yes) { deRun(cands, catalog); }
    else {
      // 用户拒绝：**如实说不可用**，不许假装还能算。
      deStatus("未获得许可：本页不拉取任何第三方数据，坐标只显示随页发布的构建期数值。", true);
    }
  });
}

// ============================================================================ 页签 + 机动性能（用户 2026-11-25）
// 口径：左栏（对比弹池）**一个字不动**，右栏在「远射性能 / 机动性能」之间切换。
// 机动性能的三块图由两个渲染器画（maneuver2d.js / maneuver3d.js），数据来自构建期注入的
// window.__MANEUVER__（= results/maneuver_envelope.json，见 docs/MANEUVER-ENVELOPE.md §4）。
// 本段只做三件事：切页签、把弹池选择喂给渲染器、在缺数据时给一行中文说明。
var PAGE = {cur: "range"};
var MAN = {data: null, alt: null, tried: false};

function manData() {
  if (MAN.data) { return MAN.data; }
  var d = (typeof window !== "undefined") ? window.__MANEUVER__ : null;
  if (d && d.missiles && d.missiles.length) { MAN.data = d; }
  return MAN.data;
}

function manAltList() {
  var d = manData();
  var out = [];
  ((d && d.track_alt_m) || []).forEach(function (a) {
    var v = +a;
    if (isFinite(v) && v > 0) { out.push(v); }
  });
  return out;
}

// 左栏的发射高度 → 最近的一档 track_alt（轨迹是解算出来的，**不插值**）。
function manNearestAlt(altM) {
  var list = manAltList();
  if (!list.length) { return null; }
  var want = +altM;
  if (!isFinite(want)) { return list[0]; }
  var best = list[0], gap = Math.abs(list[0] - want);
  list.forEach(function (a) {
    var g = Math.abs(a - want);
    if (g < gap) { best = a; gap = g; }
  });
  return best;
}

function manLaunchAlt() {
  var sp = $("#sp-alt");
  var alta = sp ? +sp.value : NaN;
  return (isFinite(alta) && alta > 0) ? alta : 10000.0;
}

// 左栏的发射高度与发射速度（页面上是公里/小时）→ 沙盒的环境参数。
// ⚠ 用户 2026-11-25 口径：环境参数**就取左栏输入**，不再是 3 个固定档位。
// 轨迹在构建期按 (高度, 初速) 网格预算好，前端按实际值双线性插值。
function manLaunchAlt() {
  var sp = $("#sp-alt");
  var v = sp ? +sp.value : NaN;
  return (isFinite(v) && v > 0) ? v : 10000.0;
}

function manLaunchSpeed() {
  var sp = $("#sp-vm0");
  var v = sp ? +sp.value : NaN;
  if (!isFinite(v) || v <= 0) { return MAN_SPEED_DEFAULT; }
  return v / 3.6;                      // 页面上是 km/h，内核吃 m/s
}

var MAN_SPEED_DEFAULT = 300.0;

function manEnvText() {
  var a = manLaunchAlt(), v = manLaunchSpeed();
  var grid = manData() || {};
  var alts = (grid.track_alt_m || []), spds = (grid.track_speed_ms || []);
  var clamped = [];
  if (alts.length && (a < alts[0] - 1e-9 || a > alts[alts.length - 1] + 1e-9)) {
    clamped.push("\u9ad8\u5ea6");
  }
  if (spds.length && (v < spds[0] - 1e-9 || v > spds[spds.length - 1] + 1e-9)) {
    clamped.push("\u521d\u901f");
  }
  var text = (a / 1000).toFixed(2).replace(/\.?0+$/, "") + " km · " +
             v.toFixed(0) + " m/s（" + Math.round(v * 3.6) + " km/h）";
  if (clamped.length) {
    text += "（" + clamped.join("、") + "超出预算范围，按边界取）";
  }
  return text;
}

function manSyncEnv() {
  var tag = $("#man3env");
  if (tag) { setText(tag, manEnvText()); }
  // 图1/图2 的参考点同样取左栏（高度 + 初速 → 动压），与沙盒共用一份输入。
  var t1 = $("#man1env");
  if (t1) {
    var grid = manData() || {};
    var ref = grid.reference || {};
    var a = manLaunchAlt(), v = manLaunchSpeed();
    var qkpa = null;
    if (isFinite(+ref.rho) && +ref.rho > 0) {
      // 用构建期那个 ρ 把当前初速换算成动压（与图1 的参考线同一口径）
      qkpa = 0.5 * (+ref.rho) * v * v / 1000.0;
    }
    var txt = (a / 1000).toFixed(2).replace(/\.?0+$/, "") + " km · " +
              v.toFixed(0) + " m/s";
    if (qkpa !== null) { txt += " · q≈" + qkpa.toFixed(1) + " kPa"; }
    setText(t1, txt);
  }
  var t2 = $("#man2env");
  if (t2) { setText(t2, manEnvText()); }
}

function manNote(ul, lines) {
  if (!ul) { return; }
  ul.textContent = "";
  (lines || []).forEach(function (t) {
    var li = document.createElement("li");
    setText(li, String(t));
    ul.appendChild(li);
  });
}

function manState(id, text) {
  var el = $("#" + id);
  if (el) { setText(el, String(text)); }
}

function manNotes(d, keys) {
  var qs = (d && d.q_kpa) || [];
  var span = qs.length ? (qs[0] + " ~ " + qs[qs.length - 1] + " kPa") : "—";
  var trackKeys = {};
  ((d && d.tracks) || []).forEach(function (t) { trackKeys[String(t.key)] = 1; });
  var missing = keys.filter(function (k) { return !trackKeys[String(k)]; });
  manNote($("#man1notes"), [
    "横轴动压 q（" + span + "），纵轴最大可用过载 n_max（G）。",
    "实线 = 燃尽质量、虚线 = 发射质量；同一枚弹的两种质量之间填成浅带。",
    "低动压段由气动限（曲线随 q 线性上升），越过拐点后由过载指令 reqAccelMax 封顶走平。",
    "n_max = min(reqAccelMax, q·SL·CyMaxAoA/(m·g0))，SL 与 CyMaxAoA 取自内核 Body。"
  ]);
  manNote($("#man2notes"), [
    "由 q = ½ρ(h)v² 反解：同一条动压下，高度越高需要越大的真空速。",
    "左图纵轴真空速、右图纵轴马赫数；两条曲线是同一组 (高度, 速度) 的两种标注，不是两套计算。",
    "ρ(h) 与声速 a(h) 全部取自内核 _atmosphere()。"
  ]);
  var d3 = manData() || {};
  var alts = (d3.track_alt_m || []), spds = (d3.track_speed_ms || []);
  manNote($("#man3notes"), [
    "俯视图：x 向右、z 向上；只画向左转的那一半（向右转与它严格对称，画上去只会把图拉宽一倍）。",
    "过载指令始终给到 reqAccelMax，但低动压时气动不够 —— 想拉也拉不出来，轨迹就是这么被物理约束出来的。",
    "这是带发动机的真实发射：推力、质量、阻力随时间变化，从载机初速起飞。不含自动高抛（弹一离架就进满过载转弯）。",
    "环境参数取左栏的发射高度与发射速度；轨迹在构建期按网格解算，这里双线性插值（实测残差 ≤ 约 1% 半径）。",
    "缩放只在框线内响应：鼠标在图框里滚轮才缩放（以图心为锚），双击复位；也可用右上角 − / ＋ / ⟲。",
    "框线外滚轮照常滚页面 —— 这条是 2026-12-04 用户口径改的（以前绑整块卡片，误触太容易）。",
    "比例只有一个，所以放大后圆还是圆。",
    missing.length ? ("这些型号没有预计算轨迹（沙盒只跑默认 11 弹池）：" + missing.join("、"))
      : ("网格：高度 " + (alts.length ? (alts[0] / 1000) + "–" + (alts[alts.length - 1] / 1000) + " km" : "—") +
         "、初速 " + (spds.length ? spds[0] + "–" + spds[spds.length - 1] + " m/s" : "—") +
         "；超出按边界取。")
  ]);
}

function manRender() {
  var d = manData();
  var keys = (typeof POOL !== "undefined" && POOL.sel) ? POOL.sel.slice() : [];
  var baseKey = (typeof poolStandard === "function") ? poolStandard() : "";
  if (!d) {
    manState("man1state", "没有数据");
    manState("man2state", "没有数据");
    manState("man3state", "没有数据");
    manNote($("#man1notes"), ["没有读到 maneuver.js（机动性能的数据脚本）。",
      "构建期会把它和 catalog.js 一起生成；本地直接打开时它必须与 index.html 同目录。"]);
    return;
  }
  if (!keys.length) {
    manState("man1state", "先选导弹");
    manState("man2state", "先选导弹");
    manState("man3state", "先选导弹");
    manNote($("#man1notes"), ["左栏「已选导弹」还是空的 —— 选几枚，这里立刻出图（与两张平面图共用选择）。"]);
    manNote($("#man2notes"), ["同上：动压只由高度与速度决定，与选了哪几枚无关。"]);
    manNote($("#man3notes"), ["同上：沙盒按已选导弹画左右两条轨迹。"]);
    return;
  }
  var M2 = window.MANEUVER2D, M3 = window.MANEUVER3D;
  var bad = [];
  try {
    if (M2 && typeof M2.renderEnvelope === "function") {
      M2.renderEnvelope($("#man1host"), d, keys, baseKey);
      manState("man1state", "已渲染 " + keys.length + " 枚");
    } else { bad.push("maneuver2d.js 没加载（图1 画不出来）"); }
  } catch (e) { bad.push("图1：" + ((e && e.message) || e)); }
  try {
    if (M2 && typeof M2.renderQAxis === "function") {
      M2.renderQAxis($("#man2host"), d, keys, baseKey);
      manState("man2state", "已渲染");
    } else { bad.push("maneuver2d.js 没加载（图2 画不出来）"); }
  } catch (e) { bad.push("图2：" + ((e && e.message) || e)); }
  try {
    if (M3 && typeof M3.render === "function") {
      M3.render($("#man3host"), d, keys, baseKey, manLaunchAlt(), manLaunchSpeed());
      manState("man3state", "已渲染 " + keys.length + " 枚");
      manSyncEnv();
    } else { bad.push("maneuver3d.js 没加载（图3 画不出来）"); }
  } catch (e) { bad.push("图3：" + ((e && e.message) || e)); }
  manNotes(d, keys);
  if (bad.length) { msg(bad.join("；"), "err"); }
}

function setPage(name) {
  var want = (name === "maneuver") ? "maneuver" : "range";
  PAGE.cur = want;
  ["range", "maneuver"].forEach(function (n) {
    var pane = $("#page-" + n), tab = $("#tab-" + n);
    if (pane) { pane.hidden = (n !== want); }
    if (tab) {
      if (n === want) { tab.classList.add("on"); } else { tab.classList.remove("on"); }
      tab.setAttribute("aria-selected", (n === want) ? "true" : "false");
    }
  });
  if (want === "maneuver") { manRender(); }
}

// ------------------------------------------------------- 图面导出（2026-12-04）
// 每张**对比图**的右上角两个半透明小按钮：复制 PNG 到剪贴板 / 下载 PNG。
// ⚠ 范围（用户口径）：图1、图2、图3 与机动性能三块；飞行轨迹沙盒（#sandbox）**不挂**
//   —— 它不是一个已经画好的对比图。
// 三条实现纪律：
//   ① 零网络、零第三方：SVG 序列化与 canvas 取像素全在本地完成；
//   ② 矢量图走 SVG → canvas（外部 CSS 在 <img> 里不生效，所以把样式表内联进去）；
//      三维图走 WebGL canvas + DOM 标签层的**合成**（标签根本不在画布里）；
//   ③ PNG 一律 2 倍像素，贴进文档里不糊。

var FIGTOOLS = [
  { box: "#fig1box", kind: "svg", file: "fig1.png", name: "图1 ΔV-β 能力平面" },
  { box: "#fig2box", kind: "svg", file: "fig2.png", name: "图2 β-ginv 能力平面" },
  { box: "#fig3box", kind: "3d",  file: "fig3.png", name: "图3 ΔV-β-ginv 三维能力空间" },
  { box: "#man1box", kind: "svg", file: "man1.png", name: "机动过载包线" },
  { box: "#man2box", kind: "svg", file: "man2.png", name: "动压对应的（真空速, 马赫数）" },
  { box: "#man3box", kind: "svg", file: "man3.png", name: "最大过载转弯轨迹" }
];

/** 页面里所有可读的 CSS 规则拼成一段文本（跨源样式表读不到就跳过）。
 *  为什么要它：SVG 一旦丢进 <img> 就是独立文档，外部 <link> 的 CSS 不会跟过去；
 *  不内联的话导出的图会**丢掉所有类名样式**（等 n* 虚线、标签字体全没了）。 */
function figCssText() {
  var out = [];
  var sheets = document.styleSheets || [];
  for (var i = 0; i < sheets.length; i++) {
    var rules = null;
    try { rules = sheets[i].cssRules; } catch (e) { continue; }
    if (!rules) { continue; }
    for (var j = 0; j < rules.length; j++) { out.push(rules[j].cssText); }
  }
  return out.join("\n");
}

/** 卡片底色（CSS 变量 --card）：导出的 PNG 不能是透明底，否则贴到深色文档里就糊成一片。 */
function figCardColor() {
  var v = "";
  try {
    v = window.getComputedStyle(document.documentElement).getPropertyValue("--card") || "";
  } catch (e) { v = ""; }
  return v && v.trim() ? v.trim() : "white";
}

function figCanvasBlob(cv) {
  return new Promise(function (resolve, reject) {
    if (!cv || !cv.toBlob) { reject(new Error("这个浏览器不支持 canvas.toBlob")); return; }
    cv.toBlob(function (b) {
      if (b) { resolve(b); } else { reject(new Error("PNG 编码失败")); }
    }, "image/png");
  });
}

/** SVG → canvas（2 倍像素）。样式表整份内联，见 figCssText 的理由。 */
function figSvgToCanvas(svg, scale) {
  return new Promise(function (resolve, reject) {
    var vb = svg.viewBox && svg.viewBox.baseVal;
    var w = (vb && vb.width) || svg.clientWidth || 900;
    var h = (vb && vb.height) || svg.clientHeight || 460;
    var clone = svg.cloneNode(true);
    // ⚠ 命名空间一律从元素自己身上取（`svg.namespaceURI`），**不写整串 URL**：
    //   「app.js 里零硬编码域名」是一条活判据（test_static_pool_page 的 W3a 正则），
    //   而 W3C 那串命名空间地址正好会被 `https?://` 抓到。克隆出来的根元素本来就在
    //   SVG 命名空间里，XMLSerializer 会自己补上 xmlns，不需要手工 setAttribute。
    var ns = svg.namespaceURI;
    clone.setAttribute("width", String(Math.round(w)));
    clone.setAttribute("height", String(Math.round(h)));
    if (ns) {
      var st = document.createElementNS(ns, "style");
      st.textContent = figCssText();
      clone.insertBefore(st, clone.firstChild);
    }
    var xml = new XMLSerializer().serializeToString(clone);
    var url = URL.createObjectURL(new Blob([xml], { type: "image/svg+xml;charset=utf-8" }));
    var img = new Image();
    img.onload = function () {
      var out = document.createElement("canvas");
      out.width = Math.round(w * scale);
      out.height = Math.round(h * scale);
      var g = out.getContext("2d");
      g.fillStyle = figCardColor();
      g.fillRect(0, 0, out.width, out.height);
      g.drawImage(img, 0, 0, out.width, out.height);
      URL.revokeObjectURL(url);
      resolve(out);
    };
    img.onerror = function () {
      URL.revokeObjectURL(url);
      reject(new Error("SVG 转 PNG 失败"));
    };
    img.src = url;
  });
}

/** 图3：WebGL 画布 + DOM 标签层合成。
 *  ⚠ 标签（弹名、刻度数字）是画布**上面**的 span，不在像素里 —— 只截 canvas 会丢一半信息。
 *  位置/字号/颜色全从元素的**行内样式 + 计算样式**读，不在这里发明任何配色。 */
function figComposite3d(box) {
  var host = box.querySelector(".figs3d-host") || box;
  var cv = host.querySelector("canvas");
  if (!cv || !cv.width || !cv.height) { return null; }
  var out = document.createElement("canvas");
  out.width = cv.width;
  out.height = cv.height;
  var g = out.getContext("2d");
  g.fillStyle = figCardColor();
  g.fillRect(0, 0, out.width, out.height);
  g.drawImage(cv, 0, 0);
  var ov = host.querySelector(".fig3-labels");
  if (ov && ov.children) {
    var k = cv.width / Math.max(1, cv.clientWidth || cv.width);
    for (var i = 0; i < ov.children.length; i++) {
      var node = ov.children[i];
      var txt = node.textContent;
      if (!txt) { continue; }
      var cs = window.getComputedStyle(node);
      var x = parseFloat(node.style.left) || 0;
      var y = parseFloat(node.style.top) || 0;
      var isPoint = String(node.className || "").indexOf("fig3-lbl") >= 0;
      g.font = (cs.fontWeight || "400") + " " + ((parseFloat(cs.fontSize) || 11) * k) + "px " + (cs.fontFamily || "sans-serif");
      g.fillStyle = node.style.color || cs.color;
      g.textAlign = isPoint ? "center" : "left";
      g.textBaseline = isPoint ? "middle" : "top";
      g.fillText(txt, x * k, y * k);
    }
  }
  return out;
}

/** 把一个图卡片取成 PNG Blob。没画好就返回 null（按钮那边如实说，不静默无事发生）。 */
function figMakeBlob(item) {
  var box = $(item.box);
  if (!box) { return null; }
  if (item.kind === "3d") {
    var cv3 = figComposite3d(box);
    return cv3 ? figCanvasBlob(cv3) : null;
  }
  var svg = box.querySelector("svg");
  if (!svg) { return null; }
  return figSvgToCanvas(svg, 2).then(figCanvasBlob);
}

function figCopyBlob(blob, name) {
  if (!window.ClipboardItem || !navigator.clipboard || !navigator.clipboard.write) {
    msg("这个浏览器不支持把图片写进剪贴板（或页面不是 https/localhost）——请用「导出」下载 PNG。", "err");
    return;
  }
  try {
    navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]).then(function () {
      msg("已复制「" + name + "」到剪贴板。", "ok");
    }, function (e) {
      msg("复制失败：" + ((e && e.message) || e) + "（可改用「导出」下载 PNG）", "err");
    });
  } catch (e) {
    msg("复制失败：" + ((e && e.message) || e) + "（可改用「导出」下载 PNG）", "err");
  }
}

function figSaveBlob(blob, file) {
  var url = URL.createObjectURL(blob);
  var a = document.createElement("a");
  a.href = url;
  a.download = file;
  document.body.appendChild(a);
  a.click();
  setTimeout(function () { URL.revokeObjectURL(url); if (a.parentNode) { a.parentNode.removeChild(a); } }, 0);
}

/** 在每张对比图的右上角挂两个半透明按钮。挂不上（图还没画）就如实提示，不静默。 */
function figToolsBoot() {
  FIGTOOLS.forEach(function (item) {
    var box = $(item.box);
    if (!box || box.querySelector(".figtools")) { return; }
    var bar = document.createElement("div");
    bar.className = "figtools";
    function run(kind) {
      return function () {
        var made = figMakeBlob(item);
        if (!made) {
          msg("这张图还没画出来，先等一会儿或换一枚导弹再试。", "err");
          return;
        }
        made.then(function (blob) {
          if (kind === "copy") { figCopyBlob(blob, item.name); } else { figSaveBlob(blob, item.file); }
        }, function (e) {
          msg("导出失败：" + ((e && e.message) || e), "err");
        });
      };
    }
    function mk(label, title, kind) {
      var b = document.createElement("button");
      b.type = "button";
      b.textContent = label;
      b.title = title;
      b.onclick = run(kind);
      bar.appendChild(b);
    }
    mk("复制", "把这张图复制成 PNG 到剪贴板", "copy");
    mk("导出", "把这张图导出成 PNG 文件", "save");
    box.appendChild(bar);
  });
}
function pageBoot() {
  var tabs = document.querySelectorAll(".modetab");
  Array.prototype.forEach.call(tabs, function (b) {
    b.onclick = function () { setPage(b.getAttribute("data-page")); };
  });
  // 左栏那两个对沙盒生效的输入：发射高度与发射速度。
  // 改了就重画（只在机动性能页略图；其余页签不白刷）。
  ["sp-alt", "sp-vm0"].forEach(function (id) {
    var el = $("#" + id);
    if (!el) { return; }
    el.addEventListener("input", function () {
      manSyncEnv();
      if (PAGE.cur === "maneuver") { manRender(); }
    });
  });
  // 缩放按钮（滚轮与拖拽在渲染器里）。
  var host = $("#man3host");
  function zoomBy(factor) {
    var M3 = window.MANEUVER3D;
    if (!M3 || typeof M3.zoomOf !== "function" || !host) { return; }
    var z = M3.zoomOf(host);
    M3.zoomSet(host, z.k * factor, z.x, z.y);
    if (typeof M3.redraw === "function") { M3.redraw(); }
  }
  if ($("#man3zin")) { $("#man3zin").onclick = function () { zoomBy(1.35); }; }
  if ($("#man3zout")) { $("#man3zout").onclick = function () { zoomBy(1 / 1.35); }; }
  if ($("#man3zreset")) {
    $("#man3zreset").onclick = function () {
      var M3 = window.MANEUVER3D;
      if (M3 && typeof M3.resetZoom === "function" && host) { M3.resetZoom(host); }
    };
  }
  // ⚠ 2026-12-04 用户口径：**机动性能页的图1 不再缩放**（滚轮/按钮/双击全部撤掉）。
  //   起因是误触：滚轮绑在整块卡片上，想滚页面时指针一进图区就被吃掉。
  //   图2 本来就缩放，现在两张一致；`maneuver2d.js` 里那四个出口也一并删了。
  //   图3（沙盒）保留缩放，但**只在框线内**响应 —— 判定在 `maneuver3d.js` 的 `insidePlot()`。
  manSyncEnv();
  manRender();
  figToolsBoot();
}
