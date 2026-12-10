"""Offline Mermaid reliability harness: valid/malformed/hostile corpus, script execution, external fetches, concurrency.

Usage: python3 tools/mermaid_reliability/harness.py [--html-labels]   (default = shipped config, htmlLabels false)
"""
import json, time, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from corpus import VALID, MALFORMED, HOSTILE
here = Path(__file__).parent
mermaid_js = here.parents[1] / "static/vendor/mermaid/mermaid.min.js"
html_labels = "--html-labels" in sys.argv
page_html = "<!doctype html><meta charset=utf-8><body style='background:#151821'><div id=out></div><script src='/mermaid.min.js'></script>"
external = []
results = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
    pg = b.new_page()
    def route(r):
        u = r.request.url
        if u.startswith("http://local.test/"):
            name = u.split("/")[-1] or "index"
            if name == "index": return r.fulfill(body=page_html, content_type="text/html")
            f = mermaid_js if name == "mermaid.min.js" else here / name
            if not f.is_file(): external.append("local-miss:" + name); return r.fulfill(status=404, body="")
            return r.fulfill(path=str(f))
        external.append(u); r.abort()
    pg.route("**/*", route)
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)[:200]))
    pg.goto("http://local.test/")
    pg.evaluate("""h => { window.mermaid.initialize(Object.assign({startOnLoad: false, securityLevel: 'strict', theme: 'dark', fontFamily: 'system-ui, sans-serif'}, h ? {} : {htmlLabels: false, flowchart: {htmlLabels: false}})); window.__pwnedFn = () => { window.__pwned = 'fn'; }; }""", html_labels)
    for group, corpus in (("valid", VALID), ("malformed", MALFORMED), ("hostile", HOSTILE)):
        for name, src in corpus.items():
            t = time.time()
            r = pg.evaluate("""async ([id, src]) => {
                const t0 = performance.now();
                try {
                    const timeout = ms => new Promise((_, no) => setTimeout(() => no(new Error('timeout ' + ms + 'ms')), ms));
                    const ok = await Promise.race([mermaid.parse(src, {suppressErrors: true}), timeout(8000)]);
                    if (!ok) return {ok: false, stage: 'parse', ms: performance.now() - t0};
                    const {svg} = await Promise.race([mermaid.render('m' + id, src), timeout(8000)]);
                    const d = new DOMParser().parseFromString(svg, 'image/svg+xml');
                    const bad = [...d.querySelectorAll('*')].filter(n => n.localName === 'script' || n.localName === 'iframe' || [...n.attributes].some(a => /^on/i.test(a.name) || /javascript:/i.test(a.value)));
                    const leftovers = [...document.body.children].filter(n => n.id !== 'out' && n.tagName !== 'SCRIPT').length;
                    return {ok: true, ms: performance.now() - t0, bytes: svg.length, unsafe: bad.map(n => n.outerHTML.slice(0, 120)), leftovers};
                } catch (e) { return {ok: false, stage: 'render', error: String(e.message || e).slice(0, 160), ms: performance.now() - t0}; }
            }""", [f"{group}_{name}", src])
            r["pwned"] = pg.evaluate("window.__pwned || null")
            results[f"{group}/{name}"] = r
    # concurrency: 20 parallel renders
    conc = pg.evaluate("""async (srcs) => { const t0 = performance.now(); const rs = await Promise.allSettled(srcs.map((s, i) => mermaid.render('c' + i, s))); return {ok: rs.filter(r => r.status === 'fulfilled').length, n: rs.length, ms: performance.now() - t0}; }""", list(VALID.values())[:20])
    results["concurrency"] = conc
    # svg-as-img rendering check: draw a few as <img> data URIs and verify they decode
    imgs = pg.evaluate("""async (srcs) => { const out = []; for (const [i, s] of srcs.entries()) { const {svg} = await mermaid.render('i' + i, s); const img = new Image(); img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg); try { await img.decode(); out.push([img.naturalWidth, img.naturalHeight]); } catch (e) { out.push('decode-fail'); } } return out; }""", list(VALID.values()))
    results["img_decode"] = dict(zip(VALID, imgs))
    results["external_requests"] = external
    results["page_errors"] = errors
    b.close()
json.dump(results, open(here / ("results_html_labels.json" if html_labels else "results_shipped.json"), "w"), indent=1)
v = [k for k in results if k.startswith("valid/")]
print("valid ok", sum(results[k]["ok"] for k in v), "/", len(v))
for k, r in results.items():
    if isinstance(r, dict) and "ok" in r and "/" in k:
        print(k, r.get("ok"), r.get("stage", ""), r.get("error", "")[:90], "ms=%.0f" % r["ms"], "unsafe=", r.get("unsafe"), "pwned=", r["pwned"], "left=", r.get("leftovers"))
print("conc", results["concurrency"]); print("img", results["img_decode"]); print("ext", external); print("errs", errors)
