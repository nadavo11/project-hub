"""Run SoftCache's real decision rule (softcache.method) on an ILLUSTRATIVE staleness signal.
No model is run: raw rel-L1 per node is a smooth synthetic curve, so counts are not measurements.
Run with an interpreter that has the softcache package (and torch) installed."""
import json, math
from softcache.method import Config, decide, regrid_tail

N = 50
base = [1.0 - k / N for k in range(N)] + [0.0]      # linear flow-matching sigmas 1 -> 1/N, then 0


def raw_signal(sigma):  # illustrative: volatile early, calm middle, rising slightly at the end
    return 0.11 + 0.35 * math.exp(-((1 - sigma) / 0.06)) + 0.06 * (1 - sigma) ** 2


def run(cfg):
    sig, i, acc, out = list(base), 0, 0.0, []
    while sig[i] > 0:
        s, s_next = sig[i], sig[i + 1]
        raw = raw_signal(s) if i else 0.0
        acc += raw
        a, jf = decide(cfg, i, s, raw, acc)
        if a == "fresh":
            acc = 0.0
        if a == "jump":
            s_next = max(0.0, s + jf * (s_next - s))
            sig = regrid_tail(sig, i, s_next)
        out.append({"i": i, "sigma": s, "next": s_next, "action": a, "jf": jf, "raw": raw})
        i += 1
    return out


res = {"base": base,
       "hard": run(Config(tau=0.8, beta=0.5, jf_max=1.0)),    # jf_max = 1 -> never jumps: refresh/reuse only
       "soft": run(Config(tau=0.8, beta=0.5)),
       "note": "illustrative raw signal; decide()/regrid_tail() from softcache.method; tau=0.8, beta=0.5, jf_max=8"}
json.dump(res, open("schedule.json", "w"), indent=1)
for k in ("hard", "soft"):
    acts = "".join(x["action"][0].upper() for x in res[k])
    print(k, len(acts), acts, "fresh:", acts.count("F"))
