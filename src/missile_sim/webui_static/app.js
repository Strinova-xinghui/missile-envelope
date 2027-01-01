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
// 极简桩 DOM 元素通用兜底：没有 closest / setAttribute / appendChild 等就补最小实现。
function stubEl(tag) {
  var el = {tagName: String(tag || "").toUpperCase(), children: [], style: {}, attrs: {}, hidden: false,
            textContent: "", className: "", title: "", value: "", disabled: false};
  el.appendChild = function (c) { this.children.push(c); return c; };
  el.removeChild = function (c) { var i = this.children.indexOf(c); if (i >= 0) { this.children.splice(i, 1); } return c; };
  el.setAttribute = function (k, v) { this.attrs[k] = String(v); };
  el.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
  el.addEventListener = function () {};
  el.focus = function () {};
  return el;
}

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
            standard: '', views: {}, dialog: null};
// 数据版本（P2，2026-12-16）：
//   · POOL.sel 是**实例数组**：[{key, tag}]，tag=null 表示本地数据（window.__CATALOG__ / __MANEUVER__）；
//   · 存档里仍写字符串数组：本地实例存裸 key，历史版本存 "key@tag"（数字开头的 tag 用 "@:" 分隔），
//     旧存档（裸 key 数组）读进来自动变成本地实例；回写永远写回旧读者也认得的字符串形状。
//   · 同 key 不同 tag 是两个实例（跨版本对比）；同 key 同 tag 只留一份。
function poolVS() { return (typeof window !== "undefined") ? (window.VERSIONSTORE || null) : null; }
// 实例归一（不依赖 versionstore.js 是否加载成功；它只负责取数与配色）。
function poolNorm(x) {
  if (x === null || x === undefined) { return null; }
  if (typeof x === "string") { return {key: x, tag: null}; }
  if (typeof x === "object" && x.key !== undefined && x.key !== null) {
    var t = x.tag;
    if (t === undefined || t === null || t === "" || t === "local") { t = null; } else { t = String(t); }
    if (t) { t = poolCanonTag(t); }
    return {key: String(x.key), tag: t};
  }
  return null;
}
// 内容去重（P2.1）：存档里只存 canonical 版本 tag；旧的别名 tag（与某个 canonical 版本内容相同）一律落到 canonical。
// 这样「同一个数据只存一份、只显示一个版本」；旧存档里写了别名的，读进来就自动并到对应 canonical。
function poolCanonTag(tag) {
  var t = String(tag || "");
  if (!t) { return ""; }
  var V = poolVS();
  if (V && typeof V.canonOf === "function") { var c = V.canonOf(t); if (c) { return c; } }
  return t;
}
// 某枚弹实际有变化的 canonical 版本（从新到旧）；known=false 表示索引没有逐弹记录（旧 schema），只能全部列出。
function poolChangesOf(key) {
  var V = poolVS();
  if (V && typeof V.changesOf === "function") { return V.changesOf(key); }
  return {known: false, tags: []};
}
function poolKeys(list) {
  var out = [];
  (list || []).forEach(function (x) { out.push(poolInstId(x)); });
  return out;
}
function poolTagOf(x) { var it = poolNorm(x); return (it && it.tag) ? String(it.tag) : null; }
// 一个实例在界面上的名字：本地与最新版本用原名；非最新历史版本追加 " (tag)"。
// 最新版本 = 版本索引第一条（由 versionstore.js 从构建期内嵌的索引里读出）。
function poolLatestTag() {
  var V = poolVS();
  if (V && typeof V.latestTag === "function") { return String(V.latestTag() || ""); }
  return "";
}
// 名字规则（用户口径）：非最新版本才追加 " (tag)"；本地数据与最新版本显示原名。
function poolInstName(x) {
  var it = poolNorm(x);
  if (!it) { return ""; }
  var m = poolEntryOf(it.key);
  var base = m ? poolRowName(m) : String(it.key);
  var V = poolVS();
  if (!it.tag || it.tag === poolLatestTag()) { return base; }
  if (V && typeof V.isLatest === "function" && V.isLatest(it.tag)) { return base; }
  return base + " (" + it.tag + ")";
}
// 实例在左栏卡片下面的那行小字：本地数据不写；归档版本显示版本号与加载状态（加载中/已加载/回退本地）。
function poolVerText(x) {
  var it = poolNorm(x);
  if (!it || !it.tag) { return {text: "", err: false}; }
  var V = poolVS();
  if (!V || typeof V.status !== "function") { return {text: "数据版本 " + it.tag + "：加载器未加载", err: true}; }
  var s = V.status(it.tag) || {};
  if (s.state === "error") { return {text: "数据版本 " + it.tag + "：加载失败，已回退本地数据" + (s.error ? "（" + s.error + "）" : ""), err: true}; }
  if (s.state === "ready") {
    var has = (typeof V.hasMissile === "function") ? V.hasMissile(it.tag, it.key) : true;
    return {text: "数据版本 " + it.tag + (has ? "" : "：该版本没有这枚弹的目录条目"), err: !has};
  }
  return {text: "数据版本 " + it.tag + "：加载中…", err: false};
}
// 后端（等时线/等时面/轨迹）只认当前目录的裸 key：把实例数组折成去重的 key 列表。
function poolBareKeys(list) {
  var out = [];
  (list || []).forEach(function (x) {
    var it = poolNorm(x);
    if (it && out.indexOf(it.key) < 0) { out.push(it.key); }
  });
  return out;
}
function poolInstId(x) {
  var it = poolNorm(x);
  if (!it) { return ""; }
  return it.tag ? (it.key + "@" + it.tag) : it.key;
}
function poolIsBase(x) {
  var want = String(poolStandard() || "");
  var it = poolNorm(x);
  if (!want || !it) { return false; }
  return poolInstId(it) === want;
}
// 解包存档字符串： "PL-12@2.58.0.35" / "PL-12@:2.5.0"（数字开头 tag）→ {key, tag}。
function poolUnpack(s) {
  var raw = String(s);
  var V = poolVS();
  var known = {};
  poolEntries().forEach(function (m) { known[String(m.key)] = 1; });
  if (known[raw]) { return {key: raw, tag: null}; }              // 裸 key 优先（含 @ 的 key 也当本地）
  if (V && typeof V.knownTag === "function" && V.knownTag(raw)) {
    // 裸字符串恰好是一个版本 tag 且不是 key：不是合法的实例存档，丢弃
    return {key: raw, tag: null};
  }
  var at = raw.lastIndexOf("@:");
  if (at > 0 && raw.indexOf("@") === at) {
    var k1 = raw.slice(0, at), t1 = raw.slice(at + 2);
    if (known[k1]) { return {key: k1, tag: poolCanonTag(t1)}; }
  }
  at = raw.lastIndexOf("@");
  if (at > 0 && raw.indexOf("@") === at) {
    var k2 = raw.slice(0, at), t2 = raw.slice(at + 1);
    if (known[k2]) { return {key: k2, tag: poolCanonTag(t2)}; }
  }
  return {key: raw, tag: null};
}
// 实例 → 存档字符串（旧读者读到的仍是 key 数组：本地 = 裸 key）。
function poolPack(x) {
  var it = poolNorm(x);
  if (!it) { return ""; }
  if (!it.tag) { return it.key; }
  return /^[0-9]/.test(it.tag) ? (it.key + "@:" + it.tag) : (it.key + "@" + it.tag);
}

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
function poolSave(save) {
  try { localStorage.setItem(POOL_KEY, JSON.stringify(save)); } catch (e) {}
}
// 两组实例是不是同一套（无序比较，按实例身份）。
function poolSameSet(a, b) {
  var x = poolKeys(a).slice(), y = poolKeys(b).slice();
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
  return saved;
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
  var V = poolVS();
  var known = {};
  poolEntries().forEach(function (m) { known[String(m.key)] = 1; });
  var out = [], seen = {};
  arr.forEach(function (rawItem) {
    var it;
    if (typeof rawItem === "string") { it = poolUnpack(rawItem); }
    else { it = poolNorm(rawItem); }
    if (!it || !known[String(it.key)]) { return; }
    if (it.tag) {
      // 历史版本只能在版本索引里找得到；不认识的 tag 丢弃（旧数据/被删版本）
      if (!V || !V.validTag(it.tag) || !V.knownTag(it.tag)) { return; }
    } else { it.tag = null; }
    var id = it.tag ? it.key + "@" + it.tag : it.key;
    if (seen[id]) { return; }
    seen[id] = 1;
    out.push(it);
  });
  return out;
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
  var dup = POOL.sel.some(function (x) { var it = poolNorm(x); return it && !it.tag && it.key === String(k); });
  if (dup) { poolStat(poolRowName(poolEntryOf(k)) + " 已经在已选导弹里了。"); }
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
  if (!POOL.sel.length) {
    var none = document.createElement("span");
    none.className = "none";
    setText(none, "还没选，点上面 ＋ 添加。");
    box.appendChild(none);
    return;
  }
  POOL.sel.forEach(function (inst) {
    var it = poolNorm(inst);
    var k = poolInstId(it);
    var m = byKey[String(it.key)];
    var isBase = poolIsBase(it);
    var pick = document.createElement("div");
    pick.className = "pick" + (isBase ? " base" : "");
    pick.setAttribute("data-inst", k);
    var card = document.createElement("div");
    card.className = "card";
    var tag = document.createElement("span");
    tag.className = "tag";
    setText(tag, "已选导弹");
    card.appendChild(tag);
    var line = document.createElement("div");
    line.className = "line";
    var nm = document.createElement("b");
    setText(nm, m ? poolInstName(it) : String(it.key));
    line.appendChild(nm);
    if (isBase) {
      var mark = document.createElement("span");
      mark.className = "base";
      setText(mark, "基准");
      line.appendChild(mark);
    }
    // ⓘ：与 statshark 同位置的小圆标 —— 现在点它打开「导弹信息」弹窗（2026-12-16 P2：数据版本选择）。
    var info = document.createElement("button");
    info.type = "button";
    info.className = "info";
    info.setAttribute("data-version", k);
    info.setAttribute("aria-label", "导弹信息：" + (m ? poolRowName(m) : String(it.key)));
    setText(info, "i");
    info.title = "导弹信息 · 数据版本";
    info.onclick = function () { verOpen(it); };
    line.appendChild(info);
    card.appendChild(line);
    var stt = poolVerText(it);
    if (stt.text) {
      var st = document.createElement("span");
      st.className = "verst" + (stt.err ? " err" : "");
      setText(st, stt.text);
      card.appendChild(st);
    }
    pick.appendChild(card);
    var x = document.createElement("button");
    x.type = "button";
    x.className = "x";
    x.setAttribute("data-remove", k);
    x.title = "从已选导弹里去掉 " + (m ? poolInstName(it) : String(it.key));
    setText(x, "✕");
    x.onclick = function () { poolRemove(k); };
    pick.appendChild(x);
    box.appendChild(pick);
  });
}
function poolMark() {
  var want = {};
  POOL.sel.forEach(function (it) {
    var o = poolNorm(it);
    if (o) { want[String(o.key)] = 1; }
  });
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
// 基准弹（绿标）= 已选实例里的一个；返回实例 id（本地实例 = 裸 key）。POOL.standard 存的是
// 用户选的实例 id（旧存档是裸 key ⇒ 对应本地实例）。没选到就回落目录默认弹的本地/首个实例。
function poolStandard() {
  var V = poolVS();
  var known = {};
  poolEntries().forEach(function (m) { known[String(m.key)] = 1; });
  var insts = (POOL.sel || []).map(poolNorm).filter(Boolean);
  var ids = insts.map(function (it) { return poolInstId(it); });
  var want = String(POOL.standard || "");
  if (want && ids.indexOf(want) >= 0) { return want; }
  var d = poolStandardDefault();
  var cand = want || d;
  if (!cand) { return ""; }
  // 裸 key：优先本地实例（id === key），否则该 key 的第一个实例
  if (ids.indexOf(cand) >= 0) { return cand; }
  for (var i = 0; i < insts.length; i++) {
    if (String(insts[i].key) === cand) { return poolInstId(insts[i]); }
  }
  if (want && known[want]) { return want; }          // 旧口径：存过、在目录里的基准弹即使不在已选里也认
  return (d && known[d]) ? d : "";
}
function poolSetStandard(key, user) {
  POOL.standard = String(key || "");
  if (user) { try { localStorage.setItem(STD_KEY, POOL.standard); } catch (e) {} }
  poolSyncBase();
  poolPicked();
  // 机动性能页的绿标（基准实例）同样跟着换：那一页不在 poolSyncBase 的三视图里，单独重画。
  if (typeof PAGE !== "undefined" && PAGE.cur === "maneuver" && typeof manRender === "function") {
    try { manRender(); } catch (e) {}
  }
  if (APPBACKEND.invalidate) { APPBACKEND.invalidate("基准弹变了"); }
}
function poolSyncBase() {
  var key = poolStandard();                       // 实例 id（或裸 key = 本地实例）
  ["plane", "bg"].forEach(function (k) {
    var v = POOL.views[k];
    if (v && typeof v.setBase === "function") { try { v.setBase(key); } catch (e) {} }
  });
  var v3 = POOL.views.fig3;
  if (v3 && typeof v3.setBase === "function") {
    // 图3 只画本地目录的当前版本：基准传裸 key
    var it = poolNorm(key);
    try { v3.setBase(it ? it.key : key); } catch (e) {}
  }
}
// 基准弹下拉：选项 = 已选导弹实例（基准弹必须在池里，否则它根本不会画出来）。
function poolBaseOptions() {
  var sel = $('#poolbase');
  if (!sel) { return; }
  var cur = poolStandard();
  sel.textContent = '';
  POOL.sel.forEach(function (x) {
    var it = poolNorm(x);
    if (!it) { return; }
    var id = poolInstId(it);
    var o = document.createElement('option');
    o.value = id;
    setText(o, poolInstName(it));
    if (id === cur) { o.selected = true; }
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
// keys 可以是实例对象、存档字符串（"PL-12" / "PL-12@2.58.0.35"）或裸 key；统一归一成 [{key, tag}]。
function poolSet(keys, user) {
  var V = poolVS();
  var known = {};
  poolEntries().forEach(function (m) { known[String(m.key)] = 1; });
  var out = [], seen = {};
  (keys || []).forEach(function (raw) {
    var it;
    if (typeof raw === "string") { it = poolUnpack(raw); }
    else { it = poolNorm(raw); }
    if (!it) { return; }
    if (typeof raw === "string") { it = {key: it.key, tag: it.tag}; }   // 存档字符串：历史 tag 需在索引里
    if (!known[String(it.key)]) { return; }
    if (it.tag) {
      if (!V || !V.validTag(it.tag) || !V.knownTag(it.tag)) { return; }
      it = {key: String(it.key), tag: String(it.tag)};
    } else { it = {key: String(it.key), tag: null}; }
    var id = poolInstId(it);
    if (seen[id]) { return; }
    seen[id] = 1;
    out.push(it);
  });
  POOL.sel = out;
  if (user) { poolHideRestored(); }     // 用户一动手（加/删/预设/全选/清空）⇒ 那条提示立刻收掉
  if (user) { poolSave(out.map(poolPack)); }
  // 选中的历史版本立即按需加载（同一 tag 只发一轮，store 内存缓存）；加载状态变化会通知 poolAfterVersion。
  if (V && typeof V.load === "function") {
    out.forEach(function (it) { if (it.tag) { try { V.load(it.tag); } catch (e) {} } });
  }
  poolMark();
  if (APPBACKEND.invalidate) { APPBACKEND.invalidate("已选导弹变了"); }   // 已画的层是旧清单的 ⇒ 收掉
}
// 去掉一个实例（id = 本地 key 或 "key@tag"）；旧调用传裸 key 只删本地那一条。
function poolRemove(key) {
  poolSet(POOL.sel.filter(function (x) { return poolInstId(x) !== String(key); }), true);
}
// 加入本地数据实例（候选列表点选的是“这枚弹的本地版本”）；同 key 同 tag 已存在则不重复。
function poolAdd(key) {
  var want = POOL.sel.slice();
  var id = String(key);
  if (!want.some(function (x) { return poolInstId(x) === id; })) { want.push({key: id, tag: null}); }
  poolSet(want, true);
}

// ---------------------------------------------------------------- 数据版本（P2，2026-12-16）
// 「导弹信息」弹窗：左栏已选条目右上的 ⓘ → 模态：标题「导弹信息」、弹名、「数据版本」区块、
// 下拉（本地数据 + 已归档版本；该版本没有这枚弹的选项置灰并注明）、当前版本提示、底部取消/保存。
var VER = {open: false, inst: null, saved: null, lastFocus: null};

// 弹窗里某一项（除本地外）对该弹是否可用：索引里没有该弹 = 加载中（可选，保存时再核）。
function verOptionMissing(tag, key) {
  var V = poolVS();
  if (!tag) { return false; }
  if (V && V.status(tag).state === "ready") { return !V.hasMissile(tag, key); }
  // 若该 tag 已经在别处可选，说明已加载且原本就有这枚弹
  if (V && V.status(tag).state === "error") { return false; }
  return false;
}
function poolMountDialog() {
  if (VER.built) { return; }
  VER.built = true;
  var haveBody = (typeof document !== "undefined" && document.body && document.body.appendChild);
  if (!haveBody) { return; }          // 极简桩 DOM（单元探针）没有 body：弹窗按需跳过，不影响取数
  var newEl = function (t) {
    var e = document.createElement(t);
    // 极简桩 DOM 只给部分标签带 appendChild/style：补成通用元素（真实浏览器永远走不到这里）
    if (!e || typeof e.appendChild !== "function" || !e.style) { return stubEl(t); }
    return e;
  };
  var ov = newEl("div");
  ov.className = "ver-overlay"; ov.id = "veroverlay"; ov.hidden = true;
  ov.setAttribute("role", "dialog"); ov.setAttribute("aria-modal", "true");
  ov.setAttribute("aria-labelledby", "vertitle");
  var card = document.createElement("div");
  card.className = "ver-card";
  var h = document.createElement("h2"); h.id = "vertitle"; h.textContent = "导弹信息";
  card.appendChild(h);
  var nm = document.createElement("div"); nm.className = "ver-name"; nm.id = "vername";
  card.appendChild(nm);
  var sec = document.createElement("div"); sec.className = "ver-sec"; sec.textContent = "数据版本";
  card.appendChild(sec);
  var desc = document.createElement("p"); desc.className = "ver-desc"; desc.id = "verdesc";
  desc.textContent = "本地数据 = 随页面内嵌的当前版本；其他版本 = 站点上归档的历史版本（打开后按需从本站加载，首次需要一点时间）。";
  card.appendChild(desc);
  var sel = document.createElement("select"); sel.id = "versel"; sel.setAttribute("aria-label", "数据版本");
  card.appendChild(sel);
  var cur = document.createElement("div"); cur.className = "ver-cur"; cur.id = "vercur"; cur.setAttribute("aria-live", "polite");
  card.appendChild(cur);
  var foot = document.createElement("div"); foot.className = "ver-foot";
  var cancel = document.createElement("button"); cancel.type = "button"; cancel.id = "vercancel"; cancel.className = "ver-btn"; cancel.textContent = "取消";
  cancel.onclick = function () { verClose(); };
  var ok = document.createElement("button"); ok.type = "button"; ok.id = "versave"; ok.className = "ver-btn primary"; ok.textContent = "保存";
  ok.onclick = function () { verSave(); };
  foot.appendChild(cancel); foot.appendChild(ok);
  card.appendChild(foot);
  ov.appendChild(card);
  ov.onclick = function (ev) { if (ev.target === ov) { verClose(); } };
  sel.onchange = function () { verHint(); };
  document.body.appendChild(ov);
  VER.overlay = ov; VER.sel = sel; VER.cur = cur; VER.name = nm; VER.ok = ok; VER.desc = desc;
  if (document.addEventListener) {
    document.addEventListener("keydown", function (ev) {
      if (!VER.open) { return; }
      if (ev.key === "Escape") { verClose(); if (ev.preventDefault) { ev.preventDefault(); } }
    });
  }
}
function verOptionLabel(row, key) {
  var tag = String(row.tag || "");
  var base = "数据版本 " + tag;
  if (tag === poolLatestTag()) { return base + "（最新，站内当前）"; }
  if (verOptionMissing(tag, key)) { return base + "（该版本没有这枚弹）"; }
  return base;
}
function verOpen(id) {
  if (!VER.built) { poolMountDialog(); }
  // 传进来的可能是实例对象、实例 id 字符串（"PL-12@2.58.0.35" / "PL-12@:2.58.0.35"）或裸 key（本地实例）。
  var it = poolNorm((typeof id === "string") ? poolUnpack(id) : id);
  if (!it) { return; }
  VER.inst = it;
  VER.lastFocus = (typeof document !== "undefined" && document.activeElement) || null;
  var nm = poolInstName(it);
  setText(VER.name, nm + "（" + it.key + "）");
  var sel = VER.sel;
  sel.textContent = "";
  var o0 = document.createElement("option");
  o0.value = "local"; o0.setAttribute("data-tag", "");
  setText(o0, "本地数据（当前站内版本）");
  sel.appendChild(o0);
  var V = poolVS();
  // 内容去重（P2.1，用户口径「只展示实际有变化的版本」）：
  //   · 版本清单只用 canonical（真正存了数据的）版本；
  //   · 对这枚弹，只列它在 changes[key] 里出现过的版本（= 它的数据真的变过的版本），
  //     没变化的版本数据与前一版完全相同，列出来没有意义；
  //   · 旧 schema 1 索引没有逐弹变化记录（changesOf.known=false）⇒ 退回列出全部 canonical 版本；
  //   · 当前选中的版本即使在筛掉的集合里也保留（让用户看得见自己选的是什么）。
  var tags = V ? ((typeof V.canonTags === "function") ? V.canonTags() : V.tags()) : [];
  var info = poolChangesOf(it.key);
  var changed = info.tags || [];
  var want = it.tag || "";
  var present = (want === "");
  var shown = [];
  tags.forEach(function (t) {
    var keep = (t === want) || !info.known || changed.indexOf(t) >= 0;
    if (!keep) { return; }
    if (t === want) { present = true; }
    var miss = verOptionMissing(t, it.key);
    var o = document.createElement("option");
    o.value = t; o.setAttribute("data-tag", t);
    setText(o, verOptionLabel({tag: t}, it.key));
    if (miss) { o.disabled = true; }
    sel.appendChild(o);
    shown.push(t);
  });
  if (VER.desc) {
    if (info.known) {
      VER.desc.textContent = "本地数据 = 随页面内嵌的当前版本；其他版本 = 这枚弹的数据实际有变化的历史版本（共 "
        + changed.length + " 个；数据没变的版本不重复列，打开后按需从本站加载，首次需要一点时间）。";
    } else {
      VER.desc.textContent = "本地数据 = 随页面内嵌的当前版本；其他版本 = 站点上归档的历史版本（打开后按需从本站加载，首次需要一点时间）。";
    }
  }
  if (want && !present) {
    // 存档里的版本已不在索引（或从未归档）：保留选项并注明，不让它静默变成别的版本
    var om = document.createElement("option");
    om.value = want; om.setAttribute("data-tag", want);
    setText(om, "数据版本 " + want + "（不在版本索引里）");
    om.disabled = true;
    sel.appendChild(om);
  }
  sel.value = want || "local";
  VER.saved = sel.value;
  VER.open = true;
  VER.overlay.hidden = false;
  VER.ok.disabled = false;
  verHint();
  if (VER.sel.focus) { try { VER.sel.focus(); } catch (e) {} }
}
function verHint() {
  var sel = VER.sel;
  if (!sel) { return; }
  var val = String(sel.value || "local");
  var tag = (val === "local" || val === "") ? "" : val;
  VER.tag = tag;
  var it = VER.inst || {key: ""};
  var msgText = "";
  var cls = "ver-cur";
  var oldTag = it.tag || "";
  var curName = poolInstName(it);
  if (!tag) {
    if (oldTag && curName !== poolRowName(poolEntryOf(it.key))) {
      msgText = "当前：本地数据（内嵌的当前版本）。保存后去掉版本后缀，显示原名：" + poolRowName(poolEntryOf(it.key)) + "。";
    } else {
      msgText = "当前：本地数据 —— 随首页内嵌的当前版本，显示原名，首屏零请求。";
    }
    VER.ok.disabled = false;
  } else if (tag === poolLatestTag()) {
    if (tag !== oldTag) { msgText = "当前：数据版本 " + tag + "（最新版本）。保存后标签不追加版本号：" + poolInstName({key: it.key, tag: tag}) + "。"; }
    else { msgText = "当前：数据版本 " + tag + "（最新版本）。标签不追加版本号，显示原名。"; }
    VER.ok.disabled = false;
  } else {
    var V = poolVS();
    var stt = V ? V.status(tag) : {state: "idle"};
    if (stt.state === "ready" && !V.hasMissile(tag, it.key)) {
      msgText = "归档版本 " + tag + " 里没有这枚弹 —— 无法保存。";
      cls += " err";
      VER.ok.disabled = true;
    } else if (stt.state === "ready") {
      var saveName = poolInstName({key: it.key, tag: tag});
      msgText = (tag === oldTag ? ("当前：归档版本 " + tag + "。") : ("当前：归档版本 " + tag + "。保存后显示为：" + saveName + "。"));
    } else if (stt.state === "error") {
      msgText = "归档版本 " + tag + " 加载失败（" + (stt.error || "加载失败") + "）。保存后会回退到本地数据渲染，并在图与左栏注明；可再次保存重试。";
      cls += " err";
    } else {
      msgText = "当前：归档版本 " + tag + "（按需从本站加载，尚未加载 — 保存后显示为 " + poolInstName({key: it.key, tag: tag}) + "）。";
    }
    if (stt.state !== "ready") { VER.ok.disabled = verOptionMissing(tag, it.key); }
  }
  if (VER.cur) { VER.cur.textContent = msgText; VER.cur.className = cls; }
}
// 弹窗开着时加载状态变了：只刷新提示文字与保存按钮可用性（不重建下拉，避免打断用户选择）。
function verHintCurrent() {
  if (!VER.open || !VER.inst) { return; }
  var val = String(VER.sel.value || "local");
  var tag = (val === "local" || val === "") ? "" : val;
  verHint();
  if (VER.cur && tag) { VER.ok.disabled = verOptionMissing(tag, VER.inst.key); }
}
function verClose() {
  VER.open = false;
  VER.inst = null;
  if (VER.overlay) { VER.overlay.hidden = true; }
  if (VER.lastFocus && typeof VER.lastFocus.focus === "function") { try { VER.lastFocus.focus(); } catch (e) {} }
  VER.lastFocus = null;
}
// 保存：把弹窗里那一个实例换成目标版本；若它原本是基准弹，基准跟到新实例；同名同版本已存在就不重复加。
function verSave() {
  if (!VER.open || !VER.inst) { return; }
  var sel = VER.sel;
  var val = String(sel.value || "local");
  var tag = (val === "local" || val === "") ? null : val;
  var old = poolNorm(VER.inst);
  var oldId = poolInstId(old);
  var newInst = {key: String(old.key), tag: tag};
  var newId = poolInstId(newInst);
  var V = poolVS();
  if (tag) {
    if (VER.ok.disabled) { verClose(); return; }
    if (V && typeof V.status === "function" && V.status(tag).state === "ready" && !V.hasMissile(tag, newInst.key)) {
      if (VER.cur) { VER.cur.textContent = "该版本没有这枚弹，无法保存。"; VER.cur.className = "ver-cur err"; }
      return;
    }
  }
  var wasBase = poolIsBase(old);
  // 同一个实例：只重试加载（失败后再次保存 = 重试）
  if (oldId === newId) {
    if (tag && V && typeof V.retry === "function" && V.status(tag).state === "error") { V.retry(tag); }
    verClose();
    return;
  }
  var want = [], placed = false;
  POOL.sel.forEach(function (x) {
    var it = poolNorm(x);
    if (!it) { return; }
    var id = poolInstId(it);
    if (id === oldId) {
      if (placed) { return; }                     // 目标版本已在它前面存在：原位删掉旧的即可
      if (id !== newId && poolKeys(want).indexOf(newId) >= 0) { placed = true; return; }
      want.push(oldInstCopy(newInst)); placed = true;
      return;
    }
    if (id === newId && !placed) {               // 目标版本已在列表里（别处）：把旧实例就地换成它、去掉后面重复的那个
      want.push(oldInstCopy(newInst)); placed = true;
      return;
    }
    if (id === newId) { return; }
    want.push(it);
  });
  if (!placed) { want.push(oldInstCopy(newInst)); }
  // 重新过一遍 poolSet（过滤未知 tag），存档写回字符串数组；基准跟到新实例（若原本是基准）
  poolSet(want, true);
  if (wasBase) {
    POOL.standard = newId;
    try { localStorage.setItem(STD_KEY, POOL.standard); } catch (e) {}
  }
  poolSyncBase();
  poolPicked();
  verClose();
  if (tag && V && typeof V.load === "function") { try { V.load(tag); } catch (e) {} }
  verNotice();
  // 选择变了：重新同步远射两图 / 图3 / 机动三图（poolSet 里已 poolMark→poolSync）
  ["plane", "bg"].forEach(function (k) {
    var v = POOL.views && POOL.views[k];
    if (v && typeof v.redraw === "function") { try { v.redraw(); } catch (e) {} }
  });
  if (typeof PAGE !== "undefined" && PAGE.cur === "maneuver" && typeof manRender === "function") { try { manRender(); } catch (e) {} }
}
function oldInstCopy(it) { return {key: String(it.key), tag: it.tag || null}; }
// 加载失败时的可见提示：页面顶部一行可读错误（图内与左栏卡片另有各自注明）。
function verNotice() {
  var V = poolVS();
  if (!V) { return; }
  var bad = [];
  POOL.sel.forEach(function (x) {
    var it = poolNorm(x);
    if (it && it.tag && V.status(it.tag).state === "error") { bad.push(it.tag + "（" + (V.errorOf(it.tag) || "加载失败") + "）"); }
  });
  var el = $("#msg");
  if (bad.length) {
    if (el && VER.notice) { /* 已有提示，等加载完再清 */ }
    msg("数据版本 " + bad.join("、") + " 加载失败 —— 已回退本地数据渲染；可点已选导弹的 ⓘ 重新保存该版本重试。", "err");
    VER.notice = true;
  } else if (VER.notice) {
    VER.notice = false;
    if (el && el.className && el.className.indexOf("err") >= 0) { msg("", ""); }
  }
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
// P2 实例化：远射两图（plane / bg）收实例数组 [{key, tag}]；图3 只画本地目录的当前版本，
// 所以只把「本地/最新版本」实例的裸 key 交给它（非最新历史版本只在远射两图与机动页呈现）。
function poolSync() {
  var insts = POOL.sel.map(function (x) { var it = poolNorm(x); return {key: String(it.key), tag: it.tag || null}; });
  var sel = insts;   // 契约名 setSelection(keys) / 旧计划里的 ["plane", "bg", "fig3"] 保留在一处注明，不改渲染器接口
  var V = poolVS();
  var latest = V && typeof V.latestTag === "function" ? V.latestTag() : "";
  var localKeys = [];
  insts.forEach(function (it) {
    // 本地数据与「最新版本」都对应内嵌的当前线上数据；图3 的点遵守同一口径。
    if (!it.tag || (latest && it.tag === latest)) { localKeys.push(it.key); }
  });
  var sk = ['plane', 'bg'];
  sk.forEach(function (k) {
    var v = POOL.views[k];
    if (v && typeof v.setSelection === "function") {
      try { v.setSelection(insts); } catch (e) {}
    }
  });
  var v3 = POOL.views && POOL.views.fig3;
  if (v3 && typeof v3.setSelection === "function") {
    try { v3.setSelection(localKeys.filter(function (k, i, a) { return a.indexOf(k) === i; })); } catch (e) {}
  }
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
// #region-net-begin —— 唯一一处 `fetch()`：托管环境万一只发了 JSON、没发 `.js` 时的兜底。
// `profile="lite"`（纯静态站）的构建会**整段剥掉**这里，并把 `poolLoadData` 换成"只认全局"，
// 于是纯静态站**零网络请求**（用户 2026-11-26 的要求；剥除的判据在 test_backend_injection）。
function poolFetchJson(url) {
  return fetch(url, {headers: {"Accept": "application/json"}})
    .then(function (r) { return r.ok ? r.json() : null; })
    .catch(function () { return null; });      // `file://` 下会直接抛 ⇒ 一律当"没有"
}
// #region-net-end
function poolLoadData() {
  var cat = window.__CATALOG__ || null;
  var notes = window.__NOTES__ || null;
  var catReq = cat ? Promise.resolve(cat) : poolFetchJson("./catalog.json");
  var notesReq = notes ? Promise.resolve(notes) : poolFetchJson("./notes.json");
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

  // 版本加载器（P2）：加载状态一变就刷新左栏状态行与图（只重画依赖版本的机动三图/远射两图）。
  (function () {
    var V = poolVS();
    if (V && typeof V.subscribe === "function") {
      V.subscribe(function () {
        if (!POOL.catalog) { return; }
        poolPicked();
        if (typeof PAGE !== "undefined" && PAGE.cur === "maneuver" && typeof manRender === "function") { try { manRender(); } catch (e) {} }
        ["plane", "bg"].forEach(function (k) {
          var v = POOL.views && POOL.views[k];
          if (v && typeof v.redraw === "function") { try { v.redraw(); } catch (e) {} }
        });
        verNotice();
        if (typeof VER !== "undefined" && VER.open) { try { verHintCurrent(); } catch (e) {} }
      });
    }
  })();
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
    poolMountDialog();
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

// #region-backend-begin —— 完整站专属：外接后端接线。
// `profile="lite"`（纯静态站）的构建会**整段剥掉**这一节（见 sitebuild.PROFILES 的 asset_strip），
// 剥掉之后页面里既没有 `backend.js` 也没有 `__BACKEND__` —— 发布产物 grep 必须为 0。
(function backendBoot() {
  var b = (typeof window !== "undefined") ? window.__BACKEND__ : null;
  if (!b || b.enabled !== true || typeof b.api_base !== "string" || !b.api_base) {
    return;                                   // ⚠ 无配置 / 未启用 ⇒ 直接返回（W3a 到此为止）
  }
  var base = b.api_base.replace(/\/+$/, "");
  APPBACKEND = { configured: true, apiBase: base, url: function (p) { return base + p; } };
  if (typeof window !== "undefined") { window.APPBACKEND = APPBACKEND; }
  var host = $("body");
  if (!host) { return; }
  // 后端条（2026-10-24 用户口径：改成**两个模式**，默认「弹道」）：
  //   模式 A 弹道（默认）—— 只算所选这几枚的飞行轨迹，在图1 的位置画成三维轨迹集合；
  //   模式 B 扫描 —— 承接原有的等时线 / 等时面（用户必须显式切过去）。
  // 两个模式共用同一颗「开始计算」，按当前模式分派；后端控件 #backend-iso / #backend-surface /
  // #backend-level 的名字与语义**不变**，只是被收进「扫描」这组里（切到弹道时整组隐藏）。
  var bar = document.createElement("div");
  bar.className = "backend-bar";
  // ---- 模式切换（单选）：默认选中「弹道」 ----
  var modeWrap = document.createElement("span");
  modeWrap.className = "backend-modes";
  var modeTraj = document.createElement("input");
  modeTraj.type = "radio"; modeTraj.name = "backend-mode"; modeTraj.id = "backend-mode-traj";
  modeTraj.value = "traj"; modeTraj.checked = true;
  var modeTrajL = document.createElement("label");
  modeTrajL.htmlFor = "backend-mode-traj"; modeTrajL.textContent = "弹道";
  modeTrajL.title = "只算所选导弹的飞行轨迹（三维）";
  var modeScan = document.createElement("input");
  modeScan.type = "radio"; modeScan.name = "backend-mode"; modeScan.id = "backend-mode-scan";
  modeScan.value = "scan";
  var modeScanL = document.createElement("label");
  modeScanL.htmlFor = "backend-mode-scan"; modeScanL.textContent = "扫描";
  modeScanL.title = "等时线 / 等时面（原有功能）";
  modeWrap.appendChild(modeTraj); modeWrap.appendChild(modeTrajL);
  modeWrap.appendChild(modeScan); modeWrap.appendChild(modeScanL);
  bar.appendChild(modeWrap);
  // ---- 扫描这组（等时线 + 等时面 + 时间滑块）：切到弹道时整组隐藏，DOM 与 id 都不动 ----
  var scanBox = document.createElement("span");
  scanBox.className = "backend-scanbox";
  var on = document.createElement("input");
  on.type = "checkbox"; on.id = "backend-iso";
  var lab = document.createElement("label");
  lab.htmlFor = "backend-iso"; lab.textContent = "等时线";
  var step = document.createElement("input");
  step.type = "number"; step.id = "backend-iso-step"; step.min = "1"; step.step = "1"; step.value = "1";
  scanBox.appendChild(on); scanBox.appendChild(lab); scanBox.appendChild(step);
  // 等时面（W3b 切片 2）：开关 + 时间滑块（`level_s`）+ 网格密度。一行，跟等时线并排。
  // ⚠ 只有配了后端才会走到这里（上面 `enabled !== true` 已经 return）⇒ 无配置时 DOM 与今天逐字节等价。
  var sf = document.createElement("input");
  sf.type = "checkbox"; sf.id = "backend-surface";
  var sfl = document.createElement("label");
  sfl.htmlFor = "backend-surface"; sfl.textContent = "等时面";
  // ⚠ 等时面的**时间滑块不在这一行**（2026-10-24 用户口径：「等时面时间滑块移到图3 自己的领域内」）。
  //   它现在长在图3 卡片里（index.html 的 #fig3iso / #fig3level），因为它只影响图3 那张面；
  //   放在顶栏离对象太远，容易让人以为它管着别的图。
  var lvl = $("#fig3level");
  var lvln = $("#fig3leveln");
  if (!lvl) {                       // 老页面/桩 DOM 兜底：没有那个滑块就临时建一个（不进 DOM）
    lvl = document.createElement("input");
    lvl.type = "range"; lvl.min = "1"; lvl.max = "90"; lvl.step = "1";
  }
  // ⚠ 初值兜底：桩 DOM / 老页面取到的 range 可能没有 value（读出来是 ""），
  //   那样 level_s 会变成 1 —— 等时面算在最浅那一层，看起来"有面但位置不对"。
  if (!lvl.value) { lvl.value = "45"; }
  if (!lvln) { lvln = document.createElement("span"); lvln.textContent = "45 s"; }
  scanBox.appendChild(sf); scanBox.appendChild(sfl);
  bar.appendChild(scanBox);
  var st = document.createElement("span");
  st.className = "backend-status"; st.textContent = "连接中…";
  bar.appendChild(st);
  // 「开始计算」（切片 3）：显式跑一轮扫描 —— 等时线（plane + bg，用已选清单）+ 等时面（当前一枚），
  // 按勾选。多弹网格会超同步上限（实测 3 枚 plane = 1032 工况 > 400）⇒ 估网格先行，大格自动改走
  // `/v1/jobs` 任务队列 + 轮询（docs/STAGE-C.md §3 的 v1 接口，后端 8dc6ed7 已有）。
  var run = document.createElement("button");
  run.type = "button"; run.id = "backend-run"; run.className = "backend-run";
  run.textContent = "开始计算";
  bar.appendChild(run);
  // 插到**展示区标题之下、第一张卡片之前**（2026-10-23 改版）：以前插在 `body` 最前面，
  // 新骨架的顶栏是 sticky 的 ⇒ 那一行会被顶栏压住/挤到页头外面。落点由 `#workbench` 兜底。
  var anchor = $("#workbench");
  if (anchor && anchor.parentNode) {
    anchor.parentNode.insertBefore(bar, anchor.nextSibling);
  } else {
    host.insertBefore(bar, host.firstChild);
  }
  // 顶栏状态：配了后端就点亮「后端已配置」，并把状态行的文字同步给 #viewhint。
  var pill = $("#tierpill");
  if (pill) { pill.textContent = "后端"; }
  var hint = $("#viewhint");
  if (hint) { hint.textContent = "已连接 " + base.replace(/^https?:\/\//, ""); }
  var pillState = $("#viewstate");
  if (pillState) { pillState.className = "statepill live"; pillState.textContent = "可叠加等时线"; }
  APPBACKEND.toggle = on; APPBACKEND.stepInput = step; APPBACKEND.status = st;
  APPBACKEND.surfToggle = sf; APPBACKEND.levelInput = lvl; APPBACKEND.levelLabel = lvln;
  APPBACKEND.runBtn = run;
  APPBACKEND.grid = 5;                       // 每轴采样数（= 后端 `DEFAULT_CUBE_N`；5 ⇒ 125 顶点）

  // ============================================ 两个模式（2026-10-24 用户口径）
  // 默认「弹道」：只算所选这几枚的**飞行轨迹**，在图1 的位置画成三维轨迹集合（像空战沙盒那样能转）。
  // 另一个「扫描」：承接原有的等时线 / 等时面 —— 用户必须显式切过去，控件才露出来。
  // 纪律：两个模式共用同一把 busy 闸（一次只跑一件事）；弹道模式下没选弹 ⇒ 「开始计算」禁用，
  // 绝不发空请求；请求失败 ⇒ 图1 回落那张静态图 + 一行可读提示，页面不白屏。
  var MODE = {cur: "traj"};                  // "traj" | "scan"
  var busy = false;
  function trajKeys() {
    return (typeof POOL !== "undefined" && POOL.sel) ? poolBareKeys(POOL.sel) : [];
  }
  function syncRun() {
    run.disabled = busy || (MODE.cur === "traj" && !trajKeys().length);
    modeTraj.disabled = busy; modeScan.disabled = busy;
  }
  APPBACKEND.mode = function () { return MODE.cur; };

  // ---- 图1 卡片抬头随模式换（三维轨迹 vs 能力平面）：只改这两行文本，DOM 不增删 ----
  var HEAD0 = null;
  function headEls() {
    var h2 = document.querySelector("#fig1 .cardtitle h2");
    var p = document.querySelector("#fig1 .cardtitle p");
    if (h2 && p && !HEAD0) { HEAD0 = {h2: h2.textContent, p: p.textContent}; }
    return {h2: h2, p: p};
  }
  // 沙盒已经独立成一张卡（#sandbox），所以**图1 的抬头永远保持「ΔV–β 能力平面」**，
  // 不再随模式改字（2026-10-24 用户口径：沙盒置顶是新的一块，不是替换图1）。
  function syncCardHead() {
    var e = headEls();
    if (!e.h2 || !e.p || !HEAD0) { return; }
    e.h2.textContent = HEAD0.h2;
    e.p.textContent = HEAD0.p;
  }

  // ---- 三维轨迹层：宿主 / 说明 / 图例都由这里运行时建（没配后端 ⇒ 一个节点都不建） ----
  var trajHost = null, trajCap = null, trajLegend = null, trajView = null, trajDead = false;
  var trajTicket = 0, trajDrawn = 0, trajFailed = [];
  function trajStaticImg() {
    var box = $("#fig1box");
    return (box && box.querySelector) ? box.querySelector("img.static") : null;
  }
  function trajStyle() {
    // 配色一律取目录 style（与两张平面图同一套）；背景/强调色取 CSS 变量，本文件不新增色值。
    var s = ((typeof POOL !== "undefined" && POOL.catalog && POOL.catalog.style) || {});
    function cssVar(name, dflt) {
      try {
        var root = (typeof window !== "undefined" && window.document) ? window.document.documentElement : null;
        var v = (root && window.getComputedStyle) ? window.getComputedStyle(root).getPropertyValue(name) : "";
        return String(v || "").trim() || dflt;
      } catch (e) { return dflt; }
    }
    return {
      bg: cssVar("--card", ""),
      grid: s.grid_major || "",
      line: s.point_color || "",
      axisX: s.point_color || "", axisY: s.base_color || "", axisZ: s.nstar_color || "",
      point: s.point_color || "", base: s.base_color || "", text: s.text || ""
    };
  }
  // 一枚弹的颜色：基准弹 = 目录 base_color（绿）；其余同色相派生深浅（不新增色相）。
  function trajColorOf(key, idx, total, st) {
    // 基准弹 = 目录 standard（用户可在左栏换）⇒ 用 base_color（绿）。poolStandard() 已经
    // 把"用户选的那枚还在不在池里"折进去了，别再自己读 POOL.standard（空串会顶掉目录默认值）。
    var base = String(poolStandard() || "");
    if (key && key === base) { return st.base; }
    var c = st.point;
    var T = (typeof window !== "undefined") ? window.TRAJFAN : null;
    if (!T || typeof T.spinHex !== "function" || total < 2) { return c; }
    // ⚠ 2026-10-24 用户口径「加上弹道颜色区分」：原来的"同色相混深浅"在 11 枚同池时
    //   相邻两条几乎一样（都从目录那个红色派生）⇒ 改成**色相等间隔旋转**，
    //   亮/饱和度仍取目录基色，所以配色依旧来自目录、没有新色值字面量。
    return T.spinHex(c, idx, total);
  }
  // 沙盒卡里的挂件（提示行 / 图例 / 播放器）统一插在沙盒卡内，**不再碰图1**。
  function trajInsert(node) {
    var box = $("#sandboxbox");
    if (!box) { return; }
    box.appendChild(node);
  }
  // ⚠ 两种失败要分开（2026-10-24）：硬失败 = 这一层根本起不来（脚本没加载 / 没有 WebGL2），
  //   之后不必再试；软失败 = 这一次请求没成（网络、后端 500、点列形状不对），下一次点「开始计算」
  //   必须还能画 —— 把软失败也钉成 trajDead 会让用户"失败一次之后永远画不出来"。
  // 收掉沙盒：**只隐藏沙盒卡**，三张图原样（2026-10-24 用户口径：静态下只显示三图）。
  function trajResetView() {
    var card = $("#sandbox");
    if (card) { card.hidden = true; card._shown = false; }
    if (trajHost) { trajHost.hidden = true; }
    if (trajCap) { trajCap.hidden = true; }
    if (trajPlayUI) { trajPlayUI.hidden = true; }
    trajTeleHide();
    if (trajLegend) { trajLegend.hidden = true; trajLegend.textContent = ""; }
    cardState("sandboxstate", "未计算", false);
  }
  var trajFailReason = "";                 // 最后一次失败原因（scanRun 汇总时要用）
  function trajFail(text) {
    trajFailReason = String(text || "");
    trajResetView();
    isoStatus(text, true);
  }
  function trajDeadFail(text) {            // 硬失败：层/GL 不可用，之后不再重试
    trajDead = true;
    trajFail(text);
  }
  function trajMount() {
    if (trajView) { return trajView; }
    if (trajDead) { return null; }
    // 沙盒是**独立的置顶卡片**（#sandbox），不再往图1 里塞东西（2026-10-24 用户口径）。
    var box = $("#sandboxbox");
    if (!box) { return null; }
    var T = (typeof window !== "undefined") ? window.TRAJFAN : null;
    if (!T || typeof T.mount !== "function") {
      trajDeadFail("三维轨迹层没加载（traj3d.js 不在同目录）—— 三张图照常");
      return null;
    }
    trajCap = document.createElement("p");
    trajCap.className = "traj3d-cap";
    trajCap.textContent = "左键拖拽旋转 / 滚轮缩放 / 右键或 Shift 拖拽平移 / 双击复位";
    trajHost = document.createElement("div");
    trajHost.className = "traj3d-host";
    trajHost.id = "traj3dhost";
    trajLegend = document.createElement("div");
    trajLegend.className = "traj3d-legend";
    box.appendChild(trajHost);
    box.appendChild(trajCap);
    box.appendChild(trajLegend);
    var v = null;
    // onHover：鼠标压到某条轨迹上时，由三维层回调"选中了哪条线、哪个采样点"，
    // 壳在这里渲染遥测窗格（2026-10-24 用户口径：鼠标放上去才显示）。
    try {
      v = T.mount(trajHost, {chrome: trajStyle(),
                             onHover: function (info, mx, my) { teleHover(info, mx, my); }});
    } catch (e) { v = null; }
    if (!v || !v.available || !v.available()) {
      trajDeadFail("这台浏览器或当前环境不支持 WebGL2 —— 沙盒画不出来，三张图照常");
      return null;
    }
    trajView = v;
    // 调试/自动化验收用：把三维视图挂到 window 上（只读引用，不改变任何行为）。
    try { if (typeof window !== 'undefined') { window.TRAJVIEW = v; } } catch (e) {}
    return v;
  }
  // 沙盒是独立的置顶卡片：显隐**只动这一张卡**，三张图一概不受影响。
  // （2026-10-24 用户口径：静态下无沙盒只显示三图；计算后才把沙盒置顶，三图往后顺延。）
  function trajShow3D(on) {
    var card = $("#sandbox");
    if (card) { card.hidden = !on; }
    if (trajHost) { trajHost.hidden = !on; }
    if (trajCap) { trajCap.hidden = !on; }
    if (trajLegend) { trajLegend.hidden = !on; }
    if (trajPlayUI) { trajPlayUI.hidden = !on; }
    if (!on) { trajTeleHide(); }
    // 首次置顶时把视口带到沙盒，别让人以为"点了没反应"（图还在下面）
    if (on && card && card.scrollIntoView && !card._shown) {
      card._shown = true;
      try { card.scrollIntoView({behavior: "smooth", block: "start"}); } catch (e) {}
    }
  }
  // 后端响应 → 三维轨迹。
  // 点列口径（Lead 2026-10-24 实测）：`[t, x, y, z, v]`，y = 高度、z 是第二个水平轴。
  // 不拿 range 当纵轴：range 是"到目标的剩余距离"（50000 → 0），画出来是反着长的。
  // 只有 3 列（老的 `[t, range, v]`）⇒ 明确说清，不假装画得出来。
  function trajDraw(payload) {
    var cases = (payload && payload.cases) || [];
    if (!cases.length) {
      if (trajView) { trajView.clear(); }
      if (trajLegend) { trajLegend.textContent = ""; }
      trajDrawn = 0;
      trajShow3D(false);
      // ⚠ 状态行必须换掉：否则它会永远停在「正在算 …」，用户以为还在跑（2026-10-24 真浏览器抓到）。
      isoStatus("后端没返回任何轨迹（所选导弹都不在它的弹池里？）—— 三张图照常", true);
      return 0;
    }
    var view = trajMount();
    if (!view) { return 0; }
    var st = trajStyle(), series = [], thin = 0, failed = [];
    cases.forEach(function (c, i) {
      var key = String((c && (c.key || c.label)) || "");
      // ⚠ 单个 case 可以自带 error（那一条算失败，整批不算）—— 后端 2026-10-24 的契约：
      //   "未知 key -> 400；内核不支持 -> 400；单个 case 里也可能带 error"。整批当失败会让
      //   一枚不支持就把其余十条本该画出来的轨迹一起吞掉。
      if (c && c.error) { failed.push((c.label || key) + "：" + c.error); return; }
      // 点列是 5 列 [t, x, y, z, v]：**直接用第 2/3/4 个元素**当世界系坐标（米），不再换算，
      // 也不去取第 6 个（没有 mach 列）。y 是高度、z 在默认迎头场景恒 0（那是物理，不是 bug）。
      var pts = [], ts = [], raw = (c && c.points) || [];
      for (var j = 0; j < raw.length; j++) {
        var p = raw[j];
        if (!p || !p.length) { continue; }
        if (p.length < 4) { thin += 1; continue; }
        var x = +p[1], y = +p[2], z = +p[3], tt = +p[0];
        if (!isFinite(x) || !isFinite(y) || !isFinite(z)) { continue; }
        pts.push([x, y, z]);
        ts.push(isFinite(tt) ? tt : 0);     // 播放器按真实时间推进，不是按点序
      }
      if (pts.length < 2) { failed.push((c.label || key) + "：点数不足"); return; }
      // 遥测（窗格用）：后端 columns 是 t,x,y,z,v,mach,n_g,mass,aoa_deg,range,acc。
      // ⚠ 按**列名下标**取，不写死数字位置 —— 后端以后加列不会把这里悄悄错位。
      var cols = (payload && payload.columns) || [];
      function col(name) {
        var ix = cols.indexOf(name);
        if (ix < 0) { return []; }
        var out = [];
        for (var q = 0; q < raw.length; q++) {
          var rowv = raw[q];
          out.push((rowv && ix < rowv.length && rowv[ix] != null && isFinite(+rowv[ix]))
                   ? +rowv[ix] : null);
        }
        return out;
      }
      series.push({key: key, label: String((c && (c.label || c.key)) || key),
                   color: trajColorOf(key, i, cases.length, st), points: pts, ts: ts,
                   tele: {mach: col("mach"), ng: col("n_g"), mass: col("mass"),
                          aoa: col("aoa_deg"), range: col("range"), acc: col("acc"),
                          v: col("v")},
                   // 命中时间/高度/已飞距离：命中标签与悬停窗格要用（后端 case 里已有，别重算）
                   tHit: (c && c.t_hit != null && isFinite(+c.t_hit)) ? +c.t_hit : null,
                   maxAlt: (c && c.max_alt_m != null && isFinite(+c.max_alt_m)) ? +c.max_alt_m : null,
                   distFlown: (c && c.dist_flown_m != null && isFinite(+c.dist_flown_m))
                              ? +c.dist_flown_m : null});
    });
    if (!series.length) {
      trajFail(thin
        ? "后端返回的是两维点列（[t, 距离, 速度]）—— 三维轨迹需要 [t, x, y, z, v]；沙盒画不出来"
        : ("后端没给出可画的轨迹点" + (failed.length ? "（" + failed.join("；") + "）" : "")
           + "；沙盒画不出来，三张图照常"));
      return 0;
    }
    var n = view.setSeries(series);
    trajDrawn = n;
    if (trajLegend) {
      trajLegend.textContent = "";
      series.forEach(function (s) {
        var sp = document.createElement("span");
        var i2 = document.createElement("i");
        i2.style.background = s.color;                  // 颜色来自目录 style（不是新色值）
        var tx = document.createElement("b");
        tx.textContent = s.label || s.key;
        tx.style.fontWeight = "500";
        sp.appendChild(i2);
        sp.appendChild(tx);
        trajLegend.appendChild(sp);
      });
    }
    trajShow3D(true);
    trajPlayer(series, view);      // 播放器：从发射播到最后一枚命中
    cardState("sandboxstate", "轨迹 " + n + " 条" + (failed.length ? "（" + failed.length + " 条失败）" : ""),
              true);
    trajFailed = failed.slice();
    return n;
  }
  // ---- 播放器（2026-10-24 用户口径：从发射播到最后一枚命中）--------------------
  // 时间轴 = [0, max(t_hit)]；滑块与播放都推进**同一个 progress**，三维层只改一个 uniform，
  // 所以拖滑块是即时的（不重建几何）。标签按"这枚弹到没到"逐个显隐。
  var trajPlayUI = null;
  function trajPlayer(series, view) {
    if (!view || typeof view.setProgress !== "function") { return; }
    var dur = view.duration ? view.duration() : 0;
    if (!(dur > 0)) { trajPlayHide(); return; }
    if (!trajPlayUI) {
      trajPlayUI = document.createElement("div");
      trajPlayUI.className = "traj3d-player";
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "traj3d-play";
      btn.title = "播放：从发射到最后一枚命中";
      var range = document.createElement("input");
      range.type = "range"; range.min = "0"; range.max = "1000"; range.step = "1"; range.value = "1000";
      range.className = "traj3d-seek";
      range.title = "拖动查看任意时刻";
      // 「跳到结束」：用户口径 2026-10-24「那不是步进，是直接到结束」——
      // 不逐帧，一键把播放位置推到末尾（全部轨迹 + 全部命中标签立刻到位）。
      var jump = document.createElement("button");
      jump.type = "button";
      jump.className = "traj3d-jump";
      jump.title = "直接跳到结束（最后一枚命中）";
      jump.textContent = "跳到结束";
      var clock = document.createElement("span");
      clock.className = "traj3d-clock";
      trajPlayUI.appendChild(btn);
      trajPlayUI.appendChild(jump);
      trajPlayUI.appendChild(range);
      trajPlayUI.appendChild(clock);
      trajInsert(trajPlayUI);
      trajPlayUI._btn = btn; trajPlayUI._range = range; trajPlayUI._clock = clock;
      trajPlayUI._jump = jump;
      jump.onclick = function () {
        view.pause(); syncPlayBtn(false);
        view.setProgress(1);
        syncClock(1);
      };
      // 三维层每帧回调 ⇒ 时钟与滑块跟着走（否则只有画面在动，读数停在原地）。
      if (typeof view.onTick === "function") {
        view.onTick(function (p) { syncClock(p); });
      }
      btn.onclick = function () {
        if (view.playing && view.playing()) { view.pause(); syncPlayBtn(false); return; }
        var ok = view.play(function () { syncPlayBtn(false); syncClock(1); });
        syncPlayBtn(!!ok);
      };
      range.oninput = function () {
        view.pause(); syncPlayBtn(false);
        var p = Number(this.value) / 1000;
        view.setProgress(p);
        syncClock(p);
      };
    }
    trajPlayUI.hidden = false;
    trajPlayUI._dur = dur;
    syncPlayBtn(false);
    view.setProgress(1);            // 算完先显示完整轨迹（用户可以直接看结果）
    syncClock(1);
    function syncPlayBtn(on) {
      if (!trajPlayUI) { return; }
      trajPlayUI._btn.textContent = on ? "暂停" : "播放";
      trajPlayUI._btn.className = "traj3d-play" + (on ? " on" : "");
    }
    function syncClock(p) {
      if (!trajPlayUI) { return; }
      var q = Math.max(0, Math.min(1, p));
      var t = q * dur;
      trajPlayUI._clock.textContent = t.toFixed(1) + " / " + dur.toFixed(1) + " s";
      trajPlayUI._range.value = String(Math.round(q * 1000));
      // ⚠ 窗格**不跟播放时间走**（2026-10-24 用户否掉了那种做法）：它只在鼠标压到
      //   某条轨迹上时出现，见 teleHover()。播放只负责推进三维层与时钟。
    }
    trajPlayUI._sync = syncClock;
  }

  // ---- 遥测窗格（2026-10-24 用户口径：「应该是鼠标放上去才显示」）------------
  // ⚠ 它**不是常驻面板**：第一版做成了固定右上角、跟着播放时间走的窗格，用户当场否掉了。
  //   现在的口径：鼠标压在某条轨迹上 ⇒ 在鼠标旁边浮出**那一条**的遥测；移开即消失。
  //   所以它必须放进画布的 overlay 里（位置跟鼠标），而不是图例那一列。
  var trajTeleUI = null;
  function trajTeleEnsure() {
    if (trajTeleUI) { return trajTeleUI; }
    var host = $("#traj3dhost");
    if (!host) { return null; }
    trajTeleUI = document.createElement("div");
    // ⚠ 不要挂 .traj3d-tip：那个类的 b/i 规则会把遥测的逐行排版压成一行（2026-10-24 实测）。
    trajTeleUI.className = "traj3d-tele";
    trajTeleUI.hidden = true;
    host.appendChild(trajTeleUI);          // 覆盖在 canvas 上，用 left/top 定位
    return trajTeleUI;
  }
  function trajTeleHide() {
    if (trajTeleUI) { trajTeleUI.hidden = true; }
  }
  // 在升序时间轴上找 <= t 的最后一个下标（点列是等间距抽稀的，直接用最近点足够）
  function nearestIdx(ts, t) {
    if (!ts || !ts.length) { return -1; }
    var lo = 0, hi = ts.length - 1;
    if (t <= ts[0]) { return 0; }
    if (t >= ts[hi]) { return hi; }
    while (lo + 1 < hi) {
      var mid = (lo + hi) >> 1;
      if (ts[mid] <= t) { lo = mid; } else { hi = mid; }
    }
    return lo;
  }
  function fmtNum(v, d, unit) {
    if (v == null || !isFinite(+v)) { return "—"; }
    return (+v).toFixed(d) + (unit ? " " + unit : "");
  }
  // app.js 里没有自己的 esc（只有 traj3d.js 有）——这里取三维层那份，
  // 取不到就退回最小转义（窗格里全是来自目录/后端的字符串，仍要防 < >）。
  function teleEsc(t) {
    var T = (typeof window !== "undefined") ? window.TRAJFAN : null;
    if (T && typeof T.esc === "function") { return T.esc(t); }
    return String(t == null ? "" : t).replace(/[&<>"']/g, function (c) {
      return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c];
    });
  }
  // 悬停某一条 ⇒ 在鼠标旁浮出**那一条**在**那个采样点**上的遥测。
  // 数值全部来自后端点列（tele），这里不重算任何物理量。
  function teleHover(info, mx, my) {
    if (!info) { trajTeleHide(); return; }
    var box = trajTeleEnsure();
    if (!box) { return; }
    var s = info.series || {};
    var ix = (info.idx != null) ? info.idx : 0;
    var tl = s.tele || {};
    function at(k) { var a = tl[k]; return (a && ix < a.length) ? a[ix] : null; }
    var pt = (s.points && s.points[ix]) ? s.points[ix] : null;
    var tHit = (s.tHit != null) ? +s.tHit : null;
    var tNow = (s.ts && ix < s.ts.length) ? +s.ts[ix] : null;
    box.innerHTML =
      '<b style="color:' + (s.color || "#4a9eff") + '">' + teleEsc(s.label || s.key) + '</b>'
      + '<span>时间：' + fmtNum(tNow, 2, "s") + '</span>'
      + '<span>速度：' + fmtNum(at("v"), 0, "m/s") + '</span>'
      + '<span>马赫：' + fmtNum(at("mach"), 2, "Ma") + '</span>'
      + '<span>高度：' + fmtNum(pt ? pt[1] : null, 0, "m") + '</span>'
      + '<span>过载：' + fmtNum(at("ng"), 2, "G") + '</span>'
      + '<span>加速度：' + fmtNum(at("acc"), 1, "m/s²") + '</span>'
      + '<span>质量：' + fmtNum(at("mass"), 1, "kg") + '</span>'
      + '<span>攻角：' + fmtNum(at("aoa"), 2, "°") + '</span>'
      + '<span>剩余距离：' + fmtNum(at("range"), 0, "m") + '</span>'
      + (tHit != null ? '<span>命中时间：' + fmtNum(tHit, 2, "s") + '</span>' : '')
      + '<span class="k">' + Math.round((info.t || 0) * 100) + '% 航程</span>';
    box.hidden = false;
    // 贴鼠标，靠近右/下边缘时翻到另一侧
    var host = box.parentNode;
    var W = host ? (host.clientWidth || 0) : 0;
    var H = host ? (host.clientHeight || 0) : 0;
    var w = box.offsetWidth || 170, h = box.offsetHeight || 150;
    var px = mx + 16, py = my + 14;
    if (W && px + w > W - 6) { px = Math.max(6, mx - w - 16); }
    if (H && py + h > H - 6) { py = Math.max(6, my - h - 14); }
    box.style.left = px + "px";
    box.style.top = py + "px";
  }
  function trajPlayHide() {
    if (trajPlayUI) { trajPlayUI.hidden = true; }
  }
  // 弹道请求：POST /v1/trajectory（body {keys, tier, scene}），一次拿全（11 枚约 2.5 s）。
  function trajRequest() {
    if (!APPBACKEND.configured) { return; }      // 闸门：没配后端 ⇒ 一个请求都不发
    var keys = trajKeys();
    if (!keys.length) { isoStatus("先在左栏把弹加进「已选导弹」，再点「开始计算」", true); return; }
    var my = ++trajTicket;
    var t0 = Date.now();
    var body = {keys: keys, tier: isoTier(), scene: sceneOf()};
    isoStatus("正在算 " + keys.length + " 枚的轨迹…");
    return fetch(APPBACKEND.url("/v1/trajectory"), {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body)})
      .then(function (r) {
        if (!r.ok) { throw new Error("HTTP " + r.status); }
        return r.json();
      })
      .then(function (payload) {
        if (my !== trajTicket) { return; }          // ⚠ 旧响应作废（后到的不许覆盖新选择）
        if (!payload || payload.ok === false) {
          throw new Error((payload && (payload.error || (payload.errors || []).join("；"))) || "后端没返回轨迹");
        }
        var n = trajDraw(payload);
        if (!n) { return; }                        // 失败文案已由 trajDraw 写
        // 面向使用者：只说画了几条 + 哪几条没成（不报后端名/耗时/缓存）
        var extra = trajFailed.length
          ? ("，" + trajFailed.length + " 条失败：" + trajFailed.join("；")) : "";
        isoStatus("轨迹 " + n + " 条" + extra, !!trajFailed.length);
      })
      .catch(function (e) {
        if (my !== trajTicket) { return; }
        trajDraw(null);
        trajFail("轨迹拿不到（" + ((e && e.message) || e) + "）—— 沙盒画不出来，三张图照常");
      });
  }
  // 只算轨迹。被 scanRun 调用时 busy 已经置真，所以这里不再自己抢闸、也不放开闸
  // （谁置的 busy 谁放开 —— 否则扫描模式跑到一半闸就被这里放开，能连点重复开跑）。
  function trajRun() {
    if (!APPBACKEND.configured) { return Promise.resolve(); }
    if (!trajKeys().length) {
      isoStatus("先在左栏把弹加进「已选导弹」，再点「开始计算」", true);
      return Promise.resolve();
    }
    return trajRequest();
  }

  // 模式切换：只有扫描模式露出那组控件；切回扫描时把三维让位（平面图/静态图照常）。
  function setMode(m) {
    MODE.cur = (m === "scan") ? "scan" : "traj";
    modeTraj.checked = (MODE.cur === "traj");
    modeScan.checked = (MODE.cur === "scan");
    scanBox.hidden = (MODE.cur !== "scan");
    // 等时面滑块长在图3 卡片里 ⇒ 只在扫描模式露出来（计算模式没有"面"可调）。
    var isoBox = $("#fig3iso");
    if (isoBox) { isoBox.hidden = (MODE.cur !== "scan"); }
    syncCardHead();
    if (MODE.cur === "scan") {
      // 扫描模式：沙盒照旧留着（都已经算了就继续显示），只是额外跑等时线/等时面。
      isoStatus("扫描模式：勾选「等时线」或「等时面」后点「开始计算」，轨迹会一并计算");
    } else {
      isoStatus(trajDrawn > 0 ? ("轨迹 " + trajDrawn + " 条") : "点「开始计算」即可绘制所选导弹的飞行轨迹");
    }
    syncRun();
  }
  modeTraj.onchange = function () { setMode("traj"); };
  modeScan.onchange = function () { setMode("scan"); };
  APPBACKEND.setMode = setMode;
  // ---- 等时线请求层（W3b）：只在 `__BACKEND__` 配好时动；防抖 + **旧响应作废** ----
  var isoTimer = {plane: null, bg: null}, isoTicket = {plane: 0, bg: 0};
  // 卡片状态（2026-10-23 改版）：后端算出东西之后，卡片右上角那枚徽标要如实变。
  // 静态时是「静态 · 标称点」；画上等时线/等时面之后换成对应的状态，别让用户以为还是静态图。
  function cardState(id, text, live) {
    var el = $("#" + id);
    if (!el) { return; }
    el.textContent = text;
    el.className = "figstate" + (live ? " live" : "");
  }
  function cardStateFromViews() {
    ["fig1", "fig2"].forEach(function (id) {
      var kind = (id === "fig1") ? "plane" : "bg";
      var v = (typeof POOL !== "undefined" && POOL.views) ? POOL.views[kind] : null;
      var ax = (v && typeof v.axis === "function") ? v.axis() : null;
      var n = (ax && ax.isoDrawn) || 0;
      cardState(id + "state", n ? ("已计算 · 等时线 " + n + " 段") : "静态 · 标称点", !!n);
    });
    var v3 = (typeof POOL !== "undefined" && POOL.views) ? POOL.views.fig3 : null;
    var s = (v3 && typeof v3.surfaceInfo === "function") ? v3.surfaceInfo() : null;
    var tris = (s && s.tris) || 0;
    cardState("fig3state", tris ? ("已计算 · 等时面 " + s.level + " s") : "静态 · 标称点", !!tris);
  }
  // 内部代号 → 给使用者看的图名（别把 plane / bg 这种开发代号暴露在界面上）
  function kindLabel(kind) {
    return kind === "bg" ? "图2" : "图1";
  }
  function isoStatus(text, err) {
    st.textContent = String(text || "");
    if (err) { st.classList.add("err"); } else { st.classList.remove("err"); }
  }
  function isoDraw(kind, payload) {
    var v = (typeof POOL !== "undefined" && POOL.views) ? POOL.views[kind] : null;
    if (!v || typeof v.setOverlay !== "function") { return 0; }
    v.setOverlay(payload);
    cardStateFromViews();
    var ax = (typeof v.axis === "function") ? v.axis() : null;
    return (ax && ax.isoDrawn) || 0;
  }
  function isoTier() {
    var b = (typeof window !== "undefined") ? window.__BACKEND__ : null;
    var t = (b && b.tier) || "fast";
    return (t === "standard" || t === "fast") ? t : "fast";
  }
  // ---- 发射参数（2026-10-23）：照 statshark 的「发射参数」区块 -------------------
  // 单位口径：速度输入是**公里/小时**，发出去转 m/s（后端 missile_solver.Scene 吃 m/s）。
  // 空值一律**不发**那个键（= 用包默认），别发 null / ""。
  var SCENE_FIELDS = [
    ["sp-vm0", "vm0", true], ["sp-alt", "alt_m", false], ["sp-pitch", "launch_pitch_deg", false],
    ["sp-heading", "launch_heading_deg", false], ["sp-tspd", "target_speed_ms", true],
    ["sp-talt", "target_alt_m", false], ["sp-range", "range_m", false],
    ["sp-tbear", "target_bearing_deg", false], ["sp-thead", "target_heading_deg", false],
    ["sp-tpitch", "target_pitch_deg", false]
  ];
  var KMH = 3.6;
  function sceneOf() {
    var out = {};
    SCENE_FIELDS.forEach(function (row) {
      var el = $("#" + row[0]);            // 用 共用的 $()：node 桩只实现了 querySelector
      if (!el) { return; }
      var raw = String(el.value === null || el.value === undefined ? "" : el.value).trim();
      if (raw === "") { return; }                    // 留空 = 不发这个键（用包默认）
      var n = parseFloat(raw);
      if (!isFinite(n)) { return; }
      out[row[1]] = row[2] ? (n / KMH) : n;          // 速度字段 km/h -> m/s
    });
    return out;
  }
  function sceneKey() { return JSON.stringify(sceneOf()); }

  function isoRequest(kind, keys) {
    if (!APPBACKEND.configured) { return; }      // 同上：闸在请求入口再上一道（双保险）
    var my = ++isoTicket[kind];
    var body = {kind: kind, keys: keys, tier: isoTier(),
                iso_step: Math.max(1, Number(step.value) || 1), scene: sceneOf()};
    isoStatus("等时线：正在计算 " + body.keys.length + " 枚…");
    return fetch(APPBACKEND.url("/v1/overlay"), {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body)})
      .then(function (r) {
        if (!r.ok) { throw new Error("HTTP " + r.status); }
        return r.json();
      })
      .then(function (payload) {
        if (my !== isoTicket[kind]) { return; }          // ⚠ 旧响应作废（后到的不许覆盖新选择）
        var n = isoDraw(kind, payload);
        var id = payload.identity || {};
        // 面向使用者：只说"画了几条"，不报缓存命中/耗时/后端名（那是开发自检的信息）。
        isoStatus("等时线 " + (payload.iso_lines || []).length + " 条");
      })
      .catch(function (e) {
        if (my !== isoTicket[kind]) { return; }
        isoStatus("等时线拿不到（" + ((e && e.message) || e) + "）—— 图照常画，不影响其它功能", true);
      });
  }
  // 开关路径（切片 3）：**估网格先行** —— 小格直接算（单弹 plane 24 工况，和今天一样快）；
  // 大格**不悄悄开任务**（勾一下就占服务器跑几十秒太吓人），提示点「开始计算」。
  // 估网格本身也吃 isoTicket：勾选又变了 ⇒ 旧预估到点不作数（isoRequest 自己再发票）。
  function isoAuto(kind, keys, my) {
    fetch(APPBACKEND.url("/v1/estimate?kind=" + encodeURIComponent(kind)
                         + "&keys=" + encodeURIComponent(keys.join(","))))
      .then(function (r) { if (!r.ok) { throw new Error("HTTP " + r.status); } return r.json(); })
      .then(function (est) {
        if (my !== isoTicket[kind]) { return; }          // ⚠ 旧作废：勾选又变了
        if (!est.ok) { throw new Error(est.error || "网格估不出来"); }
        if (est.sync_ok) { isoRequest(kind, keys); return; }
        isoStatus("等时线 " + kindLabel(kind) + "：共 " + est.nodes + " 个工况，请点「开始计算」开始计算");
      })
      .catch(function (e) {
        if (my !== isoTicket[kind]) { return; }
        isoStatus("等时线估不出来（" + ((e && e.message) || e) + "）—— 图照常画，不影响其它功能", true);
      });
  }
  function isoRefresh(kind) {
    if (!APPBACKEND.configured) { return; }      // ⚠ 唯一的"能不能碰后端"的闸：没配就一个请求都不发
    if (!on.checked) { isoDraw(kind, null); isoStatus("等时线：关"); return; }
    var keys = (typeof POOL !== "undefined" && POOL.sel) ? poolBareKeys(POOL.sel) : [];
    if (!keys.length) { isoDraw(kind, null); isoStatus("等时线：请先在左栏选择导弹"); return; }
    var my = ++isoTicket[kind];
    if (isoTimer[kind]) { clearTimeout(isoTimer[kind]); }
    isoTimer[kind] = setTimeout(function () { isoAuto(kind, keys, my); }, 250);   // 防抖（每 kind 各一个：onchange 连调 plane+bg，共享单发会把 plane 的吞掉）
  }
  APPBACKEND.refresh = isoRefresh;
  APPBACKEND.request = isoRequest;
  on.onchange = function () { isoRefresh("plane"); isoRefresh("bg"); };
  step.onchange = function () { isoRefresh("plane"); isoRefresh("bg"); };
  isoStatus("连接中…");

  // ============================================ 等时面（切片 2）：/v1/isosurface + 时间滑块
  // 口径（`docs/STAGE-C.md` §6）：**一次只算一枚弹**（`keys` 给一个），滑块改的是 `level_s`；
  // 后端把立方体按 `(key, tier, grid)` 缓存、`level_s` 不进键 ⇒ 拖滑块只重提面（毫秒级）。
  // 前端这侧同样两件：**防抖**（250 ms，别在拖动中连发）+ **旧响应作废**（后到的不能覆盖新选择）。
  var surfTimer = null, surfTicket = 0;
  function surfDraw(res) {
    var v = (typeof POOL !== "undefined" && POOL.views) ? POOL.views.fig3 : null;
    if (!v || typeof v.setSurface !== "function") { return 0; }
    var n = v.setSurface(res);
    cardStateFromViews();
    return n;
  }
  function surfKey() {
    // ⚠ 等时面是**单弹**的：优先用户点中的那枚（`POOL.current`），否则基准弹，否则已选第一枚。
    var cat = (typeof POOL !== "undefined" && POOL.catalog) ? POOL.catalog : {};
    var keys = (typeof POOL !== "undefined" && POOL.sel) ? poolBareKeys(POOL.sel) : [];
    return String(POOL.current || cat.standard || keys[0] || "");
  }
  function surfRequest() {
    if (!APPBACKEND.configured) { return; }      // 与等时线同口径的守卫：没配就一个请求都不发
    var my = ++surfTicket;
    var key = surfKey();
    if (!key) { surfDraw(null); isoStatus("等时面：先选一枚弹"); return; }
    var body = {keys: [key], tier: isoTier(), level_s: Number(lvl.value) || 1, grid: APPBACKEND.grid, scene: sceneOf()};
    isoStatus("等时面：" + key + " @ " + body.level_s + " s 计算中…");
    return fetch(APPBACKEND.url("/v1/isosurface"), {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body)})
      .then(function (r) {
        if (!r.ok) { throw new Error("HTTP " + r.status); }
        return r.json();
      })
      .then(function (payload) {
        if (my !== surfTicket) { return; }        // ⚠ 旧响应作废（后到的覆盖新选择 = 滑块会"跳回去"）
        var tris = surfDraw(payload);
        var id = payload.identity || {};
        isoStatus("等时面 " + (payload.level_s) + " s · " + (payload.key || key));
      })
      .catch(function (e) {
        if (my !== surfTicket) { return; }
        surfDraw(null);
        isoStatus("等时面拿不到（" + ((e && e.message) || e) + "）—— 散点照常画，不影响其它功能", true);
      });
  }
  function surfRefresh() {
    if (!APPBACKEND.configured) { return; }      // ⚠ 闸门与刷新入口各一道（和等时线同一个形状）
    lvln.textContent = (lvl.value) + " s";
    if (!sf.checked) { surfDraw(null); isoStatus("等时面：关"); return; }
    if (surfTimer) { clearTimeout(surfTimer); }
    surfTimer = setTimeout(function () { surfRequest(); }, 250);   // 防抖：拖滑块时不连发
  }
  APPBACKEND.surfaceRefresh = surfRefresh;
  APPBACKEND.surfaceRequest = surfRequest;
  sf.onchange = function () { surfRefresh(); };
  lvl.oninput = function () { lvln.textContent = (lvl.value) + " s"; };
  lvl.onchange = function () { surfRefresh(); };
  // ============================================ 扫描（切片 3）：「开始计算」+ /v1/jobs 任务
  // 口径（docs/STAGE-C.md §3 接口 v1）：按钮按当前勾选**顺序**跑一轮：等时面（当前那一枚）→
  // 等时线 plane → bg（用「已选导弹」清单）。每段等时线先 GET /v1/estimate：`sync_ok` 直发
  // /v1/overlay（同步）；否则 POST /v1/jobs 跑任务 + 每 1 s 轮询（state running → done/error，
  // progress 0..1），done 才落笔。纪律：① 运行中禁用全部后端控件（防连点重复开跑）；
  // ② `scanTicket` 旧作废 —— 新一轮、选池/当前弹变化（invalidate）都会把在跑的轮次（含轮询）
  // 与迟到响应整体作废；③ 失败一行可读提示，散点与静态图不受影响。
  var scanTicket = 0, scanDrawn = {plane: false, bg: false, surface: false}, scanPollFails = 0;
  function scanBusy(b) {
    // 「开始计算」的禁用态由 syncRun() 统一算（它还要管"弹道模式下没选弹 ⇒ 禁用"），
    // 其余扫描控件在这里各自开关。
    on.disabled = b; sf.disabled = b; step.disabled = b; lvl.disabled = b;
    busy = !!b; syncRun();
  }
  function scanOverlay(kind, keys, my, next) {
    if (my !== scanTicket) { return; }                 // 旧轮次：连估网格都不必了
    isoStatus("等时线 " + kindLabel(kind) + "：正在计算…");
    fetch(APPBACKEND.url("/v1/estimate?kind=" + encodeURIComponent(kind)
                         + "&keys=" + encodeURIComponent(keys.join(","))))
      .then(function (r) { if (!r.ok) { throw new Error("HTTP " + r.status); } return r.json(); })
      .then(function (est) {
        if (my !== scanTicket) { return; }             // ⚠ 旧作废：新一轮已开始
        if (!est.ok) { throw new Error(est.error || "网格估不出来"); }
        if (est.sync_ok) {
          isoStatus("等时线 " + kindLabel(kind) + "：共 " + est.nodes + " 个工况，直接计算…");
          return isoRequest(kind, keys).then(
            function () { if (my === scanTicket) { scanDrawn[kind] = true; } next("等时线 " + kind); },
            function () { next("等时线 " + kind + " 失败"); });   // 失败文案由 isoRequest 自己写
        }
        isoStatus("等时线 " + kindLabel(kind) + "：共 " + est.nodes + " 个工况，正在计算…");
        return fetch(APPBACKEND.url("/v1/jobs"), {
            method: "POST", headers: {"Content-Type": "application/json"},
            // ⚠ scene 必须一起发：11 弹的池子（默认）走的就是这条**任务队列**，
            //   不带 scene 的后果是"改了发射参数、图纹丝不动"，而且没有任何报错。
            body: JSON.stringify({op: "overlay", kind: kind, keys: keys, tier: isoTier(),
                                  iso_step: Math.max(1, Number(step.value) || 1),
                                  scene: sceneOf()})})
          .then(function (r) { if (!r.ok) { throw new Error("HTTP " + r.status); } return r.json(); })
          .then(function (j) {
            if (my !== scanTicket) { return; }
            scanPoll(j.job_id, my, kind, next);
          });
      })
      .catch(function (e) {
        if (my !== scanTicket) { return; }
        isoStatus("等时线 " + kind + " 拿不到（" + ((e && e.message) || e) + "）—— 图照常画，不影响其它功能", true);
        next("等时线 " + kind + " 失败");
      });
  }
  function scanPoll(id, my, kind, next) {
    if (my !== scanTicket) { return; }                 // ⚠ 旧轮次的轮询到点也不再发
    fetch(APPBACKEND.url("/v1/jobs/" + encodeURIComponent(id)))
      .then(function (r) { if (!r.ok) { throw new Error("HTTP " + r.status); } return r.json(); })
      .then(function (s) {
        if (my !== scanTicket) { return; }
        scanPollFails = 0;
        if (s.state === "running") {
          isoStatus("等时线 " + kind + "：任务 " + Math.round((s.progress || 0) * 100) + "%…");
          // ⚠ 2 s 一轮（30 次/分）—— 后端限流默认 60/min + burst 12，1 s 一轮的全池长任务
          //   必撞 429（全池 plane ≈ 1032 工况，fast 档要跑十几秒到几分钟）。
          setTimeout(function () { scanPoll(id, my, kind, next); }, 2000);
          return;
        }
        if (s.state === "done") {
          var res = s.result || {};
          var n = isoDraw(kind, res);
          scanDrawn[kind] = true;
          isoStatus("等时线 " + kind + "：" + (res.iso_lines || []).length + " 层 · " + n + " 段 · 任务完成");
          next("等时线 " + kind);
          return;
        }
        throw new Error(s.error || ("任务 " + s.state));
      })
      .catch(function (e) {
        if (my !== scanTicket) { return; }
        // 偶发的限流/网络抖动不轻易判死：退避重试几轮，还不行才报失败（任务还在服务器上跑）
        scanPollFails += 1;
        if (scanPollFails <= 5) {
          isoStatus("等时线 " + kind + "：轮询抖了一下（" + ((e && e.message) || e) + "），重试…");
          setTimeout(function () { scanPoll(id, my, kind, next); }, 3000);
          return;
        }
        isoStatus("等时线 " + kind + " 任务失败（" + ((e && e.message) || e) + "）—— 图照常画，不影响其它功能", true);
        next("等时线 " + kind + " 失败");
      });
  }
  // ⚠ 2026-10-24 用户口径（重写分派）：
  //   「计算模式而非扫描模式下应仅计算轨迹随后置顶显示沙盒，3 图往后顺延但无等时线、面保持静态。
  //     扫描模式下同上但添加等时线、面。」
  //   ⇒ 两个模式**都先算轨迹并置顶沙盒**；差别只在扫描模式额外跑等时线/等时面。
  function scanRun() {
    if (!APPBACKEND.configured || run.disabled) { return; }   // 闸门双保险 + 运行中连点无效
    var scanMode = (MODE.cur === "scan");
    // 扫描模式：没勾任何层就没有可扫的东西（轨迹照算，但不该让人以为勾选被忽略了）
    var wantIso = scanMode && !!on.checked, wantSurf = scanMode && !!sf.checked;
    if (scanMode && !wantIso && !wantSurf) {
      isoStatus("先勾「等时线」或「等时面」，再点开始计算"); return;
    }
    var keys = (typeof POOL !== "undefined" && POOL.sel) ? poolBareKeys(POOL.sel) : [];
    var skey = surfKey();
    if (!keys.length) { isoStatus("先在左栏把弹加进「已选导弹」，再开始计算"); return; }
    if (wantSurf && !skey) { isoStatus("等时面：先选一枚弹"); return; }
    var my = ++scanTicket;
    scanBusy(true);
    var t0 = Date.now(), parts = [], steps = [];
    // ① 两个模式都先算轨迹（沙盒置顶）
    steps.push(function (next) {
      if (my !== scanTicket) { return; }
      var p = trajRun();
      var go = function (v) {
        if (my !== scanTicket) { return; }
        // ⚠ 有弹算失败时必须如实写出来（"轨迹 2 条"会让人以为全成了）。
        // ⚠ 有弹算失败时必须如实写出来，并点名原因（"轨迹 2 条"会让人以为全成了）。
        var nf = (trajFailed && trajFailed.length) || 0;
        var why = nf ? ("：" + trajFailed.join("；"))
                  : (!trajDrawn && trajFailReason) ? ("（" + trajFailReason + "）") : "";
        parts.push("轨迹 " + (trajDrawn || 0) + " 条"
                   + (nf ? "（" + nf + " 条失败" + why + "）" : why));
        next("轨迹");
      };
      if (p && typeof p.then === "function") { p.then(go, go); } else { go(); }
    });
    if (wantSurf) {
      steps.push(function (next) {
        if (my !== scanTicket) { return; }
        var p = surfRequest();                          // 自己发票 + 状态文案（切片 2 的层）
        var go = function () { if (my === scanTicket) { scanDrawn.surface = true; } next("等时面"); };
        if (p && typeof p.then === "function") { p.then(go, go); } else { go(); }
      });
    }
    if (wantIso) {
      ["plane", "bg"].forEach(function (kind) {
        steps.push(function (next) { scanOverlay(kind, keys, my, next); });
      });
    }
    (function stepNext(i) {
      if (my !== scanTicket) { return; }                // 旧轮次到此为止（invalidate 已把按钮放开）
      if (i >= steps.length) {
        scanBusy(false);
        parts.push("用时 " + ((Date.now() - t0) / 1000).toFixed(1) + " s");
        isoStatus("计算完成：" + parts.join(" · "));
        return;
      }
      steps[i](function (part) {
        if (my !== scanTicket) { return; }
        parts.push(String(part || ""));
        stepNext(i + 1);
      });
    })(0);
  }
  // 「开始计算」按当前模式分派（2026-10-24）：弹道 → /v1/trajectory；扫描 → 原有那套
  // 等时线（plane + bg）+ 等时面。两个模式共用同一把 busy 闸，一次只跑一件事。
  // 两个模式都走 scanRun（它内部先算轨迹，扫描模式再叠等时线/等时面）。
  run.onclick = function () { scanRun(); };
  // 初值：默认「弹道」（控件组按模式显示/隐藏，状态行给一句可读说明）
  setMode("traj");
  // 选池 / 当前弹变化（`poolSet` / `poolPickCurrent` 调）：收掉已画层 + 作废在跑轮次 ——
  // 层必须**严格随输入**，绝不允许「上一批弹的等时线叠在这一批的散点上」。boot 首次铺选择时
  // 什么都没画也没在跑 ⇒ 静默跳过（不然一开页就先吃一条提示）。
  APPBACKEND.invalidate = function (why) {
    syncRun();                    // 选池变了 ⇒ 「开始计算」的禁用态跟着变（0 弹必须禁用）
    // 弹道这一侧也严格随输入：选池一变，图1 上的三维轨迹就不是这一批弹的了 ⇒ 收掉。
    // （先判"有没有东西要收"，不然 boot 首次铺选择时会先吃一条提示。）
    var hadTraj = trajDrawn > 0 || trajTicket > 0;
    if (hadTraj) {
      trajTicket++;                                    // 在跑的弹道请求作废
      if (trajView) { trajView.clear(); }
      trajDrawn = 0;
      if (trajLegend) { trajLegend.textContent = ""; }
      trajShow3D(false);        // 只收沙盒卡，三张图不受影响
    }
    if (!scanDrawn.plane && !scanDrawn.bg && !scanDrawn.surface && !run.disabled && !hadTraj) { return; }
    scanTicket++;                                      // 在跑的轮次（含 jobs 轮询）全部作废
    scanBusy(false);
    isoDraw("plane", null); isoDraw("bg", null); surfDraw(null);
    scanDrawn.plane = false; scanDrawn.bg = false; scanDrawn.surface = false;
    isoStatus((why || "选择变了") + " —— 点「开始计算」重算");
  };
  if (typeof window !== "undefined") { window.APPBACKEND = APPBACKEND; }
})();
// #region-backend-end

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

// 左栏的高度/初速 → 渲染器的参考工况（2026-12-06 用户口径「左栏联动」）：
// 图1 的灰色参考虚线/圆点、图2 的两个空心环、截线的初始值都从这一份走。
function manApplyRef() {
  var M2 = window.MANEUVER2D, d = manData();
  if (M2 && d && typeof M2.setRef === "function") {
    M2.setRef(d, manLaunchAlt(), manLaunchSpeed());
  }
}

function manSyncEnv() {
  manApplyRef();
  var tag = $("#man3env");
  if (tag) { setText(tag, manEnvText()); }
  // 图1/图2 的参考点同样取左栏（高度 + 初速 → 动压），与沙盒共用一份输入。
  var t1 = $("#man1env");
  if (t1) {
    var grid = manData() || {};
    var a = manLaunchAlt(), v = manLaunchSpeed();
    var qkpa = null;
    var M2 = window.MANEUVER2D;
    if (M2 && typeof M2.refOf === "function") {
      // q = ½ρ(h)v²，ρ 取大气表在**当前高度**的插值（不再用固定的 10 km 那个 ρ）。
      var rr = M2.refOf(grid);
      if (rr && isFinite(+rr.q_kpa)) { qkpa = +rr.q_kpa; }
    }
    var txt = (a / 1000).toFixed(2).replace(/\.?0+$/, "") + " km · " +
              v.toFixed(0) + " m/s";
    if (qkpa !== null) { txt += " · q≈" + qkpa.toFixed(1) + " kPa"; }
    setText(t1, txt);
  }
  var t2 = $("#man2env");
  if (t2) { setText(t2, manEnvText()); }
}

/* 图1 截线滑块（2026-12-06）：与图上的竖线同值双向同步。
   图2 只画截线那一个动压，所以拖动时只就地换曲线（maneuver2d.js 的 _envApply/_qaxApply），
   不整页重画 —— 拖动才跟手。 */
function manSyncCut() {
  var M2 = window.MANEUVER2D;
  var d = manData();
  var inp = $("#man1qcut"), out = $("#man1qval");
  if (!M2 || !d || !inp) { return; }
  var qs = (d.q_kpa || []).map(function (q) { return +q; })
                          .filter(function (q) { return isFinite(q) && q > 0; });
  if (!qs.length) { return; }
  var q = (typeof M2.qCutValue === "function") ? M2.qCutValue(d) : qs[0];
  inp.min = String(qs[0]);
  inp.max = String(qs[qs.length - 1]);
  inp.step = "0.5";
  inp.value = String(q);
  if (out) { setText(out, q.toFixed(1) + " kPa"); }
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
  var missing = [];
  (keys || []).forEach(function (k) {
    var it = poolNorm(k);
    if (!it) { return; }
    var lab = poolInstName(it);
    if (it.tag && !manHasMissile(it.key, it.tag)) { missing.push(lab); return; }
    if (!trackKeys[String(it.key)]) { missing.push(lab); }
  });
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
    "这是带发动机的真实发射：推力、质量、阻力随时间变化，从载机初速起飞。不含自动高抛；弹离架后先按该弹 delay_s 直飞（引擎/气动/积分照常），延迟结束才开始给满过载指令。",
    "◇ 开始机动：时间 t = delay_s（guidance.warmUpTime + guidanceAutopilot.timeOut），位置 = 该弹俯视轨迹在 t 时刻的插值。左下角插图把「发射 → 开始机动 → 之后一小段」局部放大（x / z 同比例；左下角按钮可隐藏/显示），每个菱形旁直接标出「时间s · 距发射点m」（如 1.0s · 369m），标签文字颜色与该弹曲线一致；悬停菱形看 x / z 坐标。",
    "9X / R-73 / R-74 等使用分段 PID（guidanceAutopilot.pid0…）：内核仍按时间表插值 PID 增益；这些弹 warmUpTime=1.0 s，1.0 s 内直飞、之后指令开启，再加上 PID 响应，看起来会先直飞一段再猛拉。沙盒保留内核 PID，没有另加经验延迟。",
    "环境参数取左栏的发射高度与发射速度；轨迹在构建期按网格解算，这里双线性插值（实测残差 ≤ 约 1% 半径）。",
    "缩放与拖动只在框线内响应：在图框里滚轮缩放（以指针为锚），放大后按住拖动平移，双击复位；也可用右上角 − / ＋ / ⟲。框线外滚轮照常滚页面。",
    "局部放大图像图片对象一样可以改大小：拖四边只改那一维，拖四角同时改宽高（边框整圈都能抓）；最小 180×120，不会拖出主画区或压住左下开关。改过的尺寸在重画/切弹/主图缩放后保留。",
    "框线外滚轮照常滚页面 —— 这条是 2026-12-04 用户口径改的（以前绑整块卡片，误触太容易）。",
    "比例只有一个，所以放大后圆还是圆。",
    missing.length ? ("这些型号没有预计算轨迹（沙盒只跑默认 11 弹池）：" + missing.join("、"))
      : ("网格：高度 " + (alts.length ? (alts[0] / 1000) + "–" + (alts[alts.length - 1] / 1000) + " km" : "—") +
         "、初速 " + (spds.length ? spds[0] + "–" + spds[spds.length - 1] + " m/s" : "—") +
         "；超出按边界取。")
  ]);
}

// 沙盒的当前缩放倍数（卡片标题栏的小标签）：视口由 MANEUVER3D 管，这里只读状态。
function manSyncZoom() {
  var tag = $("#man3zoom"), host = $("#man3host"), M3 = window.MANEUVER3D;
  if (!tag) { return; }
  var k = 1;
  if (M3 && typeof M3.viewStateOf === "function" && host) {
    var v = M3.viewStateOf(host);
    k = v && isFinite(+v.k) ? +v.k : 1;
  }
  var zoomed = k > 1.0001;
  tag.hidden = !zoomed;
  if (zoomed) { setText(tag, "缩放 " + k.toFixed(2) + "×"); }
}

function manRender() {
  manApplyRef();
  var d = manData();
  // 实例数组 [{key, tag}]（P2）：历史版本由渲染器经 VERSIONSTORE.maneuverOf 取；加载中先不画、
  // 失败回退本地数据并在图例/曲线上注明。
  var insts = (typeof POOL !== "undefined" && POOL.sel) ? POOL.sel.map(poolNorm).filter(Boolean) : [];
  var keys = insts.map(function (it) { return {key: String(it.key), tag: it.tag || null}; });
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
  manSyncCut();
  try {
    if (M3 && typeof M3.render === "function") {
      M3.render($("#man3host"), d, keys, baseKey, manLaunchAlt(), manLaunchSpeed());
      manState("man3state", "已渲染 " + keys.length + " 枚");
      manSyncEnv();
      manSyncZoom();
    } else { bad.push("maneuver3d.js 没加载（图3 画不出来）"); }
  } catch (e) { bad.push("图3：" + ((e && e.message) || e)); }
  manNotes(d, insts);
  manVersionNote(insts);
  if (bad.length) { msg(bad.join("；"), "err"); }
}
// 机动页的数据版本提示（P2）：加载中/失败的归档实例在机动三图上方给一行可读状态。
function manVersionNote(insts) {
  var box = $("#manver");
  if (!box) { return; }
  var lines = [];
  (insts || []).forEach(function (it) {
    if (!it.tag) { return; }
    var stt = poolVerText(it);
    var nm = poolInstName(it);
    if (stt.err || /加载中/.test(stt.text)) { lines.push(nm + "：" + stt.text); }
  });
  setText(box, lines.join("；"));
  if (!lines.length && /加载中/.test(String(box.textContent || ""))) {
    // 提示条消失（从加载中→就绪）时清掉旧文字，下次加载再重新出现
    setText(box, "");
  }
  box.hidden = !lines.length;
  box.className = "man-ver" + (lines.some(function (t) { return /失败|没有这枚/.test(t); }) ? " err" : "");
}
// 该实例在机动数据里有没有预计算包线/轨迹（加载中/失败按本地数据判断）。
function manHasMissile(key, tag) {
  var V = poolVS(), d = manData();
  if (tag) {
    if (!V || typeof V.maneuverOf !== "function") { return false; }
    var w = V.maneuverOf(tag);
    if (!w || !w.data) { return false; }
    d = w.data;
  }
  return !!d && (d.missiles || []).some(function (r) { return r && String(r.key) === String(key); });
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
  // 机动沙盒视口按钮：走 2026-12-31 从零重建的 M3 视口 API（zoomBy 以图心为锚并自行重画）。
  // 滚轮缩放（以指针为锚）与按住拖动平移都在 maneuver3d.js 里；按钮只是同一套状态的两个入口。
  // 视口一变（滚轮/拖动/按钮），渲染器就回调这里刷新标题栏的「缩放 N×」标签。
  var host = $("#man3host");
  if (window.MANEUVER3D) { window.MANEUVER3D.onViewChange = function () { manSyncZoom(); }; }
  function zoomBy(factor) {
    var M3 = window.MANEUVER3D;
    if (!M3 || typeof M3.zoomBy !== "function" || !host) { return; }
    M3.zoomBy(host, factor);
  }
  if ($("#man3zin")) { $("#man3zin").onclick = function () { zoomBy(1.35); }; }
  if ($("#man3zout")) { $("#man3zout").onclick = function () { zoomBy(1 / 1.35); }; }
  if ($("#man3zreset")) {
    $("#man3zreset").onclick = function () {
      var M3 = window.MANEUVER3D;
      if (M3 && typeof M3.resetView === "function" && host) { M3.resetView(host); }
    };
  }
  // ⚠ 2026-12-04 用户口径：**机动性能页的图1 不再缩放**（滚轮/按钮/双击全部撤掉）。
  //   起因是误触：滚轮绑在整块卡片上，想滚页面时指针一进图区就被吃掉。
  //   图2 本来就缩放，现在两张一致；`maneuver2d.js` 里那四个出口也一并删了。
  //   图3（沙盒）保留缩放，但**只在框线内**响应 —— 判定在 `maneuver3d.js` 的 `insidePlot()`。
  // 图1 截线的滑杆与回调（2026-12-06）：滑杆 → setQCut → 两张图就地更新；拖动竖线则反过来同步滑杆。
  if ($("#man1qcut")) {
    $("#man1qcut").oninput = function () {
      var M2 = window.MANEUVER2D, d = manData();
      if (M2 && d && typeof M2.setQCut === "function") { M2.setQCut(+this.value, d); }
    };
  }
  var M2cut = window.MANEUVER2D;
  if (M2cut && !M2cut.onQChange) {
    M2cut.onQChange = function (q) {
      var inp = $("#man1qcut"), out = $("#man1qval");
      if (inp && +inp.value !== q) { inp.value = String(q); }
      if (out) { setText(out, q.toFixed(1) + " kPa"); }
      if (typeof M2cut._envApply === "function") { M2cut._envApply(q); }
      if (typeof M2cut._qaxApply === "function") { M2cut._qaxApply(q); }
    };
  }
  manSyncEnv();
  manRender();
  figToolsBoot();
}
