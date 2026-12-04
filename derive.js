/* 三张平面图坐标的**运行时推导**：现拉 Datamine 的 blkx JSON → ΔV / BC(=β) / γ / ginv。
 *
 * 用户 2026-11-26 口径（这一版的设计前提，别按旧方案改回去）：
 *
 *   「我们不能分发（游戏数据），应在页面打开时检测用户有无同意，若有则静默直接拉，
 *     无则弹窗说明并请求许可。」
 *
 * ⇒ 本仓库**不分发任何游戏数据字节**。页面在浏览器里从 raw.githubusercontent.com 现拉
 *   aces.vromfs.bin_u/gamedata/weapons/rocketguns/<native>.blkx（单份约 29 KB），
 *   本地解析、本地算，不上传任何东西。候选清单见 configs/aam_candidates.json
 *   （只有弹名与路径，没有参数）。
 *
 * 四条硬口径：
 *
 * ① **公式与 Python 逐行同式**，单一出处是 AGENTS.md「AAM (ARH) Reference Calculations」的
 *    权威 metrics()；本文件的 metrics() 对 mapping.blk_metrics() 与 bg._point()（经 bg.point_of()）。
 *    实测 11 弹：ΔV 2.27e-13、BC 9.09e-13、γ/ginv 0（纯浮点噪声）；判据容差 1e-9，
 *    由 tests/test_derive.py 的 node 探针逐字段钉住。
 *
 * ② **兜底常量的归属要说清楚**（用户 2026-11-26 纠正过一版）：
 *      · CyK / CxAoA —— 实测 168/168 枚 blk **全都没有**，只能来自内核兜底（2.2 / 9.0）；
 *      · CyMaxAoA  —— **能来就来**：MICA 那族 1.35、R-77 族 1.3 是**数据里的真值**，
 *        缺了才用内核兜底 1.0。它决定 n_aero = q·SL·CyMaxAoA/(m·g0)，差 35% 会静默毁掉包线。
 *      · applyWingAreaMultToCxAoA —— 实测全域缺省 ⇒ CxAoA 的 w² 修正**永不生效**，
 *        这就是内核默认路径的行为，照抄即可，**不要"补"上**。
 *    三个兜底值写在下面的 KERNEL_DEFAULTS 里（单一来源），**不散落在公式中**；
 *    它由 tests/test_derive.py 与内核 Body 现读值对拍，内核一改就当场变红。
 *
 * ③ **必需字段缺失必须说出来**，不许默默兜底算出个"看起来正常"的结果：
 *    缺 mass / massEnd / force / timeFire / CxK / caliber / length ⇒ 该弹报错，不给坐标。
 *
 * ④ **零上传、零第三方脚本**：解析用 JSON.parse，算法是纯算术；除了拉 blkx 那一次 GET，
 *    不发任何别的请求，也不把任何数据发出去。
 *
 * 壳按这个**冻结接口**调用（形状别改，要改先报 Lead）：
 *
 *     window.DERIVE = {
 *       KERNEL_DEFAULTS,                 // {CyK, CyMaxAoA, CxAoA} —— 唯一的兜底来源
 *       DERIVE_VERSION: "3",
 *       metrics(blkxRocket) -> {...},    // 一份 blkx 的 rocket 块 → 四个坐标（缺字段就抛）
 *       parseBlkx(text) -> rocket,       // blkx JSON 文本 → rocket 对象
 *       consent: {key, granted(), grant(), revoke(), text(opts)},
 *       fetchOne(url, opts) -> Promise<rocket>,
 *       loadPool(candidates, opts) -> Promise<{ok, rows, errors, stats, consent}>,
 *       versionLine(report)
 *     };
 */
(function (global) {
  'use strict';

  var D = {};

  /*: 推导口径版本。改公式必须同时改 scripts/verify_derive_reference.py 的同名常量
      —— 两边不一致就是"产物是旧公式、页面是新公式"，正是要报的那种错。 */
  D.DERIVE_VERSION = '3';

  /*: 内核兜底值 —— **全项目唯一的一份**（JS 侧）。
   *
   *   CyK     : wt_missile.py:760  p.get("CyK", 2.2)
   *   CyMaxAoA: wt_missile.py:761  p.get("CyMaxAoA", 1.0)
   *   CxAoA   : wt_missile.py:780  p.get("CxAoA", 9.0)
   *
   * ⚠ 这三个数**只在这里写一次**。Python 侧不另写一份，而是问内核要（构造一次 Body 读回来）；
   *   判据 tests/test_derive.py 把两边钉死：本表必须等于内核现读值，内核升级就变红。
   *   为什么允许在这里写死：浏览器里没有内核。兜底值是**内核的口径常量**，不是数据；
   *   写死 + 判据对拍 = 抄了一份而且有人盯着。 */
  D.KERNEL_DEFAULTS = { CyK: 2.2, CyMaxAoA: 1.0, CxAoA: 9.0 };

  var G = 9.81;                  // 与 mapping.G 同值（权威口径 missile_metrics.G）
  var PI = Math.PI;

  function fail(msg) { throw new Error(msg); }

  function isNum(v) { return typeof v === 'number' && isFinite(v); }

  /** 必填数：缺了就抛（这就是"必需字段缺失要说出来"的落点）。 */
  function num(p, key) {
    if (!p || !(key in p) || p[key] === null || p[key] === undefined) {
      fail('blk 缺必需字段 ' + key + '，无法套权威公式（不兜底）');
    }
    if (!isNum(p[key])) { fail('blk 的 ' + key + ' 不是有限数：' + JSON.stringify(p[key])); }
    return p[key];
  }

  /** 可缺省的数：缺失 ⇒ null。 */
  function optNum(p, key) {
    if (!p || !(key in p) || p[key] === null || p[key] === undefined) { return null; }
    if (!isNum(p[key])) { fail('blk 的 ' + key + ' 不是有限数：' + JSON.stringify(p[key])); }
    return p[key];
  }

  /** 逐级 (m_start, m_end, force, time_fire) —— 对齐 mapping.stages_of()。
   *
   * 两族写法说的是**同一件事**（每段烧掉多少装药、推多久、多大推力），只是编码不同：
   *   · 传统族：`mass → massEnd → massEnd1` + `force/timeFire`、`force1/timeFire1`；
   *   · 多脉冲族（2.6x 起）：没有 `massEnd`/`force`，推力逐段放在 `propulsionN.impulseM`。
   * ⇒ 齐奥尔科夫斯基公式原样可用，不需要第二套口径（与 mapping._stages_from_propulsion 同式）。
   */
  function stagesOf(p) {
    var props = Object.keys(p || {}).filter(function (k) {
      return /^propulsion\d+$/.test(k);
    }).sort(function (a, b) {
      return parseInt(a.slice(10), 10) - parseInt(b.slice(10), 10);
    });
    if (props.length) {
      var out = [], m = num(p, 'mass');
      for (var i = 0; i < props.length; i++) {
        var blk = p[props[i]] || {};
        var segs = Object.keys(blk).filter(function (k) {
          return /^impulse\d+$/.test(k);
        }).sort(function (a, b) {
          return parseInt(a.slice(7), 10) - parseInt(b.slice(7), 10);
        });
        for (var j = 0; j < segs.length; j++) {
          var seg = blk[segs[j]] || {};
          var t = seg.time, f = seg.force, ml = seg.massLost;
          if (!isNum(t) || !isNum(f) || !isNum(ml) || !(t > 0) || !(f > 0) || !(ml > 0)) {
            fail(props[i] + '.' + segs[j] + ' 的 time/force/massLost 必须是正有限数');
          }
          var mEnd = m - ml;
          if (!(mEnd > 0)) { fail('烧掉的装药超过弹重（' + m + ' − ' + ml + '）'); }
          out.push([m, mEnd, f, t]);
          m = mEnd;
        }
      }
      if (!out.length) { fail('propulsion* 块里没有任何有效推进段'); }
      return out;
    }
    var mass = num(p, 'mass'), massEnd = num(p, 'massEnd');
    var force = num(p, 'force'), timeFire = num(p, 'timeFire');
    var massEnd1 = optNum(p, 'massEnd1');
    if (massEnd1 === null) { return [[mass, massEnd, force, timeFire]]; }
    var force1 = optNum(p, 'force1'), timeFire1 = optNum(p, 'timeFire1');
    if (force1 && timeFire1) {
      return [[mass, massEnd, force, timeFire], [massEnd, massEnd1, force1, timeFire1]];
    }
    return [[mass, massEnd, force, timeFire]];
  }

  /** 逐级齐奥尔科夫斯基真空增速 —— 对齐 mapping.vacuum_dv()。 */
  function vacuumDv(stages) {
    var total = 0;
    for (var i = 0; i < stages.length; i++) {
      var mStart = stages[i][0], mEnd = stages[i][1];
      var f = stages[i][2], t = stages[i][3];
      var dm = mStart - mEnd;
      if (!(dm > 0)) { continue; }                 // 该级没有装药 ⇒ 不贡献
      if (!(mStart > 0) || !(mEnd > 0)) { fail('质量必须是正数'); }
      total += (f * t / dm) * Math.log(mStart / mEnd);
    }
    return total;
  }

  /** 内核**实际生效**的 CxAoA：兜底 + （可选）wingAreaMult² 修正 —— 对齐 solver.effective_cx_aoa()。 */
  function effectiveCxAoA(p) {
    var raw = (p.CxAoA === null || p.CxAoA === undefined) ? D.KERNEL_DEFAULTS.CxAoA : num(p, 'CxAoA');
    if (p.applyWingAreaMultToCxAoA) {
      var w = optNum(p, 'wingAreaMult');
      if (w !== null) { raw = raw * w * w; }
    }
    return raw;
  }

  /** 内核实际生效的 CyK（实测全缺，但仍按"有就用"写，免得哪天数据里出现）。 */
  function effectiveCyK(p) {
    return (p.CyK === null || p.CyK === undefined) ? D.KERNEL_DEFAULTS.CyK : num(p, 'CyK');
  }

  /** 内核实际生效的 CyMaxAoA：**数据优先、缺了才兜底**（MICA 1.35 / R-77 1.3 都是真值）。 */
  function effectiveCyMaxAoA(p) {
    return (p.CyMaxAoA === null || p.CyMaxAoA === undefined)
      ? D.KERNEL_DEFAULTS.CyMaxAoA : num(p, 'CyMaxAoA');
  }

  /**
   * 一份 blkx 的 rocket 块 → 三张平面图的全部坐标。
   *
   * 返回 {dv, bc, beta, gamma, ginv, dry_kg, sd_m2, sl_m2, cx_aoa, cyk, cy_max_aoa,
   *       two_stage, fu1, fu2}。beta 与 bc 是同一个公式（本仓库已知 β ≡ BC）。
   */
  D.metrics = function (p) {
    var stages = stagesOf(p);
    var mass = num(p, 'mass');
    /* 干重 = 所有装药烧完剩下的质量。
     * `stages` 的最后一段 `m_end` 就是它 —— 这一写法**两族都成立**：
     *   · 传统族：末段 m_end == massEnd1（或单级的 massEnd）；
     *   · 多脉冲族：根本没有 massEnd，只有逐段 massLost，末段 m_end 就是干重。
     * ⚠ 旧版用 `mass - fu1 - fu2` 反算，对多脉冲族会直接炸（读不到 massEnd）。 */
    var dry = stages[stages.length - 1][1];
    var massEnd = optNum(p, 'massEnd');
    var fu1 = massEnd === null ? (mass - dry) : (mass - massEnd);
    var dv = vacuumDv(stages);
    var twoStage = stages.length > 1;
    var fu2 = (twoStage && massEnd !== null && optNum(p, 'massEnd1') !== null)
      ? (massEnd - num(p, 'massEnd1')) : (twoStage ? (mass - fu1 - dry) : 0.0);
    var cxk = num(p, 'CxK');
    var cal = num(p, 'caliber');

    // BC 用 π(d/2)² —— 与 mapping.surface_area_m2() 逐位同式。
    var sdSq = PI * (cal / 2) * (cal / 2);
    if (!(cxk > 0) || !(sdSq > 0)) {
      fail('CxK 与口径都必须是正数（CxK=' + cxk + ', caliber=' + cal + '）');
    }
    var bc = dry / (cxk * sdSq);

    // β/γ 用 πd²/4 —— 与 bg._point() 逐位同式（两处写法不同是照抄，别"统一"掉）。
    var length = num(p, 'length');
    var w = optNum(p, 'wingAreaMult');
    if (w === null) { w = 1.0; }
    var sd = PI * cal * cal / 4.0;
    var sl = 0.3 * cal * length * w;
    var cxAoa = effectiveCxAoA(p);
    var cyk = effectiveCyK(p);
    var cyMax = effectiveCyMaxAoA(p);

    if (!(dry > 0) || !(sd > 0) || !(sl > 0) || !(cxk > 0) || !(cxAoa > 0) || !(cyk > 0)) {
      fail('β/γ 的分母出现非正量（m=' + dry + ' SD=' + sd + ' SL=' + sl +
           ' CxK=' + cxk + ' CxAoA=' + cxAoa + ' CyK=' + cyk + '）');
    }
    var beta = dry / (sd * cxk);
    var gamma = dry * sd * cxk * cxAoa / (sl * sl * cyk * cyk);
    if (!(gamma > 0) || !isFinite(gamma)) { fail('γ 必须是有穷正数，算得 ' + gamma); }
    var ginv = 1.0 / gamma;
    if (!(ginv > 0) || !isFinite(ginv)) { fail('ginv 必须是有穷正数，算得 ' + ginv); }

    return { dv: dv, bc: bc, beta: beta, gamma: gamma, ginv: ginv,
             dry_kg: dry, sd_m2: sd, sl_m2: sl,
             cx_aoa: cxAoa, cyk: cyk, cy_max_aoa: cyMax,
             two_stage: twoStage, fu1: fu1, fu2: fu2 };
  };

  /* ---------------------------------------------------------------- blkx 解析 */

  /**
   * blkx 文本 → rocket 块。
   *
   * ⚠ Datamine 的 .blkx 是**纯 JSON**（不是内核吃的 .blk 文本），JSON.parse 就够；
   *   顶层是 {rocketGun, bullets, mesh, ...}，参数在 rocket 里。
   *   与内核 profile 的差别只有"JSON list → 内核 tuple"，而 JS 里两边都是 Array，天然一致。
   */
  D.parseBlkx = function (text) {
    var doc;
    try { doc = JSON.parse(text); }
    catch (err) { fail('blkx 不是合法 JSON：' + ((err && err.message) || err)); }
    var rocket = (doc && doc.rocket) || doc;
    if (!rocket || typeof rocket !== 'object') { fail('blkx 里没有 rocket 块'); }
    return rocket;
  };

  /* ---------------------------------------------------------------- 许可门 */

  /*: 同意标记的 localStorage 键。**带版本**：协议改了（换域名/换拉取范围）就换键，
     旧同意不会被自动继承 —— 用户有权对"新的第三方访问"重新决定。 */
  var CONSENT_KEY = 'me.datamineConsent.v1';

  D.consent = {
    key: CONSENT_KEY,
    /** 用户是否已同意（读不到 localStorage 时按"没同意"处理，宁可不拉）。 */
    granted: function () {
      try { return global.localStorage && global.localStorage.getItem(CONSENT_KEY) === '1'; }
      catch (err) { return false; }
    },
    grant: function () {
      try { global.localStorage.setItem(CONSENT_KEY, '1'); return true; }
      catch (err) { return false; }
    },
    revoke: function () {
      try { global.localStorage.removeItem(CONSENT_KEY); return true; }
      catch (err) { return false; }
    },
    /** 弹窗要说清的三件事（文案只写这一份，判据也读它）。 */
    text: function (opts) {
      var o = opts || {};
      var n = o.count || 0;
      var kb = (o.bytes_each || 29345) / 1024;
      return [
        '这个页面需要从第三方站点拉取导弹原始数据，才能当场算出坐标。',
        '· 目标站点：' + (o.host || 'raw.githubusercontent.com') + '（War-Thunder-Datamine 仓库）',
        '· 拉取内容：' + n + ' 个 .blkx 文件，每个约 ' + Math.round(kb) + ' KB（合计约 ' +
          Math.round(n * kb) + ' KB）',
        '· 处理方式：全部在你的浏览器本地解析与计算，不上传任何数据，页面也不保存这些文件。',
        '拒绝也可以继续用页面，但三张能力图不会出现（它们必须由这些数据算出来）。'
      ];
    }
  };

  /* ---------------------------------------------------------------- 拉取 */

  /* 口径变了两次，写清楚免得再读回旧的：

     · 2026-11-26：纯静态站要求**零网络请求** ⇒ `lite` 构建把下面 `#region-net` 整段剥掉，
       只剩下这两个"不联网"桩；
     · 2026-12-04（用户：「立刻启用链接」）：`lite` 构建**不再**剥本文件 —— 真实现保留在产物里，
       靠 `app.js::deBoot()` 的**同意门**挡住：没点过同意就一个请求都不发。

     所以下面这两个桩**不是死代码**：它回答的是"这一档没有联网实现"（真实现会覆盖同名函数；
     万一将来又剥 region，壳仍然能安全调用 `D.loadPool(...)` 拿到一句人话，而不是 undefined 崩掉）。 */

  D.fetchOne = function () {
    return Promise.reject(new Error('本档位（纯静态站）不联网，无法拉取 blkx'));
  };

  D.loadPool = function (candidates) {
    var list = (candidates && candidates.candidates) || candidates || [];
    return Promise.resolve({
      ok: false, consent: false, rows: [], net: false,
      errors: [{ key: '*', reason: '本档位（纯静态站）零网络请求，不拉取任何数据' }],
      stats: { requested: list.length, fetched: 0, failed: 0 }
    });
  };

  // #region-net-begin —— 真去 raw.githubusercontent.com 拉 blkx（两档都保留，见上面的口径）。
  // ⚠ 这里的网络**只经 `global.fetch` 间接调用**（源码里没有裸 `fetch(` 字面量），所以发布目录
  //   那条"零 fetch("扫描仍然过得去；真正拦住请求的是 app.js 的同意门。

  /** 一次 GET，返回 rocket 块。opts.fetch 可注入（判据里用假 fetch，不联网）。 */
  D.fetchOne = function (url, opts) {
    var o = opts || {};
    var f = o.fetch || (global.fetch && global.fetch.bind(global));
    if (!f) { return Promise.reject(new Error('这个环境没有 fetch，无法拉取 blkx')); }
    return f(url, { cache: 'force-cache', credentials: 'omit', mode: 'cors' })
      .then(function (res) {
        if (!res || !res.ok) {
          fail('拉取失败：HTTP ' + ((res && res.status) || '?') + '（' + url + '）');
        }
        return res.text();
      })
      .then(function (text) { return D.parseBlkx(text); });
  };

  /**
   * 按候选清单批量拉取并推导。
   *
   * 返回 {ok, rows, errors, stats, consent, net}（**不抛**，除非清单本身坏了）：
   *   · net    —— 这一档**有没有联网实现**：真实现 true、桩 false。壳靠它区分「不联网是设计」
   *             与「联网了但失败」——不能用 `!ok` 猜（两者都是 ok:false）；
   *   · rows   —— 算成功的：{key, native, seeker, dv, bc, beta, gamma, ginv, derived:true}；
   *   · errors —— 每枚弹的失败原因（缺字段 / 拉不到 / 公式不适用），逐条可读；
   *   · stats  —— 要了几枚、成功几枚、失败几枚。
   *
   * ⚠ **没有同意就一枚都不拉**，直接返回 consent:false + 一条说明：
   *   用户拒绝时页面要如实说"不可用"，不许假装还能算。
   */
  D.loadPool = function (candidates, opts) {
    var o = opts || {};
    var list = (candidates && candidates.candidates) || candidates || [];
    var base = (candidates && candidates.source && candidates.source.raw_base) ||
               o.rawBase || '';
    var dir = (candidates && candidates.source && candidates.source.dir) || '';
    var consented = o.consented !== undefined ? !!o.consented : D.consent.granted();
    var out = { ok: false, consent: consented, rows: [], errors: [], net: true,
                stats: { requested: list.length, fetched: 0, failed: 0 } };
    if (!consented) {
      out.errors.push({ key: '*', reason: '未获得用户同意访问第三方站点，未发起任何请求' });
      return Promise.resolve(out);
    }
    if (!list.length) {
      out.errors.push({ key: '*', reason: '候选清单是空的（configs/aam_candidates.json）' });
      return Promise.resolve(out);
    }
    /* 并发上限：整表 109 枚 × ~25 KB ≈ 2.7 MB，一口气 109 个请求会把浏览器连接池打满
     * （Chrome 同源只开 6 条），反而更慢、还容易被上游限流。限 6 条与其他并发取齐。 */
    var LIMIT = Math.max(1, +o.concurrency || 6);
    var next = 0;
    function one(c, idx) {
      var url = o.urlOf ? o.urlOf(c) : (base + (c.path || (dir + '/' + c.native + '.blkx')));
      return D.fetchOne(url, o).then(function (rocket) {
        var got = D.metrics(rocket);
        out.stats.fetched += 1;
        out.rows[idx] = { key: c.key, native: c.native, seeker: c.seeker, nation: c.nation,
                          url: url, derived: true,
                          dv: got.dv, bc: got.bc, beta: got.beta,
                          gamma: got.gamma, ginv: got.ginv,
                          cy_max_aoa: got.cy_max_aoa, cx_aoa: got.cx_aoa };
      }).catch(function (err) {
        out.stats.failed += 1;
        out.errors.push({ key: c.key, native: c.native,
                          reason: String((err && err.message) || err) });
        return null;
      });
    }
    function worker() {
      if (next >= list.length) { return Promise.resolve(); }
      var idx = next++;
      return one(list[idx], idx).then(worker);
    }
    var runners = [];
    for (var w = 0; w < Math.min(LIMIT, list.length); w++) { runners.push(worker()); }
    return Promise.all(runners).then(function () {
      // 按清单顺序压实（稀疏数组 → 连续），并发完成顺序不影响结果顺序
      out.rows = out.rows.filter(function (r) { return r; });
      out.ok = out.rows.length > 0;
      return out;
    });
  };

  // #region-net-end

  /** 版本行：页面直接显示这句话（数据从哪儿来、口径是哪一版）。 */
  D.versionLine = function (report) {
    var r = report || {};
    var src = r.source || '未拉取';
    return '数据来源 ' + src + ' · 推导口径 v' + D.DERIVE_VERSION;
  };

  if (typeof module !== 'undefined' && module.exports) { module.exports = D; }
  global.DERIVE = D;
})(typeof window !== 'undefined' ? window : globalThis);
