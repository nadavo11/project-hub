import json

A = "/home/nadavo/project-hub/skills/visual-communication/examples/pilot-f-chat/q3-feature-matching/after"
j = json.load(open(A + "/matches.json"))
pct = 100 * j["inl"] / j["n"]
corr = {
    "title": "SuperPoint + LightGlue on HPatches i_ajuntament 1→2 (real run)",
    "left": {"src": A + "/ajuntament_1.jpg", "label": "image 1"},
    "right": {"src": A + "/ajuntament_2.jpg", "label": "image 2"},
    "matches": j["m"],
    "max_lines": 300,
    "caption": (
        "Measured: %d LightGlue matches from 1305 / 1272 SuperPoint keypoints; %d (%.1f%%) lie within 3 px "
        "of the ground-truth homography H_1_2 (median error %.2f px). One illumination-change pair (640x480), "
        "official weights, default threshold 0.1. Source: pointmatch-atlas results/model-smoke/lightglue/result.npz; "
        "inlier flag computed against GT, not by RANSAC." % (j["n"], j["inl"], pct, j["med"])
    ),
}

ans = open(A + "/answer_template.md").read().replace("@@CORR@@", "```correspondences\n" + json.dumps(corr) + "\n```")
open(A + "/answer.md", "w").write(ans)
