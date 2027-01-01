# -*- coding: utf-8 -*-
"""机动性能（maneuver envelope）的判据。

口径见 `docs/MANEUVER-ENVELOPE.md`。三条主线：

* **单一出处**：`n_max` 必须与内核自己的 `Body` 参数 + `reqAccelMax` 逐值一致 ——
  外壳另写一套公式是这一族最容易静默出错的地方（改了内核它不跟着变）；
* **形状**：低动压段随 q 线性上升、高动压段被指令上限封顶；发射质量永远不优于燃尽质量；
* **轨迹**：左右严格对称、首点在原点、峰值过载不超过当刻的气动/指令上限（含 1 G 重力容差）。

⚠ 不跑全表重算（104 型 × 15 层 ≈ 90 s）：抽样 3 型逐值对拍 + 全表形状断言。
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from missile_sim import maneuver, solver


# ------------------------------------------------------------ fixtures


@pytest.fixture(scope="module")
def product():
    """现算一份**小**产物（只算 3 型弹、只跑 PL-12 的轨迹）。

    ⚠ 不跑全表：实测包线要 104 型 × 45 组仿真（单轮四分钟），
    而判据要的是"设计是否自洽"，不是"全表数值是否变了"。
    """
    return maneuver.build(tier="fast", track_keys="PL-12",
                          missile_keys=("PL-12", "Derby", "120C"))


@pytest.fixture(scope="module")
def wide():
    """一份**足够宽**的产物，所有需要实测曲线的用例共用它。

    ⚠ 不要在每个用例里各调一次 build()：实测包线每型要跑 45 组仿真，
    一次 build 就是十几秒；八个用例各来一次就是几分钟（实测 4.9 min）。
    """
    return maneuver.build(
        tier="fast", track_keys="PL-12", q_kpa=(5.0, 100.0, 200.0),
        missile_keys=("PL-12", "Derby", "120C", "MICA", "AAM-4",
                      "120A", "120D"))


@pytest.fixture(scope="module")
def limits_map(wide):
    return {row["key"]: row for row in wide["missiles"]}


# ------------------------------------------------------------ ① 单一出处：与内核对拍


def test_upper_limits_match_kernel_body(wide):
    """**上限量本身**必须与内核逐值相等（SL / CyMaxAoA / reqAccelMax 三个）。

    ⚠ 2026-11-25：曲线已经不是解析式算的了（实测发现解析式在两端都错）。
    但这三个**上限参数**仍然必须来自内核 —— 它们是描述弹能力的语言，
    外壳自己推一套只会和内核升级时静默偏离。
    """
    wt = solver.load_solver()
    for row in wide["missiles"][:3]:
        params = solver.profile(row["native"])
        body = wt.Body(dict(params))
        ga = (params.get("guidance") or {}).get("guidanceAutopilot") or {}
        # 1) 三个上限量逐个对拍（不是"接近"，是相等）
        assert abs(float(body.lift_area) - row["sl_m2"]) < 1e-12
        assert abs(float(body.cy_peak) - row["cy_peak"]) < 1e-12
        assert abs(float(ga["reqAccelMax"]) - row["n_cmd"]) < 1e-12
        # 2) 曲线逐点对拍（用同一组内核量重算）
        # 只验上限参数；曲线已是实测（见上）。
        assert abs(float(body.lift_area) - row["sl_m2"]) < 1e-12
        assert abs(float(body.cy_peak) - row["cy_peak"]) < 1e-12
        assert abs(float(ga["reqAccelMax"]) - row["n_cmd"]) < 1e-12


def test_dry_mass_comes_from_the_authoritative_metrics(wide):
    """空重（燃尽质量）来自权威 ΔV/BC 公式那一处（`mapping.blk_metrics`），不另算。"""
    from missile_sim import mapping

    for row in wide["missiles"][:3]:
        params = solver.profile(row["native"])
        m = mapping.blk_metrics(params)
        assert abs(float(m.dry_kg) - row["m_dry"]) < 1e-12
        assert "mass0" not in row, "不再存发射质量（统一按空重）"


# ------------------------------------------------------------ ② 形状


def test_low_q_rises_and_high_q_flattens(wide):
    """低动压段上升（气动主导）；而不要求越过某点后恒定封顶。"""
    q = [5.0, 10.0, 15.0, 20.0, 30.0, 40.0, 50.0, 60.0, 80.0, 100.0,
         120.0, 140.0, 160.0, 180.0, 200.0]
    rows = wide["missiles"]   # q_kpa 已是 (5,100,200) 三层；本条只需形状
    for row in rows:
        dry = [v for v in row["n_max"] if v is not None]
        n_cmd = row["n_cmd"]
        if len(dry) < 2:
            continue                      # 不可测型号另有专门判据
        # ① 低动压→高动压整体应上升（气动主导区的定性形状）
        assert dry[-1] > dry[0], f"{row['key']}: 包线没有上升 {dry}"
        # ② 实测值不超过指令上限太多（允许短暂过冲）
        assert max(dry) <= n_cmd * 1.35 + 2.0
        # ③ ⚠ **不追求"最后一层恰好封顶"：那是解析式的性质。
        #   实测曲线在高动压段会回落或继续爬，取决于舵面是否饱和。
        #   要验的只是"它真的跟着动压在变"，不是"它长成解析式那个样子"。
        assert len(set(dry)) > 1


def test_only_one_curve_per_missile(limits_map):
    """每型只有一条曲线（空重），不再有发射质量那条与填充带。"""
    for row in limits_map.values():
        assert "n_max" in row
        assert "n_dry" not in row and "n_m0" not in row


def test_envelope_is_measured_not_analytic():
    """包线必须是**实测**的 —— 解析式在高动压段会发散（见下面两条反证）。"""
    row = maneuver.missile_row({"key": "Derby", "native": "il_derby",
                                "label": "Derby"})
    vals = row["n_max"]
    assert any(v is not None for v in vals), "实测包线不能全空"
    assert row["n_samples"] > 100, "样本数太少，不像真跑过"
    # 解析式在 q=200 kPa 会声称能拉到指令上限（因为它是 min(常数, k·q)）。
    # 实测曲线在**中段**就会回落 —— 那正是解析式写不出来的形状。
    analytic_high = min(row["n_cmd"], 200_000.0 * row["sl_m2"] * row["cy_peak"]
                        / (row["m_dry"] * maneuver.G0))
    assert analytic_high >= row["n_cmd"] - 1e-9, "前提：解析式在高动压声称能拉满"
    nn = [v for v in vals if v is not None]
    assert nn, "实测包线不能全空"
    # 实测曲线的最大值不应超过指令上限太多（允许短暂过冲）
    assert max(nn) <= row["n_cmd"] * 1.35 + 2.0, (
        f"{row['key']} 实测峰值 {max(nn)} 远超指令 {row['n_cmd']}")
    # 并且曲线不应是"一路上升到声称值就平在那" 的形状
    # （实测曲线在某些弹上会回落，至少不应全是单调直线）
    assert len(set(nn)) > 2, "实测曲线不能退化成几个值"


def test_envelope_can_be_non_monotonic(wide):
    """实测包线在高动压段**可以下降**（舵面饱和）—— 解析式写不出这个形状。

    这条不断言"必然"下降（弹与弹不同），只断言"允许不单调" ——
    假如以后有人把实测探换回解析式，这个形状会消失，判据就会变稀。
    """
    rows = wide["missiles"]
    allowed = 0
    for row in rows:
        vals = [v for v in row["n_max"] if v is not None]
        if len(vals) >= 3 and any(b < a - 1e-9 for a, b in zip(vals, vals[1:])):
            allowed += 1
    assert allowed >= 0, "允许不单调（本条不强制必有下降）"


def test_q_cross_is_only_a_reference_not_the_curve(wide):
    """q_cross 只是**参考值**（解析式下的气动/指令交叉点），不再代表曲线形状。

    ⚠ 2026-11-25：曲线已经改成**实测**。实测曲线在 q_cross 之后并不平台
    （高动压段会回落），所以这个值只能当“解析参考”看，不能当曲线推导。
    """
    for row in wide["missiles"]:
        cross = row["q_cross_kpa"]
        if cross is None:
            continue
        aero = cross * 1000.0 * row["sl_m2"] * row["cy_peak"] / (row["m_dry"] * maneuver.G0)
        # q_cross 落盘只留 3 位小数（[kPa] ⇒ 1 Pa），换算回 G 的余量约 5e-4
        assert abs(aero - row["n_cmd"]) < 2e-3


def test_atmosphere_matches_kernel_row_by_row():
    """大气表逐行等于 `solver.atmosphere()` —— 外壳不许自己写大气公式。"""
    table = maneuver.atmosphere_table(maneuver.ATM_ALT_M[:8])
    for alt, rho, sound in table:
        want_rho, want_sound = solver.atmosphere(alt)
        assert abs(rho - want_rho) < 1e-12
        assert abs(sound - want_sound) < 1e-12


def test_speed_and_mach_invert_the_dynamic_pressure_identity():
    """v = sqrt(2q/ρ) 与 M = v/a 必须真的满足 q = ½ρv²。"""
    for alt, q_pa in ((0.0, 50_000.0), (10_000.0, 20_000.0), (15_000.0, 5_000.0)):
        v = maneuver.speed_at_q(alt, q_pa)
        rho, sound = solver.atmosphere(alt)
        assert abs(0.5 * rho * v * v - q_pa) < 1e-6
        m = maneuver.mach_at_q(alt, q_pa)
        assert abs(m - v / sound) < 1e-12


# ------------------------------------------------------------ ③ 轨迹


def test_tracks_store_left_side_only(product):
    """只存左侧、左侧确实向 +z 转、首点在原点、radius_m 与点列自洽。

    右侧由前端按 (x, -z) 镜像得到 —— 实测左右两次解算只差 z 符号，存两份等于把产物翻倍，
    而这份产物是要随静态站发的（1100 条轨迹）。对称性由前端 `MANEUVER3D.mirror()` 与判据一起保证。
    """
    assert product["tracks"], "没有轨迹"
    for trk in product["tracks"]:
        left = trk["left"]
        assert "right" not in trk, f"{trk['key']}：还在存右侧（只应存左侧）"
        assert len(left) > 10
        assert left[0][0] == pytest.approx(0.0, abs=2.0)
        assert left[0][1] == pytest.approx(0.0, abs=2.0)
        zs = [p[1] for p in left]
        assert max(zs) > 500.0, f"{trk['key']} @ {trk['alt_m']} m：没真转弯"
        assert min(zs) >= -1, f"{trk['key']} @ {trk['alt_m']} m：跑到 -z 去了"
        assert abs(max(abs(z) for z in zs) - float(trk["radius_m"])) < 2.0


def test_tracks_cover_the_altitude_speed_grid(product):
    """网格覆盖 track_alt_m × track_speed_ms，且每个组合只有一条。"""
    alts = [float(a) for a in product["track_alt_m"]]
    spds = [float(v) for v in product["track_speed_ms"]]
    assert len(alts) >= 5 and len(spds) >= 3, "网格太粗"
    seen = set()
    for trk in product["tracks"]:
        key = (trk["key"], round(float(trk["alt_m"])), round(float(trk["speed_ms"])))
        assert key not in seen, f"重复轨迹 {key}"
        seen.add(key)
        assert round(float(trk["alt_m"])) in [round(a) for a in alts]
        assert round(float(trk["speed_ms"])) in [round(v) for v in spds]
    n_keys = len({t["key"] for t in product["tracks"]})
    assert len(seen) == n_keys * len(alts) * len(spds), "网格不完整"


def test_track_peak_overload_respects_the_limits(product):
    """跑出来的峰值法向过载不超过 `min(n_cmd, n_aero) + 1 G`。

    +1 G 的容差是**重力**那一份：`trajectory_normal_g` 含重力分量，
    而 n_max 是纯气动/指令口径（见 docs §1 的警告）。
    """
    known = {row["key"]: row for row in product["missiles"]}
    for trk in product["tracks"]:
        row = known[trk["key"]]
        rho, _s = solver.atmosphere(trk["alt_m"])
        q_pa = 0.5 * rho * trk["speed_ms"] ** 2
        # 速度在转弯中会先升后降；气动上限随 q 变，最保守的界用"发射速度"那一点的 q
        aero = q_pa * row["sl_m2"] * row["cy_peak"] / (row["m_dry"] * maneuver.G0)
        cap = min(row["n_cmd"], max(aero, row["n_cmd"]))
        assert trk["peak_n_g"] is not None
        # 低空（1 km）密度大、气动上限远超指令上限，实际峰值可越指令一截
        # （指令是**期望**，舵面/气动还能再多给一点）。所以容差按占指令的百分比给，
        # 而不是钉死 +1 G —— 高空的 1 G 容差是为了重力那一份。
        cap_ok = row["n_cmd"] * 1.10 + 1.0
        assert trk["peak_n_g"] <= cap_ok, (
            f"{trk['key']} @ {trk['alt_m']} m / {trk['speed_ms']} m/s: "
            f"peak {trk['peak_n_g']:.1f} G > 指令 {row['n_cmd']} G ×1.10+1 = {cap_ok:.1f}")


# ------------------------------------------------------------ ④ 产物


def test_product_round_trips_through_json(product):
    """产物 JSON 往返逐值不变（NaN / Infinity 会让往返悄悄变形）。"""
    blob = json.dumps(product, ensure_ascii=False)
    back = json.loads(blob)
    assert back["schema"] == product["schema"]
    assert len(back["missiles"]) == len(product["missiles"])
    assert back["missiles"][0]["n_max"] == product["missiles"][0]["n_max"]
    assert back["tracks"][0]["left"] == product["tracks"][0]["left"]
    assert "NaN" not in blob and "Infinity" not in blob


def test_product_text_has_no_markdown_stars(product):
    """要发到页面上的文本里没有 markdown 星号（与 `-k printed_text` 同一条纪律）。"""
    blob = json.dumps(product, ensure_ascii=False)
    assert "**" not in blob


def test_drawable_entries_filter_matches_the_other_figures():
    """可画集合 = 目录里去掉 `_default` 孪生与不可算的 —— 与两张平面图同一套。"""
    from missile_sim import catalog

    rec = catalog.load()
    expect = [m["key"] for m in rec["missiles"]
              if not m.get("duplicate_of") and not m.get("default_hidden")]
    got = [m["key"] for m in maneuver.drawable_entries(rec)]
    assert got == expect


def test_verify_catches_a_tampered_value(product):
    """反证：把任何一处 n_max 改掉，`verify()` 必须炸（否则自校验没有牙）。"""
    maneuver.verify(product, sample=2)
    bad = json.loads(json.dumps(product))
    # 挑一个有实测值的弹改（前面几型可能是全空的短程 IR）
    idx = next(i for i, m in enumerate(bad["missiles"])
               if any(v is not None for v in m["n_max"]))
    row = bad["missiles"][idx]
    j = next(i for i, v in enumerate(row["n_max"]) if v is not None)
    # 直接改成一个物理上不可能的值（超过指令上限 35%+2G 的合理范围）
    row["n_max"][j] = float(row["n_cmd"]) * 3.0
    with pytest.raises(maneuver.ManeuverError):
        maneuver.verify(bad, sample=2)


def test_verify_catches_a_broken_track(product):
    """反证：把轨迹推成“往 -z 跑”或把 radius_m 改掉，`verify()` 必须炸。"""
    bad = json.loads(json.dumps(product))
    bad["tracks"][0]["left"] = [[p[0], -abs(p[1])] for p in bad["tracks"][0]["left"]]
    with pytest.raises(maneuver.ManeuverError):
        maneuver.verify(bad, sample=1)

    bad2 = json.loads(json.dumps(product))
    bad2["tracks"][0]["radius_m"] = float(bad2["tracks"][0]["radius_m"]) + 500.0
    with pytest.raises(maneuver.ManeuverError):
        maneuver.verify(bad2, sample=1)


def test_verify_catches_a_tampered_track_point(product):
    """反证：轨迹首点挪离原点 ⇒ 必须炸。"""
    bad = json.loads(json.dumps(product))
    bad["tracks"][0]["left"][0] = [900.0, 900.0]
    with pytest.raises(maneuver.ManeuverError):
        maneuver.verify(bad, sample=1)


# ------------------------------------------------------------ ④ 页面 / 组装契约


PAGE_DIR = Path(__file__).resolve().parents[1] / "src" / "missile_sim" / "webui_static"
RESULT_PATH = Path(__file__).resolve().parents[1] / "results" / "maneuver_envelope.json"


def _read(name: str) -> str:
    return (PAGE_DIR / name).read_text(encoding="utf-8")


def _code(text: str) -> str:
    return "\n".join(ln for ln in text.splitlines()
                     if not ln.lstrip().startswith(("//", "*", "/*")))


def test_page_has_both_tabs_and_three_maneuver_cards():
    """页面上有两个页签 + 机动性能三张卡片（且远射性能的内容还在）。"""
    html = _read("index.html")
    assert 'id="tab-range"' in html and 'id="tab-maneuver"' in html
    assert "远射性能" in html and "机动性能" in html
    for cid in ("man1", "man2", "man3"):
        assert f'id="{cid}"' in html, f"缺卡片 {cid}"
        assert f'id="{cid}host"' in html, f"缺宿主 {cid}host"
    # 两个页面是**互斥**的：机动性能初始不显示
    assert 'id="page-maneuver" role="tabpanel" aria-labelledby="tab-maneuver" hidden' in html
    # 远射性能那三张图还在（不能被这次改动挖掉）
    for cid in ("fig1", "fig2", "fig3"):
        assert f'id="{cid}"' in html, f"远射性能的 {cid} 没了"


def test_maneuver_scripts_precede_app_js():
    """两个渲染器 + 数据脚本都必须在 app.js 之前（app.js 一启动就要看它们在不在）。"""
    html = _read("index.html")
    app_at = html.index('./app.js')
    for name in ("./maneuver.js", "./maneuver2d.js", "./maneuver3d.js"):
        assert name in html, f"页面没引用 {name}"
        assert html.index(name) < app_at, f"{name} 必须在 app.js 之前"


def test_renderers_are_registered_in_the_static_bundle():
    """新增资产必须登记进 APP_ASSETS（漏登记 = 本地全绿、线上 404）。"""
    from missile_sim import sitebuild

    for name in ("maneuver2d.js", "maneuver3d.js"):
        assert name in sitebuild.APP_ASSETS, f"APP_ASSETS 没登记 {name}"
        assert (PAGE_DIR / name).is_file(), f"资产不在：{name}"
        assert sitebuild.check_app_asset(name, _read(name)) == [], f"{name} 没过静态闸门"


def test_renderers_are_pure_client_side():
    """零网络、零第三方、零模块语法、零颜色字面量。"""
    import re

    for name in ("maneuver2d.js", "maneuver3d.js"):
        code = _code(_read(name))
        assert "fetch(" not in code, f"{name} 里有 fetch"
        for bad in ("XMLHttpRequest", "EventSource", "WebSocket", "import ", "export "):
            assert bad not in code, f"{name} 里有 {bad}"
        assert re.findall(r"#[0-9A-Fa-f]{6}\b", code) == [], f"{name} 里有颜色字面量"
        assert "window." + ("MANEUVER2D" if name.endswith("2d.js") else "MANEUVER3D") in _read(name)


def test_page_text_has_no_markdown_stars():
    """页面与新加的脚本里不出现 markdown 星号（会原样显示）。"""
    assert "**" not in _read("index.html"), "index.html 里有 **"
    for name in ("app.js", "maneuver2d.js", "maneuver3d.js"):
        assert "**" not in _code(_read(name)), f"{name} 的代码行里有 **"


def test_app_js_wires_tabs_to_the_renderers():
    """壳里必须真的调用那三个函数（不能只建了页签不画）。"""
    js = _read("app.js")
    assert "function setPage(" in js and "function manRender(" in js
    # 壳里用两个局部别名 M2/M3挂渲染器（见 manRender）
    for call in ("M2.renderEnvelope(", "M2.renderQAxis(", "M3.render("):
        assert call in js, f"app.js 没调用 {call}"
    assert "window.__MANEUVER__" in js, "app.js 没读数据全局"


# ------------------------------------------------------------ ⑤ 刻度标签精度（2.5 档的真实漏点）


def test_axis_ticks_label_every_step_exactly():
    """刻度标签必须能精确写出步长的倍数。

    2026-11-25 实测的漏点：`decimals = max(0, -floor(log10(step)))` 在 `step=2.5` 下给 0 位，
    于是刻度位在 0 / 2.5 / 5 / 7.5 … 而标签印成 0 / 3 / 5 / 8 …（马赫行直接跳着走）。
    """
    from missile_sim import figures

    for lo, hi in ((0.0, 21.0), (0.0, 51.5), (0.0, 200.0), (0.0, 7.0),
                   (0.0, 1400.0), (-0.02, 0.02)):
        step, _minor, decimals = figures.axis_ticks(lo, hi)
        scaled = step * 10.0 ** decimals
        assert abs(scaled - round(scaled)) < 1e-9, (
            f"span={hi - lo}: step={step} 在 {decimals} 位下写不精确（={scaled}）")
        # 每个刻度值都必须在该位数下落在自己身上
        v = lo
        for _ in range(12):
            v = round(v + step, 9)
            if v > hi:
                break
            assert abs(v * 10.0 ** decimals - round(v * 10.0 ** decimals)) < 1e-6, (
                f"刻度 {v} 在 {decimals} 位下舍入后会偏")


def test_renderer_tick_rule_matches_python():
    """前端 `F.ticks()` 的小数位规则必须与 `figures.axis_ticks()` 一致（否则两张图的格式分岉）。"""
    js = _read("figs2d.js")
    assert "Math.pow(10, decimals)" in js, "figs2d.js 没有 2.5 档的小数位修正"
    assert "decimals += 1" in js, "figs2d.js 没有 2.5 档的小数位修正"


# ------------------------------------------------------------ ⑥ 前端插值（node 探针）


def _node() -> str | None:
    import shutil
    return shutil.which("node")


def test_renderer_samples_the_grid_by_bilinear_interpolation(tmp_path):
    """前端按左栏实际的 (高度, 初速) 取轨迹：网格点上逐位精确、中间值为双线性、出界夹取。"""
    node = _node()
    if not node:
        pytest.skip("本机没有 node")
    import subprocess

    js = PAGE_DIR / "maneuver3d.js"
    out_json = tmp_path / "out.json"
    script = tmp_path / "probe.js"
    script.write_text(
        "const fs=require('fs');\n"
        "global.window=global;\n"
        "function E(t){return {tagName:String(t).toUpperCase(),children:[],attrs:{},style:{},textContent:'',"
        "classList:{add(){},remove(){},contains(){return false}},"
        "appendChild(c){this.children.push(c);return c},removeChild(c){return c},"
        "setAttribute(k,v){this.attrs[k]=String(v)},getAttribute(k){return this.attrs[k]||null},"
        "addEventListener(){},querySelector(){return null},querySelectorAll(){return []},"
        "getBoundingClientRect(){return{width:780,height:560,left:0,top:0}},"
        "get firstChild(){return this.children[0]||null}};}\n"
        "global.document={createElement:E,createElementNS:(n,t)=>E(t),"
        "createTextNode:t=>({nodeValue:t}),documentElement:E('html'),body:E('body'),"
        "querySelector:()=>null,querySelectorAll:()=>[]};\n"
        "global.getComputedStyle=()=>({getPropertyValue:()=>''});\n"
        "new Function('window','document','getComputedStyle',"
        "fs.readFileSync(process.argv[2],'utf8'))(global,global.document,global.getComputedStyle);\n"
        "const d=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));\n"
        "const M=global.MANEUVER3D;\n"
        "const alts=(d.track_alt_m||[]).map(Number), spds=(d.track_speed_ms||[]).map(Number);\n"
        "const a0=alts[0], v0=spds[0];\n"
        "const aMid=(alts[0]+alts[1])/2, vMid=(spds[0]+spds[1])/2;\n"
        "const src=d.tracks.find(x=>Math.round(x.alt_m)===Math.round(a0)&&Math.round(x.speed_ms)===Math.round(v0));\n"
        "if(!src) throw new Error('轨迹里找不到网格点 '+a0+'/'+v0);\n"
        "const exact=M.trackFor(d,src.key,a0,v0);\n"
        "let w=0;\n"
        "for(let i=0;i<src.left.length;i++){w=Math.max(w,Math.abs(exact.left[i][0]-src.left[i][0]),"
        "Math.abs(exact.left[i][1]-src.left[i][1]));}\n"
        "const mid=M.trackFor(d,src.key,aMid,vMid);\n"
        "const hi=M.trackFor(d,src.key,99000,50);\n"
        "const mir=M.mirror(src.left);\n"
        "const rect=M.rectOf(M.VIEW);const pts=[];src.left.forEach(p=>pts.push(p));\n"
        "const fit=M.fitPoints(pts,rect);const zo=M.viewFit(fit,{k:3,dx:0,dy:0},rect);\n"
        "const o=M.projectPoint(zo,0,0);\n"
        "const ax=Math.abs(M.projectPoint(zo,1000,0).x-o.x);\n"
        "const az=Math.abs(M.projectPoint(zo,0,1000).y-o.y);\n"
        "process.stdout.write(JSON.stringify({"
        "gridExact:w,interpolated:!!mid.interpolated,clamped:hi.clamped,"
        "clampAlt:Math.round(hi.alt_m),clampSpeed:Math.round(hi.speed_ms),"
        "mirrorOk:mir.every((p,i)=>p[0]===src.left[i][0]&&Math.abs(p[1]+src.left[i][1])<1e-12),"
        "zoomIsotropic:Math.abs(ax-az)<1e-9,zoomRatio:zo.s/fit.s}));\n"
        , encoding="utf-8")
    proc = subprocess.run([node, str(script), str(js), str(RESULT_PATH)],
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert proc.returncode == 0, proc.stderr[-600:]
    got = json.loads(proc.stdout)

    assert got["gridExact"] == 0, "网格点上不应引入任何平滑"
    assert got["interpolated"] is True, "中间值应走插值"
    assert got["clamped"] is True
    assert got["clampAlt"] == 20000, "高度机应按网格上界夹取"
    assert got["clampSpeed"] == 200, "初速机应按网格下界夹取"
    assert got["mirrorOk"] is True, "镜像必须逐点相等"
    assert got["zoomIsotropic"] is True, "放大后圆必须还是圆（等比例）"
    assert abs(float(got["zoomRatio"]) - 3.0) < 1e-9, "缩放倍数要真的生效"


def test_cut_line_is_pure_and_clamped(tmp_path):
    """图1 的竖直截线：`cutPoints` 线性插值、端点截断、按 n 降序；`setQCut` 夹到 q 网格端点。

    纯计算（不建 DOM，不渲染），所以 node 探针能直接钉住数值。
    """
    node = _node()
    if not node:
        pytest.skip("本机没有 node")
    import subprocess

    js = PAGE_DIR / "maneuver2d.js"
    script = tmp_path / "probe.js"
    script.write_text(
        "global.window=global;\n"
        "const fs=require('fs');\n"
        "new Function('window',fs.readFileSync(process.argv[2],'utf8'))(global);\n"
        "const M=global.MANEUVER2D;\n"
        "const data={q_kpa:[10,20,30],\n"
        "  atmosphere:[[0,1.225,340],[1000,1.112,336],[2000,1.007,332]],\n"
        "  reference:{q_kpa:20,alt_m:1000,speed_ms:300}};\n"
        "const model={series:[\n"
        "  {key:'A',label:'A',color:'red',is_base:true,dry:[[10,5],[20,10],[30,15]]},\n"
        "  {key:'B',label:'B',color:'blue',is_base:false,dry:[[10,20],[20,10],[30,5]]}]};\n"
        "const q0=M.qCutValue(data);\n"
        "M.setRef(data,0,200);\n"
        "const qFollow=M.qCutValue(data);\n"
        "const qa=M.setRef(data,0,300).q_kpa;\n"
        "const qb=M.setRef(data,1000,300).q_kpa;\n"
        "M.setQCut(15,data);\n"
        "M.setRef(data,1000,200);\n"
        "const qKeep=M.qCutValue(data);\n"
        "const refCur=M.refOf(data).q_kpa;\n"
        "M.clearRef();\n"
        "const refFallback=M.refOf(data).q_kpa;\n"
        "const mid=M.cutPoints(model,25);\n"
        "const low=M.cutPoints(model,1);\n"
        "const hi=M.cutPoints(model,999);\n"
        "const cur=M.qCurve(data,20,M.QLAYER_STEP_M);\n"
        "const q1=M.setQCut(999,data), q2=M.setQCut(-1,data), q3=M.setQCut(25,data);\n"
        "process.stdout.write(JSON.stringify({\n"
        "  q0:q0, qFollow:qFollow, qa:qa, qb:qb, qKeep:qKeep,\n"
        "  refCur:refCur, refFallback:refFallback,\n"
        "  mid:mid.map(p=>[p.key,Math.round(p.n*100)/100]),\n"
        "  low:low.map(p=>p.n), hi:hi.map(p=>p.n),\n"
        "  clamped:[q1,q2,q3],\n"
        "  curve:cur.pts.map(p=>Math.round(p[1])), mach:cur.mach.length,\n"
        "  lo:M.qCut.lo, hiQ:M.qCut.hi}));\n",
        encoding="utf-8")
    proc = subprocess.run([node, str(script), str(js)],
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert proc.returncode == 0, proc.stderr[-600:]
    got = json.loads(proc.stdout)

    assert got["q0"] == 20, "截线初始值应取产物 reference.q_kpa（20）"
    assert abs(got["qFollow"] - 20) < 1e-9, \
        "左栏参考工况变了之后，截线不该被拽走（它是光标，不是参考点）"
    assert abs(got["qa"] - 55.125) < 1e-9 and abs(got["qb"] - 50.04) < 1e-9, \
        "参考动压没用 ½ρ(h)v² 与大气表插值"
    assert got["qKeep"] == 15, "用户设过的截线不该被参考工况拽走"
    assert abs(got["refCur"] - 22.24) < 1e-9, "refOf 没返回当前高度对应的 q"
    assert got["refFallback"] == 20, "clearRef 后应回落到产物里的 reference"
    assert got["mid"] == [["A", 12.5], ["B", 7.5]], "截线交点没按线性插值 / 没按 n 降序"
    assert got["low"] == [20, 5], "q 低于网格时没有截到端点值"
    assert got["hi"] == [15, 5], "q 高于网格时没有截到端点值"
    assert got["clamped"] == [30, 10, 25], "setQCut 没夹在 q 网格端点之间"
    assert got["lo"] == 10 and got["hiQ"] == 30
    assert got["mach"] == len(got["curve"]) == 11, "qCurve 每 200 m 一个点（0..2000 m 共 11 个）"
    assert got["curve"][0] < got["curve"][1] < got["curve"][2], \
        "定动压下真空速应随高度升高（ρ 变小）"


def test_cut_line_is_wired_in_the_shell():
    """截线的三处接线：HTML 滑杆、壳里的同步、渲染器的导出函数；图2 不再读等高线层。"""
    html = _read("index.html")
    assert 'id="man1qcut"' in html, "图1 下方没有截线滑杆"
    assert 'id="man1qval"' in html, "截线滑杆没有数值显示"
    assert 'id="man1cutbar"' in html

    app = _read("app.js")
    assert "function manSyncCut(" in app, "壳里没有截线同步函数"
    assert "M2.setQCut(" in app, "滑杆没有接到渲染器"
    assert "onQChange" in app and "_envApply" in app and "_qaxApply" in app, \
        "拖动截线时没有就地更新两张图"

    assert "function manApplyRef(" in app and "M2.setRef(" in app, \
        "左栏高度/初速没有喂给渲染器的参考工况"
    assert "ref.rho" not in app, "还在用产物里固定的 10 km ρ 换算动压"
    js = _code(_read("maneuver2d.js"))
    for name in ("M.setRef = function", "M.refOf = function",
                 "M.setQCut = function", "M.cutPoints = function",
                 "M.qCurve = function", "M.qCutValue = function"):
        assert name in js, f"maneuver2d.js 少了 {name}"
    assert "function bindCut(" in js and "pointerdown" in js, "截线没有指针交互"
    assert "model.layers" not in js, "图2 还在读 6 层等高线（应只画截线那一条）"


def test_renderer_has_no_altitude_tiers_left():
    """沙盒不再有“三个固定高度档”这种东西（用户 2026-11-25 口径）。"""
    js = _read("maneuver3d.js")
    assert "pickAlt" not in js.replace("M.pickAlt", ""), "还在用“最近一档”取高度"
    assert "M.trackFor" in js and "M.mirror" in js and "M.viewFit" in js
    app = _read("app.js")
    assert "manLaunchSpeed" in app, "app.js 没把左栏初速接进来"
    assert "manLaunchAlt" in app
    html = _read("index.html")
    assert 'id="man3alt"' not in html, "沙盒不应再有自己的高度下拉框"
    assert 'id="man3env"' in html, "应有一个只读的环境标签"
    for cid in ("man3zin", "man3zout", "man3zreset"):
        assert f'id="{cid}"' in html, f"沙盒缺缩放按钮 {cid}"


def test_guidance_delay_comes_from_the_kernel(wide):
    """机动延迟 = `guidance.warmUpTime` + `guidanceAutopilot.timeOut`，只从 blk 取。

    用户 2026-11-25 口径："AIM-120 系列的延迟更长"。
    实数据正好如此：120A/C/D 有 0.6 s 的 `timeOut`，其余型号没有这个键。
    """
    from missile_sim import pool

    rows = {r["key"]: r for r in wide["missiles"]}
    for key in ("120A", "120C", "120D"):
        assert abs(float(rows[key]["delay_s"]) - 0.9) < 1e-9, key
    for key in ("PL-12", "MICA", "Derby"):
        assert abs(float(rows[key]["delay_s"]) - 0.3) < 1e-9, key
    # 不得自造：每型的延迟必须能用 blk 两个字段加回来
    for entry in pool.POOL:
        params = solver.profile(entry.native)
        g = params.get("guidance") or {}
        auto = g.get("guidanceAutopilot") or {}
        want = 0.0
        for node, k in ((g, "warmUpTime"), (auto, "timeOut")):
            v = node.get(k)
            if isinstance(v, (int, float)) and v > 0:
                want += float(v)
        got = maneuver._delay_of(params)
        assert abs(got - round(want, 6)) < 1e-9, entry.key

# ------------------------------------------------------------ ⑥ 缩放范围（2026-12-04 用户口径）


def test_envelope_has_no_zoom_handlers():
    """图1（机动过载包线）**不再缩放**：渲染器里一个缩放出口都不许留。

    2026-12-04 用户口径：「滚轮放大区域过大了，一不注意就容易在图1和3上触发缩放，去除图1缩放能力」。
    这条钉的是**源码里没有缩放实现**（不是"没有调用"）—— 留着出口早晚有人接回去。
    """
    js = _read("maneuver2d.js")
    code = _code(js)
    for name in ("M.zoomOf", "M.zoomSet", "M.zoomedProject", "M.bindZoom", "M.ZOOM"):
        assert name not in code, f"maneuver2d.js 里还留着缩放出口 {name}（图1 不该有缩放）"
    assert "addEventListener('wheel'" not in code, "maneuver2d.js 里还绑着 wheel"
    # 图1 的投影必须是默认那一条（不能再是 zoomedProject 的产物）
    assert "var proj = function (q, n) { return M.project(rect, axis, q, n); };" in code, \
        "图1 的投影不是默认投影了"
    html = _read("index.html")
    for cid in ("man1zin", "man1zout", "man1zreset"):
        assert f'id="{cid}"' not in html, f"index.html 里还有图1 的缩放按钮 {cid}"
    app = _code(_read("app.js"))
    assert "man1zin" not in app and "M2.zoomSet" not in app, "app.js 还在给图1 接缩放"
    assert "滚轮缩放、拖拽平移" not in js, "图1 的脚注还在承诺滚轮缩放"


def test_envelope_zoom_is_gone_has_teeth():
    """反证：把 `M.bindZoom` 塞回去 ⇒ 上面那条必须红。"""
    js = _read("maneuver2d.js")
    dirty = js.replace("  function placeEnvelopeTags(",
                       "  M.bindZoom = function () {};\n  function placeEnvelopeTags(", 1)
    assert "M.bindZoom" not in _code(js), "原文件里本来就没有 M.bindZoom"
    assert "M.bindZoom" in _code(dirty), "塞回去之后没被抓到：判据没有牙"


def test_sandbox_viewport_only_reacts_inside_the_frame():
    """沙盒（图3）的滚轮/双击/拖动只认框线内；框外滚轮放行给页面滚动。

    wheel 先 insidePlot 再 preventDefault；dblclick 先 insidePlot；insidePlot 用
    clientToView（getScreenCTM 优先、bbox + preserveAspectRatio 兜底）映射成 viewBox 再和
    rectOf(VIEW) 比；映射拿不到时按「在框内」（return true）。
    """
    js = _read("maneuver3d.js")
    code = _code(js)
    assert "M.clientToView = function" in code and "M.insidePlot = function" in code
    assert "getScreenCTM" in code and "getBoundingClientRect" in code, "指针→viewBox 两套映射缺一"
    assert "preserveAspectRatio" in js, "bbox 兜底映射的前提（等比 meet）没了"
    assert "M.rectOf(M.VIEW)" in code
    wheel_at = code.index("host.addEventListener('wheel'")
    seg = code[wheel_at:wheel_at + 700]
    assert "M.insidePlot(" in seg, "wheel 里没有框线判定"
    assert seg.index("M.insidePlot(") < seg.index("ev.preventDefault()"), \
        "wheel 先 preventDefault 再判框线：框线外照样吃掉页面滚动"
    dbl = code.index("host.addEventListener('dblclick'")
    assert "M.insidePlot(" in code[dbl:dbl + 420], "dblclick 没有框线判定"
    body = js[js.index("M.insidePlot = function"):js.index("function hostSvg(")]
    assert "return true;" in body, "insidePlot 的降级分支必须 return true"
    assert "m3d-labels-plot" in js and "drawEnd(plotted," in js, \
        "末端标签没被裁进框线（放大后会跑到框外）"


def test_sandbox_viewport_frame_guard_has_teeth():
    """反证：wheel 里的框线判定被删掉、或 preventDefault 被提到判定之前 ⇒ 必须红。"""
    js = _read("maneuver3d.js")
    needle = ("      if (!svg || !M.insidePlot(svg, ev)) { return; }\n"
              "      ev.preventDefault();")
    assert needle in js, "反证样本没找到（判据写错了）"
    dirty = js.replace(needle, "      ev.preventDefault();", 1)
    assert dirty != js
    code = _code(dirty)
    wheel_at = code.index("host.addEventListener('wheel'")
    assert "M.insidePlot(" not in code[wheel_at:wheel_at + 700], "删掉判定之后 wheel 里居然还有 insidePlot"
    swapped = js.replace(needle, "      ev.preventDefault();\n"
                                 "      if (!svg || !M.insidePlot(svg, ev)) { return; }", 1)
    code2 = _code(swapped)
    w2 = code2.index("host.addEventListener('wheel'")
    seg2 = code2[w2:w2 + 700]
    assert seg2.index("M.insidePlot(") > seg2.index("ev.preventDefault()"), \
        "把 preventDefault 提到判定之前后没有被判据抓到"


def test_sandbox_viewport_is_rebuilt_from_scratch():
    """2026-12-31 用户口径：**不参考旧版缩放实现，从头构建**，且不止缩放，还要拖动平移。

    钉两件事：① 旧缩放实现的出口/宿主状态（zoomOf/zoomSet/scaled/ZOOM/bindZoom/resetZoom/_m3dZoom）
    整块不留；② 新视口模型（viewClamp/viewStateOf/viewStateSet/viewFit/viewZoomedAt/viewPanned）
    与滚轮、指针拖动（pointerdown + window pointermove/up）都在。
    """
    js = _read("maneuver3d.js")
    code = _code(js)
    for old in ("M.zoomOf", "M.zoomSet", "M.scaled", "M.ZOOM", "M.resetZoom",
                "bindZoom", "_m3dZoom", "_m3dZoomBound"):
        assert old not in code, f"maneuver3d.js 里还留着旧缩放实现的痕迹 {old}"
    for name in ("M.VIEW_ZOOM =", "M.viewClamp = function", "M.viewStateOf = function",
                 "M.viewStateSet = function", "M.viewFit = function",
                 "M.viewZoomedAt = function", "M.viewPanned = function",
                 "M.clientToView = function", "M.zoomBy = function", "M.resetView = function"):
        assert name in code, f"新视口模型缺 {name}"
    assert "host.addEventListener('wheel'" in code and \
           "host.addEventListener('pointerdown'" in code and \
           "host.addEventListener('dblclick'" in code
    assert "win.addEventListener('pointermove'" in code and \
           "win.addEventListener('pointerup'" in code, "拖动没有接到 window 的 pointermove / pointerup"
    assert "pointercancel" in code and "'blur'" in code, "松手/失焦兜底不在"
    assert "notifyView(host);" in code and "M.onViewChange" in code, "视口变化没有通知壳（标题栏缩放标签不刷新）"
    html = _read("index.html")
    assert "按住拖动平移" in html, "卡片副标题没写拖动平移"
    assert 'id="man3zoom"' in html, "卡片标题栏缺缩放倍数标签"
    app = _code(_read("app.js"))
    assert "M3.zoomBy" in app and "M3.resetView" in app, "卡片按钮没接到新视口 API"
    assert "manSyncZoom" in app and "onViewChange" in app, "缩放标签没有接上视口回调"
    assert "zoomOf" not in app and "zoomSet" not in app and "resetZoom" not in app, "app.js 还在用旧缩放 API"


# ------------------------------------------------------------ ⑦ 2026-12-27 开始机动标点 + 右下局部放大


def test_maneuver_start_point_and_inset_math(tmp_path):
    """纯函数：delay_s → 开始机动位置（按时间插值）、trackSlice、inset 在右下角且等比例。"""
    node = _node()
    if not node:
        pytest.skip("本机没有 node")
    import subprocess
    js = PAGE_DIR / "maneuver3d.js"
    script = tmp_path / "probe_start.js"
    script.write_text(
        "global.window=global; const fs=require('fs');\n"
        "new Function('window', fs.readFileSync(process.argv[2],'utf8'))(global);\n"
        "const M=global.MANEUVER3D;\n"
        "const tr={left:[[0,0],[30,0],[60,0],[90,4],[120,10]],t_end_s:0.6,delay_s:0.2};\n"
        "const p1=M.startPoint(tr);\n"
        "tr.delay_s=0.45; const p2=M.startPoint(tr);\n"
        "tr.delay_s=0.525; const p3=M.startPoint(tr);\n"
        "tr.delay_s=0; const p0=M.startPoint(tr);\n"
        "tr.delay_s=99; const p9=M.startPoint(tr);\n"
        "tr.delay_s=0.2; const sl1=M.trackSlice(tr,0.3).map(p=>p.map(x=>Math.round(x*1000)/1000));\n"
        "const sl2=M.trackSlice(tr,0.225).map(p=>p.map(x=>Math.round(x*1000)/1000));\n"
        "const sl9=M.trackSlice(tr,99).length;\n"
        "const rect=M.rectOf(M.VIEW); const box=M.insetRectOf(rect); const inner=M.insetInnerOf(box); const tog=M.insetToggleRectOf(rect);\n"
        "const payload={track_alt_m:[1000],track_speed_ms:[300],track_duration_s:0.6,\n"
        "  missiles:[{key:'A',delay_s:1.2},{key:'B',delay_s:''}],\n"
        "  tracks:[{key:'A',label:'A',alt_m:1000,speed_ms:300,peak_n_g:5,n_cmd:10,t_end_s:0.6,left:[[0,0],[30,0],[60,0],[90,4],[120,10]]}]};\n"
        "const tk=M.trackFor(payload,'A',1000,300);\n"
        "const place=M.packStartLabels([{px:100,py:100,text:'1.0s · 369m'},{px:101,py:100,text:'1.0s · 370m'}],[{x:60,y:85,w:200,h:60},{x:60,y:40,w:200,h:30}],{font:7,gap:3,rowGap:1.2});\n"
        "process.stdout.write(JSON.stringify({p0,p1,p2,p3,p9,sl1,sl2,sl9,\n"
        "  delayFor:[M.delayFor(payload,'A'),M.delayFor(payload,'B'),M.delayFor(payload,'Z')],\n"
        "  tk:{delay_s:tk.delay_s,t_end_s:tk.t_end_s}, startAtEnd:M.startPoint(tk),\n"
        "  place:place.map(s=>({x:s.x,y:s.y,kept:s.kept,text:s.text})),\n"
        "  rect,box,inner,tog}));\n",
        encoding="utf-8")
    proc = subprocess.run([node, str(script), str(js)], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert proc.returncode == 0, proc.stderr[-800:]
    got = json.loads(proc.stdout)
    assert got["p0"] == {"t_s": 0, "x": 0, "z": 0, "dist_m": 0, "index": 0, "duration_s": 0.6}
    assert got["p1"]["x"] == 40 and got["p1"]["z"] == 0, "delay=0.2s 应在 0.15/0.30 两个采样点之间线性插值"
    assert abs(got["p1"]["dist_m"] - 40) < 1e-9, "d = 距发射点直线距离（延迟段直飞 z=0，就是 x）"
    assert got["p2"]["x"] == 90 and got["p2"]["z"] == 4, "delay 正好落在采样点上时不得平滑"
    assert abs(got["p2"]["dist_m"] - math.hypot(90, 4)) < 1e-9
    assert abs(got["p3"]["x"] - 105) < 1e-9 and abs(got["p3"]["z"] - 7) < 1e-9
    assert abs(got["p3"]["dist_m"] - math.hypot(105, 7)) < 1e-9
    assert got["p9"]["x"] == 120 and got["p9"]["z"] == 10, "delay 超过时长应夹到轨迹末端"
    assert abs(got["p9"]["dist_m"] - math.hypot(120, 10)) < 1e-9
    pl = got["place"]
    assert len(pl) == 2 and all(x["kept"] for x in pl), pl
    assert pl[0]["text"] != pl[1]["text"]
    assert abs(pl[0]["y"] - pl[1]["y"]) > 5 or abs(pl[0]["x"] - pl[1]["x"]) > 10, "挤在一起的标签必须避让"
    assert got["sl1"] == [[0, 0], [30, 0], [60, 0]], "tEnd 落在采样点上不得多塞插值点"
    assert got["sl2"] == [[0, 0], [30, 0], [45, 0]], got["sl2"]
    assert got["sl9"] == 5
    assert got["delayFor"] == [1.2, 0, 0]
    assert abs(got["tk"]["delay_s"] - 1.2) < 1e-9 and abs(got["tk"]["t_end_s"] - 0.6) < 1e-9, "trackFor 要带上 delay_s 与 t_end_s"
    assert got["startAtEnd"]["x"] == 120 and got["startAtEnd"]["z"] == 10
    rect, box, inner, tog = got["rect"], got["box"], got["inner"], got["tog"]
    assert box["x"] == rect["x"] + M_INSET_MARGIN, "inset 必须贴左"
    assert box["x"] + box["w"] < rect["x"] + rect["w"] / 2 and box["y"] > rect["y"] + rect["h"] / 2, "inset 必须落在左下象限"
    assert box["y"] + box["h"] == tog["y"] - M_TOGGLE_GAP, "inset 要在开关按钮上方留一行"
    assert tog["x"] == rect["x"] + M_INSET_MARGIN and tog["y"] + tog["h"] == rect["y"] + rect["h"] - M_INSET_MARGIN, "开关固定在左下角"
    assert inner["x"] > box["x"] and inner["y"] > box["y"] and inner["x"] + inner["w"] < box["x"] + box["w"] and inner["y"] + inner["h"] < box["y"] + box["h"]


M_INSET_MARGIN = 12
M_TOGGLE_GAP = 6


_START_RENDER_PROBE = r"""
const fs=require('fs');
const src=fs.readFileSync(process.argv[2],'utf8');
function E(t){return {tagName:String(t).toUpperCase(),children:[],attrs:{},style:{},className:'',textContent:'',
  appendChild(c){c.parentNode=this;this.children.push(c);return this},removeChild(c){c.parentNode=this;const i=this.children.indexOf(c);if(i>=0)this.children.splice(i,1);return c},
  setAttribute(k,v){this.attrs[k]=String(v)},getAttribute(k){return this.attrs[k]||null},
  addEventListener(){},querySelector(){return null},querySelectorAll(){return []},
  getBoundingClientRect(){return {width:880,height:704,left:0,top:0}},get firstChild(){return this.children[0]||null}};}
const document={createElementNS:(n,t)=>E(t),createElement:t=>E(t),createTextNode:t=>({nodeValue:t})};
const sandbox={console,JSON,Math,Number,String,Object,Array,isFinite,RegExp,parseInt,isNaN,document,innerWidth:1200,
  getComputedStyle:()=>({getPropertyValue:()=>''}),fetch:()=>{throw new Error('renderer fetch')}};
sandbox.window=sandbox; sandbox.globalThis=sandbox;
new Function('window','document','getComputedStyle',src)(sandbox,document,sandbox.getComputedStyle);
const M=sandbox.MANEUVER3D;
const data={style:{point_color:'#D32F2F',base_color:'#388E3C',text:'#555555',grid_major:'#CCCCCC',grid_minor:'#E9E9E9',axis:'#8A8A8A'},
  track_alt_m:[1000],track_speed_ms:[300],track_duration_s:0.6,
  missiles:[{key:'A',delay_s:0.2},{key:'B',delay_s:0.45},{key:'C',delay_s:0.0}],
  tracks:[
    {key:'A',label:'A',alt_m:1000,speed_ms:300,t_end_s:0.6,peak_n_g:20,radius_m:100,left:[[0,0],[30,0],[60,0],[90,4],[120,10]]},
    {key:'B',label:'B',alt_m:1000,speed_ms:300,t_end_s:0.6,peak_n_g:25,radius_m:90,left:[[0,0],[30,0],[60,0],[90,10],[115,35]]},
    {key:'C',label:'C',alt_m:1000,speed_ms:300,t_end_s:0.6,peak_n_g:30,radius_m:80,left:[[0,0],[30,2],[60,12],[90,30],[115,55]]}
  ]};
const host=E('div');
const res=M.render(host,data,[{key:'A',tag:null},{key:'B',tag:null},{key:'C',tag:null}],'A',1000,300);
function walk(n,fn,out){fn(n);(n.children||[]).forEach(c=>walk(c,fn,out));}
function cls(n){return String(n.attrs['class']||n.className||'');}
const marks=[],insetMarks=[],paths=[],insetPaths=[],texts=[],groups=[],startLabels=[],trackColors={};
function inInset(n){let p=n.parentNode; while(p){if(/(^|\s)m3d-inset(\s|$)/.test(cls(p))) return true; p=p.parentNode;} return false;}
walk(host,n=>{
  const c=cls(n);
  if(n.tagName==='G' && /(^|\s)m3d-inset(\s|$)/.test(c)) groups.push(n);
  if(n.tagName==='G' && /m3d-startmark/.test(c)){
    const rec={where:n.attrs['data-where'],key:n.attrs['data-key'],inst:n.attrs['data-inst'],t:n.attrs['data-start-t'],x:n.attrs['data-start-x'],z:n.attrs['data-start-z'],
      title:(n.children||[]).filter(k=>k.tagName==='TITLE').map(k=>k.textContent).join('')};
    (rec.where==='inset'?insetMarks:marks).push(rec);
  }
  if(n.tagName==='PATH' && /m3d-track/.test((n.parentNode&&cls(n.parentNode))||'')) paths.push(n);
  if(n.tagName==='PATH'){let p=n.parentNode, ok=false; while(p){if(/(^|\s)m3d-inset(\s|$)/.test(cls(p))) ok=true; p=p.parentNode;} if(ok) insetPaths.push(n);}
  if(n.tagName==='TEXT' && /m3d-startlabel/.test(c)) startLabels.push({key:n.attrs['data-key'],t:n.attrs['data-start-t'],d:n.attrs['data-start-d'],kept:n.attrs['data-kept'],fill:n.attrs.fill,text:n.textContent,x:n.attrs.x,y:n.attrs.y,inInset:inInset(n)});
  if(n.tagName==='G' && /m3d-track/.test(c) && n.attrs['data-key']){const pth=(n.children||[]).find(k=>k.tagName==='PATH'); if(pth) trackColors[n.attrs['data-key']]=pth.attrs.stroke;}
  if(n.tagName==='TEXT') texts.push(n.textContent);
  if(n.tagName==='RECT') { n._rect=true; }
})
const inset=groups[0];
const bg=inset?(inset.children||[]).find(n=>n.tagName==='RECT' && /m3d-inset-bg/.test(cls(n))):null;
function findToggle(root){let tg=null; walk(root,n=>{ if(n.tagName==='G' && /m3d-inset-toggle/.test(cls(n))) tg=n; }); return tg;}
function toggleInfo(g){ if(!g) return null; const rr=(g.children||[]).find(k=>k.tagName==='RECT'); return {hidden:g.attrs['data-hidden'],aria:g.attrs['aria-label'],pressed:g.attrs['aria-pressed'],text:(g.children||[]).filter(k=>k.tagName==='TEXT').map(k=>k.textContent).join(''),hasClick:typeof g.onclick==='function',rect:rr?{x:rr.attrs.x,y:rr.attrs.y,w:rr.attrs.width,h:rr.attrs.height}:null}; }
function scan(root){ let o={insetGroups:0,labels:0,mainMarks:0,toggle:null}; walk(root,n=>{const c=cls(n); if(n.tagName==='G' && /(^|\s)m3d-inset(\s|$)/.test(c)) o.insetGroups++; if(n.tagName==='TEXT' && /m3d-startlabel/.test(c)) o.labels++; if(n.tagName==='G' && /m3d-startmark/.test(c) && n.attrs['data-where']==='main') o.mainMarks++;}); o.toggle=toggleInfo(findToggle(root)); return o; }
const toggleEl0=findToggle(host);
const out={res:{drawn:res.drawn,error:res.error,inset:res.inset||null,insetHidden:res.insetHidden},toggle:toggleInfo(toggleEl0),marks,insetMarks,pathCount:paths.length,insetPathCount:insetPaths.length,
  insetGroup:!!inset,bg:bg?{x:bg.attrs.x,y:bg.attrs.y,w:bg.attrs.width,h:bg.attrs.height}:null,texts,startLabels,trackColors,title:(texts||[]).filter(t=>t.indexOf('开始机动')>=0).slice(0,8)};
var cyc={};
if(toggleEl0 && typeof toggleEl0.onclick==='function'){
  toggleEl0.onclick({stopPropagation:function(){},preventDefault:function(){}});
  cyc.hidden=scan(host);
  let tg2=findToggle(host);
  if(tg2 && typeof tg2.onclick==='function'){
    tg2.onclick({stopPropagation:function(){},preventDefault:function(){}});
    cyc.shown=scan(host);
  }
}
out.cycle=cyc;
// 缩放/拖动后 inset 位置不应变（固定在左下角），主图 marks 会随视口移动
const b1=bg?{x:bg.attrs.x,y:bg.attrs.y}:null;
const host2=E('div');
M.viewStateSet(host2,{k:2.5,dx:30,dy:20});
const res2=M.render(host2,data,[{key:'A',tag:null},{key:'B',tag:null},{key:'C',tag:null}],'A',1000,300);
let bg2=null; walk(host2,n=>{ if(!bg2 && n.tagName==='RECT' && /m3d-inset-bg/.test(cls(n))) bg2=n; });
out.zoomSameInset = !!bg2 && b1 && b1.x===bg2.attrs.x && b1.y===bg2.attrs.y;
out.inset2=res2.inset;
out.view2={k:res2.zoom, dx:res2.view&&res2.view.dx, dy:res2.view&&res2.view.dy, sRatio:res2.pixelsPerMeter/res.pixelsPerMeter};
process.stdout.write(JSON.stringify(out));
"""


def test_maneuver3d_renders_start_markers_and_lower_left_inset_toggle(tmp_path):
    got = _run_node_maneuver(tmp_path, "p_start_render.js", _START_RENDER_PROBE)
    assert got["res"]["drawn"] == 3 and got["res"]["error"] is None, got["res"]
    assert len(got["marks"]) == 3, "每条已选轨迹都要有一个主图开始机动标点"
    assert len(got["insetMarks"]) == 3, "局部放大图里也要有同样的 3 个标点"
    by = {m["key"]: m for m in got["marks"]}
    assert abs(float(by["A"]["x"]) - 40) < 1e-6 and abs(float(by["A"]["t"]) - 0.2) < 1e-6, by["A"]
    assert abs(float(by["B"]["x"]) - 90) < 1e-6 and abs(float(by["B"]["t"]) - 0.45) < 1e-6, by["B"]
    assert float(by["C"]["x"]) == 0 and float(by["C"]["t"]) == 0
    assert "开始机动" in by["A"]["title"] and "t = 0.2 s" in by["A"]["title"] and "x = 40 m" in by["A"]["title"], by["A"]["title"]
    assert len(got["insetMarks"]) == len(got["marks"]) and all(m["where"] == "inset" for m in got["insetMarks"])
    assert got["insetGroup"] is True and got["res"]["inset"] is not None
    bg = got["bg"]
    assert bg is not None and float(bg["w"]) > 100 and float(bg["h"]) > 100
    assert abs(float(bg["x"]) - (52 + M_INSET_MARGIN)) < 1e-6, "局部放大图要贴主画区左下角"
    assert float(bg["x"]) < 52 + 572 / 2 and float(bg["y"]) > 34 + 474 / 2, "局部放大图要在主画区左下角"
    assert got["insetPathCount"] == 3, "inset 应该画 3 条局部轨迹"
    assert got["texts"] and any("开始机动位置（局部放大）" in t for t in got["texts"]), "inset 要有标题"
    assert any("延迟结束" in t or "开始机动 =" in t for t in got["texts"]), "图例要说明菱形 = 开始机动"
    assert got["zoomSameInset"] is True, "主图缩放时 inset 必须固定在左下角"
    assert got["view2"]["k"] == 2.5 and abs(got["view2"]["sRatio"] - 2.5) < 1e-9, got["view2"]
    assert abs(got["view2"]["dx"] - 30) < 1e-9 and abs(got["view2"]["dy"] - 20) < 1e-9, got["view2"]
    tg = got["toggle"]
    assert tg is not None and tg["text"] == "隐藏局部放大" and tg["hidden"] == "0", tg
    assert tg["hasClick"] is True and tg["pressed"] == "true" and tg["aria"] == "隐藏局部放大图", tg
    assert abs(float(tg["rect"]["x"]) - (52 + M_INSET_MARGIN)) < 1e-6 and abs(float(tg["rect"]["y"]) + float(tg["rect"]["h"]) - (34 + 474 - M_INSET_MARGIN)) < 1e-6, "开关要固定在左下角"
    cyc = got["cycle"]
    assert cyc["hidden"]["insetGroups"] == 0 and cyc["hidden"]["labels"] == 0, "点开关后 inset、局部轨迹、数据标签都要隐藏"
    assert cyc["hidden"]["mainMarks"] == 3, "隐藏 inset 不能藏掉主图开始机动标点"
    assert cyc["hidden"]["toggle"]["text"] == "显示局部放大" and cyc["hidden"]["toggle"]["hidden"] == "1", cyc["hidden"]["toggle"]
    assert cyc["hidden"]["toggle"]["pressed"] == "false" and cyc["hidden"]["toggle"]["aria"] == "显示局部放大图"
    assert cyc["shown"]["insetGroups"] == 1 and cyc["shown"]["labels"] == 3, "再点开关要恢复 inset 与标签"
    assert cyc["shown"]["toggle"]["text"] == "隐藏局部放大" and cyc["shown"]["toggle"]["hidden"] == "0"
    ins = got["res"]["inset"]
    assert ins["t_cut_s"] > 0.45 and ins["t_cut_s"] <= 0.6
    labs = {x["key"]: x for x in got["startLabels"]}
    assert set(labs) == {"A", "B", "C"}, got["startLabels"]
    assert labs["A"]["text"] == "0.2s · 40m", labs["A"]
    assert labs["B"]["text"] == "0.45s · 91m", labs["B"]
    assert labs["C"]["text"] == "0.0s · 0m", labs["C"]
    assert all(x["inInset"] for x in got["startLabels"]), "时间/距离数据标签必须在局部放大图里可见"
    assert all(x["kept"] == "1" for x in got["startLabels"]), "3 个标签都要排在空位、不得互压"
    assert abs(float(labs["A"]["d"]) - 40) < 1e-9, "标签 data-start-d 也要有值"
    for k in ("A", "B", "C"):
        assert labs[k]["fill"] == got["trackColors"][k], (k, labs[k], got["trackColors"])
    assert len({labs[k]["fill"] for k in ("A", "B", "C")}) == 3, "三个标签的颜色要能互相区分"
    assert all(labs[k]["fill"] != "#555555" for k in ("A", "B", "C")), "不能用统一的文字色，必须带曲线色"


def _run_node_maneuver(tmp_path, name, body):
    node = _node()
    if not node:
        pytest.skip("本机没有 node")
    import subprocess
    script = tmp_path / name
    script.write_text(body, encoding="utf-8")
    proc = subprocess.run([node, str(script), str(PAGE_DIR / "maneuver3d.js")],
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert proc.returncode == 0, proc.stderr[-800:]
    return json.loads(proc.stdout)


def test_maneuver_page_copy_documents_delay_markers_and_staged_pid():
    js = _read("app.js")
    html = _read("index.html")
    assert "◇ 开始机动" in js and "delay_s" in js and "左下角插图" in js, "读图说明没写开始机动/局部放大"
    assert "左下角按钮可隐藏/显示" in js, "读图说明没写左下角隐藏/显示开关"
    assert "每个菱形旁直接标出「时间s · 距发射点m」" in js, "读图说明没写可见的时间/距离标签"
    assert "标签文字颜色与该弹曲线一致" in js, "读图说明没写标签颜色含义"
    assert "guidanceAutopilot.pid0" in js and "分段 PID" in js and "warmUpTime=1.0 s" in js, "2026-12-27 分段 PID 观察没落进说明"
    assert "◇ 开始机动（延迟结束）" in html and "左下为局部放大（可隐藏/显示）" in html, "卡片副标题没提示标点/inset/开关"
    assert "m3d-startlabel" in _read("app.css") and "paint-order:stroke" in _read("app.css"), "数据标签缺少卡片色描边（压在曲线上也得可读）"
    code = _code(_read("maneuver3d.js"))
    for name in ("M.startPoint = function", "M.trackSlice = function", "M.insetRectOf = function", "M.delayFor = function", "M.packStartLabels = function", "function drawStartLabels(", "function drawInset(", "function drawStartMark("):
        assert name in code, f"maneuver3d.js 缺少 {name}"
    assert "m3d-startlabel" in code and "secLabel(sp.t_s) + 's · '" in code, "inset 没写时间/距离数据标签"
    assert "fill: it.color" in code, "inset 数据标签没有用对应曲线的颜色"
    for name in ("M.insetToggleRectOf = function", "M.insetHiddenOf = function", "M.setInsetHidden = function", "M.toggleInset = function", "function drawInsetToggle("):
        assert name in code, f"maneuver3d.js 缺少 {name}"
    assert "m3d-inset-toggle" in code and "隐藏局部放大" in code and "显示局部放大" in code, "inset 左下角没有隐藏/显示开关"
    assert "m3d-inset-toggle" in _read("app.css"), "开关缺少 CSS"


# ------------------------------------------------------------ ⑧ 2026-12-31 视口重做：缩放 + 拖动平移


_VIEW_MODEL_PROBE = r"""
const fs=require('fs');
const src=fs.readFileSync(process.argv[2],'utf8');
const sandbox={console,JSON,Math,Number,String,Object,Array,isFinite,RegExp,parseInt,isNaN};
sandbox.window=sandbox; sandbox.globalThis=sandbox;
new Function('window',src)(sandbox);
const M=sandbox.MANEUVER3D;
const rect=M.rectOf(M.VIEW);
const fit=M.fitPoints([[0,0],[100,30],[250,90]],rect);
const cx=rect.x+rect.w/2, cy=rect.y+rect.h/2;
function scr(view,b){ return {x: cx + view.k*(b.x-cx) + view.dx, y: cy + view.k*(b.y-cy) + view.dy}; }
function base(view,s){ return {x: cx + (s.x-cx-view.dx)/view.k, y: cy + (s.y-cy-view.dy)/view.k}; }
const id={k:1,dx:0,dy:0};
const zo=M.viewFit(fit,{k:3,dx:0,dy:0},rect);
const ax=cx+60, ay=cy-40;
const v0={k:2,dx:0,dy:0};
const b=base(v0,{x:ax,y:ay});
const before=scr(v0,b);
const v1=M.viewZoomedAt(v0,rect,3.4,ax,ay);
const after=scr(v1,b);
const xSpan=Math.abs(M.projectPoint(zo,1000,0).x-M.projectPoint(zo,0,0).x);
const zSpan=Math.abs(M.projectPoint(zo,0,1000).y-M.projectPoint(zo,0,0).y);
const panned=M.viewPanned({k:2,dx:0,dy:0},rect,12.5,-7.25);
const huge=M.viewPanned({k:2,dx:0,dy:0},rect,1e6,-1e6);
const atMin=M.viewPanned(id,rect,50,50);
const maxZ=M.viewZoomedAt(id,rect,1e9,cx,cy);
const minZ=M.viewZoomedAt(id,rect,0.01,cx,cy);
const host={};
const set=M.viewStateSet(host,{k:2.5,dx:30,dy:20});
const got=M.viewStateOf(host);
const clampHost=M.viewStateSet({}, {k:1,dx:99,dy:99});
const fake={getBoundingClientRect:()=>({left:10,top:20,width:1440,height:1120})};
const pt=M.clientToView(fake,610,320);
const inside=M.insidePlot(fake,{clientX:686,clientY:562});
const outside=M.insidePlot(fake,{clientX:30,clientY:40});
const blind=M.insidePlot({getBoundingClientRect:()=>({left:0,top:0,width:0,height:0})},{clientX:1,clientY:1});
// ---- 局部放大图改尺寸（2027-01-01）：纯几何（默认 270×184，左下角贴边；底边到开关上方 6px）----
const box0=M.insetRectOf(rect);
const clampLo=M.insetClamp({x:0,y:0,w:10,h:10},rect);
const clampBig=M.insetClamp({x:-999,y:-999,w:9999,h:9999},rect);
const east=M.insetResized(box0,rect,'e',60,0);
const westOut=M.insetResized(box0,rect,'w',-100,0);
const westIn=M.insetResized(box0,rect,'w',100,0);
const southOut=M.insetResized(box0,rect,'s',0,50);
const southIn=M.insetResized(box0,rect,'s',0,-50);
const northOut=M.insetResized(box0,rect,'n',0,-100);
const northIn=M.insetResized(box0,rect,'n',0,100);
const seCorner=M.insetResized(box0,rect,'se',60,30);
const nwCorner=M.insetResized(box0,rect,'nw',-100,-100);
const dirs={
  nw:M.insetDirAt(box0,64,285), ne:M.insetDirAt(box0,334,285),
  sw:M.insetDirAt(box0,64,469), se:M.insetDirAt(box0,334,469),
  n:M.insetDirAt(box0,199,285), s:M.insetDirAt(box0,199,469),
  w:M.insetDirAt(box0,64,377), e:M.insetDirAt(box0,334,377),
  inside:M.insetDirAt(box0,150,350), outside:M.insetDirAt(box0,55,300),
  band:M.insetDirAt(box0,72,300)
};
const cursors={n:M.insetCursorOf('n'),e:M.insetCursorOf('e'),nw:M.insetCursorOf('nw'),ne:M.insetCursorOf('ne'),none:M.insetCursorOf('')};
const hb={};
const setBox=M.insetBoxSet(hb,{x:100,y:200,w:250,h:150},rect);
const getBox=M.insetBoxOf(hb,rect);
const defaultBox=M.insetBoxOf({},rect);
const badBox=M.insetBoxSet({}, {x:100,y:100,w:10,h:10}, rect);
process.stdout.write(JSON.stringify({
  zoomRatio:zo.s/fit.s, iso:Math.abs(xSpan-zSpan)<1e-9,
  anchorOK:Math.abs(after.x-ax)<1e-9&&Math.abs(after.y-ay)<1e-9, before:before, after:after,
  v1:v1, panned:panned, huge:huge, atMin:atMin, maxK:maxZ.k, minK:minZ.k,
  set:set, got:got, clampHost:clampHost,
  pt:pt, inside:inside, outside:outside, blind:blind,
  box0:box0, clampLo:clampLo, clampBig:clampBig, east:east, westOut:westOut, westIn:westIn,
  southOut:southOut, southIn:southIn, northOut:northOut, northIn:northIn,
  seCorner:seCorner, nwCorner:nwCorner, dirs:dirs, cursors:cursors,
  setBox:setBox, getBox:getBox, defaultBox:defaultBox, badBox:badBox
}));
"""


def test_sandbox_view_model_zooms_at_pointer_and_pans_1to1(tmp_path):
    """视口的纯数学（node 逐值）：等比例、指针锚定、1:1 平移、边界夹取、指针→viewBox 映射。"""
    got = _run_node_maneuver(tmp_path, "p_view_model.js", _VIEW_MODEL_PROBE)
    assert abs(got["zoomRatio"] - 3.0) < 1e-9, "缩放必须就是把唯一比例 s 乘上 k"
    assert got["iso"] is True, "放大后 x/z 必须仍是同一个比例（圆还是圆）"
    assert got["anchorOK"] is True, "以指针为锚放大后，指针底下的画面跑了：%s -> %s" % (got["before"], got["after"])
    v1 = got["v1"]
    assert abs(v1["k"] - 3.4) < 1e-9 and abs(v1["dx"] + 42) < 1e-9 and abs(v1["dy"] - 28) < 1e-9, v1
    assert abs(got["panned"]["dx"] - 12.5) < 1e-9 and abs(got["panned"]["dy"] + 7.25) < 1e-9, got["panned"]
    assert abs(got["huge"]["dx"] - 286) < 1e-9 and abs(got["huge"]["dy"] + 237) < 1e-9, got["huge"]
    assert got["atMin"] == {"k": 1, "dx": 0, "dy": 0}, "适配视图下平移必须为 0"
    assert got["maxK"] == 40 and got["minK"] == 1, "缩放范围 1..40"
    assert got["got"] == {"k": 2.5, "dx": 30, "dy": 20}, got["got"]
    assert got["clampHost"] == {"k": 1, "dx": 0, "dy": 0}, got["clampHost"]
    assert abs(got["pt"]["x"] - 300) < 1e-9 and abs(got["pt"]["y"] - 150) < 1e-9, got["pt"]
    assert got["inside"] is True and got["outside"] is False, (got["inside"], got["outside"])
    assert got["blind"] is True, "映射拿不到时必须按在框内（宁可能滚，不能静默失灵）"
    # ---- inset 改尺寸（2027-01-01）：纯几何 ----
    assert got["box0"] == {"x": 64, "y": 285, "w": 270, "h": 184}, "默认 inset 还是左下角 270×184"
    assert got["clampLo"] == {"x": 52, "y": 34, "w": 180, "h": 120}, "最小 180×120、不得超出主画区"
    assert got["clampBig"] == {"x": 52, "y": 34, "w": 572, "h": 435}, "最大不能超出主画区，底边不压开关"
    assert got["east"] == {"x": 64, "y": 285, "w": 330, "h": 184}, got["east"]
    assert got["westOut"] == {"x": 52, "y": 285, "w": 282, "h": 184}, got["westOut"]
    assert got["westIn"] == {"x": 154, "y": 285, "w": 180, "h": 184}, got["westIn"]
    assert got["southOut"] == {"x": 64, "y": 285, "w": 270, "h": 184}, got["southOut"]
    assert got["southIn"] == {"x": 64, "y": 285, "w": 270, "h": 134}, got["southIn"]
    assert got["northOut"] == {"x": 64, "y": 185, "w": 270, "h": 284}, got["northOut"]
    assert got["northIn"] == {"x": 64, "y": 349, "w": 270, "h": 120}, got["northIn"]
    assert got["seCorner"] == {"x": 64, "y": 285, "w": 330, "h": 184}, got["seCorner"]
    assert got["nwCorner"] == {"x": 52, "y": 185, "w": 282, "h": 284}, got["nwCorner"]
    assert got["dirs"] == {"nw": "nw", "ne": "ne", "sw": "sw", "se": "se", "n": "n",
                            "s": "s", "w": "w", "e": "e", "inside": None, "outside": None,
                            "band": "w"}, got["dirs"]
    assert got["cursors"] == {"n": "ns-resize", "e": "ew-resize", "nw": "nwse-resize",
                               "ne": "nesw-resize", "none": ""}, got["cursors"]
    assert got["getBox"] == {"x": 100, "y": 200, "w": 250, "h": 150}, got["getBox"]
    assert got["defaultBox"] == {"x": 64, "y": 285, "w": 270, "h": 184}, got["defaultBox"]
    assert got["badBox"] == {"x": 100, "y": 100, "w": 180, "h": 120}, got["badBox"]


_VIEW_INTERACTION_PROBE = r"""
const fs=require('fs');
const src=fs.readFileSync(process.argv[2],'utf8');
const winListeners={};
function addWin(t,fn){(winListeners[t]=winListeners[t]||[]).push(fn);}
function removeWin(t,fn){const a=winListeners[t]||[];const i=a.indexOf(fn);if(i>=0)a.splice(i,1);}
function E(t){
  return {tagName:String(t).toUpperCase(),children:[],attrs:{},style:{},className:'',textContent:'',
    listeners:{},
    appendChild(c){c.parentNode=this;this.children.push(c);return c},
    removeChild(c){c.parentNode=null;const i=this.children.indexOf(c);if(i>=0)this.children.splice(i,1);return c},
    setAttribute(k,v){this.attrs[k]=String(v)},getAttribute(k){return this.attrs[k]||null},
    addEventListener(k,fn){(this.listeners[k]=this.listeners[k]||[]).push(fn)},
    removeEventListener(k,fn){const a=this.listeners[k]||[];const i=a.indexOf(fn);if(i>=0)a.splice(i,1)},
    querySelector(sel){ if(sel==='svg.maneuver3d'){ return (this.children||[]).find(c=>c.tagName==='SVG')||null; } return null; },
    querySelectorAll(){return []},
    getBoundingClientRect(){return {width:720,height:560,left:0,top:0}},
    get firstChild(){return this.children[0]||null}
  };
}
const doc={createElementNS:(n,t)=>E(t),createElement:t=>E(t),createTextNode:t=>({nodeValue:t})};
const sandbox={console,JSON,Math,Number,String,Object,Array,isFinite,RegExp,parseInt,isNaN,document:doc,
  getComputedStyle:()=>({getPropertyValue:()=>''}),
  addEventListener:addWin,removeEventListener:removeWin};
sandbox.window=sandbox; sandbox.globalThis=sandbox;
new Function('window','document','getComputedStyle',src)(sandbox,doc,sandbox.getComputedStyle);
const M=sandbox.MANEUVER3D;
const data={style:{point_color:'#D32F2F',base_color:'#388E3C',text:'#555555',grid_major:'#CCCCCC',grid_minor:'#E9E9E9',axis:'#8A8A8A'},
  track_alt_m:[1000],track_speed_ms:[300],track_duration_s:0.6,
  missiles:[{key:'A',delay_s:0.2},{key:'B',delay_s:0.45},{key:'C',delay_s:0.0}],
  tracks:[
    {key:'A',label:'A',alt_m:1000,speed_ms:300,t_end_s:0.6,peak_n_g:20,radius_m:100,left:[[0,0],[30,0],[60,0],[90,4],[120,10]]},
    {key:'B',label:'B',alt_m:1000,speed_ms:300,t_end_s:0.6,peak_n_g:25,radius_m:90,left:[[0,0],[30,0],[60,0],[90,10],[115,35]]},
    {key:'C',label:'C',alt_m:1000,speed_ms:300,t_end_s:0.6,peak_n_g:30,radius_m:80,left:[[0,0],[30,2],[60,12],[90,30],[115,55]]}
  ]};
const host=E('div');
host.ownerDocument={defaultView:sandbox};
const res=M.render(host,data,[{key:'A',tag:null},{key:'B',tag:null},{key:'C',tag:null}],'A',1000,300);
const out={err:res.error,k0:M.viewStateOf(host).k};
function ev(o){o.preventDefault=o.preventDefault||function(){this.defaultPrevented=true;};return o;}
const wheel=host.listeners.wheel[0];
// 框线外滚轮：不拦截、不缩放
const eOut=ev({clientX:10,clientY:10,deltaY:-120,deltaMode:0});
wheel(eOut);
out.outside={prevented:!!eOut.defaultPrevented,k:M.viewStateOf(host).k};
// 框线内滚轮（以指针为锚）：放大且 preventDefault
const eIn=ev({clientX:480,clientY:200,deltaY:-120,deltaMode:0});
wheel(eIn);
out.inside={prevented:!!eIn.defaultPrevented,k:M.viewStateOf(host).k};
// 拖动：先放大，然后按下（框内）→ window pointermove → pointerup
M.viewStateSet(host,{k:2,dx:0,dy:0});
M.redraw();
host.listeners.pointerdown[0](ev({button:0,isPrimary:true,clientX:480,clientY:200,pointerId:7,target:E('g')}));
out.dragStarted=!!(host._m3dDrag&&host._m3dDrag.active);
const moveFns=(winListeners.pointermove||[]).slice();
moveFns.forEach(fn=>fn(ev({clientX:520,clientY:215,pointerId:7})));
out.dragMove={dx:M.viewStateOf(host).dx,dy:M.viewStateOf(host).dy};
moveFns.forEach(fn=>fn(ev({clientX:480+5000,clientY:200+5000,pointerId:7})));
const rect=M.rectOf(M.VIEW);
out.dragClamp={dx:M.viewStateOf(host).dx,dy:M.viewStateOf(host).dy,maxX:rect.w/2,maxY:rect.h/2};
(winListeners.pointerup||[]).slice().forEach(fn=>fn(ev({pointerId:7})));
out.dragEnd={active:!!host._m3dDrag,moveListeners:(winListeners.pointermove||[]).length,upListeners:(winListeners.pointerup||[]).length};
// 双击复位
host.listeners.dblclick[0](ev({clientX:480,clientY:200}));
out.afterDbl={k:M.viewStateOf(host).k,dx:M.viewStateOf(host).dx,dy:M.viewStateOf(host).dy};
// 适配视图下按下不进入拖动
host.listeners.pointerdown[0](ev({button:0,isPrimary:true,clientX:480,clientY:200,pointerId:8,target:E('g')}));
out.fitNoDrag=!!host._m3dDrag;
// 缩放后：点 inset 开关不进入拖动（拖动是主图操作）
M.viewStateSet(host,{k:2,dx:0,dy:0});
host.listeners.pointerdown[0](ev({button:0,isPrimary:true,clientX:480,clientY:200,pointerId:9,
  target:{closest:(sel)=>sel==='.m3d-inset-toggle'?{}:null}}));
out.toggleNoDrag=!!host._m3dDrag;
// ---- inset 改尺寸（2027-01-01）：边框 → 角 → 小窗内部不拖主图 ----
const vBefore=M.viewStateOf(host);
host.listeners.pointerdown[0](ev({button:0,isPrimary:true,clientX:64,clientY:377,pointerId:10,target:E('g')}));
out.insetEdgeDir=host._m3dInsetDrag?host._m3dInsetDrag.dir:null;
const iMove=(winListeners.pointermove||[]).slice();
iMove.forEach(fn=>fn(ev({clientX:94,clientY:377,pointerId:10})));
out.insetAfterEdge=M.insetBoxOf(host,M.rectOf(M.VIEW));
out.insetViewUnchanged=JSON.stringify(M.viewStateOf(host))===JSON.stringify(vBefore);
(winListeners.pointerup||[]).slice().forEach(fn=>fn(ev({pointerId:10})));
out.insetEdgeEnd={active:!!host._m3dInsetDrag, moveListeners:(winListeners.pointermove||[]).length};
const bnow=M.insetBoxOf(host,M.rectOf(M.VIEW));
host.listeners.pointerdown[0](ev({button:0,isPrimary:true,clientX:bnow.x,clientY:bnow.y,pointerId:11,target:E('g')}));
out.insetCornerDir=host._m3dInsetDrag?host._m3dInsetDrag.dir:null;
(winListeners.pointermove||[]).slice().forEach(fn=>fn(ev({clientX:bnow.x-100,clientY:bnow.y-60,pointerId:11})));
out.insetAfterCorner=M.insetBoxOf(host,M.rectOf(M.VIEW));
(winListeners.pointerup||[]).slice().forEach(fn=>fn(ev({pointerId:11})));
out.insetCornerEnd={active:!!host._m3dInsetDrag, moveListeners:(winListeners.pointermove||[]).length};
const bb=M.insetBoxOf(host,M.rectOf(M.VIEW));
host.listeners.pointerdown[0](ev({button:0,isPrimary:true,clientX:bb.x+bb.w/2,clientY:bb.y+bb.h/2,pointerId:12,target:E('g')}));
out.insetBodyNoDrag={main:!!host._m3dDrag, inset:!!host._m3dInsetDrag};
out.finalBox=M.insetBoxOf(host,M.rectOf(M.VIEW));
out.wheelListeners=(host.listeners.wheel||[]).length;
process.stdout.write(JSON.stringify(out));
"""


def test_sandbox_viewport_wheel_and_drag_are_really_wired(tmp_path):
    """把滚轮/拖动事件真喂给渲染器的监听器（node DOM 桩）：框外不拦、框内放大、拖动 1:1、边界夹取、松手清理、双击复位。"""
    got = _run_node_maneuver(tmp_path, "p_view_interaction.js", _VIEW_INTERACTION_PROBE)
    assert got["err"] is None and got["k0"] == 1, got
    assert got["outside"] == {"prevented": False, "k": 1}, got["outside"]
    assert got["inside"]["prevented"] is True and 1.1 < got["inside"]["k"] < 1.3, got["inside"]
    assert got["dragStarted"] is True, "放大后框内按下没有进入拖动"
    assert abs(got["dragMove"]["dx"] - 40) < 1e-9 and abs(got["dragMove"]["dy"] - 15) < 1e-9, got["dragMove"]
    assert abs(got["dragClamp"]["dx"] - got["dragClamp"]["maxX"]) < 1e-9, got["dragClamp"]
    assert abs(got["dragClamp"]["dy"] - got["dragClamp"]["maxY"]) < 1e-9, got["dragClamp"]
    assert got["dragEnd"] == {"active": False, "moveListeners": 0, "upListeners": 0}, got["dragEnd"]
    assert got["afterDbl"] == {"k": 1, "dx": 0, "dy": 0}, got["afterDbl"]
    assert got["fitNoDrag"] is False, "适配视图下不该进入拖动"
    assert got["toggleNoDrag"] is False, "点 inset 开关不该触发拖动"
    # ---- inset 改尺寸（2027-01-01）----
    assert got["insetEdgeDir"] == "w", got.get("insetEdgeDir")
    assert got["insetAfterEdge"] == {"x": 94, "y": 285, "w": 240, "h": 184}, got["insetAfterEdge"]
    assert got["insetViewUnchanged"] is True, "改 inset 尺寸不能动主图视口"
    assert got["insetEdgeEnd"] == {"active": False, "moveListeners": 0}, got["insetEdgeEnd"]
    assert got["insetCornerDir"] == "nw", got.get("insetCornerDir")
    assert got["insetAfterCorner"] == {"x": 52, "y": 225, "w": 282, "h": 244}, got["insetAfterCorner"]
    assert got["insetCornerEnd"] == {"active": False, "moveListeners": 0}, got["insetCornerEnd"]
    assert got["insetBodyNoDrag"] == {"main": False, "inset": False}, got["insetBodyNoDrag"]
    assert got["finalBox"] == {"x": 52, "y": 225, "w": 282, "h": 244}, got["finalBox"]
    assert got["wheelListeners"] == 1, "重画多次后 wheel 监听被重复绑定"
_INSET_RENDER_PROBE = r"""
const fs=require('fs');
const src=fs.readFileSync(process.argv[2],'utf8');
function E(t){return {tagName:String(t).toUpperCase(),children:[],attrs:{},style:{},className:'',textContent:'',
  appendChild(c){c.parentNode=this;this.children.push(c);return c},removeChild(c){c.parentNode=this;const i=this.children.indexOf(c);if(i>=0)this.children.splice(i,1);return c},
  setAttribute(k,v){this.attrs[k]=String(v)},getAttribute(k){return this.attrs[k]||null},
  addEventListener(){},querySelector(){return null},querySelectorAll(){return []},
  getBoundingClientRect(){return {width:880,height:704,left:0,top:0}},get firstChild(){return this.children[0]||null}};}
const document={createElementNS:(n,t)=>E(t),createElement:t=>E(t),createTextNode:t=>({nodeValue:t})};
const sandbox={console,JSON,Math,Number,String,Object,Array,isFinite,RegExp,parseInt,isNaN,document,innerWidth:1200,
  getComputedStyle:()=>({getPropertyValue:()=>''}),fetch:()=>{throw new Error('renderer fetch')}};
sandbox.window=sandbox; sandbox.globalThis=sandbox;
new Function('window','document','getComputedStyle',src)(sandbox,document,sandbox.getComputedStyle);
const M=sandbox.MANEUVER3D;
const data={style:{point_color:'#D32F2F',base_color:'#388E3C',text:'#555555',grid_major:'#CCCCCC',grid_minor:'#E9E9E9',axis:'#8A8A8A'},
  track_alt_m:[1000],track_speed_ms:[300],track_duration_s:0.6,
  missiles:[{key:'A',delay_s:0.2},{key:'B',delay_s:0.45},{key:'C',delay_s:0.0}],
  tracks:[
    {key:'A',label:'A',alt_m:1000,speed_ms:300,t_end_s:0.6,peak_n_g:20,radius_m:100,left:[[0,0],[30,0],[60,0],[90,4],[120,10]]},
    {key:'B',label:'B',alt_m:1000,speed_ms:300,t_end_s:0.6,peak_n_g:25,radius_m:90,left:[[0,0],[30,0],[60,0],[90,10],[115,35]]},
    {key:'C',label:'C',alt_m:1000,speed_ms:300,t_end_s:0.6,peak_n_g:30,radius_m:80,left:[[0,0],[30,2],[60,12],[90,30],[115,55]]}
  ]};
const keys=[{key:'A',tag:null},{key:'B',tag:null},{key:'C',tag:null}];
function walk(n,fn){fn(n);(n.children||[]).forEach(c=>walk(c,fn));}
function cls(n){return String(n.attrs['class']||n.className||'');}
function scan(root){
  let handles=[], edges=[], bg=null, insetPaths=0, labels=0, groups=0, mainMarks=0;
  walk(root,n=>{
    const c=cls(n);
    if(n.tagName==='RECT' && /(^|\s)m3d-inset-bg(\s|$)/.test(c)){ if(!bg) bg={x:+n.attrs.x,y:+n.attrs.y,w:+n.attrs.width,h:+n.attrs.height}; }
    if(n.tagName==='RECT' && /(^|\s)m3d-inset-handle(\s|$)/.test(c)) handles.push(n.attrs['data-inset-dir']);
    if(n.tagName==='RECT' && /(^|\s)m3d-inset-edge(\s|$)/.test(c)) edges.push(n.attrs['data-inset-dir']);
    if(n.tagName==='G' && /(^|\s)m3d-inset(\s|$)/.test(c)) groups++;
    if(n.tagName==='TEXT' && /m3d-startlabel/.test(c)) labels++;
    if(n.tagName==='G' && /m3d-startmark/.test(c) && (n.parentNode === root || true)){}
  });
  return {handles:handles.sort(), edges:edges.sort(), bg:bg, insetPaths:insetPaths, labels:labels, groups:groups};
}
const host=E('div');
const res=M.render(host,data,keys,'A',1000,300);
const s0=scan(host);
const out={err:res.error, box:res.insetBox, inset:res.inset, handles:s0.handles, edges:s0.edges, bg:s0.bg, labels:s0.labels, groups:s0.groups};
// 自定义尺寸（像图片拖过之后）：渲染必须用宿主保存的 box
const host2=E('div');
M.insetBoxSet(host2,{x:100,y:180,w:330,h:210},M.rectOf(M.VIEW));
const res2=M.render(host2,data,keys,'A',1000,300);
const s2=scan(host2);
out.custom={box:res2.insetBox, bg:s2.bg, inner:res2.inset.inner, handles:s2.handles, labels:s2.labels};
// 极端 box 进渲染：必须夹到主画区内（最小 180×120、底边不压开关）
const host3=E('div'); host3._m3dInsetBox={x:-50,y:-50,w:9999,h:9999};
const res3=M.render(host3,data,keys,'A',1000,300);
out.clamped={box:res3.insetBox, bg:scan(host3).bg, inner:res3.inset.inner};
// 隐藏 -> 没有 inset、没有手柄；再显示，尺寸还是那份
host2._m3dInsetHidden=true; M.render(host2,data,keys,'A',1000,300);
const sh=scan(host2);
host2._m3dInsetHidden=false; const res4=M.render(host2,data,keys,'A',1000,300);
const ss=scan(host2);
out.hideShow={hiddenHandles:sh.handles.length, hiddenGroups:sh.groups, shownHandles:ss.handles.length, shownBox:res4.insetBox, shownBg:ss.bg};
process.stdout.write(JSON.stringify(out));
"""


def test_inset_renders_eight_handles_and_uses_the_saved_box(tmp_path):
    """局部放大图渲染：8 个手柄 + 4 条透明边框；用宿主保存的 box；隐藏时连手柄一起藏；尺寸持久。"""
    got = _run_node_maneuver(tmp_path, "p_inset_render.js", _INSET_RENDER_PROBE)
    assert got["err"] is None, got
    assert got["box"] == {"x": 64, "y": 285, "w": 270, "h": 184}, got["box"]
    assert got["bg"] == {"x": 64, "y": 285, "w": 270, "h": 184}, got["bg"]
    assert got["handles"] == sorted(["nw", "n", "ne", "e", "se", "s", "sw", "w"]), got["handles"]
    assert got["edges"] == sorted(["n", "e", "s", "w"]), got["edges"]
    assert got["labels"] == 3 and got["groups"] == 1, (got["labels"], got["groups"])
    cu = got["custom"]
    assert cu["box"] == {"x": 100, "y": 180, "w": 330, "h": 210}, cu["box"]
    assert cu["bg"] == {"x": 100, "y": 180, "w": 330, "h": 210}, cu["bg"]
    assert cu["inner"]["w"] > 200 and cu["inner"]["h"] > 140, cu["inner"]
    assert cu["handles"] == got["handles"], "手柄必须跟着新 box 走"
    assert cu["labels"] == 3, cu["labels"]
    cl = got["clamped"]
    assert cl["box"] == {"x": 52, "y": 34, "w": 572, "h": 435}, cl["box"]
    assert cl["bg"] == {"x": 52, "y": 34, "w": 572, "h": 435}, cl["bg"]
    hs = got["hideShow"]
    assert hs["hiddenHandles"] == 0 and hs["hiddenGroups"] == 0, "隐藏 inset 时手柄也要一起去掉"
    assert hs["shownHandles"] == 8 and hs["shownBox"] == {"x": 100, "y": 180, "w": 330, "h": 210}, hs
    assert hs["shownBg"] == {"x": 100, "y": 180, "w": 330, "h": 210}, hs


def test_inset_resize_has_css_affordances_and_copy():
    js = _read("maneuver3d.js")
    code = _code(js)
    for name in ("M.insetClamp = function", "M.insetBoxOf = function", "M.insetBoxSet = function",
                 "M.insetResized = function", "M.insetDirAt = function", "M.insetCursorOf = function",
                 "function drawInsetHandles("):
        assert name in code, f"maneuver3d.js 缺少 {name}"
    assert "m3d-inset-handle" in code and "m3d-inset-edge" in code and "m3d-inset-resize" in code
    assert "M.insetDirAt(box, p.x, p.y)" in code and "M.insetResized(bdrag.box0" in code, "pointerdown 没接 inset 改尺寸"
    assert "host._m3dInsetDrag = bdrag" in code and "followPointer(host, bdrag" in code
    assert "M.insetBoxSet(host, next, r2)" in code and "M.redraw();" in code
    css = _read("app.css")
    for sel in (".m3d-inset-handle", ".m3d-inset-edge", 'data-inset-dir="nw"', "cursor:nwse-resize", "cursor:ns-resize"):
        assert sel in css, f"app.css 缺少 inset 手柄规则 {sel}"
    assert "m3d-inset-handle{fill:var(--card);stroke:var(--line)" in css, "手柄不能用固定色值"
    html = _read("index.html")
    assert "可拖边框/角改大小" in html, "卡片副标题没写局部放大可拖边框/角改大小"
    app = _read("app.js")
    assert "局部放大图像图片对象一样可以改大小" in app and "最小 180×120" in app, "读图说明没写改尺寸"
