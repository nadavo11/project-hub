"""Build the operator calibration page for the 18-item subset of the fresh workflow-selection set.

    python3 workflows/eval/calibration_page.py [--data DIR] [--out FILE]

The page is self-contained (no network). It shows one request at a time with its prior thread messages, collects
Direct / Repair / Software / Research choices (or several, when more than one is acceptable) and reveals the blind
annotators' labels only after every item is answered and the answers are locked. The result is a short line the
operator pastes back into the thread.
"""
import argparse
import base64
import html
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data" / "workflow-eval"
TASK = re.compile(r"AI-COMPLETE TASK #\d+\s*\n\s*TASK\s*\n(.*?)\n\s*\n\s*CONTEXT", re.S)


def headline(text):
    match = TASK.search(text or "")
    if match:
        return "AI-complete task: " + match.group(1).strip(), True
    text = (text or "").strip()
    if text.startswith("[attachment content]"):
        return text, False
    return text, False


def build(data_dir):
    fresh = json.loads((data_dir / "fresh_set.json").read_text())
    ids = json.loads((data_dir / "fresh_operator_subset.json").read_text())["ids"]
    by_id = {item["id"]: item for item in fresh["items"]}
    items, labels = [], {}
    for item_id in ids:
        item = by_id[item_id]
        head, wrapped = headline(item["text"])
        items.append({"id": item_id, "project": item.get("project") or "", "head": head[:4000],
                      "full": item["text"][:12000] if wrapped or len(item["text"]) > 4000 else "",
                      "history": [headline(h)[0][:1500] for h in item.get("context", {}).get("history", [])]})
        label = item["label"]
        labels[item_id] = {"mode": label["mode"], "variant": label.get("variant", ""), "votes": label.get("votes", []),
                           "agreement": label.get("agreement", "")}
    hidden = base64.b64encode(json.dumps(labels).encode()).decode()
    return PAGE.replace("__ITEMS__", json.dumps(items).replace("</", "<\\/")).replace("__LABELS__", hidden) \
        .replace("__N__", str(len(items))).replace("__SET__", html.escape(fresh.get("name", "fresh set")))


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Workflow calibration</title>
<style>
:root{--bg:#f7f7f5;--card:#fff;--ink:#1d2129;--mute:#646b76;--line:#e2e4e8;--acc:#2f6fdf;--ok:#1f8a4c;--warn:#b26a00;--bad:#c23b32}
@media (prefers-color-scheme:dark){:root{--bg:#15171b;--card:#1d2026;--ink:#e8eaee;--mute:#9aa1ad;--line:#2c3038;--acc:#6b9cff;--ok:#4cc184;--warn:#e0a040;--bad:#ff7a70}}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;background:var(--bg);color:var(--ink)}
main{max-width:860px;margin:0 auto;padding:16px}
header{display:flex;align-items:center;gap:12px;margin-bottom:12px}
h1{font-size:15px;margin:0;font-weight:600}.mute{color:var(--mute)}
.dots{display:flex;gap:4px;flex-wrap:wrap;margin-left:auto}
.dot{width:22px;height:22px;border-radius:6px;border:1px solid var(--line);background:var(--card);font-size:10px;cursor:pointer;color:var(--mute)}
.dot.done{background:var(--acc);border-color:var(--acc);color:#fff}.dot.cur{outline:2px solid var(--acc);outline-offset:1px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin-bottom:12px}
.req{white-space:pre-wrap;font-size:15px;max-height:280px;overflow:auto}
.meta{font-size:12px;color:var(--mute);margin-bottom:6px}
details{margin-top:8px}summary{cursor:pointer;color:var(--mute);font-size:12px}
.hist{white-space:pre-wrap;font-size:12.5px;border-left:3px solid var(--line);padding:4px 10px;margin:6px 0;color:var(--mute);max-height:160px;overflow:auto}
.choices{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
.choice{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:8px;padding:10px 8px;cursor:pointer;text-align:left;transition:border-color .12s,background .12s}
.choice b{display:block;font-size:14px}.choice span{font-size:11.5px;color:var(--mute)}
.choice[aria-pressed=true]{border-color:var(--acc);background:color-mix(in srgb,var(--acc) 12%,var(--card))}
.row{display:flex;gap:10px;align-items:center;margin-top:10px;flex-wrap:wrap}
.variant{display:none;gap:6px}.variant.on{display:flex}
.pill{border:1px solid var(--line);border-radius:99px;padding:3px 10px;background:none;color:var(--ink);cursor:pointer;font-size:12px}
.pill[aria-pressed=true]{border-color:var(--acc);color:var(--acc)}
button.primary{background:var(--acc);color:#fff;border:0;border-radius:8px;padding:8px 14px;cursor:pointer;font-weight:600}
button.ghost{background:none;border:1px solid var(--line);color:var(--ink);border-radius:8px;padding:7px 12px;cursor:pointer}
button:disabled{opacity:.45;cursor:default}
input[type=text]{flex:1;min-width:180px;border:1px solid var(--line);border-radius:8px;padding:7px 10px;background:var(--card);color:var(--ink)}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
.agree{color:var(--ok);font-weight:600}.differ{color:var(--bad);font-weight:600}
.code{font-family:ui-monospace,monospace;font-size:12.5px;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:10px;user-select:all;word-break:break-word}
.kpi{display:flex;gap:18px;margin:6px 0 12px}.kpi div b{display:block;font-size:20px}
@media (max-width:620px){.choices{grid-template-columns:repeat(2,1fr)}}
</style></head><body><main>
<header><h1>Workflow calibration</h1><span class="mute" id="count"></span><div class="dots" id="dots"></div></header>
<section id="ask"></section><section id="done" hidden></section>
</main><script>
const ITEMS = __ITEMS__;
const HIDDEN = "__LABELS__";
const MODES = [["direct","Direct","execute, verify, report"],["repair","Repair","reproduce → root cause → fix"],["software","Software","spec → plan → tasks"],["research","Research","exploration or protocol"]];
const SHORT = {direct:"D",repair:"R",software:"S",research:"X"};
const store = (() => { try { const k = "hub-calibration-v1"; localStorage.setItem(k + ":t", "1"); return { get: () => JSON.parse(localStorage.getItem(k) || "null"), set: v => localStorage.setItem(k, JSON.stringify(v)) }; } catch { return { get: () => null, set: () => {} }; } })();
let state = store.get() || { answers: {}, index: 0, locked: false };
const $ = id => document.getElementById(id);
const el = (tag, attrs = {}, ...kids) => { const n = document.createElement(tag); for (const [k, v] of Object.entries(attrs)) { if (k === "class") n.className = v; else if (k.startsWith("on")) n.addEventListener(k.slice(2), v); else n.setAttribute(k, v); } for (const kid of kids.flat()) if (kid != null) n.append(kid); return n; };
const answered = id => (state.answers[id]?.modes || []).length > 0;
function save() { store.set(state); }
function dots() {
  $("count").textContent = `${Object.keys(state.answers).filter(answered).length} / ${ITEMS.length} answered`;
  $("dots").replaceChildren(...ITEMS.map((it, i) => el("button", { class: `dot${answered(it.id) ? " done" : ""}${i === state.index && !state.locked ? " cur" : ""}`, title: it.id, onclick: () => { if (!state.locked) { state.index = i; render(); } } }, String(i + 1))));
}
function render() {
  dots();
  if (state.locked) return reveal();
  const it = ITEMS[state.index];
  const a = state.answers[it.id] || (state.answers[it.id] = { modes: [], multiple: false, variant: "", note: "" });
  const pick = mode => {
    if (a.multiple) a.modes = a.modes.includes(mode) ? a.modes.filter(m => m !== mode) : [...a.modes, mode];
    else a.modes = a.modes[0] === mode ? [] : [mode];
    save(); render();
  };
  const choices = el("div", { class: "choices", role: "group", "aria-label": "Workflow" }, MODES.map(([m, label, hint]) =>
    el("button", { class: "choice", "aria-pressed": String(a.modes.includes(m)), onclick: () => pick(m) }, el("b", {}, label), el("span", {}, hint))));
  const variant = el("div", { class: `variant${a.modes.includes("research") ? " on" : ""}` }, el("span", { class: "mute" }, "Research:"),
    ["exploratory", "confirmatory"].map(v => el("button", { class: "pill", "aria-pressed": String(a.variant === v), onclick: () => { a.variant = a.variant === v ? "" : v; save(); render(); } }, v)));
  const multi = el("label", {}, el("input", { type: "checkbox", ...(a.multiple ? { checked: "" } : {}), onchange: e => { a.multiple = e.target.checked; if (!a.multiple) a.modes = a.modes.slice(0, 1); save(); render(); } }), " Multiple acceptable");
  const note = el("input", { type: "text", placeholder: "Optional note (why)", value: a.note || "", oninput: e => { a.note = e.target.value; save(); } });
  const all = ITEMS.every(x => answered(x.id));
  const nav = el("div", { class: "row" },
    el("button", { class: "ghost", onclick: () => { state.index = Math.max(0, state.index - 1); save(); render(); }, ...(state.index === 0 ? { disabled: "" } : {}) }, "← Back"),
    state.index < ITEMS.length - 1 ? el("button", { class: "primary", onclick: () => { state.index++; save(); render(); }, ...(answered(it.id) ? {} : { disabled: "" }) }, "Next →") : null,
    el("span", { style: "flex:1" }),
    el("button", { class: "primary", onclick: () => { if (confirm("Lock your answers and reveal the annotators' labels? Answers cannot be changed afterwards.")) { state.locked = true; save(); render(); } }, ...(all ? {} : { disabled: "", title: "Answer every item first" }) }, "Lock & reveal labels"));
  const card = el("div", { class: "card" },
    el("div", { class: "meta" }, `${it.id} · item ${state.index + 1} of ${ITEMS.length}${it.project ? " · project " + it.project : ""}`),
    el("div", { class: "req" }, it.head),
    it.full ? el("details", {}, el("summary", {}, "Full message as sent"), el("div", { class: "hist" }, it.full)) : null,
    it.history.length ? el("details", {}, el("summary", {}, `Prior messages in this thread (${it.history.length})`), it.history.map(h => el("div", { class: "hist" }, h))) : el("div", { class: "meta", style: "margin-top:8px" }, "First message in its thread."));
  const q = el("div", { class: "card" }, el("div", { class: "meta" }, "Which workflow should the agent use for this request?"), choices,
    el("div", { class: "row" }, multi, variant), el("div", { class: "row" }, note), nav);
  $("ask").replaceChildren(card, q);
}
function code() {
  return "CAL1 " + ITEMS.map(it => { const a = state.answers[it.id]; const v = a.modes.includes("research") && a.variant ? (a.variant[0] === "e" ? "e" : "c") : ""; return `${it.id}:${a.modes.map(m => SHORT[m]).join("+")}${v}${a.note ? '"' + a.note.replace(/["\s]+/g, " ").trim().slice(0, 80) + '"' : ""}`; }).join(" ");
}
function reveal() {
  $("ask").hidden = true; const box = $("done"); box.hidden = false;
  const labels = JSON.parse(atob(HIDDEN));
  let agree = 0;
  const rows = ITEMS.map(it => { const a = state.answers[it.id], l = labels[it.id]; const ok = a.modes.includes(l.mode); agree += ok;
    return el("tr", {}, el("td", {}, it.id), el("td", {}, it.head.slice(0, 90) + (it.head.length > 90 ? "…" : "")),
      el("td", {}, a.modes.join(" / ") + (a.variant ? ` (${a.variant})` : "")),
      el("td", {}, l.mode + (l.variant ? ` (${l.variant})` : ""), el("div", { class: "meta" }, `votes ${l.votes.join(", ")}`)),
      el("td", { class: ok ? "agree" : "differ" }, ok ? "agree" : "differ")); });
  const text = code();
  box.replaceChildren(el("div", { class: "card" },
    el("div", { class: "kpi" }, el("div", {}, el("b", {}, `${agree}/${ITEMS.length}`), el("span", { class: "mute" }, "agree with annotator consensus")),
      el("div", {}, el("b", {}, String(ITEMS.filter(it => state.answers[it.id].modes.length > 1).length)), el("span", { class: "mute" }, "multiple acceptable"))),
    el("div", { class: "meta" }, "Paste this line into the thread so the agent can score it (copy button or select the text):"),
    el("div", { class: "code", id: "code" }, text),
    el("div", { class: "row" }, el("button", { class: "primary", onclick: async e => { try { await navigator.clipboard.writeText(text); e.target.textContent = "Copied"; } catch { const r = document.createRange(); r.selectNodeContents($("code")); getSelection().removeAllRanges(); getSelection().addRange(r); e.target.textContent = "Selected — press Ctrl+C"; } } }, "Copy result"))),
    el("div", { class: "card" }, el("table", {}, el("thead", {}, el("tr", {}, ["Item", "Request", "You", "Annotators", ""].map(h => el("th", {}, h)))), el("tbody", {}, rows))));
}
render();
</script></body></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    out = args.out or args.data / "calibration.html"
    out.write_text(build(args.data), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
