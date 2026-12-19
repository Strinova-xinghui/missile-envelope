# -*- coding: utf-8 -*-
"""纯静态图册的生成逻辑（路径 A）—— 只读产物、不跑求解器、零第三方资源。

> 为什么这段逻辑在 `src/` 而不是 `scripts/`：`scripts/` **不随分发包**，
> 而 `tests/test_static_site.py` 的判据要能在**包内自检**里跑（包里有 `figures/`、`results/`、
> `LICENSE`，正好够用）。薄壳 CLI 留在 `scripts/build_static_site.py`。

只抄 `figures/` 里两个 `_static` 变体的三格式：

| 卡片 | 图 | 文件 | 为什么是这一版 |
| --- | --- | --- | --- |
| 图1 | ΔV–β 散点 | `fig_isotime_plane_static.*` | **不含等时线**的那一版（`with_iso=false`） |
| 图2 | β–ginv 能力平面 | `fig_bg_plane_static.*` | 纵轴 `ginv = 1/γ` 的**修正版**，且**未跑仿真**（`with_scan=false`） |

⚠ **构建期闸门**（不是文档提醒）：每张卡片都从对应产物 JSON 现读开关，发现 `with_iso` / `with_scan`
为真或 `iso_levels` 非空 ⇒ **拒绝出站**，免得把含等时线的版本当"静态版"发出去
（2026-10-04 的 `_static` 陈旧事故就是这一族）。

页面本身：无 CDN、无 web font、无 JS，亮色主题，与仓库前端口径一致；页头的内核版本 / 工况 /
轴范围**从 `results/*_static.json` 现读**（不写死）；文案里不许出现 markdown 星号；输出可复现
（页面里没有构建时间戳）。
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from . import figures

#: 默认根目录：本文件在 `<root>/src/missile_sim/` 里（分发包里就是 `app/`），
#: 而 `figures/`、`results/`、`LICENSE` 都在那个根下。
DEFAULT_ROOT = Path(__file__).resolve().parents[2]
FORMATS = ("png", "pdf", "svg")

#: (figures/ 里的文件名主干, 产物 JSON, 图号, 标题, 副标题, 口径说明, 产物里的"有没有等时线"开关)
PLAN = (
    (
        "fig_isotime_plane_static",
        "plane_static.json",
        "图1",
        "理想总增速 ΔV — 简化弹道系数 β",
        "11 枚弹的标称点（自适应轴）",
        "横轴 = ΔV（理想（真空等效）总增速，越大越好）；纵轴 = β（简化弹道系数，越大越好）。"
        "本版只画标称点，「不含等时线」——等时线属于提交计算后出的那一版。",
        "with_iso",
    ),
    (
        "fig_bg_plane_static",
        "bg_static.json",
        "图2",
        "β — ginv 能力平面",
        "直飞保能 β vs 转向能力 ginv = 1/γ",
        "横轴 = β（直飞保能）；纵轴 = ginv = 1/γ（转向能力，取倒数后两根轴同为「向上更好」，"
        "不必再看符号）。本版「未跑仿真扫描」，所以没有等时线。",
        "with_scan",
    ),
)


class GateError(RuntimeError):
    """构建期闸门：要发的不是「无等时线」的那一版。"""


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_card_meta(meta_name: str, flag_key: str, *, root: Path = DEFAULT_ROOT) -> dict:
    """读某张图的产物元数据，并**在构建期**校验「这一版确实没有等时线」。"""
    path = Path(root) / "results" / meta_name
    if not path.is_file():
        raise GateError(f"产物不在：results/{meta_name}（先跑 scripts\\refresh_products.py）")
    d = _read_json(path)
    if d.get(flag_key) is not False or d.get("iso_levels"):
        raise GateError(
            f"results/{meta_name} 不是「无等时线」的那一版：{flag_key}={d.get(flag_key)!r}、"
            f"iso_levels={len(d.get('iso_levels') or [])} 层 ⇒ 拒绝出站")
    return d


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:,.3f}".rstrip("0").rstrip(".")
    return str(v)


def _scene_line(scene: dict) -> str:
    if not scene:
        return ""
    bits = []
    if scene.get("range_m") is not None:
        bits.append(f"发射距离 {_fmt(float(scene['range_m']) / 1000.0)} km（水平）")
    if scene.get("alt_m") is not None:
        bits.append(f"载机高度 {_fmt(float(scene['alt_m']) / 1000.0)} km")
    if scene.get("vm0") is not None:
        bits.append(f"载机 {_fmt(float(scene['vm0']))} m/s")
    if scene.get("target_bearing_deg") is not None:
        bits.append(f"目标方位 {_fmt(float(scene['target_bearing_deg']))}°")
    return " · ".join(bits)


def _identity_line(solver: dict) -> str:
    """给读者看的数据版本行 —— **只写版本号**。

    ⚠ 2026-10-25 发布口径清理：内核型号（python-game-6dof-v1）、wt-missile、sha256
      都是维护者自检信息，读者只关心"这版数据是什么时候的"。别再抖出去。
    """
    if not solver:
        return ""
    return f"数据版本 {solver.get('version', '?')}"


def card_html(stem: str, no: str, title: str, sub: str, note: str, meta: dict,
              notes=()) -> str:
    ident = _identity_line(meta.get("solver") or {})
    scene = _scene_line(meta.get("scene") or {})
    axis = meta.get("axis") or {}
    rows = [("数据版本", ident), ("基准弹", str(meta.get("standard") or "")), ("工况", scene)]
    if axis.get("xlim") and axis.get("ylim"):
        rows.append(("轴范围", "自适应 x [%s, %s] · y [%s, %s]" % (
            _fmt(axis["xlim"][0]), _fmt(axis["xlim"][1]),
            _fmt(axis["ylim"][0]), _fmt(axis["ylim"][1]))))
    if meta.get("tag"):
        rows.append(("产物", f"tag {meta['tag']}"))
    dl = "\n".join(f"        <dt>{k}</dt><dd>{v}</dd>" for k, v in rows if v)
    links = " · ".join(f'<a href="figures/{stem}.{e}">{e.upper()}</a>' for e in FORMATS)
    note_block = ""
    if notes:
        items = "\n".join(f"        <li>{line}</li>" for line in notes)
        note_block = f"""
      <details class="notes" open>
        <summary>图注（原先画在图里，现已移到页面）</summary>
        <ul>
{items}
        </ul>
      </details>"""
    return f"""    <section class="card" id="{stem}">
      <header class="cardhead">
        <span class="no">{no}</span>
        <h2>{title}</h2>
        <p class="sub">{sub}</p>
      </header>
      <a class="shot" href="figures/{stem}.png"><img src="figures/{stem}.png" alt="{no} {title}"></a>
      <p class="note">{note}</p>{note_block}
      <p class="links">下载：{links}</p>
      <dl class="meta">
{dl}
      </dl>
    </section>"""


PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>导弹包线图 · 静态图册</title>
<style>
  :root {{ color-scheme: light; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #f7f8f9; color: #1f2933;
         font-family: system-ui, "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif; }}
  .wrap {{ max-width: 1100px; margin: 0 auto; padding: 28px 20px 56px; }}
  header.top h1 {{ margin: 0 0 6px; font-size: 26px; }}
  header.top .sub {{ margin: 0 0 4px; color: #52606d; }}
  header.top .meta {{ margin: 0 0 8px; color: #52606d; font-size: 13px; }}
  .card {{ background: #fff; border: 1px solid #e3e8ee; border-radius: 10px;
           padding: 18px 20px 14px; margin: 18px 0 0; }}
  .cardhead {{ display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }}
  .cardhead h2 {{ margin: 0; font-size: 19px; }}
  .cardhead .no {{ background: #eaf2fb; color: #2661d9; border-radius: 6px;
                   padding: 2px 8px; font-size: 13px; }}
  .cardhead .sub {{ margin: 0; color: #52606d; font-size: 13px; }}
  .shot {{ display: block; margin: 12px 0 4px; }}
  .shot img {{ width: 100%; height: auto; border: 1px solid #eef1f4; border-radius: 6px; }}
  .note {{ color: #3e4c59; font-size: 13px; line-height: 1.65; }}
  .notes {{ margin: 8px 0 2px; border-left: 3px solid #e3e8ee; padding: 2px 0 2px 10px; }}
  .notes summary {{ cursor: pointer; color: #52606d; font-size: 12.5px; }}
  .notes ul {{ margin: 6px 0 2px 16px; padding: 0; }}
  .notes li {{ color: #3e4c59; font-size: 12.5px; line-height: 1.7; }}
  .links {{ font-size: 13px; }}
  .meta {{ display: grid; grid-template-columns: max-content 1fr; gap: 2px 14px;
           font-size: 12.5px; color: #52606d; border-top: 1px dashed #e3e8ee; padding-top: 8px; }}
  .meta dt {{ color: #7b8794; }}
  .meta dd {{ margin: 0; }}
  footer {{ margin-top: 26px; color: #52606d; font-size: 12.5px; line-height: 1.7; }}
  footer a {{ color: #2661d9; }}
</style>
</head>
<body>
<div class="wrap">
  <header class="top">
    <h1>导弹包线图 · 静态图册</h1>
    <p class="sub">图1（ΔV–β）与图2（β–ginv）的成品图，均为「不含等时线」的静态版。</p>
    <p class="meta">{head_meta}</p>
    <p class="nav"><a href="method.html">看图前必读：γ 与两张图的口径 →</a></p>
  </header>
{cards}
  <footer>
    <p>这两张图由本项目的求解器与出图管线生成，本页与图表按
      <strong>AGPL-3.0-only</strong> 发布，许可正文见同目录的 <code>LICENSE</code>。</p>
    <p>读法：两根轴都是「向上更好」；图2 的纵轴是 γ 的倒数（ginv = 1/γ），
      这样「右上角」就同时意味着最好，不必再判符号。</p>
    <p>图由仿真计算得到，并非游戏内实测；各图的数据版本见其元数据。{source_line}</p>
  </footer>
</div>
</body>
</html>
"""


METHOD_PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>看图前必读：γ 与两张图的口径</title>
<style>
  :root { color-scheme: light; }
  * { box-sizing: border-box; }
  body { margin: 0; background: #f7f8f9; color: #1f2933;
         font-family: system-ui, "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif; }
  .wrap { max-width: 860px; margin: 0 auto; padding: 28px 20px 56px; }
  header.top h1 { margin: 0 0 6px; font-size: 25px; }
  header.top .sub { margin: 0 0 4px; color: #52606d; }
  header.top .meta { margin: 0 0 8px; color: #52606d; font-size: 13px; }
  .card { background: #fff; border: 1px solid #e3e8ee; border-radius: 10px;
          padding: 16px 20px 12px; margin: 16px 0 0; }
  .card h2 { margin: 0 0 8px; font-size: 18px; }
  .card h3 { margin: 14px 0 6px; font-size: 15px; color: #243b53; }
  p, li { line-height: 1.75; font-size: 14px; }
  ul { margin: 6px 0 6px 18px; padding: 0; }
  code { background: #f1f4f8; border-radius: 4px; padding: 1px 5px;
         font-family: Consolas, "Courier New", monospace; font-size: 13px; }
  .fml { display: block; margin: 8px 0; padding: 10px 12px; background: #f8fafc;
         border: 1px dashed #d9e2ec; border-radius: 6px; font-size: 13.5px; }
  footer { margin-top: 22px; color: #52606d; font-size: 12.5px; line-height: 1.7; }
  footer a, a { color: #2661d9; }
</style>
</head>
<body>
<div class="wrap">
  <header class="top">
    <h1>看图前必读：γ 与两张图的口径</h1>
    <p class="sub">这一页说明图2 纵轴 γ（诱导阻力项）的来历与读法。</p>
    <p class="meta">{{facts_line}}</p>
  </header>

  <section class="card">
    <h2>0. 这两张图是什么</h2>
    <p>图1 画 ΔV–β（横轴理想总增速、纵轴弹道系数口径）；图2 画 β–ginv（横轴直飞保能、纵轴转向能力）。
       两图都是<strong>不含等时线</strong>的静态版：只放 11 枚弹的标称点，不随工况重算。</p>
    <p>本页只包含成图与口径说明，<strong>不附带程序，也不包含游戏数据文件</strong>。</p>
  </section>

  <section class="card">
    <h2>1. β 是什么（一句）</h2>
    <p class="fml"><code>β = m燃尽 / (SD · CxK)</code>　[kg/m²]</p>
    <p>就是通常说的弹道系数（BC）口径，<strong>直飞保能，越大越好</strong>。其中
       <code>SD = π·d²/4</code> 为阻力参考面积，<code>CxK</code> 是零升阻力系数。</p>
  </section>

  <section class="card">
    <h2>2. γ 是什么</h2>

    <h3>2.1 一句话</h3>
    <p>γ 是把「用升力换取过载」折算成「诱导阻力损失」的<strong>单一系数</strong>，单位 [kg/m²]，
       <strong>越大越差</strong>（转向越贵）。</p>

    <h3>2.2 定义</h3>
    <p class="fml"><code>γ = m燃尽 · SD · CxK · CxAoA / (SL² · CyK²)</code>　[kg/m²]</p>
    <p>逐项：<code>SD = π·d²/4</code>（drag_area，口径面积）、
       <code>SL = 0.3 · d · L · wingAreaMult</code>（lift_area，升力面积）、
       <code>CxK</code> 零升阻力系数、<code>CxAoA</code> 诱导阻力系数、<code>CyK</code> 升力线斜率、
       <code>m燃尽</code> 燃尽质量。两个面积均按弹体几何直接给出。</p>

    <h3>2.3 为什么说它「对应单位过载」</h3>
    <p>阻力可写成两项之和（q 为动压、M 为马赫数、α 为迎角）：</p>
    <p class="fml"><code>D = q · SD · CxK · [ f(M) + CxAoA · F(M) · sin²α ]</code></p>
    <p>升力一侧是 <code>L = q · SL · CyK · sinα</code>，而过载按定义是 <code>n ≡ L / (m · g0)</code>；
       把 <code>sinα</code> 用 n 表示、再整式除以质量，就得到按过载表达的减速度损失：</p>
    <p class="fml"><code>a_loss = q · f(M) / β　+　γ · F(M) · (n · g0)² / q</code><br>
       <span style="color:#52606d">└── 基础项（∝ q）──┘　└──── 诱导阻力项（∝ 1/q）────┘</span></p>
    <p>⇒ 第二项的系数<strong>就是 γ</strong>：在 <code>n = 1</code>（单位过载）时它就给出该弹的诱导阻力损失水平。
       n 倍过载时按 <strong>n²</strong> 增长（因为 <code>sinα ∝ n</code>）。两项对动压的依赖方向相反，
       这就是「高空高速看 β、低空缠斗看 ginv」的根源。</p>

    <h3>2.4 为什么它能当坐标轴（是弹的固有量）</h3>
    <p>β、γ 都用<strong>标称</strong>值：<code>f(M)</code>、<code>F(M)</code> 这两个马赫修正留在「损失」那一侧，
       不并进系数本身；质量取燃尽质量。于是它们与高度、速度、过载都无关，只由弹自身几何与系数决定
       —— 否则同一枚弹每隔一个马赫数就换个值，没法当坐标轴。</p>

    <h3>2.5 为什么图上画的是 ginv = 1/γ</h3>
    <p>β 大 = 好，γ 大 = 差，两者方向相反。取倒数之后两根轴<strong>同为「向上＝更好」</strong>，
       右上角就是天然的双优区，读图不用再在脑子里翻符号。</p>
    <p><strong>ginv 只是读数方式</strong>：γ 的定义一个字没改，<code>ginv = 1/γ</code>（单位 [m²/kg]），
       换算只在唯一一处完成。</p>

    <h3>2.6 由它派生的几个量（读等 n* 线要用）</h3>
    <ul>
      <li><code>Q = √(β · γ · F/f)</code>　机动敏感度 [kg/m²]</li>
      <li><code>n* = q / (Q · g0)</code>　临界过载 [G]：机动损失恰好等于基础损失的那一点，越小越「贵」</li>
      <li><code>R = (n / n*)²</code>　机动惩罚比（R = 1 时两项等量）</li>
      <li><code>β_eff = β / (1 + R)</code>　把机动折回 BC 口径的等效弹道系数</li>
    </ul>
    <p>在 ginv 轴上，同一 n* 的点连起来是一条<strong>过原点的直线</strong>（因为 γ ∝ β），
       所以图2 里的虚线族是直线而不是曲线。</p>

    <h3>2.7 适用边界（不要越界引用）</h3>
    <p>上述关系只在<strong>升力线性段</strong>成立（<code>CyK · sinα ≤ CyMaxAoA</code>），并且是
       准平衡、无角速度的假设；<code>n</code> 取的是实际气动过载。</p>
  </section>

  <section class="card">
    <h2>3. 一个例子：{{standard}}</h2>
    <p>β = <strong>{{standard_beta}}</strong> kg/m²，γ = <strong>{{standard_gamma}}</strong> kg/m²，
       ginv = <strong>{{standard_ginv}}</strong> m²/kg；
       在参考工况（{{ref_line}}）下 n* = <strong>{{standard_nstar}}</strong> G。</p>
    <p>弹池范围：β ∈ [{{beta_min}}, {{beta_max}}] kg/m²、γ ∈ [{{gamma_min}}, {{gamma_max}}] kg/m²、
       ginv ∈ [{{ginv_min}}, {{ginv_max}}] m²/kg、ΔV ∈ [{{dv_min}}, {{dv_max}}] m/s。</p>
  </section>

  <section class="card">
    <h2>4. 已知限制</h2>
    <ul>
      <li>模拟器自身的<strong>绝对阻力水平未标定</strong>：β/γ 是标称系数，不等于实测气动数据。</li>
      <li>ΔV/BC 与乘数之间是<strong>等效映射</strong>（同样总增速 / 同样弹道系数），不代表真实气动外形。</li>
      <li>图是<strong>仿真结果</strong>，不是游戏内实测。</li>
    </ul>
  </section>

  <section class="card">
    <h2>5. 免责与许可</h2>
    <ul>
      <li>本项目是<strong>独立的社区研究项目</strong>，与 Gaijin Entertainment 及 War Thunder
          没有任何隶属、赞助、合作或背书关系；图中出现的型号名仅用于技术指代。</li>
      <li><strong>游戏数据（原始参数文件）的权利归 Gaijin</strong>；本页<strong>不分发任何游戏数据文件</strong>。</li>
      <li>本页与各图表按 <strong>AGPL-3.0-only</strong> 发布，许可正文见同目录的 LICENSE。</li>
      <li>仅供学习与研究参考，<strong>请勿作为 bug 上报依据</strong>。</li>
    </ul>
    <p class="src">{{source_line}}</p>
  </section>

  <p><a href="index.html">← 回到图册</a></p>
  <footer>口径来源：本项目采用的 β–γ 定义与配套的弹道计算说明。页内数字均在生成图表时自动写入。</footer>
</div>
</body>
</html>
"""

#: 口径页的占位符白名单（大小写敏感）。渲染后**任何 `{{` 残留都拒绝出站**。
PLACEHOLDER_NAMES = (
    "facts_line", "ref_line", "standard",
    "standard_beta", "standard_gamma", "standard_ginv", "standard_nstar",
    "beta_min", "beta_max", "gamma_min", "gamma_max", "ginv_min", "ginv_max",
    "dv_min", "dv_max", "source_line",
)


def read_site_facts(root=DEFAULT_ROOT) -> dict:
    """从两个 `_static` 产物现读口径页要注入的数字；缺字段/空点集一律 `GateError`。"""
    root = Path(root)
    plane = _read_json(root / "results" / "plane_static.json")
    bgp = _read_json(root / "results" / "bg_static.json")
    p_pts = plane.get("points") or []
    b_pts = bgp.get("points") or []
    dv = [float(p["dv"]) for p in p_pts if p.get("dv") is not None]
    beta = [float(p["bc"]) for p in p_pts if p.get("bc") is not None]
    gamma = [float(p["gamma"]) for p in b_pts if p.get("gamma") is not None]
    ginv = [float(p["ginv"]) for p in b_pts if p.get("ginv") is not None]
    nstar = [float(p["n_star"]) for p in b_pts if p.get("n_star") is not None]
    ref = bgp.get("reference") or {}
    std = str(bgp.get("standard") or plane.get("standard") or "")
    std_pt = next((p for p in b_pts
                   if str(p.get("label")) == std or str(p.get("key")) == std), None)
    if not (dv and beta and gamma and ginv and nstar) or std_pt is None or not ref:
        raise GateError("口径页要的产物字段不全（results/*_static.json 的 points / reference / standard）")

    solver = plane.get("solver") or {}
    scene = plane.get("scene") or {}
    # 面向读者的一行元信息：只写"数据版本 + 工况 + 参考点"。
    # ⚠ 别再把内核型号（python-game-6dof-v1）、wt-missile、sha256 抖出来 ——
    #   那是开发自检信息，读者关心的是"这版数据是什么时候的"。
    facts = " · ".join(x for x in (
        f"数据版本 {solver.get('version', '?')}",
        ("工况：" + _scene_line(scene)) if scene else "",
        f"参考工况 {float(ref['alt_m']) / 1000.0:.0f} km / {float(ref['speed_ms']):.0f} m/s",
    ) if x)
    ref_line = (f"{float(ref['alt_m']) / 1000.0:.0f} km、{float(ref['speed_ms']):.0f} m/s"
                f"（Ma {float(ref['mach']):.3f}、q = {float(ref['q_pa']):,.0f} Pa）")
    return {
        "facts_line": facts,
        "ref_line": ref_line,
        "standard": std,
        "standard_beta": f"{float(std_pt['beta']):,.1f}",
        "standard_gamma": f"{float(std_pt['gamma']):,.2f}",
        "standard_ginv": f"{float(std_pt['ginv']):.5f}",
        "standard_nstar": f"{float(std_pt['n_star']):,.2f}",
        "beta_min": f"{min(beta):,.1f}", "beta_max": f"{max(beta):,.1f}",
        "gamma_min": f"{min(gamma):,.2f}", "gamma_max": f"{max(gamma):,.2f}",
        "ginv_min": f"{min(ginv):.5f}", "ginv_max": f"{max(ginv):.5f}",
        "dv_min": f"{min(dv):,.1f}", "dv_max": f"{max(dv):,.1f}",
        "n_points": len(p_pts),
        "standard_dv": float(std_pt["dv"]),
    }


def figure_notes(meta: dict, facts: dict) -> list:
    """这张图**原在图内、现已移到页面**的批注文本（**单一出处 = `figures`**，不在这里另写一份）。

    用户 2026-10-04 口径：坐标轴下方的批注全部移出图外 ⇒ 文本住 `figures`，
    图不再画它，页面负责渲染。图2 靠产物的 `figure == "beta-ginv"` 判别。
    """
    if str(meta.get("figure") or "") == "beta-ginv":
        return list(figures.BG_FOOTNOTES) + [
            figures.BG_READ_NOTE,
            figures.bg_scan_def(facts["standard_dv"]),
            figures.bg_scan_note(bool(meta.get("with_scan"))),
        ]
    return list(figures.plane_notes(int(facts["n_points"])))


def render_method(facts: dict, *, source_url: str | None = None, template: str | None = None) -> str:
    """把口径页模板 + 现读的数字渲染成 HTML；**有占位符残留就拒绝出站**。

    `template=None` 时用模块常量 `METHOD_PAGE`；显式传模板只给判据的反证演练用。
    """
    page = METHOD_PAGE if template is None else template
    values = dict(facts)
    values["source_line"] = (
        f'源码与复现命令：<a href="{source_url}">{source_url}</a>。' if source_url
        else "本图册未附带程序与数据；如需源码与复现步骤，见作者公布的仓库。")
    for name in PLACEHOLDER_NAMES:
        page = page.replace("{{" + name + "}}", str(values.get(name, "")))
    if "{{" in page:
        i = page.index("{{")
        raise GateError(f"口径页有未替换的占位符：{page[i:i + 40]!r}（白名单见 PLACEHOLDER_NAMES）")
    return page


def build(out_dir, *, source_url: str | None = None, plan=PLAN, root=DEFAULT_ROOT) -> dict:
    """组装静态图册；返回 {written: [...], source_url: ...}。**任一闸门不过就抛错、不留半成品。**"""
    root = Path(root)
    out = Path(out_dir)
    metas, notes = [], []
    for stem, meta_name, _no, _title, _sub, _note, flag_key in plan:
        for e in FORMATS:
            src = root / "figures" / f"{stem}.{e}"
            if not src.is_file():
                raise GateError(f"成品图不在：figures/{stem}.{e}（先跑 scripts\\refresh_products.py）")
        metas.append(read_card_meta(meta_name, flag_key, root=root))

    # 只读一次产物：卡片上的图注与 γ 口径页用的是同一批数字
    facts = read_site_facts(root=root)

    head_bits = []
    for m in metas:
        line = _identity_line(m.get("solver") or {})
        if line and line not in head_bits:
            head_bits.append(line)
    head_meta = " · ".join(head_bits) or "内核版本见各图元数据"
    scene = _scene_line((metas[0].get("scene") if metas else {}) or {})
    if scene:
        head_meta += " · 工况：" + scene

    cards = "\n".join(
        card_html(stem, no, title, sub, note, meta, notes=figure_notes(meta, facts))
        for (stem, _mn, no, title, sub, note, _fk), meta in zip(plan, metas))
    src_line = ""
    if source_url:
        src_line = f' 源码与复现命令：<a href="{source_url}">{source_url}</a>。'
    page = PAGE.format(head_meta=head_meta, cards=cards, source_line=src_line)
    # 口径页与首页一样，**先全部渲染好再落盘**：闸门不过就一个字节都不写
    method = render_method(facts, source_url=source_url)

    written = []
    out.mkdir(parents=True, exist_ok=True)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    for stem, *_ in plan:
        for e in FORMATS:
            dst = out / "figures" / f"{stem}.{e}"
            shutil.copyfile(root / "figures" / f"{stem}.{e}", dst)
            written.append(dst)
    shutil.copyfile(root / "LICENSE", out / "LICENSE")
    written.append(out / "LICENSE")
    (out / "index.html").write_text(page, encoding="utf-8", newline="\n")
    written.append(out / "index.html")
    (out / "method.html").write_text(method, encoding="utf-8", newline="\n")
    written.append(out / "method.html")
    return {"written": written, "source_url": source_url, "notes": notes}


# ---------------------------------------------------------------- 静态托管版（Static 分支）

#: 静态托管版要一起发的**页面资源**（都在 `webui_static/` 下）。
#: 少一个 ⇒ 托管上直接白屏/无样式，所以组装期逐个查在不在。
#: ⚠ 2026-10-24：加了「弹道模式」的三维轨迹层 traj3d.js（手写 WebGL2）。
#: 构建只复制**这个白名单里**的文件 ⇒ 新加资产漏登记 = 本地测试全绿、线上 404。
APP_ASSETS = ("index.html", "app.css", "app.js", "figs2d.css", "figs2d.js", "fig3.css", "fig3.js",
              "traj3d.js", "maneuver2d.js", "maneuver3d.js",
              # 数据版本加载器（P2，2026-12-16）：全站唯一允许出现 fetch( 的文件，只请求
              # 同源的相对路径 ./versions/<tag>/{catalog,maneuver}.json（判据见 test_version_select）。
              "versionstore.js",
              # 等时线/等时面的客户端插值层（B 方案，2026-11-26）：静态站没有求解器，
              # 只能对构建期预生成的网格插值。与 figs2d.js 同属"页面自己的纯资源"。
              # ⚠ 2026-12-06 用户口径：**datamine 现拉退役** —— 它与"云端 action 每小时重算并发布"
              #   冲突（两个数据来源、两次版本漂移）。derive.js / aam_candidates.js 不再随站发布，
              #   lite 只认构建期烙进去的 catalog / maneuver，页面零网络请求回到"绝对"。
              )

#: 静态页里**不许**出现的东西 —— 托管的静态站没有后端，出现即等于坏链或没替换掉的模板。
#: `/api/` 与 `/static/`＝指向不存在的服务端；`__XXX__`＝服务端占位符没被冻结。
FORBIDDEN_IN_APP = ("/api/", "/static/", "__FIG1NOTES__", "__FIG2NOTES_STATIC__", "__FIG2NOTES_SCAN__",
                    "__PRESETS__", "__ENVPRESETS__", "__DEFAULTS__", "__META__", "__FIG3ROWS__",
                    "__PRESETCHIPS__", "__PRESETSELECT__", "__SOLVER__")
#: ⚠ `__CATALOG__` / `__NOTES__` **不在此列**：它们是本设计里页面合法使用的全局名
#: （`catalog.js` / `notes.js` 用 `<script src>` 赋的，见 `build_static_app`）——
#: 当初那张清单是"服务端占位符"，别把新的全局名一起禁掉（2026-10-05 自己踩过一次，闸门当场拦下）。

#: 图注 JSON 的标题（与页面里那条 `<summary>` 同一句话；文本本身仍来自 `figures`）。
NOTES_TITLE = "图注（原先画在图里，现已移到页面）"


def check_app_asset(name: str, text: str) -> list:
    """静态页资源的**路径/占位符闸门** —— 返回问题清单（空 = 过）。

    规则两条（都能被反证演练）：① 引用一律**相对**（不许 `/x`、不许 `http(s)://`）；
    ② 不许出现 `FORBIDDEN_IN_APP` 里的任何一条（后端路径或没冻结的服务端占位符）。
    """
    problems = []
    for token in FORBIDDEN_IN_APP:
        if token in text:
            problems.append(f"{name}: 出现 `{token}`（静态站没有后端/服务端占位符）")
    for ref in re.findall(r'(?:src|href)\s*=\s*"([^"]+)"', text):
        if ref.startswith(("/", "http://", "https://", "//")):
            problems.append(f"{name}: 引用不是相对路径：{ref}")
    return problems


# ---------------------------------------------------------------- 发布档位（profile）
#
# 用户 2026-11-26 拍板：「此后路线改为**同时维护纯静态站和完整站两个版本**」。
# 这不是过渡状态 —— 两个发布物**长期并存**：
#
#   lite（= 发布目录 build/site-app）= 纯静态站，零后端，动态能力一律给可读的降级提示；
#   full（= 本地版 / 带后端那条线）= 完整站，默认仍零后端，只在显式给 api_base 时才接线。
#
# ⚠ 两版的差异**全部收在这张表里**，不许散落成 if：散一处就漏一处，用户看到的就是
#   「静态站上写着『点开始计算』，可页面上根本没有那个按钮」。
#
# 表项含义：
#   mode            —— 写进 index.html 的 `<html data-mode="…">`。前端据此**静态地**决定渲染
#                      哪套文案（构建期决定，运行期不探测 —— 探测必然要发请求）。
#   backend_allowed —— 允许生成 `backend.js`（唯一开关）。False 时就算给了 api_base 也拒绝构建。
#   page_extra      —— 该档位专属的页面文案补丁：`原文` → `改写`，组装期在 index.html 里做
#                      **全等替换**；替换不上立刻 GateError（源页面文案一改这里就红，
#                      不会静默留下一句过时承诺）。
#: 纯静态站要**整段剥掉**的源码区间 —— 起止哨兵之间的一切（含两行哨兵本身）。
#: 只对 `PROFILES["lite"]["asset_strip"]` 列出的文件生效，剥完在文件头留一行说明。
#: ⚠ 剥的是**文本区间**，不是"想办法藏起来"：剥掉的那一段确实不存在于产物里，
#:   所以发布目录的 grep 才能真的为 0（留一行注释都算没剥干净）。
#: 纯静态站要剥掉的两类区间（名字 → 起/止哨兵）。两类各自独立，可以只剥一类。
REGIONS = {
    # 后端接线：只有完整站才可能有后端，纯静态站把整段接线删掉。
    "backend": (("// #region-backend-begin", "/* #region-backend-begin"),
                ("// #region-backend-end", "/* #region-backend-end")),
    # 兜底的 `fetch()`：lite 里连"本页自己的 catalog.json 兜底"也剥掉 —— 数据全部构建期注入，
    # 页面零请求。（2026-12-06：datamine 现拉已退役，这条只剩本地兜底这一处。）
    "net": (("// #region-net-begin", "/* #region-net-begin"),
            ("// #region-net-end", "/* #region-net-end")),
}

PROFILES = {
    "lite": {
        "mode": "lite",
        "backend_allowed": False,
        # 纯静态站里根本没有"后端接线"这回事，且要求**零网络请求** ⇒ 把对应的源码区间
        # 整段剥掉（不是靠守卫挡住）。剥完 `poolLoadData` 会引用不存在的函数，
        # 所以下面还有一条 `asset_patch` 把它换成"只认构建期全局"。
        # ⚠ 2026-12-06 用户口径：**现拉退役**（与云端 action 冲突）。lite 里连 app.js 的
        #   fetch 兜底也剥掉，产物里**一个 fetch( 都不许有**。
        #   判据见 tests/test_backend_injection.py::test_lite_release_issues_zero_network_requests。
        "region_strip": {"backend": ("app.js", "app.css"), "net": ("app.js",)},
        # 剥掉 fetch 兜底之后，`poolLoadData` 换成"只认构建期写进去的全局"。
        # 纯静态站的数据**全部构建期烙进去**（catalog.js / notes.js 就是那两份），
        # 所以这里不会缺数据；真缺了也只会走"回落静态图 + 一行提示"，不会静默白屏。
        "asset_patch": (
            ("app.js",
             ('  var catReq = cat ? Promise.resolve(cat) : poolFetchJson("./catalog.json");\n'
              '  var notesReq = notes ? Promise.resolve(notes) : poolFetchJson("./notes.json");',
              '  var catReq = Promise.resolve(cat);          // 纯静态站：零网络请求，只认构建期全局\n'
              '  var notesReq = Promise.resolve(notes);      // 同上（数据在 catalog.js / notes.js 里）')),
        ),
        # 纯静态站上根本点不到的东西：留着它就是一个「看得见、按不动」的控件。
        # （它是等时面的时间滑块；等时面在静态站上不存在。）
        "page_drop": (
            ('<div class="fig3-iso" id="fig3iso" hidden>\n'
             '<span class="fig3-iso-label">等时面时间</span>\n'
             '<input type="range" id="fig3level" min="1" max="90" step="1" value="45">\n'
             '<span class="fig3-iso-val" id="fig3leveln">45 s</span>\n'
             '</div>\n', "等时面时间滑块"),
            # 飞行轨迹沙盒整块：它是一个「算轨迹」的入口，纯静态站上永远算不出来。
            # （页面里本来就是 hidden，但留着一个「未计算」的空卡片只会让人以为坏了。）
            ('<!-- 沙盒（三维飞行轨迹）：独立的一块，置顶（2026-10-24 用户口径）。'
             '\n     它不再塞进图1 的卡片里 —— 那样会把 ΔV–β 图挤掉/顶掉。静态下整块隐藏，只显示三张图。 -->'
             '\n<section class="card figcard" id="sandbox" hidden>'
             '\n<header class="cardhead">'
             '\n<div class="cardtitle"><span class="fignum">◆</span><div><h2>飞行轨迹沙盒</h2>'
             '<p>所选导弹的三维飞行轨迹 · 可拖拽旋转</p></div></div>'
             '\n<div class="cardtools"><span class="figstate" id="sandboxstate">未计算</span></div>'
             '\n</header>'
             '\n<div class="figbox" id="sandboxbox"></div>'
             '\n</section>\n', "飞行轨迹沙盒整块"),
            # 上面这个滑块的位置说明注释：滑块已经摘了，注释留着就是过时说明。
            ('<!-- 等时面的时间滑块归属图3（2026-10-24 用户口径：「等时面时间滑块移到图3 自己的领域内」）：\n'
             '     它只影响图3 那张等时面，放在顶栏那排控件里既远又容易看错对象。 -->\n',
             "时间滑块的位置说明注释"),
        ),
        # 有序的 (原文, 改写) 对；用 tuple 而不是 dict —— 顺序即替换顺序，想读也读得出。
        "page_extra": (
            # ① 顶栏：静态站不会「连上」任何东西，「未连接」看起来像坏了。
            ('<span class="tierpill" id="tierpill">静态</span>',
             '<span class="tierpill" id="tierpill">纯静态</span>'),
            ('<span class="statehint" id="viewhint">未连接</span>',
             '<span class="statehint" id="viewhint">纯本地渲染 · 零后端</span>'),
            # ② 抬头说明：本页是什么 / 怎么用 / 缺什么（缺的那三样**并列**说清楚）。
            ('<p class="viewsub" id="viewsub">左栏选定导弹后点「开始计算」，即可得到三维飞行轨迹与三张能力图。'
             '切到「扫描」可额外叠加等时线与等时面。</p>',
             '<p class="viewsub">11 枚主动弹的标称能力对比：左栏选定导弹，右侧三张平面图与'
             '「机动性能」页立即跟着变；全部数值在浏览器本地渲染，零后端。等时线、等时面与'
             '任意工况轨迹不经求解器算不出来，需要完整版（本地版）。</p>'),
            # ③ 图3 抬头：静态站没有面可叠。
            ('<p>可拖拽旋转 · 后端可用时叠加等时面</p>',
             '<p>可拖拽旋转 · 只画标称点</p>'),
            # ④ 图3 卡内提示：这是「本页为只读版本」最显眼的一处（它挨着三维图）。
            ('<p class="hint" id="fig3fallback">图3 是可交互的三维视图：左键旋转、滚轮缩放、'
             '右键平移。它与图1、图2 共用左栏的导弹选择。当前浏览器无法显示三维内容，'
             '图1、图2 不受影响。</p>',
             '<p class="hint" id="fig3fallback">图3 是可交互的三维视图：左键旋转、滚轮缩放、'
             '右键平移，与图1、图2 共用左栏的导弹选择。本页为只读版本，轨迹计算需要本地版'
             '（完整版）。当前浏览器无法显示三维内容时，图1、图2 不受影响。</p>'),

        ),
    },
    "full": {
        "mode": "full",
        "backend_allowed": True,
        "region_strip": {},
        "asset_patch": (),
        "page_drop": (),
        "page_extra": (),
    },
}
#: 默认档位 = 纯静态站。用户口径（2026-11-26）：「默认 0 后端，给显式开关才带」。
DEFAULT_PROFILE = "lite"

#: 把 `<html data-mode="…">` 改成当前档位（源页面写的是 `full`，即"按原样"）。
_HTML_MODE_RE = re.compile(r'(<html\b[^>]*?)\s+data-mode="[^"]*"')


def _strip_regions(name: str, text: str, region: str, profile: str):
    """剥掉某个 `#region-<region>-begin` … `#region-<region>-end` 区间（含哨兵行）。

    返回 `(新文本, 问题清单)`。规则三条：
      ① 起止哨兵**各恰好一行**（多了少了都算问题 —— 那说明区间是坏的）；
      ② 剥完在原来的位置留一行说明（读产物的人要知道这里曾经有什么，而不是看见一个空洞）；
      ③ 剥不掉就报问题，**绝不静默放行**（静默放行 = 后端痕迹/网络请求混进纯静态站）。
    """
    problems = []
    begin, end = REGIONS[region]
    lines = text.split(chr(10))
    starts = [i for i, ln in enumerate(lines) if ln.strip().startswith(begin)]
    ends = [i for i, ln in enumerate(lines) if ln.strip().startswith(end)]
    if len(starts) != 1 or len(ends) != 1:
        return text, [f"{name}: `#region-{region}` 哨兵不是各 1 行（起 {len(starts)} / 止 {len(ends)}）"]
    if ends[0] < starts[0]:
        return text, [f"{name}: `#region-{region}` 的结束哨兵在开始之前"]
    note = ("/* 本文件是 %s 档（纯静态站）的产物：源码里 `#region-%s` 那段已被构建期剥除"
            "（见 src/missile_sim/sitebuild.py 的 PROFILES.region_strip）。 */" % (profile, region))
    return chr(10).join(lines[:starts[0]] + [note] + lines[ends[0] + 1:]), problems

def _apply_profile(html_text: str, profile: str):
    """把发布档位落到 index.html：`<html data-mode>` + 该档位专属文案补丁。

    返回 `(新文本, 问题清单)`。两条纪律：① `data-mode` 必须**恰好命中一次**；
    ② 文案补丁是**全等替换**，锚点不在页面里就算问题（源文案一改，这里当场红）。
    """
    spec = PROFILES[profile]
    problems = []
    out, n = _HTML_MODE_RE.subn(lambda m: m.group(1) + ' data-mode="' + spec["mode"] + '"', html_text)
    if n != 1:
        problems.append(f"index.html 的 <html data-mode> 命中 {n} 次（应恰好 1 次）")
    # ⚠ 顺序要紧：**先摘掉 lite 不该有的控件，再做文案替换** —— 文案补丁里有几段锚点
    #   就包含那个滑块，反过来做会让锚点先失配（然后被当成"页面改了就红"的假警报）。
    for token, why in spec.get("page_drop", ()):
        if token not in out:
            problems.append(f"要摘掉的「{why}」不在页面里（源页面一改这里就红）")
            continue
        out = out.replace(token, "", 1)
    for old, new in spec["page_extra"]:
        if old not in out:
            problems.append("文案补丁的锚点不在页面里：" + old.replace(chr(10), " ")[:70] + "…")
            continue
        out = out.replace(old, new, 1)
    return out, problems


#: 纯静态站的发布闸门：**按文件**禁的后端痕迹。
#: ⚠ `app.js` 是**豁免**的：它是配置读取端（`window.__BACKEND__` 是冻结的契约名，
#:   `tests/test_static_pool_page.py` 要求它就在那儿）。没有 `backend.js` 时
#:   `backendBoot()` 第一行就 return —— 不建 DOM、不发请求（那条判据在同一个文件里）。
#:   真正要拦的是「**接线**」：`backend.js` 这个文件本身，以及页面/数据里对它的引用。
RELEASE_BANNED_TOKENS = ("backend.js", "__BACKEND__", "strinova")
RELEASE_SCAN_EXEMPT = ("app.js",)

#: 数据版本加载器（P2，2026-12-16）：纯静态站里**唯一**允许出现网络调用的文件。
VERSION_LOADER = "versionstore.js"
#: 所有被禁的网络 API（按去掉注释后的代码行判）。fetch( 只在加载器里放行一处。
NETWORK_APIS = ("fetch(", "XMLHttpRequest", "WebSocket", "EventSource", "sendBeacon", "importScripts")
#: 加载器唯一允许的 URL 形态（必须逐字长这样，变量名/常量都在判据里钉死）。
LOADER_FETCH_CALL = 'return fetch(url, { headers: { "Accept": "application/json" } }).then(function (r) {'
LOADER_PREFIX_LINE = 'var PREFIX = "./versions/";'
LOADER_FILES_LINE = 'var FILES = { catalog: "catalog.json", maneuver: "maneuver.json" };'
LOADER_URL_LINES = ('var catUrl = PREFIX + t + "/" + FILES.catalog;',
                    'var manUrl = PREFIX + t + "/" + FILES.maneuver;')


def _js_code_lines(text: str):
    """去掉整行 // 注释与 /* … */ 块注释后的代码行（注释里提到 fetch( 不算调用）。"""
    out, in_block = [], False
    for ln in text.splitlines():
        s = ln.strip()
        if in_block:
            if "*/" in s:
                in_block = False
                s = s.split("*/", 1)[1].strip()
            else:
                continue
        while s.startswith("/*"):
            if "*/" in s:
                s = s.split("*/", 1)[1].strip()
            else:
                in_block = True
                s = ""
                break
        if not s or s.startswith("//"):
            continue
        out.append(s)
    return out


def network_problems(name: str, text: str) -> list:
    """单个发布资源文本的网络调用判据（纯函数，反证直接喂改坏的文本）。

    P2 口径（取代 2026-12-06 的“产物里一个 fetch( 都不许有”）：
      · 只有版本加载器 `versionstore.js` 允许出现网络调用，且只允许一处 `fetch(`；
      · 那一处必须逐字是 `return fetch(url, …)`，`url` 只能由
        `PREFIX + t + "/" + FILES.<catalog|maneuver>` 拼出，`PREFIX` 只能是 `./versions/`；
      · 加载器里不许出现任何外链（http(s):// 或 // 主机），不许 XHR/WebSocket/…
      · 其它文件（app.js / index.html / 各渲染器…）里出现任何网络 API 都是违规。
    """
    bad = []
    code_lines = _js_code_lines(text)
    code = "\n".join(code_lines)
    is_loader = (name == VERSION_LOADER)
    if not is_loader:
        for ln in code_lines:
            for api in NETWORK_APIS:
                if api in ln:
                    bad.append(f"{name}: {api} → {ln[:80]}")
        return bad
    # ---- 加载器自己的严格形态 ----
    for ln in code_lines:
        for api in NETWORK_APIS:
            if api not in ln:
                continue
            if api != "fetch(":
                bad.append(f"{VERSION_LOADER}: 不允许 {api} → {ln[:80]}")
        if "fetch(" in ln and ln != LOADER_FETCH_CALL:
            bad.append(f"{VERSION_LOADER}: fetch( 只许出现在唯一那一行固定调用里 → {ln[:100]}")
    n = code.count("fetch(")
    if n != 1:
        bad.append(f"{VERSION_LOADER}: fetch( 应恰好 1 处（版本数据按需加载），现在 {n} 处")
    if LOADER_FETCH_CALL not in code_lines:
        bad.append(f"{VERSION_LOADER}: 唯一的 fetch( 调用行不在（应逐字为 {LOADER_FETCH_CALL!r}）")
    if LOADER_PREFIX_LINE not in code_lines:
        bad.append(f"{VERSION_LOADER}: 版本根 PREFIX 必须逐字是 {LOADER_PREFIX_LINE!r}（同源相对路径 ./versions/）")
    if LOADER_FILES_LINE not in code_lines:
        bad.append(f"{VERSION_LOADER}: FILES 只许是 {LOADER_FILES_LINE!r}")
    for need in LOADER_URL_LINES:
        if need not in code_lines:
            bad.append(f"{VERSION_LOADER}: URL 必须只由已校验 tag 拼出：缺 {need!r}")
    # 外链 / 协议相对 URL：加载器正文（含注释）里一个都不许有
    if "http://" in text or "https://" in text or re.search(r"(?<![A-Za-z0-9:])//[A-Za-z0-9]", text.replace("// ", "")):
        bad.append(f"{VERSION_LOADER}: 出现外链或协议相对 URL（只许同源相对路径 ./versions/）")
    # tag 必须先过校验 + 索引白名单，才可能拼进 URL
    if "TAG_RE.test(t)" not in code or "!V.knownTag(t)" not in code:
        bad.append(f"{VERSION_LOADER}: 拼 URL 之前没有做 tag 白名单校验（TAG_RE.test + knownTag）")
    if "kindOf(" not in code and "maneuverOf" not in code:
        bad.append(f"{VERSION_LOADER}: 缺按版本取数入口")
    return bad


def check_release_network(out_dir) -> list:
    """纯静态站发布目录的**网络调用**判据：只有 versionstore.js 能 fetch，且只能同源 ./versions/<tag>/…。"""
    out = Path(out_dir)
    problems = []
    for p in sorted(out.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in (".html", ".js"):
            continue
        rel = p.relative_to(out).as_posix()
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            problems.append(f"{rel}: 读不出来，网络调用判据无法核验")
            continue
        problems.extend(network_problems(p.name, text))
    if not (out / VERSION_LOADER).is_file():
        problems.append(f"{VERSION_LOADER}: 版本加载器不在发布产物里（选了归档版本必然加载失败）")
    return problems
RELEASE_SCAN_SUFFIXES = (".html", ".js", ".css", ".json")


def check_release_lite(out_dir) -> list:
    """纯静态站（`profile="lite"`）的**发布闸门** —— 返回问题清单（空 = 过）。

    在**落盘之后**扫整个发布目录，而不是只看 index.html：手滑把一个 `backend.js`
    丢进去必须当场红，而不是"看起来一切正常"（用户 2026-11-26 的原话是「要有牙」）。
    """
    out = Path(out_dir)
    problems = []
    for p in sorted(out.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(out).as_posix()
        if p.name == "backend.js":
            problems.append(f"{rel}: 纯静态站不许有 backend.js（后端接线只属于 profile=full）")
            continue
        if p.name in RELEASE_SCAN_EXEMPT or p.suffix.lower() not in RELEASE_SCAN_SUFFIXES:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            problems.append(f"{rel}: 读不出来，发布闸门无法核验（不许蒙混过关）")
            continue
        for token in RELEASE_BANNED_TOKENS:
            if token in text:
                problems.append(f"{rel}: 出现 `{token}`（纯静态站零后端）")
    # 网络调用只许出现在版本加载器里（同源相对路径 ./versions/<tag>/…；外链=红）
    problems.extend(check_release_network(out))
    return problems


VERSIONS_INDEX_REL = ("versions", "index.json")


def _versions_payload(root, versions_index=None) -> dict:
    """版本索引（给前端版本下拉的**唯一来源**）。

    - `versions_index` 显式给了：dict 直接用；路径就按 JSON 读（给了路径却读不到 = 构建期
      明确报错，不能静默产出一个没有历史版本的下拉）。
    - 没给：看 `root/versions/index.json`，不在就是空索引（普通本地构建 / 测试没有归档目录）。
    只带下拉与「最新 = 第一条」要用的摘要字段；不发任何版本数据本身。
    """
    import json as _json
    if versions_index is not None:
        if isinstance(versions_index, dict):
            raw = versions_index
        else:
            p = Path(versions_index)
            if not p.is_file():
                raise GateError(f"版本索引文件不在：{p}")
            try:
                raw = _json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise GateError(f"版本索引读不了：{p}（{exc}）") from exc
    else:
        p = Path(root).joinpath(*VERSIONS_INDEX_REL)
        raw = _json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"schema": 1, "versions": []}
    if not isinstance(raw, dict) or not isinstance(raw.get("versions"), list):
        raise GateError("版本索引形状不对（要 {schema, versions:[{tag,…}]}）")
    rows = []
    for r in raw.get("versions") or []:
        if not isinstance(r, dict):
            continue
        tag = str(r.get("tag") or "")
        if not re.match(r"^[0-9][0-9A-Za-z._-]*$", tag) or ".." in tag:
            raise GateError(f"版本索引里有非法 tag：{tag!r}")
        rows.append({"tag": tag, "generated_utc": str(r.get("generated_utc") or ""),
                     "catalog_count": int(r.get("catalog_count") or 0),
                     "computable": int(r.get("computable") or 0),
                     "maneuver_missiles": int(r.get("maneuver_missiles") or 0),
                     "tracks": int(r.get("tracks") or 0),
                     "bytes": int(r.get("bytes") or 0)})
    # P2.1（2026-12-17）：schema 2 索引带 latest_tag / aliases / changes（前端据此只展示实际有变化的版本）。
    # 旧 schema 1 只有 versions：原样透传成 {schema:1, versions}，前端按「不限」处理。
    out = {"schema": int(raw.get("schema") or 1),
           "generated_utc": str(raw.get("generated_utc") or ""), "versions": rows}
    if isinstance(raw.get("latest_tag"), str) and raw.get("latest_tag"):
        lt = str(raw.get("latest_tag"))
        if not re.match(r"^[0-9][0-9A-Za-z._-]*$", lt) or ".." in lt:
            raise GateError(f"版本索引里有非法 latest_tag：{lt!r}")
        out["latest_tag"] = lt
    if isinstance(raw.get("aliases"), dict):
        al = {}
        for a, c in raw.get("aliases").items():
            a, c = str(a), str(c)
            if not re.match(r"^[0-9][0-9A-Za-z._-]*$", a) or not re.match(r"^[0-9][0-9A-Za-z._-]*$", c):
                raise GateError(f"版本索引里有非法 alias：{a!r} → {c!r}")
            al[a] = c
        out["aliases"] = al
    if isinstance(raw.get("changes"), dict):
        tags = {r["tag"] for r in rows}
        ch = {}
        for k, v in raw.get("changes").items():
            if not isinstance(v, list):
                raise GateError(f"版本索引 changes[{k!r}] 不是列表")
            ch[str(k)] = [str(t) for t in v if str(t) in tags]
        out["changes"] = ch
    return out


def build_static_app(out_dir, *, root=DEFAULT_ROOT, source_url: str | None = None,
                     profile: str = DEFAULT_PROFILE, api_base: str | None = None,
                     backend_enabled: bool = True,
                     assets=APP_ASSETS, plan=PLAN, versions_index=None) -> dict:
    """组装**静态托管版**（GitHub Pages / Cloudflare）：页面 + 目录 + 图注 + 图件 + 许可 + γ 口径页。

    数据全部走**相对路径的静态 JSON**（`catalog.json` / `notes.json`）：页面零 `/api`、零后端，
    切弹池由客户端自渲染（`figs2d.js` / `fig3.js`）。目录与图注**复用壳那边的单一出处**
    （`webui.catalog_payload()` / `webui.page_figure_notes()`），本函数不另写一份口径。
    """
    from . import webui                                   # 惰性：只在组装静态站时才需要
    if profile not in PROFILES:
        raise GateError(f"未知的发布档位：{profile!r}（只认 {sorted(PROFILES)}）")
    spec = PROFILES[profile]
    if api_base and not spec["backend_allowed"]:
        raise GateError(
            f"profile={profile!r} 是纯静态站，不接受 api_base={api_base!r}；"
            "要带后端请用 profile='full'（CLI: --with-backend）")
    root, out = Path(root), Path(out_dir)
    src_dir = Path(root) / "src" / "missile_sim" / "webui_static"
    payload = webui.catalog_payload()
    # 机动性能的产物：构建期读现成的 results/maneuver_envelope.json（不在组装期解算 —— 那要 26 s）。
    # 产物缺失时只退回 None（机动性能页签自己会显示"没有数据"），不让图册那条路跟着失败。
    try:
        maneuver_payload = _read_json(root / "results" / "maneuver_envelope.json")
    except (OSError, ValueError):
        maneuver_payload = None
    # ⚠ 2026-10-23 用户口径**推翻** 2026-10-05 的"静态站全红"：基准弹与它的绿标要回来
    #   （"选择基准弹和基准弹绿色标记也没了"）。目录里的 `standard` 就是 `DEFAULT_MISSILE`，
    #   原样下发 ⇒ 两个渲染器把基准弹画成 `base_color`（绿）+ 壳标「基准」。
    #   用户也可以在左栏自己换一枚（`POOL.standard`），换完三张图一起跟着变。
    #   ⇒ 这里**不再置空**；保留这一行是为了让后来的人知道它曾经被置空过。
    payload["standard"] = str(payload.get("standard") or "")
    notes_all = webui.page_figure_notes()
    notes = {"title": NOTES_TITLE, "fig1": list(notes_all.get("fig1") or ()),
             "fig2": list(notes_all.get("fig2_static") or ())}
    if not payload.get("missiles") or not notes["fig1"] or not notes["fig2"]:
        raise GateError("静态托管版要的目录/图注拿不到（webui.catalog_payload / page_figure_notes）")

    # ① 先全部读进内存并过闸门 —— 不过就一个字节都不写（与图册同一条纪律）
    texts, problems = {}, []
    for name in assets:
        p = src_dir / name
        if not p.is_file():
            problems.append(f"页面资源不在：webui_static/{name}")
            continue
        texts[name] = p.read_text(encoding="utf-8")
        for region, files in spec.get("region_strip", {}).items():
            if name not in files:
                continue
            texts[name], strip_problems = _strip_regions(name, texts[name], region, profile)
            problems.extend(strip_problems)
        for patch_name, (old, new) in spec.get("asset_patch", ()):
            if patch_name != name:
                continue
            if old not in texts[name]:
                problems.append(f"{name}: asset_patch 的锚点不在源码里（构建不能静默跳过一次改写）")
                continue
            texts[name] = texts[name].replace(old, new, 1)
        problems.extend(check_app_asset(name, texts[name]))
    # 发布档位的文案补丁（lite 要把「开始计算 / 扫描 / 等时线面」那类承诺换成如实描述）。
    # ⚠ 只动 index.html，且在生成数据脚本**之前**改文本 —— 指纹会照着改完的内容算。
    if "index.html" in texts:
        texts["index.html"], prof_problems = _apply_profile(texts["index.html"], profile)
        problems.extend(prof_problems)
    facts = read_site_facts(root=root)
    metas = [read_card_meta(mn, fk, root=root) for _s, mn, _n, _t, _su, _no, fk in plan]
    if problems:
        raise GateError("静态托管版闸门不过：\n  " + "\n  ".join(problems))

    # ② 落盘
    written = []
    out.mkdir(parents=True, exist_ok=True)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    # ② 内容指纹：给 index.html 里引用的本地资源加 ?v=<8位哈希>。
    # ⚠ 不加的话，CDN（GitHub Pages 是 max-age=600）+ 浏览器缓存会让用户**刷新后仍拿到旧 JS**，
    #   于是"本地已修好、用户那边还是坏的"（2026-10-25 真实踩到：图3 修完用户仍看到空白）。
    import hashlib as _hl
    def _stamp(html_text: str, files: dict) -> str:
        import re as _re
        def repl(m):
            head, name = m.group(1), m.group(2)
            body = files.get(name)
            if body is None:
                return m.group(0)
            h = _hl.sha256(body.encode("utf-8")).hexdigest()[:8]
            return head + name + "?v=" + h + m.group(3)
        # ⚠ backend.js 由构建期按配置**另行生成**（可能根本不生成），不在 texts 里；
        #   它必须保持原样引用，否则 `<script src="./backend.js">` 会被改成带未生成哈希的地址。
        def repl_skip_runtime(m):
            if m.group(2) == "backend.js":
                return m.group(0)
            return repl(m)
        return _re.sub(r'((?:src|href)="\./)([A-Za-z0-9_.\-]+\.(?:js|css))(")',
                       repl_skip_runtime, html_text)
    # 先生成数据脚本，好把它们的指纹也算进 index.html（catalog.js 变=数据变，也必须击穿缓存）
    gen = {}
    pairs = [("catalog.json", payload, None), ("notes.json", notes, None),
             ("catalog.js", payload, "__CATALOG__"), ("notes.js", notes, "__NOTES__")]
    if maneuver_payload is not None:
        # 机动性能的三块图（用户 2026-11-25）：与 catalog 同形态，file:// 双击也能读。
        pairs += [("maneuver.json", maneuver_payload, None),
                  ("maneuver.js", maneuver_payload, "__MANEUVER__")]
    # 数据版本（P2）：只内嵌**版本索引**（几百字节），版本数据本身按需同源加载。
    # 没归档目录时也生成一份空索引，让 versionstore.js 永远有确定形状可读。
    versions_payload = _versions_payload(root, versions_index)
    pairs += [("versions.json", versions_payload, None),
              ("versions.js", versions_payload, "__VERSIONS__")]
    for name, rec, g in pairs:
        body = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
        if g:
            body = f"window.{g} = {body};\n"
        else:
            body += "\n"
        gen[name] = body
    stampable = dict(texts)
    stampable.update({k: v for k, v in gen.items() if k.endswith(".js")})
    texts["index.html"] = _stamp(texts["index.html"], stampable)
    for name, text in texts.items():
        (out / name).write_text(text, encoding="utf-8", newline="\n")
        written.append(out / name)
    # 数据脚本（catalog/notes 的 .js 与 .json 两种形态）：正文在上面 gen 里已生成。
    # ⚠ 用 write_bytes 而不是 write_text：后者在 Windows 上会把换行翻成 CRLF，而仓库 blob 是 LF
    # ⇒ "发布字节 = 构建字节" 不成立（2026-10-05 实测：只差一个尾随 CR，内容一致）。
    for name, body in gen.items():
        (out / name).write_bytes(body.encode("utf-8"))
        written.append(out / name)
    for stem, *_ in plan:
        for e in FORMATS:
            shutil.copyfile(root / "figures" / f"{stem}.{e}", out / "figures" / f"{stem}.{e}")
            written.append(out / "figures" / f"{stem}.{e}")
    (out / "method.html").write_text(render_method(facts, source_url=source_url),
                                     encoding="utf-8", newline="\n")
    written.append(out / "method.html")
    # `.nojekyll`：GitHub Pages 默认过一遍 Jekyll（会忽略下划线开头的文件、也会多一层处理）。
    # 我们不需要它，放一个空文件直接关掉 —— 发布到 `gh-pages` 分支时这个文件就在站点根。
    (out / ".nojekyll").write_text("", encoding="utf-8", newline="\n")
    written.append(out / ".nojekyll")
    shutil.copyfile(root / "LICENSE", out / "LICENSE")
    written.append(out / "LICENSE")
    # ⚠ 后端接线 = **构建期注入**（2026-10-05 裁决，见 docs/STAGE-C.md §2）：
    # 只有调用方**显式给了 `api_base`** 才生成 `backend.js`（`window.__BACKEND__`）并在 `index.html`
    # 里引用它；**没给就完全不生成、完全不引用** ⇒ 无后端时页面与"纯静态版"**逐字节等价、零请求** ✓
    # （运行时探测做不到这一点：浏览器要知道"文件在不在"必然发一次请求 ✗）。
    # `backend.js` 是生成文件，**不进 `assets`** ⇒ 上面那条资源闸门不扫它（URL 字面量不会落在被扫资产里）；
    # `app.js`/`figs2d.js`/`fig3.js` 只许引用 `window.__BACKEND__`（判据在 test_static_pool_page）。
    # ⚠ 后端接线是**完整站专属**：lite 档在建函数入口已经拒过 api_base，这里再兜一道
    #   （`spec["backend_allowed"]` 是唯一真相，别在两处各写一个 if）。
    if api_base and spec["backend_allowed"]:
        if not str(api_base).startswith(("http://", "https://")):
            raise GateError(f"api_base 必须是 http(s) URL：{api_base!r}")
        backend_js = ('window.__BACKEND__ = ' +
                      json.dumps({"api_base": str(api_base).rstrip("/"),
                                  "enabled": bool(backend_enabled)},
                                 ensure_ascii=False, separators=(",", ":")) + ";\n")
        (out / "backend.js").write_bytes(backend_js.encode("utf-8"))
        written.append(out / "backend.js")
        idx = out / "index.html"
        html = idx.read_text(encoding="utf-8")
        tag = '<script src="./backend.js"></script>\n'
        if tag not in html:
            # 引用插在第一条页面脚本之前（顺序无所谓，但必须在 app.js 读取 __BACKEND__ 之前）
            # ⚠ 锚点不能写死 catalog.js 那一整串 —— 内容指纹会把它改成 ./catalog.js?v=xxxx，
            #   写死的锚点会静默失配（2026-10-25 就是这么漏掉 backend.js 的）。
            import re as _re2
            m2 = _re2.search(r'<script src="\./catalog\.js[^"]*">', html)
            if m2:
                html = html[:m2.start()] + tag + html[m2.start():]
                idx.write_bytes(html.encode("utf-8"))
            else:
                raise GateError("index.html 里找不到 catalog.js 引用，backend.js 无法挂载")
    # ③ 发布闸门：纯静态站**落盘之后**再扫一遍整个目录 —— 手滑丢进去的 backend.js
    #    必须当场红（只在内存里判会把"谁后来又塞了一个文件"漏掉）。
    if profile == "lite":
        release_problems = check_release_lite(out)
        if release_problems:
            raise GateError("纯静态站发布闸门不过：\n  " + "\n  ".join(release_problems))
    return {"written": written, "payload": payload, "notes": notes, "profile": profile,
            "cards": [m.get("solver") for m in metas], "source_url": source_url,
            "backend": {"api_base": api_base, "enabled": bool(backend_enabled) if api_base else False}}
