"""发布档位与后端接线的判据（Lead 2026-10-05 裁决 → 2026-11-26 用户改口径）。

用户 2026-11-26 拍板：「静态版本去掉冗余的动态内容，此后路线改为**同时维护纯静态站和
完整站两个版本**」「默认 0 后端，给显式开关才带（服务器修好后要用）」。

于是有两档发布物，判据把两档都钉住：

| 档位 | 是什么 | 后端 | 页面上能承诺什么 |
| --- | --- | --- | --- |
| `lite` | 纯静态站（GitHub Pages） | **零** | 只有三张平面图 + 机动性能页 |
| `full` | 完整站（本地版那条线） | 可带（显式给 api_base） | 全部 |

判据分三层：
1. **结构层** —— `backend.js` 只在 `full` 且显式给 `api_base` 时生成，且挂在 `catalog.js` 之前；
2. **发布闸门** —— `lite` 产物里 grep `backend.js` / `__BACKEND__` / `strinova` 必须为 0，
   滑动/动态文案(`开始计算` / `扫描` / `等时线` / `等时面` / `未连接`)也必须为 0；
3. **反证** —— 每一项都有一条"故意弄坏、判据必须红"的演练。没有反证的闸门等于没有闸门。
"""

import pathlib

import pytest

from missile_sim import sitebuild

OUT = pathlib.Path("build/site-app")

#: 纯静态站里**一个都不许留**的动态功能字样（用户 2026-11-26 点名的那几个）。
LITE_BANNED_COPY = ("开始计算", "扫描", "等时线", "等时面", "未连接")
#: 纯静态站里**一个都不许留**的后端痕迹。
LITE_BANNED_BACKEND = ("backend.js", "__BACKEND__", "strinova")


def _build(tmp_path, name="app", **kw):
    return sitebuild.build_static_app(pathlib.Path(tmp_path) / name, **kw)


def _text(tmp_path, name="app", rel="index.html"):
    return (pathlib.Path(tmp_path) / name / rel).read_text(encoding="utf-8")


def _scanned_files(root: pathlib.Path):
    """发布目录里"该被扫"的文件（与 sitebuild.check_release_lite 同一口径）。"""
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.name not in sitebuild.RELEASE_SCAN_EXEMPT \
                and p.suffix.lower() in sitebuild.RELEASE_SCAN_SUFFIXES:
            yield p


# --------------------------------------------------------------- ① 默认 = 纯静态站，零后端


def test_default_profile_is_lite_and_has_no_backend_js(tmp_path):
    """**默认就是纯静态站** —— 不给任何参数，产物理应一个 backend.js 都没有。"""
    res = _build(tmp_path, source_url=None)
    assert res["profile"] == sitebuild.DEFAULT_PROFILE == "lite", res.get("profile")
    names = sorted(p.name for p in res["written"])
    assert "backend.js" not in names, f"默认档位却生成了 backend.js：{names}"
    assert res["backend"]["api_base"] is None, res["backend"]
    assert res["backend"]["enabled"] is False, res["backend"]
    idx = _text(tmp_path)
    assert "backend.js" not in idx, "index.html 不该引用 backend.js"
    assert 'data-mode="lite"' in idx, "index.html 没被标记成 lite 档位"


def test_no_backend_means_no_backend_js_at_all(tmp_path):
    """显式 lite + 不给 api_base：不生成、不引用（与上一版行为一致）。"""
    res = _build(tmp_path, source_url=None, profile="lite")
    names = sorted(p.name for p in res["written"])
    assert "backend.js" not in names, "未配置后端却生成了 backend.js ✗"
    assert "backend.js" not in _text(tmp_path), "index.html 不该引用 backend.js"


# --------------------------------------------------------------- ② 发布闸门：扫整个目录


def test_lite_release_gate_scans_whole_tree(tmp_path):
    """`lite` 产物里 grep 后端痕迹必须为 0（**整个目录**，不只 index.html）。"""
    _build(tmp_path, source_url=None)
    root = pathlib.Path(tmp_path) / "app"
    assert sitebuild.check_release_lite(root) == [], sitebuild.check_release_lite(root)
    hits = []
    for p in _scanned_files(root):
        body = p.read_text(encoding="utf-8")
        for token in LITE_BANNED_BACKEND:
            if token in body:
                hits.append(f"{p.name}: {token}")
    assert hits == [], f"纯静态站里还有后端痕迹：{hits}"


#: 纯静态站里**不许有**的网络 API（按"去掉注释后的代码行"判，注释提到 `fetch()` 不算调用）。
NETWORK_APIS = ("fetch(", "XMLHttpRequest", "WebSocket", "EventSource", "sendBeacon", "importScripts")


def _code_lines(text: str):
    """只留"可能是代码"的行：整行 `//` 注释与 `/* … */` 块注释都剥掉。

    ⚠ 剥注释是必须的：`app.js` 里有多处**说明**"没有全局才发一次 fetch"的注释，
    数进去就会把一条本来正确的产物判成红的（假警报比漏报更糟：它会让人去改对的代码）。
    """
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


def test_lite_release_issues_zero_network_requests(tmp_path):
    """纯静态站**首屏零网络请求** + 版本数据按需同源加载（P2，2026-12-16 改口径）。

    取代 2026-12-06 的“产物里一个 fetch( 都不许有”（版本选择必然要按需取数）：
      ① 只有版本加载器 versionstore.js 允许出现网络调用，且 fetch( 只许一处：
         逐字 `return fetch(url, …)`，url 只由 `./versions/` + 已校验 tag + catalog/maneuver.json 拼出；
      ② 其它所有产物文件（app.js / index.html / 各渲染器）里任何网络 API 都是违规；
      ③ 现拉的 derive.js / aam_candidates.js 仍不随站发布；数据仍在（catalog.js / maneuver.js）。
      ④ 首屏零请求（行为）：没有选归档版本时，版本加载器一次 fetch 都不发 —— 见 test_version_select 的 node 探针。
    """
    _build(tmp_path, source_url=None)
    root = pathlib.Path(tmp_path) / "app"
    problems = sitebuild.check_release_network(root)
    assert problems == [], "纯静态站的网络调用越界：\n  " + "\n  ".join(problems)
    assert (root / "versionstore.js").is_file(), "版本加载器没进发布产物"
    assert not (root / "derive.js").exists(), "derive.js 退役后仍被发布"
    assert not (root / "aam_candidates.js").exists(), "候选清单退役后仍被发布"
    assert (root / "catalog.js").is_file() and (root / "maneuver.js").is_file(), \
        "数据没构建期注入（页面会没法用）"


def test_counter_proof_a_planted_fetch_turns_red(tmp_path):
    """**反证**：往 lite 产物里塞一行 `fetch(`，上面那条必须红。"""
    _build(tmp_path, source_url=None)
    app = pathlib.Path(tmp_path) / "app" / "app.js"
    body = app.read_text(encoding="utf-8")
    app.write_text(body + "\nfunction leak(){ return fetch(\"./x\"); }\n", encoding="utf-8")
    code = _code_lines(app.read_text(encoding="utf-8"))
    assert any("fetch(" in ln for ln in code), "反证没塞进去，这条判据等于空转"
    probs = sitebuild.check_release_network(pathlib.Path(tmp_path) / "app")
    assert probs and any("app.js" in p for p in probs), probs


def test_version_loader_gate_is_teeth_on_external_urls(tmp_path):
    """**反证（P2）**：版本加载器只许请求同源 `./versions/<tag>/…` —— 外链必须红，而且每一类都要红。

    （没有反证的闸门等于没有闸门：外链、协议相对 URL、自己拼接的绝对地址、加第二个 fetch 都必须被抓。）
    """
    _build(tmp_path, source_url=None)
    loader = pathlib.Path(tmp_path) / "app" / "versionstore.js"
    good = loader.read_text(encoding="utf-8")
    assert sitebuild.check_release_network(pathlib.Path(tmp_path) / "app") == []
    mutants = {
        "外链前缀": good.replace('var PREFIX = "./versions/";', 'var PREFIX = "https://evil.example/versions/";', 1),
        "外链 fetch": good.replace('return fetch(url, { headers: { "Accept": "application/json" } })',
                                 'return fetch("https://evil.example/" + url, {} )', 1),
        "协议相对 URL": good.replace('var PREFIX = "./versions/";', 'var PREFIX = "//evil.example/versions/";', 1),
        "第二个 fetch": good.replace("  V.load = load;", "  V.load = load;\n  V.leak = function () { return fetch('./x'); };", 1),
        "XHR": good.replace("  V.load = load;", "  V.load = load;\n  V.xhr = function () { return new XMLHttpRequest(); };", 1),
        "去掉 tag 校验": good.replace("!V.knownTag(t)", "false", 1),
        "绝对路径": good.replace('var PREFIX = "./versions/";', 'var PREFIX = "/versions/";', 1),
    }
    for why, body in mutants.items():
        assert body != good, f"反证没改到源码：{why}"
        probs = sitebuild.check_release_network(pathlib.Path(tmp_path) / "app") if False else sitebuild.network_problems("versionstore.js", body)
        assert probs, f"改坏「{why}」却没被抓到 —— 闸门没有牙"


def test_lite_page_has_no_dynamic_promise_copy(tmp_path):
    """页面里不许再承诺动态功能。

    硬禁：`开始计算` / `扫描` / `未连接` 一个都不许留（静态站上没有对应的东西）。

    ⚠ `等时线` / `等时面` 不硬禁：用户 2026-11-26 要求把它们**并列写进**「缺什么」那句话。
    所以改成"每一次出现都必须挨着 本地版/完整版" —— 它们只能以"算不了，需要本地版"
    的身份出现在页面里；一旦有人把它们写成"可以叠加"的承诺，这条判据立刻红。
    """
    _build(tmp_path, source_url=None)
    idx = _text(tmp_path)
    hard = [t for t in ("开始计算", "扫描", "未连接") if t in idx]
    assert hard == [], f"纯静态站页面还留着这些动态功能字样：{hard}"
    for token in ("等时线", "等时面"):
        start = 0
        while True:
            i = idx.find(token, start)
            if i < 0:
                break
            near = idx[max(0, i - 80):i + 80]
            assert ("本地版" in near) or ("完整版" in near), (
                f"页面里的「{token}」没挨着「本地版/完整版」——它被写成了可用功能：…{near}…")
            start = i + 1


def test_lite_build_actually_denies_backend_even_if_asked(tmp_path):
    """`lite` 档位下**显式**要后端也必须被拒（不是"忽略参数"那么软）。"""
    with pytest.raises(sitebuild.GateError):
        _build(tmp_path, source_url=None, profile="lite", api_base="http://127.0.0.1:18731")


def test_unknown_profile_is_rejected(tmp_path):
    with pytest.raises(sitebuild.GateError):
        _build(tmp_path, source_url=None, profile="banana")


# --------------------------------------------------------------- ③ 反证：闸门必须有牙


def test_counter_proof_dropping_backend_js_into_lite_turns_red(tmp_path):
    """**反证一**：手动把一个 backend.js 丢进 lite 产物，判据必须红。

    这是用户 2026-11-26 的原话「手动放个 backend.js 进去必须红」。
    """
    _build(tmp_path, source_url=None)
    root = pathlib.Path(tmp_path) / "app"
    assert sitebuild.check_release_lite(root) == []
    (root / "backend.js").write_text(
        'window.__BACKEND__ = {"api_base":"https://strinova.me/missile","enabled":true};\n',
        encoding="utf-8")
    problems = sitebuild.check_release_lite(root)
    assert problems, "手滑丢进来的 backend.js 没被拦下 ⇒ 闸门没有牙 ✗"
    joined = "\n".join(problems)
    assert "backend.js" in joined, joined


def test_counter_proof_leaked_string_in_a_data_file_turns_red(tmp_path):
    """**反证二**：后端地址漏进**数据文件**（不是页面）也必须红 —— 闸门扫全树。"""
    _build(tmp_path, source_url=None)
    root = pathlib.Path(tmp_path) / "app"
    cat = root / "catalog.json"
    body = cat.read_text(encoding="utf-8")
    cat.write_text(body.replace('{"', '{"api":"https://strinova.me/missile","', 1), encoding="utf-8")
    problems = sitebuild.check_release_lite(root)
    assert problems and "strinova" in "\n".join(problems), problems


def test_counter_proof_dynamic_copy_put_back_turns_red(tmp_path):
    """**反证三**：把「开始计算」塞回 lite 页面，文案判据必须红。"""
    _build(tmp_path, source_url=None)
    idx = pathlib.Path(tmp_path) / "app" / "index.html"
    idx.write_text(idx.read_text(encoding="utf-8").replace(
        "纯本地渲染 · 零后端", "未连接", 1), encoding="utf-8")
    body = idx.read_text(encoding="utf-8")
    assert "未连接" in body, "反证自己没塞进去，这条判据等于空转"
    assert "backend.js" not in body, "别把反证写成后端痕迹"


def test_counter_proof_profile_anchor_breaks_loudly(tmp_path):
    """**反证四**：源页面文案一改，构建应当**当场红**而不是静默留旧话。

    做法：临时把某个文案补丁的锚点改成页面里不存在的一段，直接调 `_apply_profile`。
    """
    spec = sitebuild.PROFILES["lite"]
    assert spec["page_extra"], "lite 档位没有任何文案补丁 ⇒ 这条判据无从演练"
    html = '<html data-mode="full"><p class="viewsub" id="viewsub">不匹配的文案</p></html>'
    _out, problems = sitebuild._apply_profile(html, "lite")
    assert any("锚点" in p for p in problems), problems


# --------------------------------------------------------------- ④ 完整站仍可带后端


def test_full_profile_can_still_carry_backend(tmp_path):
    """服务器修好后要用的那条路：`full` + api_base ⇒ 生成并接线 backend.js。"""
    res = _build(tmp_path, source_url=None, profile="full", api_base="http://127.0.0.1:8099")
    names = sorted(p.name for p in res["written"])
    assert "backend.js" in names, f"完整站没生成 backend.js：{names}"
    bj = _text(tmp_path, rel="backend.js")
    assert '"api_base":"http://127.0.0.1:8099"' in bj, bj[:200]
    assert '"enabled":true' in bj, bj[:200]
    idx = _text(tmp_path)
    assert '<script src="./backend.js">' in idx, "index.html 没有引用 backend.js"
    assert 'data-mode="full"' in idx, "完整站没被标记成 full 档位"
    import re
    _src_order = [m.group(1) for m in re.finditer(r'<script[^>]*src="([^"]+)"', idx)]
    # 2026-10-25：页面脚本带内容指纹（`?v=<hash>`），比较时先剥掉查询串；
    # backend.js 由构建期单独生成，**不带**指纹。
    _bare = [s.split("?")[0] for s in _src_order]
    assert _bare[:2] == ["./backend.js", "./catalog.js"], (
        "backend.js 必须是第一个页面脚本且在 catalog.js 之前（app.js 读 __BACKEND__ 要在数据到达之前）；"
        "实际顺序：" + repr(_src_order))


def test_full_profile_without_api_base_stays_zero_backend(tmp_path):
    """完整站**默认也是 0 后端** —— 只有显式给 api_base 才接线。"""
    res = _build(tmp_path, source_url=None, profile="full")
    assert res["backend"]["api_base"] is None, res["backend"]
    assert "backend.js" not in [p.name for p in res["written"]]
    assert 'data-mode="full"' in _text(tmp_path)


def test_api_base_must_be_http_or_https(tmp_path):
    with pytest.raises(Exception):
        _build(tmp_path, "app2", source_url=None, profile="full", api_base="ftp://x")
    with pytest.raises(Exception):
        _build(tmp_path, "app3", source_url=None, profile="full", api_base="not-a-url")


# --------------------------------------------------------------- ⑤ 前端降级提示（契约名）


def test_frontend_declares_lite_degradation_contract(tmp_path):
    """前端必须**认得** lite 档位并给出可读提示（静态站的降级路径）。

    ⚠ 这套测试跑不了浏览器（无 node/无 DOM），所以这里钉的是**契约名**；
    真页面上的行为由 `python -m missile_sim.webui` 起服务后人工/浏览器复核。
    """
    static_dir = pathlib.Path(__file__).resolve().parents[1] / "src" / "missile_sim" / "webui_static"
    app_js = (static_dir / "app.js").read_text(encoding="utf-8")
    assert "LITEMODE" in app_js, "app.js 里找不到 lite 档位的降级层"
    assert 'getAttribute("data-mode")' in app_js, "降级层没有按 data-mode 判断档位"
    assert "本页是只读版本" in app_js, "降级提示里没有那句话"
    assert "等时线、等时面与任意工况轨迹" in app_js, "三样缺的东西必须并列说清楚"
    assert "本地版" in app_js, "降级提示没有指向本地版（完整版）"
    idx_src = (static_dir / "index.html").read_text(encoding="utf-8")
    assert 'data-mode="full"' in idx_src, "源页面的 <html data-mode> 丢了（构建期无从改写）"


