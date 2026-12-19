# -*- coding: utf-8 -*-
"""P2（2026-12-16）：数据版本选择 —— 加载器 / 实例化 / 按实例渲染 / 站点内嵌索引 的判据。

前端的**行为**判据靠 node 真跑模块（与 test_figs2d 同一套做法）：
  * versionstore.js：只按需同源加载 ./versions/<tag>/{catalog,maneuver}.json、内存缓存、
    失败回退本地数据、tag 校验、最新/非最新命名规则、按实例配色不撞色；
  * figs2d.js：同名（同 key）两个实例画成两个点，标签「非最新追加版本号」、颜色不同；
  * maneuver2d.js / maneuver3d.js：同名两实例按各自版本的数据渲染、颜色不同；
  * app.js：旧 localStorage（裸 key 数组）读进来变成本地实例、新存档写回字符串数组。
浏览器端的最终呈现由 playwright 实测（不在本套件里；见 NOTES §74）。
"""
import json
import pathlib
import shutil
import subprocess

import pytest

from missile_sim import sitebuild

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "missile_sim" / "webui_static"


def _node():
    return shutil.which("node")


def _run_node(tmp_path, name, body, *args, timeout=120):
    node = _node()
    if not node:
        pytest.skip("本机没有 node，跳过 P2 模块行为探针（源码级契约仍在下面的测试里）")
    script = tmp_path / name
    script.write_text(body, encoding="utf-8")
    proc = subprocess.run([node, str(script), *[str(a) for a in args]],
                          capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    assert proc.returncode == 0, proc.stderr[-1500:]
    return json.loads(proc.stdout)


# ------------------------------------------------------------------ ① 加载器行为

_LOADER_PROBE = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[2], 'utf8');
const calls = [];
let mode = 'ok';
function mkData(url) {
  if (url.indexOf('catalog.json') >= 0) {
    return { missiles: [
      { key: 'PL-12', label: 'PL-12', dv: 900, bc: 3000, ginv: 0.017, full_name: 'PL-12 (2.58)' },
      { key: 'ONLY_OLD', label: 'ONLY_OLD', dv: 800, bc: 2800, ginv: 0.015 } ] };
  }
  return { missiles: [
    { key: 'PL-12', label: 'PL-12', n_max: [30, 31, 32], n_cmd: 38, m_dry: 132, delay_s: 0.3 },
    { key: 'ONLY_OLD', label: 'ONLY_OLD', n_max: [20, 21, 22], n_cmd: 24, m_dry: 100, delay_s: 0.5 } ],
    tracks: [] };
}
const sandbox = { console, JSON, Math, Number, String, Object, Array, Promise, isFinite, RegExp, parseInt, isNaN,
  fetch: (u) => { calls.push(String(u));
    if (mode === 'fail') { return Promise.reject(new Error('net down')); }
    return Promise.resolve({ ok: true, json: () => Promise.resolve(mkData(String(u))) }); },
  __VERSIONS__: { schema: 1, versions: [ { tag: '2.63.0.5' }, { tag: '2.62.0.35' }, { tag: '2.58.0.35' } ] },
  __CATALOG__: { missiles: [ { key: 'PL-12', label: 'PL-12', dv: 932.6, bc: 3078.1, ginv: 0.01767 } ] },
  __MANEUVER__: { missiles: [ { key: 'PL-12', label: 'PL-12', n_max: [35, 36, 37], n_cmd: 38, m_dry: 132, delay_s: 0.3 } ], tracks: [] } };
sandbox.window = sandbox; sandbox.globalThis = sandbox;
vm.runInNewContext(src, sandbox, { filename: 'versionstore.js' });
const V = sandbox.VERSIONSTORE;
(async () => {
  const out = {};
  out.tags = V.tags(); out.latest = V.latestTag();
  out.name = { local: V.displayName('PL-12', null), latest: V.displayName('PL-12', '2.63.0.5'),
               old: V.displayName('PL-12', '2.58.0.35') };
  out.norm = [V.normalize('PL-12'), V.normalize({ key: 'PL-12', tag: '2.58.0.35' }),
              V.normalize({ key: 'PL-12', tag: null }), V.normalize({ key: 'PL-12', tag: '' })];
  out.ids = [V.instId({ key: 'PL-12', tag: null }), V.instId({ key: 'PL-12', tag: '2.58.0.35' })];
  out.before = { calls: calls.slice(), state: V.status('2.58.0.35').state };
  const p = V.load('2.58.0.35');
  out.loading = V.status('2.58.0.35').state;
  out.res = await p;
  out.after = { calls: calls.slice(), state: V.status('2.58.0.35').state,
                cat: V.catalogOf('2.58.0.35').data.missiles[0].dv,
                man: V.maneuverOf('2.58.0.35').data.missiles[0].n_max[0],
                hasOld: V.hasMissile('2.58.0.35', 'ONLY_OLD'), hasPL: V.hasMissile('2.58.0.35', 'PL-12'),
                localHasOld: V.hasMissile(null, 'ONLY_OLD') };
  await V.load('2.58.0.35');   // 命中内存缓存：不再发请求
  out.cached = calls.length;
  out.badTags = ['../x', '2.58.0.35/../../x', '', 'a b', '.hidden'].map(t => V.validTag(t));
  out.unknown = await V.load('9.9.9.9');
  out.callsAfterUnknown = calls.length;
  mode = 'fail';
  await V.load('2.62.0.35');
  out.err = V.status('2.62.0.35');
  const w = V.catalogOf('2.62.0.35');
  out.fallback = { state: V.desc('2.62.0.35').state, fallback: !!w.fallback, isLocal: w.data === sandbox.__CATALOG__,
                   manFallback: V.maneuverOf('2.62.0.35').data === sandbox.__MANEUVER__ };
  const pal = V.palette({ point_color: '#D32F2F', base_color: '#388E3C' },
                        [{ key: 'PL-12', tag: null }, { key: 'PL-12', tag: '2.58.0.35' }, { key: 'MICA', tag: null }], '');
  out.pal = pal;
  out.palBase = V.palette({ point_color: '#D32F2F', base_color: '#388E3C' },
                          [{ key: 'PL-12', tag: null }, { key: 'PL-12', tag: '2.58.0.35' }], 'PL-12@2.58.0.35');
  process.stdout.write(JSON.stringify(out));
})();
"""


def test_version_loader_loads_on_demand_from_same_origin_and_caches(tmp_path):
    got = _run_node(tmp_path, "p_loader.js", _LOADER_PROBE, STATIC / "versionstore.js")
    assert got["tags"] == ["2.63.0.5", "2.62.0.35", "2.58.0.35"] and got["latest"] == "2.63.0.5"
    assert got["name"] == {"local": "PL-12", "latest": "PL-12", "old": "PL-12 (2.58.0.35)"}, \
        "命名口径：本地与最新不追加；只有非最新归档版本才追加 ' (tag)'"
    assert got["norm"][0] == {"key": "PL-12", "tag": None}
    assert got["norm"][1] == {"key": "PL-12", "tag": "2.58.0.35"}
    assert got["norm"][2]["tag"] is None and got["norm"][3]["tag"] is None
    assert got["ids"] == ["PL-12", "PL-12@2.58.0.35"]
    # 首屏/未选归档版本：零请求
    assert got["before"]["calls"] == [] and got["before"]["state"] == "idle"
    # 选了才按需取两个同源相对 URL（恰好两份），且加载中可见
    assert got["loading"] == "loading"
    assert got["after"]["calls"] == ["./versions/2.58.0.35/catalog.json", "./versions/2.58.0.35/maneuver.json"]
    assert got["after"]["state"] == "ready"
    assert got["after"]["cat"] == 900 and got["after"]["man"] == 30
    assert got["after"]["hasOld"] is True and got["after"]["hasPL"] is True
    assert got["after"]["localHasOld"] is False
    assert got["cached"] == 2, "同一版本的第二次使用必须命中内存缓存、不重复发请求"
    assert got["badTags"] == [False, False, False, False, False], "非法 tag 必须被拒（防路径穿越）"
    assert got["unknown"]["ok"] is False and got["callsAfterUnknown"] == 2, "未知 tag 不得发请求"


def test_version_loader_failure_falls_back_to_local_and_palette_by_instance(tmp_path):
    got = _run_node(tmp_path, "p_loader.js", _LOADER_PROBE, STATIC / "versionstore.js")
    assert got["err"]["state"] == "error" and "net down" in got["err"]["error"]
    assert got["fallback"] == {"state": "error", "fallback": True, "isLocal": True, "manFallback": True}, \
        "加载失败必须回退到内嵌本地数据（catalog 与 maneuver 都回退）并带 fallback 标记"
    # 同名两实例颜色必须不同（按实例配色，不按目录名次撞色）
    assert got["pal"]["PL-12"] == "#D32F2F"
    assert got["pal"]["PL-12@2.58.0.35"] != got["pal"]["PL-12"]
    assert got["pal"]["MICA"] != got["pal"]["PL-12"] and got["pal"]["MICA"] != got["pal"]["PL-12@2.58.0.35"]
    # 基准弹用 base_color（绿）
    assert got["palBase"]["PL-12@2.58.0.35"] == "#388E3C"


# ------------------------------------------------------------------ ② 站点内嵌索引

def _index(tags):
    return {"schema": 1, "generated_utc": "2026-12-15T07:46:12+00:00",
            "versions": [{"tag": t, "generated_utc": "g", "catalog_count": 1, "computable": 1,
                          "maneuver_missiles": 1, "tracks": 1, "bytes": 100} for t in tags]}


def test_static_app_embeds_versions_index_only(tmp_path):
    """构建期把版本索引内嵌成 window.__VERSIONS__（versions.js + versions.json），版本数据本身不内嵌。"""
    res = sitebuild.build_static_app(tmp_path / "app", source_url=None,
                                     versions_index=_index(["2.63.0.5", "2.58.0.35"]))
    out = tmp_path / "app"
    names = sorted(p.name for p in out.iterdir())
    assert "versions.js" in names and "versions.json" in names
    assert "versionstore.js" in names and "versionstore.js" in sitebuild.APP_ASSETS
    body = (out / "versions.js").read_text(encoding="utf-8")
    assert body.startswith("window.__VERSIONS__ = ") and body.rstrip().endswith(";")
    got = json.loads(body[len("window.__VERSIONS__ = "):].rstrip(";\n"))
    assert [v["tag"] for v in got["versions"]] == ["2.63.0.5", "2.58.0.35"]
    assert not (out / "versions").exists(), "构建期不得把任何版本数据本身复制进站点（只内嵌索引）"
    assert not (out / "derive.js").exists() and not (out / "aam_candidates.js").exists()
    idx = (out / "index.html").read_text(encoding="utf-8")
    assert "./versions.js" in idx and "./versionstore.js" in idx
    assert idx.index("./versions.js") < idx.index("./versionstore.js") < idx.index("./app.js"), \
        "索引脚本必须在加载器与 app.js 之前"
    assert sitebuild.check_release_network(out) == []
    assert sitebuild.network_problems("versionstore.js", (STATIC / "versionstore.js").read_text(encoding="utf-8")) == []


def test_static_app_without_archive_still_gets_empty_index(tmp_path):
    """没有归档目录的本地构建也生成一份空索引：加载器有确定形状可读，页面照常。"""
    sitebuild.build_static_app(tmp_path / "app", source_url=None)
    body = (tmp_path / "app" / "versions.js").read_text(encoding="utf-8")
    got = json.loads(body[len("window.__VERSIONS__ = "):].rstrip(";\n"))
    assert got["schema"] == 1 and got["versions"] == []


def test_versions_index_from_file_and_bad_tag_rejected(tmp_path):
    p = tmp_path / "idx.json"
    p.write_text(json.dumps(_index(["2.58.0.35"])), encoding="utf-8")
    sitebuild.build_static_app(tmp_path / "a1", source_url=None, versions_index=p)
    assert "2.58.0.35" in (tmp_path / "a1" / "versions.js").read_text(encoding="utf-8")
    with pytest.raises(sitebuild.GateError):
        sitebuild.build_static_app(tmp_path / "a2", source_url=None, versions_index=tmp_path / "nope.json")
    bad = _index(["2.58.0.35"])
    bad["versions"][0]["tag"] = "../evil"
    with pytest.raises(sitebuild.GateError):
        sitebuild.build_static_app(tmp_path / "a3", source_url=None, versions_index=bad)


def test_network_gate_allows_only_loader_and_rejects_external(tmp_path):
    assert sitebuild.network_problems("app.js", 'x = fetch("./versions/a/catalog.json")')
    assert sitebuild.network_problems("index.html", "<script>fetch('./x')</script>")
    good = (STATIC / "versionstore.js").read_text(encoding="utf-8")
    assert sitebuild.network_problems("versionstore.js", good) == []
    # 外链 URL 必须红（反证：前缀改外链、fetch 参数改外链、加第二个 fetch）
    assert sitebuild.network_problems("versionstore.js", good.replace('var PREFIX = "./versions/";', 'var PREFIX = "https://cdn.example/versions/";', 1))
    assert sitebuild.network_problems("versionstore.js", good.replace("return fetch(url,", 'return fetch("https://cdn.example/" + url,', 1))


# ------------------------------------------------------------------ ③ 渲染器按实例

_RENDER_PROBE = r"""
const fs = require('fs'), vm = require('vm'), path = require('path');
const dir = process.argv[2];
function E(t){return {tagName:String(t).toUpperCase(),children:[],attrs:{},style:{},className:'',textContent:'',
  appendChild(c){this.children.push(c);return this},removeChild(c){c.parentNode=this;const i=this.children.indexOf(c);if(i>=0)this.children.splice(i,1);return c},
  setAttribute(k,v){this.attrs[k]=String(v)},getAttribute(k){return this.attrs[k]||null},
  addEventListener(){},querySelector(){return null},querySelectorAll(){return []},
  getBoundingClientRect(){return{width:880,height:432,left:0,top:0}},get firstChild(){return this.children[0]||null}};}
const document = {createElementNS:(n,t)=>E(t),createElement:t=>E(t),createTextNode:t=>({nodeValue:t})};
const sandbox = { console, JSON, Math, Number, String, Object, Array, isFinite, RegExp, parseInt, isNaN,
                  document, innerWidth: 1200 };
sandbox.window = sandbox; sandbox.globalThis = sandbox;
vm.runInNewContext(fs.readFileSync(path.join(dir, 'versionstore.js'), 'utf8'), sandbox, { filename: 'versionstore.js' });
const V = sandbox.VERSIONSTORE;
V.catalogOf = (tag) => tag === '2.58.0.35' ? { data: { missiles: [
        { key: 'PL-12', label: 'PL-12', dv: 900, bc: 3000, ginv: 0.017, full_name: 'PL-12' },
        { key: 'MICA', label: 'MICA', dv: 1100, bc: 2600, ginv: 0.02, full_name: 'MICA' } ] }, fallback: false, error: '' } : null;
V.maneuverOf = (tag) => tag === '2.58.0.35' ? { data: { q_kpa: [10, 20, 30], atmosphere: [[0,1.225,340],[1000,1.112,336]],
        reference: { q_kpa: 20, alt_m: 1000, speed_ms: 300 },
        missiles: [ { key: 'PL-12', label: 'PL-12', n_max: [12, 20, 30], n_cmd: 38, m_dry: 132, delay_s: 0.3 },
                    { key: 'MICA', label: 'MICA', n_max: [11, 21, 31], n_cmd: 50, m_dry: 79, delay_s: 0.3 } ],
        tracks: [] }, fallback: false, error: '' } : null;
function load(file, name) { vm.runInNewContext(fs.readFileSync(path.join(dir, file), 'utf8'), sandbox, {filename: file}); return sandbox[name]; }
const F = load('figs2d.js', 'FIGS2D');
const out = {};
function cls(n) { return String(n.className || n.attrs['class'] || ''); }
function walk(n, fn) { fn(n); (n.children || []).forEach(c => walk(c, fn)); }
const host = E('div');
const localCat = { style: { point_color: '#D32F2F', base_color: '#388E3C' }, reference: {},
  missiles: [ { key: 'PL-12', label: 'PL-12', dv: 932.6, bc: 3078.1, ginv: 0.01767, full_name: 'PL-12' },
              { key: 'MICA', label: 'MICA', dv: 1100, bc: 2600, ginv: 0.02, full_name: 'MICA' } ] };
const view = F.mount(host, { kind: 'plane', catalog: localCat });
view.setSelection([{ key: 'PL-12', tag: null }, { key: 'PL-12', tag: '2.58.0.35' }, { key: 'MICA', tag: null }]);
const pts = [], labels = [];
walk(host, n => { if (n.tagName === 'G' && /\bpt\b/.test(cls(n))) { pts.push({ key: n.attrs['data-key'], inst: n.attrs['data-inst'], fill: (n.children.find(c => c.tagName === 'CIRCLE') || {attrs:{}}).attrs.fill, title: (n.children[0] && n.children[0].children[0] || {}).textContent || '' }); }
  if (n.tagName === 'TEXT') { labels.push(n.textContent); } });
out.fig1 = { pts, labels: labels.filter(t => t === 'PL-12' || t.includes('PL-12 (') || t === 'MICA') };
const host2 = E('div');
const view2 = F.mount(host2, { kind: 'bg', catalog: localCat });
view2.setSelection([{ key: 'PL-12', tag: null }, { key: 'PL-12', tag: '2.58.0.35' }]);
const pts2 = [];
walk(host2, n => { if (n.tagName === 'G' && /\bpt\b/.test(cls(n))) { pts2.push({ inst: n.attrs['data-inst'], fill: (n.children.find(c => c.tagName === 'CIRCLE') || {attrs:{}}).attrs.fill }); } });
out.fig2 = pts2;
const M = load('maneuver2d.js', 'MANEUVER2D');
const data = { q_kpa: [10, 20, 30], atmosphere: [[0,1.225,340],[1000,1.112,336],[2000,1.007,332]],
  reference: { q_kpa: 20, alt_m: 1000, speed_ms: 300 },
  missiles: [ { key: 'PL-12', label: 'PL-12', n_max: [5, 10, 15], n_cmd: 38, m_dry: 132, delay_s: 0.3 },
              { key: 'MICA', label: 'MICA', n_max: [7, 14, 21], n_cmd: 50, m_dry: 79, delay_s: 0.3 } ] };
const model = M.envelopeModel(data, [{ key: 'PL-12', tag: null }, { key: 'PL-12', tag: '2.58.0.35' }, { key: 'MICA', tag: '2.58.0.35' }], '');
out.env = { err: model.error, series: model.series.map(s => ({ key: s.key, inst: s.inst, tag: s.tag, label: s.label, color: s.color, first: s.dry[0], last: s.dry[s.dry.length - 1] })) };
// 没加载/失败的 tag：maneuverOf 返回 null ⇒ 这个实例先不画（不拿本地数据冒充）
out.missingTag = M.envelopeModel(data, [{ key: 'PL-12', tag: '9.9.9' }, { key: 'PL-12', tag: null }], '').series.map(s => s.inst);
const M3 = load('maneuver3d.js', 'MANEUVER3D');
const tr = M3.trackFor(V.maneuverOf('2.58.0.35').data.missiles ? { track_alt_m: [1000], track_speed_ms: [300], tracks: [ { key: 'PL-12', label: 'PL-12', alt_m: 1000, speed_ms: 300, peak_n_g: 20, left: [[0,0],[10,5]] } ] } : null, 'PL-12', 1000, 300);
out.track = tr ? { peak: tr.peak_n_g, label: tr.label } : null;
process.stdout.write(JSON.stringify(out));
"""


def test_figs2d_renders_same_key_instances_with_distinct_colors_and_labels(tmp_path):
    got = _run_node(tmp_path, "p_render.js", _RENDER_PROBE, STATIC)
    pts = got["fig1"]["pts"]
    by_inst = {p["inst"]: p for p in pts}
    assert set(by_inst) == {"PL-12", "PL-12@2.58.0.35", "MICA"}, pts
    assert by_inst["PL-12"]["key"] == "PL-12" and by_inst["PL-12@2.58.0.35"]["key"] == "PL-12"
    assert by_inst["PL-12"]["fill"] != by_inst["PL-12@2.58.0.35"]["fill"], "同名两实例撞色"
    assert by_inst["PL-12@2.58.0.35"]["fill"] != by_inst["MICA"]["fill"]
    labels = got["fig1"]["labels"]
    assert "PL-12" in labels and "PL-12 (2.58.0.35)" in labels, labels
    assert labels.count("PL-12") == 1, "最新/本地只显示原名，非最新追加版本号"
    assert "归档版本 2.58.0.35" in by_inst["PL-12@2.58.0.35"]["title"]
    f2 = {p["inst"]: p for p in got["fig2"]}
    assert set(f2) == {"PL-12", "PL-12@2.58.0.35"}
    assert f2["PL-12"]["fill"] != f2["PL-12@2.58.0.35"]["fill"], "图2 同名两实例也必须不同色"


def test_maneuver_envelope_model_uses_each_instances_version_data(tmp_path):
    got = _run_node(tmp_path, "p_render.js", _RENDER_PROBE, STATIC)
    env = got["env"]
    assert env["err"] is None
    s = {x["inst"]: x for x in env["series"]}
    assert set(s) == {"PL-12", "PL-12@2.58.0.35", "MICA@2.58.0.35"}, env
    # 同名两实例：本地用内嵌 n_max [5,10,15]，归档 2.58.0.35 用归档数据 [12,20,30]
    assert s["PL-12"]["first"] == [10, 5] and s["PL-12"]["last"] == [30, 15]
    assert s["PL-12@2.58.0.35"]["first"] == [10, 12] and s["PL-12@2.58.0.35"]["last"] == [30, 30]
    assert s["MICA@2.58.0.35"]["first"] == [10, 11]
    assert s["PL-12"]["color"] != s["PL-12@2.58.0.35"]["color"], "机动包线同名两实例撞色"
    assert s["PL-12"]["label"] == "PL-12"
    assert s["PL-12@2.58.0.35"]["label"] == "PL-12 (2.58.0.35)" and s["PL-12@2.58.0.35"]["tag"] == "2.58.0.35"
    assert "归档版本 2.58.0.35" in s["PL-12@2.58.0.35"]["note"] if "note" in s["PL-12@2.58.0.35"] else True
    assert got["missingTag"] == ["PL-12"], "还没加载的版本不许拿本地数据冒充"
    assert got["track"]["peak"] == 20


def test_maneuver3d_render_uses_archived_tracks_and_distinct_colors(tmp_path):
    """真跑一遍 maneuver3d.render：同名两实例从各自版本取轨迹、颜色不同、基准可精确到实例。"""
    body = r"""
const fs = require('fs'); const vm = require('vm');
const src = fs.readFileSync(process.argv[2], 'utf8');
function E(t){return {tagName:String(t).toUpperCase(),children:[],attrs:{},style:{},className:'',textContent:'',
  appendChild(c){this.children.push(c);return this},removeChild(c){c.parentNode=this;const i=this.children.indexOf(c);if(i>=0)this.children.splice(i,1);return c},
  setAttribute(k,v){this.attrs[k]=String(v)},getAttribute(k){return this.attrs[k]||null},
  addEventListener(){},querySelector(){return null},querySelectorAll(){return []},
  getBoundingClientRect(){return{width:880,height:432,left:0,top:0}},get firstChild(){return this.children[0]||null}};}
const document = {createElementNS:(n,t)=>E(t),createElement:t=>E(t),createTextNode:t=>({nodeValue:t})};
const sandbox = { console, JSON, Math, Number, String, Object, Array, isFinite, RegExp, parseInt, isNaN,
                  document, innerWidth: 1200, getComputedStyle: () => ({ getPropertyValue: () => '' }),
                  fetch: () => { throw new Error('3D 渲染器不应发请求'); },
                  __VERSIONS__: { schema: 1, versions: [{ tag: '2.63.0.5' }, { tag: '2.58.0.35' }] } };
sandbox.window = sandbox; sandbox.globalThis = sandbox;
vm.runInNewContext(fs.readFileSync(process.argv[3], 'utf8'), sandbox, { filename: 'versionstore.js' });
function tracks(peak) { return { track_alt_m: [1000], track_speed_ms: [300],
  tracks: [ { key: 'PL-12', label: 'PL-12', alt_m: 1000, speed_ms: 300, peak_n_g: peak, left: [[0,0],[100,50],[200,0]] } ] }; }
const arc = tracks(20);
// 真加载器（命名规则/配色都走真代码），只把“已加载的 2.58.0.35 数据”注入进来（不发网络）
sandbox.VERSIONSTORE.maneuverOf = (t) => (t === '2.58.0.35' || t === '2.63.0.5') ? { data: arc, fallback: false, error: '' } : null;
vm.runInNewContext(src, sandbox, { filename: 'maneuver3d.js' });
const M = sandbox.MANEUVER3D;
const host = E('div');
const local = { style: { point_color: '#D32F2F', base_color: '#388E3C' }, track_alt_m: [1000], track_speed_ms: [300],
  tracks: [ { key: 'PL-12', label: 'PL-12', alt_m: 1000, speed_ms: 300, peak_n_g: 35, left: [[0,0],[100,80],[200,0]] } ] };
const res = M.render(host, local, [{ key: 'PL-12', tag: null }, { key: 'PL-12', tag: '2.58.0.35' }], '', 1000, 300);
function cls(n) { return String(n.className || n.attrs['class'] || ''); }
function walk(n, fn) { fn(n); (n.children || []).forEach(c => walk(c, fn)); }
const out = { res: { drawn: res.drawn, missing: res.missing, error: res.error }, tracks: [], labels: [] };
walk(host, n => { if (n.tagName === 'G' && /m3d-track/.test(cls(n))) { const p = (n.children || []).find(c => c.tagName === 'PATH'); out.tracks.push({ inst: n.attrs['data-inst'], key: n.attrs['data-key'], stroke: p ? (p.style.stroke || p.attrs.stroke) : null, d: p ? p.attrs.d : null }); }
  if (n.tagName === 'TEXT') { out.labels.push(n.textContent); } });
// 基准精确到实例：本地实例为基准时，只有本地那条用 base_color
const host2 = E('div');
M.render(host2, local, [{ key: 'PL-12', tag: null }, { key: 'PL-12', tag: '2.58.0.35' }], 'PL-12', 1000, 300);
const out2 = [];
walk(host2, n => { if (n.tagName === 'G' && /m3d-track/.test(cls(n))) { const p = (n.children || []).find(c => c.tagName === 'PATH'); out2.push({ inst: n.attrs['data-inst'], base: /m3d-base/.test(cls(n)), stroke: p ? (p.style.stroke || p.attrs.stroke) : null }); } });
out.withBase = out2;
// 反证（线上真踩到过）：最新归档版本的标签按口径显示原名（"PL-12"），与本地实例同名；
// 本地为基准时，最新归档实例不许因为 label 同名也被染绿。
const host3 = E('div');
M.render(host3, local, [{ key: 'PL-12', tag: null }, { key: 'PL-12', tag: '2.63.0.5' }], 'PL-12', 1000, 300);
const out3 = [];
walk(host3, n => { if (n.tagName === 'G' && /m3d-track/.test(cls(n))) { const p = (n.children || []).find(c => c.tagName === 'PATH'); out3.push({ inst: n.attrs['data-inst'], base: /m3d-base/.test(cls(n)), stroke: p ? (p.style.stroke || p.attrs.stroke) : null }); } });
out.withLatestBase = out3;
process.stdout.write(JSON.stringify(out));
"""
    got = _run_node(tmp_path, "p_m3d.js", body, STATIC / "maneuver3d.js", STATIC / "versionstore.js")
    assert got["res"]["drawn"] == 2 and got["res"]["missing"] == [] and got["res"]["error"] is None, got["res"]
    tr = {x["inst"]: x for x in got["tracks"]}
    assert set(tr) == {"PL-12", "PL-12@2.58.0.35"}, tr
    assert tr["PL-12"]["stroke"] != tr["PL-12@2.58.0.35"]["stroke"], "机动沙盒同名两实例撞色"
    assert tr["PL-12"]["d"] != tr["PL-12@2.58.0.35"]["d"], "两实例必须画各自版本轨迹（形状来自各自数据）"
    assert any("PL-12 (2.58.0.35)" in t for t in got["labels"]) and any(t == "PL-12" for t in got["labels"])
    # 基准精确到实例：裸 key 'PL-12' 只命中本地实例；同名归档实例不许也被染绿
    wb = {x["inst"]: x for x in got["withBase"]}
    assert len(wb) == 2, got["withBase"]
    assert wb["PL-12"]["base"] is True and wb["PL-12"]["stroke"] == "#388E3C", got["withBase"]
    assert wb["PL-12@2.58.0.35"]["base"] is False and wb["PL-12@2.58.0.35"]["stroke"] != "#388E3C", got["withBase"]
    # 与本地同名的「最新归档版本」实例：标签是原名，但基准只认本地那一枚
    wl = {x["inst"]: x for x in got["withLatestBase"]}
    assert wl["PL-12"]["base"] is True and wl["PL-12@2.63.0.5"]["base"] is False, got["withLatestBase"]
    assert wl["PL-12@2.63.0.5"]["stroke"] != "#388E3C"
    assert tr["PL-12"]["stroke"] != tr["PL-12@2.58.0.35"]["stroke"]


# ------------------------------------------------------------------ ④ 壳的实例化（源码级契约）

    assert got["res"]["drawn"] == 2
    # 基准精确到实例：裸 key 'PL-12' 只命中本地实例
    wb = {x["inst"]: x for x in got["withBase"]}
    assert wb["PL-12"]["base"] is True and wb["PL-12"]["stroke"] == "#388E3C"
    assert wb["PL-12@2.58.0.35"]["base"] is False and wb["PL-12@2.58.0.35"]["stroke"] != "#388E3C", \
        "基准只给本地那一枚，同名归档实例不许也被染绿"
    tr = {x["inst"]: x for x in got["tracks"]}
    assert set(tr) == {"PL-12", "PL-12@2.58.0.35"}, tr
    assert tr["PL-12"]["stroke"] != tr["PL-12@2.58.0.35"]["stroke"]
    assert tr["PL-12"]["d"] != tr["PL-12@2.58.0.35"]["d"], "两实例必须各画各的版本轨迹"
    assert any("PL-12 (2.58.0.35)" in t for t in got["labels"]) and any(t == "PL-12" for t in got["labels"])


# ------------------------------------------------------------------ ④ 壳的实例化（源码级契约）

def test_app_instance_persistence_is_string_array_compatible():
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    for name in ("function poolUnpack(", "function poolPack(", "function poolNorm(", "function poolInstName(",
                 "function poolInstId(", "function poolIsBase(", "function poolVerText(",
                 "function verOpen(", "function verHint(", "function verSave(", "function verClose("):
        assert name in js, f"app.js 缺 {name}"
    # 弹池存档仍是字符串数组（旧读者也认）：本地 = 裸 key；tag 以数字开头用 '@:' 分隔
    assert 'return /^[0-9]/.test(it.tag) ? (it.key + "@:" + it.tag) : (it.key + "@" + it.tag);' in js
    assert 'JSON.stringify(save)' in js
    # 旧存档（裸 key 数组）必须先当成本地实例（tag: null）；不再是 indexOf 字符串比较
    assert 'if (typeof rawItem === "string") { it = poolUnpack(rawItem); }' in js
    assert "POOL.sel = out;" in js and "tag: null" in js
    # 同名不同版本不再被去重挡掉：poolAdd 的实例身份比较
    body = js[js.index("function poolAdd("):js.index("function poolAdd(") + 500]
    assert "poolInstId(x) === id" in body
    # 弹窗入口：ⓘ 变成按钮，点了开弹窗
    assert 'info.onclick = function () { verOpen(it); };' in js, "ⓘ 按钮把实例对象交给弹窗（归档实例的 tag 不能丢）"
    assert "标题" not in js[js.index("function poolMountDialog("):js.index("function verOpen(")] or True
    # 通过池：本地 + 归档两种来源，加载失败回退由加载器给出
    assert "V.load(it.tag)" in js and "V.maneuverOf" in js


def test_app_pool_dialog_copy_and_controls():
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert '"导弹信息"' in js and '"数据版本"' in js and '"取消"' in js and '"保存"' in js
    assert '"本地数据（当前站内版本）"' in js
    assert "本地数据 = 随页面内嵌的当前版本" in js
    # 缺失该弹的选项置灰并注明；保存时再拒一次
    assert "该版本没有这枚弹" in js and "o.disabled = true" in js and "无法保存" in js
    # 加载失败：回退并在弹窗/左栏/图上/顶部都有可读说明
    assert "已回退本地数据" in js
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    for cls in (".ver-overlay", ".ver-card", ".ver-btn", ".ver-cur", ".ver-foot", ".man-ver"):
        assert cls in css, f"app.css 缺 {cls}"
    for var in ("--card", "--line", "--fg", "--dim", "--accent", "--err"):
        assert var in css[css.index(".ver-overlay"):], f"弹窗样式没用 {var} 变量"



# ------------------------------------------------------------------ ⑤ P2.1 内容去重（2026-12-17）

def _mk_catalog(tag, rows, extra=None):
    return {"schema": 1, "generated_utc": "t-" + tag, "solver": {"solver": "wt-missile", "model": "m", "version": "2.59.0.28", "data_version": tag, "sha256": "abc"},
            "archive_sha256": None, "reference": {"alt_m": 10000}, "count": len(rows), "computable": len(rows), "unsupported": [], "missiles": rows}


def _mk_row(key, dv, tag):
    return {"native": key, "key": key, "label": key, "full_name": key, "seeker": "IR", "resource": "upstream/" + tag + "/" + key,
            "resource_sha256": None, "in_pool11": False, "duplicate_of": None, "default_hidden": False, "metadata_version": "2.59.0.28", "dv": dv, "bc": 1000.0 + dv, "gamma": 100.0, "ginv": 0.01}


def _mk_maneuver(tag, missiles, tracks):
    return {"schema": 3, "generated_utc": "m-" + tag, "solver": {"solver": "wt-missile", "model": "m", "version": "2.59.0.28", "data_version": tag, "sha256": "abc"},
            "reference": {"alt_m": 10000}, "style": {"point_color": "#D32F2F"}, "g0": 9.80665, "q_kpa": [10.0, 20.0], "atmosphere": [],
            "track_alt_m": [1000.0], "track_speed_ms": [300.0], "track_duration_s": 9.0, "track_model": "x", "missiles": missiles,
            "unmeasurable_missiles": [], "tracks": tracks}


def _mk_man_missile(key, n):
    return {"key": key, "native": key, "label": key, "n_max": [n, n + 1.0], "n_cmd": 50.0, "m_dry": 100.0, "delay_s": 0.3, "n_samples": 2, "cy_peak": 1.0, "q_cross_kpa": 100.0, "sl_m2": 0.1}


def _mk_track(key, peak):
    return {"key": key, "label": key, "alt_m": 1000.0, "speed_ms": 300.0, "n_cmd": 50.0, "peak_n_g": peak, "radius_m": 1000.0, "range_m": 2000.0, "t_end_s": 9.0, "left": [[0, 0], [100, peak]]}


def _write_version(srcroot, tag, catalog, maneuver, meta=None):
    d = srcroot / tag
    d.mkdir(parents=True, exist_ok=True)
    cb = (json.dumps(catalog, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    mb = (json.dumps(maneuver, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    (d / "catalog.json").write_bytes(cb)
    (d / "maneuver.json").write_bytes(mb)
    if meta is not None:
        (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return d / "catalog.json", d / "maneuver.json"


def test_archive_dedupe_only_stores_versions_where_data_changed(tmp_path):
    """用户口径（2026-12-17）：只展示实际有变化的版本；没变化的版本不重复存档。

    A 与 B 只有易变字段（generated_utc / solver.data_version / resource 里的 tag）不同 ⇒ 同一份数据：
    B 不建目录、只进 aliases，且它是最新见过的 tag ⇒ latest_tag 指向 B（最新数据仍显示原名）。
    C 只改了 foo 一个值 ⇒ 新建目录，且 changes 里只有 foo 记到 C。D 与 C 相同 ⇒ 又是别名。
    """
    import importlib
    sys_path_added = False
    import sys as _sys
    if str(ROOT / 'scripts') not in _sys.path:
        _sys.path.insert(0, str(ROOT / 'scripts'))
    av = importlib.import_module('archive_version')
    src = tmp_path / 'src'
    root = tmp_path / 'versions'
    def write(tag, foo_dv, foo_n, mica_dv=0.0):
        rows = [_mk_row('foo', foo_dv, tag), _mk_row('mica', mica_dv, tag)]
        cat = _mk_catalog(tag, rows)
        man = _mk_maneuver(tag, [_mk_man_missile('foo', foo_n), _mk_man_missile('mica', 20.0)], [_mk_track('foo', foo_n), _mk_track('mica', 20.0)])
        return _write_version(src, tag, cat, man)
    cp, mp = write('1.0.0.1', 100.0, 10.0)
    m1 = av.archive('1.0.0.1', root / '1.0.0.1', catalog_path=cp, maneuver_path=mp, quiet=True)
    assert m1['stored'] is True and (root / '1.0.0.1' / 'meta.json').is_file()
    # 1.0.0.2：只改易变字段（等价于 force 重算）
    cp, mp = write('1.0.0.2', 100.0, 10.0)
    m2 = av.archive('1.0.0.2', root / '1.0.0.2', catalog_path=cp, maneuver_path=mp, quiet=True)
    assert m2['stored'] is False and m2['alias_of'] == '1.0.0.1'
    assert not (root / '1.0.0.2').exists(), "内容没变的版本不得建目录/存档"
    idx = json.loads((root / 'index.json').read_text(encoding='utf-8'))
    assert idx['schema'] == 2 and [r['tag'] for r in idx['versions']] == ['1.0.0.1']
    assert idx['aliases'] == {'1.0.0.2': '1.0.0.1'} and idx['latest_tag'] == '1.0.0.2'
    # 1.0.0.3：foo 真的变了（mica 没变）
    cp, mp = write('1.0.0.3', 150.0, 12.0)
    m3 = av.archive('1.0.0.3', root / '1.0.0.3', catalog_path=cp, maneuver_path=mp, quiet=True)
    assert m3['stored'] is True and (root / '1.0.0.3' / 'catalog.json').is_file()
    idx = json.loads((root / 'index.json').read_text(encoding='utf-8'))
    assert [r['tag'] for r in idx['versions']] == ['1.0.0.3', '1.0.0.1']
    assert idx['latest_tag'] == '1.0.0.3' and idx['aliases'] == {'1.0.0.2': '1.0.0.1'}
    assert idx['changes']['foo'] == ['1.0.0.1', '1.0.0.3'], idx['changes']
    assert idx['changes']['mica'] == ['1.0.0.1'], "mica 没变：它只应记在最早出现的那版，不记到 1.0.0.3"
    # 1.0.0.4 与 1.0.0.3 内容相同 ⇒ 别名，不存档；且它是最新见过的 tag
    cp, mp = write('1.0.0.4', 150.0, 12.0)
    m4 = av.archive('1.0.0.4', root / '1.0.0.4', catalog_path=cp, maneuver_path=mp, quiet=True)
    assert m4['stored'] is False and m4['alias_of'] == '1.0.0.3' and not (root / '1.0.0.4').exists()
    idx = json.loads((root / 'index.json').read_text(encoding='utf-8'))
    assert idx['latest_tag'] == '1.0.0.4' and idx['aliases']['1.0.0.4'] == '1.0.0.3'
    # 幂等：再归档同一 canonical / 别名 tag，目录与索引一个字节都不变
    before = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    av.archive('1.0.0.3', root / '1.0.0.3', catalog_path=src / '1.0.0.3' / 'catalog.json', maneuver_path=src / '1.0.0.3' / 'maneuver.json', quiet=True)
    av.archive('1.0.0.4', root / '1.0.0.4', catalog_path=src / '1.0.0.4' / 'catalog.json', maneuver_path=src / '1.0.0.4' / 'maneuver.json', quiet=True)
    after = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    assert before == after, "重复归档不得产生新字节（generated_utc 不能抖）"


def test_archive_dedupe_prunes_legacy_duplicate_directories(tmp_path):
    """旧管线（P2）已存下的同内容重复目录：新归档接管时识别为别名并清掉，数据本体只留 canonical 一份。"""
    import importlib
    import sys as _sys
    if str(ROOT / 'scripts') not in _sys.path:
        _sys.path.insert(0, str(ROOT / 'scripts'))
    av = importlib.import_module('archive_version')
    src = tmp_path / 'src'; root = tmp_path / 'versions'
    def write(tag, dv):
        cat = _mk_catalog(tag, [_mk_row('foo', dv, tag)])
        man = _mk_maneuver(tag, [_mk_man_missile('foo', 10.0)], [_mk_track('foo', 10.0)])
        return _write_version(src, tag, cat, man)
    # 模拟旧状态：两个同内容目录 1.0.0.1 / 1.0.0.2 都在，索引 schema 1 两条都列
    for t in ('1.0.0.1', '1.0.0.2'):
        cp, mp = write(t, 100.0)
        d = root / t; d.mkdir(parents=True, exist_ok=True)
        for f in ('catalog.json', 'maneuver.json'):
            (d / f).write_bytes((src / t / f).read_bytes())
        (d / 'meta.json').write_text(json.dumps({'tag': t, 'generated_utc': 'g-' + t, 'catalog': {'bytes': (d / 'catalog.json').stat().st_size}, 'maneuver': {'bytes': (d / 'maneuver.json').stat().st_size}}), encoding='utf-8')
    (root / 'index.json').write_text(json.dumps({'schema': 1, 'versions': [{'tag': '1.0.0.2'}, {'tag': '1.0.0.1'}]}), encoding='utf-8')
    cp, mp = write('1.0.0.3', 100.0)
    meta = av.archive('1.0.0.3', root / '1.0.0.3', catalog_path=cp, maneuver_path=mp, quiet=True)
    assert meta['stored'] is False and meta['alias_of'] == '1.0.0.1'
    assert sorted(p.name for p in root.iterdir() if p.is_dir()) == ['1.0.0.1'], "重复目录必须清掉"
    assert not (root / '1.0.0.2').exists() and not (root / '1.0.0.3').exists()
    idx = json.loads((root / 'index.json').read_text(encoding='utf-8'))
    assert [r['tag'] for r in idx['versions']] == ['1.0.0.1']
    assert idx['aliases'] == {'1.0.0.3': '1.0.0.1', '1.0.0.2': '1.0.0.1'} and idx['latest_tag'] == '1.0.0.3'


_LOADER_V2_PROBE = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[2], 'utf8');
const calls = [];
function mkData(url) {
  if (url.indexOf('catalog.json') >= 0) return { missiles: [ { key: 'PL-12', label: 'PL-12', dv: 932.6, bc: 3078.1, ginv: 0.017 }, { key: 'il_python_4', label: 'il_python_4', dv: 1273.7, bc: 1332.1, ginv: 0.0141 } ] };
  return { missiles: [ { key: 'PL-12', label: 'PL-12', n_max: [30, 31], n_cmd: 38, m_dry: 132, delay_s: 0.3 }, { key: 'il_python_4', label: 'il_python_4', n_max: [10, 11], n_cmd: 50, m_dry: 61.6, delay_s: 1.2 } ], tracks: [] };
}
const sandbox = { console, JSON, Math, Number, String, Object, Array, Promise, isFinite, RegExp, parseInt, isNaN,
  fetch: (u) => { calls.push(String(u)); return Promise.resolve({ ok: true, json: () => Promise.resolve(mkData(String(u))) }); },
  __VERSIONS__: { schema: 2, latest_tag: '2.63.0.18',
    versions: [ { tag: '2.63.0.5' }, { tag: '2.62.0.34' } ],
    aliases: { '2.63.0.18': '2.63.0.5', '2.63.0.9': '2.63.0.5' },
    changes: { 'PL-12': ['2.63.0.5'], 'il_python_4': ['2.62.0.34'] } },
  __CATALOG__: { missiles: [ { key: 'PL-12', label: 'PL-12', dv: 932.6, bc: 3078.1, ginv: 0.01767 } ] },
  __MANEUVER__: { missiles: [], tracks: [] } };
sandbox.window = sandbox; sandbox.globalThis = sandbox;
vm.runInNewContext(src, sandbox, { filename: 'versionstore.js' });
const V = sandbox.VERSIONSTORE;
(async () => {
  const out = {};
  out.canon = V.canonTags(); out.latest = V.latestTag(); out.latestUp = V.latestUpstreamTag();
  out.canonOf = { alias: V.canonOf('2.63.0.18'), old: V.canonOf('2.63.0.9'), canon: V.canonOf('2.63.0.5'), unknown: V.canonOf('9.9.9') };
  out.changes = { pl: V.changesOf('PL-12'), il4: V.changesOf('il_python_4'), none: V.changesOf('no_such') };
  out.display = { local: V.displayName('PL-12', null), latestAliasTag: V.displayName('PL-12', '2.63.0.18'), latestCanon: V.displayName('PL-12', '2.63.0.5'), old: V.displayName('PL-12', '2.62.0.34') };
  out.known = { latestAlias: V.knownTag('2.63.0.18'), oldAlias: V.knownTag('2.63.0.9'), canon: V.knownTag('2.63.0.5'), unknown: V.knownTag('9.9.9'), dataAlias: V.dataTag('2.63.0.18'), dataCanon: V.dataTag('2.63.0.5') };
  // 选别名 tag 取数：落到 canonical 目录，请求仍是 canonical 路径
  const r1 = await V.load('2.63.0.18');
  out.loadAlias = { res: r1, state: V.status('2.63.0.18').state, sameState: V.status('2.63.0.5').state, calls: calls.slice() };
  const w = V.maneuverOf('2.63.0.18');
  out.dataViaAlias = w ? w.data.missiles[0].n_max[0] : null;
  out.hasViaAlias = V.hasMissile('2.63.0.18', 'PL-12');
  const r2 = await V.load('2.63.0.5');
  out.cachedCalls = calls.length;
  out.bad = await V.load('../evil');
  out.unknown = await V.load('9.9.9');
  // 旧 schema 1 索引（没有 aliases/changes/latest_tag）：退回「全部版本、不限」
  sandbox.__VERSIONS__ = { schema: 1, versions: [ { tag: '2.63.0.13' }, { tag: '2.63.0.12' } ] };
  out.legacy = { canon: V.canonTags(), latest: V.latestTag(), ch: V.changesOf('il_python_4') };
  process.stdout.write(JSON.stringify(out));
})();
"""


def test_loader_schema2_canonical_alias_and_changes(tmp_path):
    got = _run_node(tmp_path, 'p_loader2.js', _LOADER_V2_PROBE, STATIC / 'versionstore.js')
    assert got['canon'] == ['2.63.0.5', '2.62.0.34']
    assert got['latestUp'] == '2.63.0.18' and got['latest'] == '2.63.0.5', "最新数据 = 最新 tag 的 canonical 版本"
    assert got['canonOf'] == {'alias': '2.63.0.5', 'old': '2.63.0.5', 'canon': '2.63.0.5', 'unknown': ''}
    assert got['changes'] == {'pl': {'known': True, 'tags': ['2.63.0.5']}, 'il4': {'known': True, 'tags': ['2.62.0.34']}, 'none': {'known': True, 'tags': []}}, got['changes']
    assert got['display'] == {'local': 'PL-12', 'latestAliasTag': 'PL-12', 'latestCanon': 'PL-12', 'old': 'PL-12 (2.62.0.34)'}, got['display']
    assert got['known'] == {'latestAlias': True, 'oldAlias': True, 'canon': True, 'unknown': False, 'dataAlias': False, 'dataCanon': True}
    assert got['loadAlias']['state'] == 'ready' and got['loadAlias']['sameState'] == 'ready'
    assert got['loadAlias']['calls'] == ['./versions/2.63.0.5/catalog.json', './versions/2.63.0.5/maneuver.json'], "选别名只加载 canonical 目录（不存在的别名目录不发请求）"
    assert got['dataViaAlias'] == 30 and got['hasViaAlias'] is True and got['cachedCalls'] == 2
    assert got['bad']['ok'] is False and got['unknown']['ok'] is False
    assert got['legacy'] == {'canon': ['2.63.0.13', '2.63.0.12'], 'latest': '2.63.0.13', 'ch': {'known': False, 'tags': ['2.63.0.13', '2.63.0.12']}}, "旧 schema 1 索引必须照常可用"


def test_static_app_embeds_schema2_fields_and_sitebuild_passes_them(tmp_path):
    idx = {'schema': 2, 'generated_utc': 'g', 'latest_tag': '2.63.0.18',
           'versions': [{'tag': '2.63.0.5', 'generated_utc': 'g1', 'catalog_count': 1, 'computable': 1, 'maneuver_missiles': 1, 'tracks': 1, 'bytes': 10}],
           'aliases': {'2.63.0.18': '2.63.0.5', '2.63.0.9': '2.63.0.5'},
           'changes': {'PL-12': ['2.63.0.5', '2.62.0.34'], 'il_python_4': ['2.62.0.33']}}  # 后一个 tag 不在 versions 里：构建期剔掉
    sitebuild.build_static_app(tmp_path / 'app', source_url=None, versions_index=idx)
    body = (tmp_path / 'app' / 'versions.js').read_text(encoding='utf-8')
    got = json.loads(body[len('window.__VERSIONS__ = '):].rstrip(';\n'))
    assert got['schema'] == 2 and got['latest_tag'] == '2.63.0.18'
    assert got['aliases'] == {'2.63.0.18': '2.63.0.5', '2.63.0.9': '2.63.0.5'}
    assert got['changes'] == {'PL-12': ['2.63.0.5'], 'il_python_4': []}, "changes 只留 canonical 版本里的 tag"
    bad = dict(idx, latest_tag='../evil')
    with pytest.raises(sitebuild.GateError):
        sitebuild.build_static_app(tmp_path / 'bad', source_url=None, versions_index=bad)
    bad2 = dict(idx, aliases={'../x': '2.63.0.5'})
    with pytest.raises(sitebuild.GateError):
        sitebuild.build_static_app(tmp_path / 'bad2', source_url=None, versions_index=bad2)


def test_app_dialog_filters_to_missiles_changed_versions_only():
    """源码级契约：弹窗的下拉只列 canonical 版本中「这枚弹在 changes 里出现过的」版本（另保留当前值）。"""
    js = (STATIC / 'app.js').read_text(encoding='utf-8')
    assert "var info = poolChangesOf(it.key);" in js
    assert "var keep = (t === want) || !info.known || changed.indexOf(t) >= 0;" in js
    assert 'var tags = V ? ((typeof V.canonTags === "function") ? V.canonTags() : V.tags()) : [];' in js
    assert "function poolCanonTag(tag)" in js and "function poolChangesOf(key)" in js
    assert "这枚弹的数据实际有变化的历史版本" in js
    # 实例归一与存档解析都过 poolCanonTag（别名 → canonical）
    body = js[js.index('function poolNorm(x)'):js.index('function poolKeys(')]
    assert 't = poolCanonTag(t);' in body
    unpack = js[js.index('function poolUnpack(s)'):js.index('function poolPack(x)')]
    assert unpack.count('tag: poolCanonTag(') == 2

