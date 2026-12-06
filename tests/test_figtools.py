# -*- coding: utf-8 -*-
"""图面导出按钮（每张对比图右上角的「复制」「导出」）的判据。

用户 2026-12-04 口径：**每张对比图的右上角**两个**半透明小按钮**，用来**复制图片**与**导出文件**；
范围 = 图1、图2、图3 与**机动性能三块**（man1/man2/man3），**飞行轨迹沙盒不含**，
并补一句「机动性的沙盒本质是图也提供」—— 所以 man3 那张「最大过载转弯轨迹」要挂，
而 `#sandbox`（三维轨迹回放）是**算出来的**、不是画出来的图，不挂。

判据分四层，每层都配一条**反证**（不演练的闸门等于没有闸门）：

| 层 | 钉住什么 | 为什么 |
| --- | --- | --- |
| 范围 | `FIGTOOLS` 恰六项（图1/图2/图3/man1/man2/man3），`#sandboxbox` **必须不在** | 用户点名"不含沙盒"；多挂一个 = 让步进 |
| 挂载 | 六个宿主 id 都在 `index.html` 里；`figToolsBoot()` 在 `pageBoot()` 内被调用 | 挂不上的按钮是死代码 |
| 像素 | 3D 必须 `preserveDrawingBuffer: true`；SVG 必须把样式表内联；3D 必须合成标签层 | 三条都是"静默出白图/丢样式"的坑 |
| 纪律 | 导出块**零第三方、零网络、零硬编码域名**；过 `sitebuild.check_app_asset` 闸门 | 静态站是 GitHub Pages 子路径，且本项目一贯零 CDN |

⚠ 前端行为在这里跑不起来（无浏览器、无 node 的 DOM）：这里只钉**契约名与形状**，
真正的复制/下载必须用真浏览器验一次（见 `docs/WEBUI.md` 的同款提醒）。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from missile_sim import sitebuild  # noqa: E402

PAGE = ROOT / "src" / "missile_sim" / "webui_static"
HTML = PAGE / "index.html"
CSS = PAGE / "app.css"
JS = PAGE / "app.js"
FIG3 = PAGE / "fig3.js"

#: 用户点名的六张图（顺序即 `FIGTOOLS` 的顺序，也是按钮挂载的顺序）。
HOSTS = ("#fig1box", "#fig2box", "#fig3box", "#man1box", "#man2box", "#man3box")
#: 导出块的起止标记：注释分隔行 → `function pageBoot()` 之前。
BLOCK_RE = re.compile(r"//\s*-{10,}\s*图面导出.*?(?=\nfunction pageBoot\s*\()", re.S)


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _block(js: str | None = None) -> str:
    """取出「图面导出」那一整块源码（导出功能全部住在这里，便于整套断言）。"""
    text = _read(JS) if js is None else js
    m = BLOCK_RE.search(text)
    assert m, "app.js 里找不到「图面导出」那一块（分隔注释被改名/删了？）"
    return m.group(0)


def _boxes(block: str) -> list:
    return re.findall(r'\{ box: "(#[A-Za-z0-9_.\-]+)"', block)


# ------------------------------------------------------------------ ① 范围

def test_scope_is_the_six_figures_and_never_the_sandbox():
    """挂哪六张、以及**沙盒为什么不挂**。

    沙盒 `#sandbox` 是「跑一次求解器 → 回放三维轨迹」，它的图是**算出来的**：
    静态站上整块被 `sitebuild` 的 `page_drop` 摘掉，本地版里也要先有任务才有像素。
    而用户要的「机动性的沙盒」是 man3 那张**最大过载转弯轨迹**（`maneuver.json` 里现成的），
    它在页面里是一张真图 ⇒ 挂 man3、不挂 sandbox。
    """
    block = _block()
    got = _boxes(block)
    assert got == list(HOSTS), f"FIGTOOLS 的宿主应恰为 {HOSTS}，实际 {got}"
    assert "#sandboxbox" not in block, "导出块里出现了 #sandboxbox：用户口径是「仅限对比图，不含沙盒」"
    # 三个 upload 文件名要唯一，否则连点两张图会互相覆盖
    files = re.findall(r'file: "([^"]+)"', block)
    assert len(files) == 6 and len(set(files)) == 6, f"导出文件名应 6 个且唯一，实际 {files}"
    assert all(f.endswith(".png") for f in files), f"导出必须是 PNG（剪贴板只吃 image/png）：{files}"
    kinds = re.findall(r'kind:\s*"([^"]+)"', block)
    assert sorted(set(kinds)) == ["3d", "svg"], f"kind 只有 svg / 3d 两种，实际 {set(kinds)}"
    assert kinds.count("3d") == 1, "三维图只该有一张（图3）"


def test_scope_has_teeth():
    """反证：把沙盒塞进 `FIGTOOLS` ⇒ 上面那条必须红（判据不是空的）。"""
    block = _block()
    dirty = block.replace('{ box: "#man3box"' , '{ box: "#sandboxbox"' , 1)
    assert _boxes(dirty) != list(HOSTS), "把 man3 换成沙盒后宿主列表居然没变：判据没有牙"


# ---------------------------------------------------------------- ② 挂载

def test_every_host_exists_and_the_boot_is_wired():
    """六个宿主都在页面里，并且 `figToolsBoot()` 真的被 `pageBoot()` 调用。"""
    html = _read(HTML)
    for h in HOSTS:
        assert f'id="{h[1:]}"' in html, f"index.html 里没有宿主 {h}（按钮无处可挂）"
    # 沙盒卡片仍在页面里（只是不挂按钮）—— 免得以后有人"顺手"把它和按钮一起删了
    assert 'id="sandboxbox"' in html, "沙盒宿主不该被删：它只是不挂导出按钮"
    js = _read(JS)
    tail = js[js.index("function pageBoot("):]
    assert "figToolsBoot();" in tail, "pageBoot() 里没有调用 figToolsBoot()：按钮永远不会出现"
    assert tail.index("figToolsBoot();") > tail.index("manRender();"), \
        "figToolsBoot() 必须排在渲染之后（渲染会重建卡片内部节点）"


def test_boot_is_idempotent_guarded():
    """重复调用不许叠出两排按钮（`manRender()` 之后可能再来一次）。"""
    block = _block()
    assert 'box.querySelector(".figtools")' in block, "缺少「已经挂过就跳过」的判断"


# ---------------------------------------------------------------- ③ 像素

def _webgl_problems(src: str) -> list:
    """3D 导出必须留着绘制缓冲；否则 `drawImage` / `toBlob` 拿到一片空白。"""
    out = []
    for m in re.finditer(r"getContext\(\s*['\"]webgl2?['\"]\s*(?:,\s*\{[^}]*\})?\s*\)", src):
        if not re.search(r"preserveDrawingBuffer\s*:\s*true", m.group(0)):
            out.append(f"WebGL 上下文没开 preserveDrawingBuffer: {m.group(0)[:60]}")
    if not out and "webgl2" not in src and "webgl" not in src:
        out.append("fig3.js 里找不到 WebGL 上下文：三维图根本没画？")
    return out


def test_webgl_keeps_the_drawing_buffer():
    assert _webgl_problems(_read(FIG3)) == [], \
        "WebGL 画布必须 preserveDrawingBuffer: true，否则导出的 PNG 是空白"


def test_webgl_checker_has_teeth():
    dirty = _read(FIG3).replace("preserveDrawingBuffer: true", "preserveDrawingBuffer: false")
    assert _webgl_problems(dirty), "把 preserveDrawingBuffer 改成 false 居然没被抓到：判据没有牙"


def test_svg_export_inlines_the_stylesheet():
    """SVG 丢进 `<img>` 就是独立文档，外部 `<link>` 的 CSS 不会跟过去 ⇒ 必须内联。"""
    block = _block()
    assert "function figCssText(" in block, "缺少 figCssText()：导出的 SVG 会丢掉全部类名样式"
    assert "document.styleSheets" in block, "figCssText() 应当读 document.styleSheets"
    svg_fn = block[block.index("function figSvgToCanvas("):]
    assert "figCssText()" in svg_fn, "figSvgToCanvas() 没有把样式表内联进去"
    assert "XMLSerializer" in svg_fn, "SVG 必须经 XMLSerializer 序列化（outerHTML 不带命名空间）"
    assert "fillRect(0, 0" in svg_fn, "PNG 必须先铺卡片底色：透明底贴进深色文档会糊成一片"


def test_3d_export_composites_the_label_layer():
    """三维图的弹名/刻度是画布**上面**的 span，不在像素里 —— 只截 canvas 会丢一半信息。"""
    block = _block()
    fn = block[block.index("function figComposite3d("):]
    fn = fn[:fn.index("function figMakeBlob(")]
    assert ".fig3-labels" in fn, "合成时没找标签层"
    assert "getComputedStyle" in fn, "标签的字号/颜色要从计算样式读，不许在导出里另发明配色"
    assert "fillText" in fn, "标签没有被画到合成画布上"
    assert "cv.width / " in fn or "cv.clientWidth" in fn, \
        "标签坐标要按 CSS 像素 → 设备像素缩放（否则高清屏上全挤在左上角）"


# ---------------------------------------------------------------- ④ 纪律

def test_export_block_is_pure_client_side():
    """零第三方库、零网络请求、零硬编码域名（静态站是子路径 + 本项目一贯零 CDN）。"""
    block = _block()
    for bad in ("fetch(", "XMLHttpRequest", "html2canvas", "dom-to-image", "cdn.",
                "http://", "https://"):
        assert bad not in block, f"导出块里出现 {bad!r}：必须是纯本地实现"
    assert "ClipboardItem" in block and "navigator.clipboard" in block, "复制走的是剪贴板 API"
    assert "createObjectURL" in block and "download" in block, "导出走的是 createObjectURL + <a download>"
    assert "revokeObjectURL" in block, "不回收 blob URL 会一直占内存"


def test_export_block_passes_the_static_gate():
    """过 `sitebuild` 的发布闸门（`/api/`、`/static/`、未冻结占位符一律不许出现）。"""
    for name, path in (("app.js", JS), ("app.css", CSS), ("fig3.js", FIG3)):
        problems = sitebuild.check_app_asset(name, _read(path))
        assert problems == [], f"{name} 过不了静态站闸门：{problems}"


def test_buttons_sit_top_right_and_are_translucent():
    """样式层：右上角、半透明、悬停变清晰。"""
    css = _read(CSS)
    m = re.search(r"\.figtools\{([^}]*)\}", css)
    assert m, "app.css 里没有 .figtools 规则"
    rule = m.group(1)
    assert "position:absolute" in rule, "按钮条必须绝对定位（挂在图卡片右上角）"
    for side in ("right:", "top:"):
        assert side in rule, f".figtools 缺少 {side}（位置不是右上角）"
    assert re.search(r"\bopacity\s*:\s*0?\.\d+", rule), \
        f".figtools 必须是半透明（opacity < 1），实际规则：{rule}"
    assert ".figbox{position:relative}" in css.replace(" ", ""), \
        ".figbox 必须是 position:relative，否则绝对定位的按钮会飘到页面角落"
    assert ".figbox:hover .figtools" in css, "缺少悬停变清晰的规则"


def test_style_checker_has_teeth():
    """反证：去掉半透明 ⇒ 上面那条必须红。"""
    css = _read(CSS)
    dirty = re.sub(r"(\n\.figtools\{[^}]*?)opacity\s*:\s*0?\.\d+", r"\1opacity:1", css, count=1)
    m = re.search(r"\.figtools\{([^}]*)\}", dirty)
    assert m and not re.search(r"\bopacity\s*:\s*0?\.\d+", m.group(1)), \
        "把透明度改成 1 之后判据仍然通过：判据没有牙"



def test_export_styles_are_not_in_the_backend_region():
    """导出按钮的样式**必须活在 `#region-backend` 之外**（纯静态站也要它）。

    2026-12-04 实况事故：第一版把 `.figtools` 写在 `#region-backend-begin/end` 之间，
    `lite` 构建整段剥掉 ⇒ 线上 `app.css` 里一条都没有。页面照常 200、按钮照常在 DOM 里，
    只是**没有定位也没有透明度** —— 看起来像排版坏了，而所有"文件在不在"的验收都通过。
    """
    css = _read(CSS)
    begin = css.index("#region-backend-begin")
    end = css.index("#region-backend-end")
    inside = css[begin:end]
    outside = css[:begin] + css[end:]
    assert ".figtools" in outside, "`.figtools` 不在后端区段之外 —— lite 构建会把它剥掉"
    assert ".figtools" not in inside, "`.figtools` 还留在后端区段里（lite 档会连样式一起剥掉）"
    assert ".figbox{position:relative}" in outside.replace(" ", ""), \
        "`.figbox{position:relative}` 也必须在后端区段之外"


def test_lite_build_keeps_the_layout_css(tmp_path):
    """真构建一次，验证 `lite` 的 `app.css` **保住了版式**、只剥掉后端条。

    2026-12-04 实况：`#region-backend-begin/end` 当时画在第 253~403 行，把**整段界面改版**
    （顶栏 / 品牌 / 卡片 / `.figbox` / `.figtools` …）都圈了进去。`lite` 一剥，线上 CSS 只剩
    `:root` 和骨架 —— 截图里品牌方块与图例被放大成几个黑疙瘩。所有"文件在不在 / 字节一不一致"
    的验收全绿，因为坏的是**内容**。这条判据从构建产物那一侧钉住它。
    """
    root = Path(tmp_path) / "app"
    sitebuild.build_static_app(root, source_url=None)
    css = (root / "app.css").read_text(encoding="utf-8")
    for keep in (".topbar", ".brandmark", ".cardhead", ".figbox", ".figtools", ".sitefoot", "@media"):
        assert keep in css, f"lite 构建后的 app.css 里没有 {keep}：版式被 `#region-backend` 整段吃掉了"
    for gone in (".backend-bar", ".backend-modes", ".iso-line"):
        assert gone not in css, f"lite 构建后的 app.css 里还留着 {gone}（后端专属样式没被剥掉）"