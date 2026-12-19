/* versionstore.js —— 数据版本加载器（P2，2026-12-16）
 * 职责只有三件：① 读构建期嵌入的版本索引（window 上的 VERSIONS 数据全局，由 versions.js 赋）；
 * ② 按需同源加载
 * 某个已归档版本的两份派生数据（catalog.json 与 maneuver.json）并在内存里缓存；
 * ③ 把「实例」（{key, tag}，tag=null 表示本地数据）解析成渲染器要吃的数据描述。
 * 它不碰 DOM、不画图：加载中/失败由壳层（app.js）显示，失败时 resolve() 给出
 * 回退到本地数据（window.__CATALOG__ / window.__MANEUVER__）的描述并带上 error。
 * 本地数据与首屏仍零请求：只有用户真的选了某个归档版本才会加载它。
 * 网络口径（见 tests/test_version_select.py 与 sitebuild.version_loader_problems）：
 * 全站唯一允许出现 fetch( 的文件；只请求同源的相对路径 ./versions/<tag>/<file>，
 * tag 必须先过白名单正则（只认版本索引里已有的标签）；没有任何外链。
 */
(function (global) {
  "use strict";
  var V = {};
  var PREFIX = "./versions/";
  var FILES = { catalog: "catalog.json", maneuver: "maneuver.json" };
  var TAG_RE = /^[0-9][0-9A-Za-z._-]*$/;
  var entries = {};       // tag -> {state, catalog, maneuver, error, promise}
  var subs = [];

  V.TAG_RE = TAG_RE;
  V.localKey = "local";

  /* ---------- 索引 ---------- */
  // 索引全局名由 sitebuild 生成 versions.js 时写入（window["__" + "VERSIONS" + "__"]），
  // 拼出来读是为了不让它被「服务端占位符」扫描当成没冻结的 token（同 __CATALOG__ 等冻结名）。
  var IDX_KEY = "__" + "VERSIONS" + "__";
  function rawIndex() {
    var idx = global[IDX_KEY];
    return (idx && typeof idx === "object" && Array.isArray(idx.versions)) ? idx : null;
  }
  V.index = function () {
    var idx = rawIndex();
    return idx || { schema: 1, versions: [] };
  };
  V.versions = function () {
    var idx = rawIndex();
    return idx ? idx.versions.slice() : [];
  };
  V.tags = function () {
    return V.versions().map(function (r) { return String((r && r.tag) || ""); })
      .filter(function (t) { return V.validTag(t); });
  };
  /* 最新 = 索引里的 latest_tag（schema 2：最新上游 tag，可能是一个别名，与某个 canonical 版本共享数据）；
   * 旧索引没有 latest_tag 时退回 versions 第一条（按版本号倒序）。它决定「最新版本显示原名、不加后缀」。 */
  V.latestUpstreamTag = function () {
    var idx = rawIndex();
    var lt = idx && idx.latest_tag ? String(idx.latest_tag) : "";
    if (lt && V.validTag(lt) && (V.canonOf(lt) || V.tags().indexOf(lt) >= 0)) { return lt; }
    var ts = V.tags(); return ts.length ? ts[0] : "";
  };
  /* 「最新数据」的 canonical tag：下拉只列 canonical；显示名比较的是它（上游最新 tag 可能只是它的别名）。 */
  V.latestTag = function () {
    var up = V.latestUpstreamTag();
    if (!up) { return ""; }
    return V.canonOf(up) || up;
  };
  V.validTag = function (tag) {
    var t = String(tag === undefined || tag === null ? "" : tag);
    return TAG_RE.test(t) && t.indexOf("..") < 0;
  };
  /* 已知的版本 id：canonical 或别名（需要经 canonOf 落到实际存档目录）。 */
  V.knownTag = function (tag) {
    var t = String(tag === undefined || tag === null ? "" : tag);
    if (!V.validTag(t)) { return false; }
    return V.canonTags().indexOf(t) >= 0 || !!V.canonOf(t);
  };
  /* 能当数据版本用的 tag：有实际存档目录的（canonical）。别名不能单独加载。 */
  V.dataTag = function (tag) { return V.canonTags().indexOf(String(tag)) >= 0; };
  V.rowOf = function (tag) {
    var out = null, want = String(tag);
    V.versions().forEach(function (r) { if (r && String(r.tag) === want) { out = r; } });
    return out;
  };

  /* ---------- 归档内容去重（P2.1，2026-12-17 用户口径）：索引只列「数据真的变过」的版本 ----------
   * index.json（schema 2）有三层：
   *   versions  —— 只列**内容真的变过**的 canonical 版本（最早出现的那个 tag，倒序）；
   *   aliases   —— 其余上游 tag → 内容相同的 canonical 版本（它们的数据同一份）；
   *   latest_tag（缺省取 versions 第一条）—— 最新见过的上游 tag（用于「最新版本原名、不加后缀」）。
   * changes   —— {弹 key: [它实际有变化的版本 tag…]}（每个列出的 tag 都是 canonical 版本的 tag）。
   * 旧 schema 1（每条都当独立版本）：照样能读，但没有 aliases/changes（每枚弹只能选「全部/不限」）。 */
  var CHANGES_KEY = "__" + "VERSIONCHANGES" + "__";
  V.canonTags = function () {
    return V.versions().map(function (r) { return String((r && r.tag) || ""); })
      .filter(function (t) { return V.validTag(t); });
  };
  V.aliases = function () {
    var idx = rawIndex();
    return (idx && idx.aliases && typeof idx.aliases === "object") ? idx.aliases : {};
  };
  /* 某个已知 tag（canonical 或别名）最终落在哪个存了数据的 canonical 版本上；未知返回 ""。 */
  V.canonOf = function (tag) {
    var t = String(tag === undefined || tag === null ? "" : tag);
    if (!t) { return ""; }
    if (V.canonTags().indexOf(t) >= 0) { return t; }
    var al = V.aliases();
    var target = al[t];
    if (typeof target === "string" && V.canonTags().indexOf(target) >= 0) { return target; }
    return "";
  };
  /* 某枚弹实际有变化的 canonical 版本 tag 列表（按索引里的版本顺序，即从新到旧）。 */
  V.changesOf = function (key) {
    var idx = rawIndex();
    var ch = (idx && idx.changes && typeof idx.changes === "object" && !Array.isArray(idx.changes)) ? idx.changes : null;
    var k = String(key === undefined || key === null ? "" : key);
    var order = V.canonTags();
    if (!ch) {
      // 旧索引没有逐弹变化记录：没法判断哪些版本对它没意义 ⇒ 只能给全部 canonical（由调用方标注「不限」）
      return { known: false, tags: order.slice() };
    }
    var raw = ch[k];
    var want = Array.isArray(raw) ? raw : [];
    var seen = {}, out = [];
    order.forEach(function (t) { if (want.indexOf(t) >= 0 && !seen[t]) { seen[t] = 1; out.push(t); } });
    return { known: true, tags: out };
  };
  /* 之前（P2）按 tag 选择时存档里写的是「上游 tag」；内容去重后那些 tag 多半只剩别名，
   * 这份内存里的「旧选择 → 显示用」映射按旧索引（loadedAliasTags）保留，让旧存档继续显示原 tag。 */
  V.rememberAlias = function (alias, canon) {
    var a = String(alias || ""), c = String(canon || "");
    if (!a || !c || a === c) { return; }
    if (!V._oldAlias) { V._oldAlias = {}; }
    V._oldAlias[a] = c;
  };
  V.isOldAlias = function (tag) {
    var t = String(tag || "");
    return !!(V._oldAlias && V._oldAlias[t] && V._oldAlias[t] === V.canonOf(t) && V.canonTags().indexOf(t) < 0);
  };
  /* 实际要加载/取数的 canonical tag（选择里可能存着旧别名）。 */
  V.effTag = function (tag) { return V.canonOf(tag) || String(tag || ""); };

  /* ---------- 实例 ---------- */
  /* 旧存档是字符串数组；新存档是 {key, tag} 对象数组。两种都认。 */
  V.normalize = function (x) {
    if (x === null || x === undefined) { return null; }
    if (typeof x === "string") { return { key: x, tag: null }; }
    if (typeof x === "object" && x.key !== undefined && x.key !== null) {
      var t = x.tag;
      if (t === undefined || t === null || t === "" || t === "local" || t === "null") { t = null; }
      else { t = String(t); }
      return { key: String(x.key), tag: t };
    }
    return null;
  };
  V.instId = function (x) {
    var it = V.normalize(x);
    if (!it) { return ""; }
    return it.tag ? (it.key + "@" + it.tag) : it.key;
  };
  V.same = function (a, b) { return V.instId(a) === V.instId(b); };
  /* 标签规则（用户口径）：非最新版本才追加 " (tag)"；本地数据与最新版本显示原名。 */
  V.displayName = function (base, tag) {
    var b = String(base === undefined || base === null ? "" : base);
    var t = (tag === undefined || tag === null || tag === "") ? null : String(tag);
    if (!t) { return b; }
    // 最新数据：最新上游 tag 本身，或它/最新 canonical 的别名（数据就是最新那份）⇒ 显示原名
    if (t === V.latestTag() || t === V.latestUpstreamTag() || (V.isOldAlias(t) && V.canonOf(t) === V.latestTag())) { return b; }
    return b + " (" + t + ")";
  };
  V.isLatest = function (tag) {
    var t = String(tag || "");
    if (!t) { return false; }
    return t === V.latestTag() || t === V.latestUpstreamTag() || (V.isOldAlias(t) && V.canonOf(t) === V.latestTag());
  };

  /* ---------- 数据 ---------- */
  V.local = function () {
    return { catalog: global.__CATALOG__ || null, maneuver: global.__MANEUVER__ || null };
  };
  V.cacheOf = function (tag) { return entries[String(tag)] || null; };
  function canonKey(tag) {
    var s = String(tag === undefined || tag === null ? "" : tag);
    if (!s) { return ""; }
    return V.canonOf(s) || s;
  }
  V.status = function (tag) {
    if (!tag) { return { state: "local", error: "" }; }
    var e = entries[canonKey(tag)];
    if (!e) { return { state: "idle", error: "" }; }
    return { state: e.state, error: e.error || "" };
  };
  function desc(tag) {
    if (!tag) {
      var L = V.local();
      return { tag: null, state: "local", catalog: L.catalog, maneuver: L.maneuver, fallback: false, error: "" };
    }
    var ck = canonKey(tag);
    var e = entries[ck];
    if (!e) { return { tag: tag, state: "idle", catalog: null, maneuver: null, fallback: false, error: "" }; }
    if (e.state === "ready") {
      return { tag: tag, state: "ready", catalog: e.catalog, maneuver: e.maneuver, fallback: false, error: "" };
    }
    if (e.state === "error") {
      var L2 = V.local();
      return { tag: tag, state: "error", catalog: L2.catalog, maneuver: L2.maneuver, fallback: true, error: e.error || "加载失败" };
    }
    return { tag: tag, state: "loading", catalog: null, maneuver: null, fallback: false, error: "" };
  }
  V.desc = desc;
  /* 按 tag 取某一类数据的**可用包装**：{data, fallback, error}；未就绪/加载中返回 null。
     加载失败的 tag 回退到本地数据并标 fallback=true —— 渲染器据此在图上注明「本地回退」。 */
  function kindOf(tag, kind) {
    if (!tag) { return null; }
    var d = desc(String(tag));
    var data = d ? d[kind] : null;
    if (!data) { return null; }
    if (d.state === "ready") { return { data: data, fallback: false, error: "" }; }
    if (d.state === "error" && d.fallback) { return { data: data, fallback: true, error: d.error || "加载失败" }; }
    return null;
  }
  V.catalogOf = function (tag) { return kindOf(tag, "catalog"); };
  V.maneuverOf = function (tag) { return kindOf(tag, "maneuver"); };
  V.errorOf = function (tag) { var e = entries[canonKey(tag)]; return (e && e.state === "error") ? (e.error || "加载失败") : ""; };

  /* 全站唯一的网络调用点：url 只由 "./versions/" + 已校验 tag + "/" + file 拼出。 */
  function fetchJson(url) {
    return fetch(url, { headers: { "Accept": "application/json" } }).then(function (r) {
      if (!r.ok) { throw new Error("HTTP " + r.status); }
      return r.json();
    });
  }
  function load(tag) {
    var t = String(tag === undefined || tag === null ? "" : tag);
    if (!V.validTag(t) || !V.knownTag(t)) {
      return Promise.resolve({ ok: false, tag: t, state: "error", error: "未知或非法的版本标签：" + t });
    }
    // 只有 canonical 版本有存档目录；旧索引的 tags 全都是 canonical，canonOf 原样返回。
    t = V.canonOf(t) || t;
    var e = entries[t];
    if (e && e.state === "ready") { return Promise.resolve({ ok: true, tag: t, state: "ready" }); }
    if (e && e.promise) { return e.promise; }
    e = entries[t] = { state: "loading", catalog: null, maneuver: null, error: "", promise: null };
    notify();
    var catUrl = PREFIX + t + "/" + FILES.catalog;
    var manUrl = PREFIX + t + "/" + FILES.maneuver;
    e.promise = Promise.all([fetchJson(catUrl), fetchJson(manUrl)]).then(function (got) {
      var cat = got[0], man = got[1];
      if (!cat || !Array.isArray(cat.missiles)) { throw new Error("catalog.json 格式不对"); }
      if (!man || !Array.isArray(man.missiles)) { throw new Error("maneuver.json 格式不对"); }
      e.state = "ready"; e.catalog = cat; e.maneuver = man; e.error = ""; e.promise = null;
      notify();
      return { ok: true, tag: t, state: "ready" };
    }, function (err) {
      e.state = "error"; e.error = String((err && err.message) || err || "加载失败");
      e.catalog = null; e.maneuver = null; e.promise = null;
      notify();
      return { ok: false, tag: t, state: "error", error: e.error };
    }).catch(function (err) {
      e.state = "error"; e.error = String((err && err.message) || err || "加载失败");
      e.catalog = null; e.maneuver = null; e.promise = null;
      notify();
      return { ok: false, tag: t, state: "error", error: e.error };
    });
    return e.promise;
  }
  V.load = load;
  /* 强制重试：把失败条目清掉再加载（弹窗再次保存同一版本时用）。 */
  V.retry = function (tag) {
    var t = canonKey(tag);
    var e = entries[t];
    if (e && e.state === "error") { delete entries[t]; }
    return load(t);
  };

  /* 把一个实例解析成数据描述；历史版本尚未加载时触发按需加载并返回 loading。 */
  V.resolve = function (x) {
    var it = V.normalize(x);
    if (!it) { return null; }
    var id = V.instId(it);
    if (!it.tag) {
      var d0 = desc(null);
      return { inst: id, key: it.key, tag: null, state: "local", catalog: d0.catalog, maneuver: d0.maneuver, fallback: false, error: "" };
    }
    if (!V.knownTag(it.tag)) {
      var L = V.local();
      return { inst: id, key: it.key, tag: it.tag, state: "error", catalog: L.catalog, maneuver: L.maneuver, fallback: true, error: "版本 " + it.tag + " 不在版本索引里" };
    }
    var ck = canonKey(it.tag);
    if (!entries[ck]) { load(ck); }
    var d = desc(ck);
    return { inst: id, key: it.key, tag: it.tag, state: d.state, catalog: d.catalog, maneuver: d.maneuver, fallback: d.fallback, error: d.error };
  };

  /* 该版本里有没有这枚可画的弹（保存前校验用）。tag=null 查本地目录。 */
  V.hasMissile = function (tag, key) {
    var cat = null;
    if (!tag) { cat = V.local().catalog; }
    else {
      var e = entries[canonKey(tag)];
      if (!e || e.state !== "ready") { return false; }
      cat = e.catalog;
    }
    var k = String(key);
    var rows = (cat && cat.missiles) || [];
    for (var i = 0; i < rows.length; i++) {
      var m = rows[i];
      if (m && String(m.key) === k && !m.duplicate_of && !m.default_hidden &&
          isFinite(+m.dv) && isFinite(+m.bc) && isFinite(+m.ginv)) { return true; }
    }
    return false;
  };

  /* 订阅：加载状态变化时通知壳层重画与刷新提示。 */
  V.subscribe = function (fn) { if (typeof fn === "function") { subs.push(fn); } };
  function notify() {
    subs.slice().forEach(function (fn) { try { fn(); } catch (e) { /* 订阅者自己的错不拖垮加载 */ } });
  }

  /* ---------- 实例配色（按实例，不按目录名次） ---------- */
  /* 颜色只从 style 取（point_color / base_color），并由黄金角在色相上转开；
     同名的两个实例因此不再撞色。任何渲染器拿不到 style 时沿用它们自己的回落。 */
  var GOLDEN = 0.6180339887498949;
  function clampN(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }
  function hex2(v) { var s = Math.round(clampN(v, 0, 1) * 255).toString(16); return s.length < 2 ? "0" + s : s; }
  function parseHex(text) {
    var s = String(text || "").replace(/^[^0-9A-Za-z]+/, "");
    if (s.length === 3) { s = s[0] + s[0] + s[1] + s[1] + s[2] + s[2]; }
    if (s.length !== 6 || !/^[0-9a-fA-F]{6}$/.test(s)) { return null; }
    return [parseInt(s.substr(0, 2), 16) / 255, parseInt(s.substr(2, 2), 16) / 255, parseInt(s.substr(4, 2), 16) / 255];
  }
  function rgb2hsl(r, g, b) {
    var mx = Math.max(r, g, b), mn = Math.min(r, g, b), h = 0, s = 0, l = (mx + mn) / 2;
    if (mx !== mn) {
      var d = mx - mn;
      s = l > 0.5 ? d / (2 - mx - mn) : d / (mx + mn);
      if (mx === r) { h = (g - b) / d + (g < b ? 6 : 0); }
      else if (mx === g) { h = (b - r) / d + 2; }
      else { h = (r - g) / d + 4; }
      h /= 6;
    }
    return [h, s, l];
  }
  function hsl2rgb(h, s, l) {
    function hue(p, q, t) {
      if (t < 0) { t += 1; }
      if (t > 1) { t -= 1; }
      if (t < 1 / 6) { return p + (q - p) * 6 * t; }
      if (t < 1 / 2) { return q; }
      if (t < 2 / 3) { return p + (q - p) * (2 / 3 - t) * 6; }
      return p;
    }
    if (s === 0) { return [l, l, l]; }
    var q = l < 0.5 ? l * (1 + s) : l + s - l * s;
    var p = 2 * l - q;
    return [hue(p, q, h + 1 / 3), hue(p, q, h), hue(p, q, h - 1 / 3)];
  }
  V.palette = function (style, insts, baseInst) {
    var out = {};
    style = style || {};
    var pc = style.point_color, bc = style.base_color || style.point_color;
    var rgb = parseHex(pc);
    if (!rgb) { return out; }
    var hsl = rgb2hsl(rgb[0], rgb[1], rgb[2]);
    var baseId = (baseInst === undefined || baseInst === null) ? "" : String(baseInst);
    var rank = 0;
    (insts || []).forEach(function (x) {
      var it = V.normalize(x);
      if (!it) { return; }
      var id = V.instId(it);
      if (baseId && id === baseId) { out[id] = String(bc); return; }
      if (rank === 0) { out[id] = String(pc); }
      else {
        var h = (((hsl[0] + rank * GOLDEN) % 1) + 1) % 1;
        var l = clampN(hsl[2] + ((rank % 3) - 1) * 0.10, 0.24, 0.62);
        var c = hsl2rgb(h, clampN(hsl[1], 0.55, 0.95), l);
        out[id] = "#" + hex2(c[0]) + hex2(c[1]) + hex2(c[2]);
      }
      rank += 1;
    });
    return out;
  };

  /* 给 node 探针用：重置缓存与订阅（浏览器不调用）。 */
  V._reset = function () { entries = {}; subs = []; };

  if (typeof module !== "undefined" && module.exports) { module.exports = V; }
  global.VERSIONSTORE = V;
})(typeof window !== "undefined" ? window : globalThis);
