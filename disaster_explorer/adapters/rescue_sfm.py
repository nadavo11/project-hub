"""Bounded local three-view SfM trial. Run offline: python adapters/rescue_sfm.py"""
import hashlib
import itertools
import json
from pathlib import Path

import cv2 as cv
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/rescuenet"
OUT = DATA / "michael-train/sfm"
IDS = "10778 10779 10780 10782 10783 10784 10785 10786".split()
SIZE = (1500, 1125)
SEED = 417


def rounded(x):
    return round(float(x), 4)


def load_frames():
    manifest = json.loads((DATA / "manifest.json").read_text())
    scene = next(s for s in manifest["scenes"] if s["id"] == "michael-train")
    assert scene["split"] == "train"
    sift = cv.SIFT_create(nfeatures=5000)
    images, features, sources = {}, {}, []
    calibration = None
    for key in IDS:
        f = next(f for f in scene["frames"] if f["id"] == key)
        provenance = f["sourceMembers"]["image"]
        assert provenance["member"] == f"train-org-img/{key}.jpg"
        path = OUT.parent / f"{key}.jpg"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == provenance["sha256"]
        native = cv.imread(str(path), cv.IMREAD_COLOR | cv.IMREAD_IGNORE_ORIENTATION)
        assert native.shape[:2] == (f["height"], f["width"]) == (3000, 4000)
        xmp = f["metadata"]["xmp"]
        intr = [xmp[k] for k in ("CalibratedFocalLength", "CalibratedOpticalCenterX",
                                 "CalibratedOpticalCenterY")]
        assert calibration is None or intr == calibration
        calibration = intr
        images[key] = cv.resize(native, SIZE, interpolation=cv.INTER_AREA)
        kp, desc = sift.detectAndCompute(cv.cvtColor(images[key], cv.COLOR_BGR2GRAY), None)
        features[key] = np.float64([p.pt for p in kp]), desc
        sources.append(dict(id=key, member=provenance["member"], sha256=provenance["sha256"],
                            image=f["image"], keypoints=len(kp)))
    focal, cx, cy = calibration
    s = SIZE[0] / 4000
    K = np.array([[focal*s, 0, (cx+.5)*s-.5], [0, focal*s, (cy+.5)*s-.5], [0, 0, 1]])
    return images, features, sources, calibration, K


def ratio(a, b):
    pairs = cv.BFMatcher(cv.NORM_L2).knnMatch(a, b, k=2)
    return {m.queryIdx: m.trainIdx for m, n in pairs if m.distance < .75 * n.distance}


def project(X, R, t, K):
    cam = X @ R.T + t.ravel()
    pix = cam @ K.T
    return pix[:, :2] / pix[:, 2:], cam[:, 2]


def pair_trial(a, b, features, K):
    pa, da = features[a]
    pb, db = features[b]
    ab, ba = ratio(da, db), ratio(db, da)
    ij = np.array([(i, j) for i, j in ab.items() if ba.get(j) == i], int).reshape(-1, 2)
    # Repeated SIFT orientations can otherwise count a pixel more than once.
    seen_a, seen_b, keep = set(), set(), []
    for i, j in ij:
        u, v = tuple(np.round(pa[i], 1)), tuple(np.round(pb[j], 1))
        if u not in seen_a and v not in seen_b:
            seen_a.add(u)
            seen_b.add(v)
            keep.append((i, j))
    ij = np.array(keep, int).reshape(-1, 2)
    p, q = pa[ij[:, 0]], pb[ij[:, 1]]
    row = dict(frames=[a, b], mutualDistinct=len(ij), essentialInliers=0, homographyInliers=0,
               cheiral=0, filtered=0, offHomography=0, medianParallaxDeg=None,
               medianMaxReprojectionPx=None, seedEligible=False)
    accepted = np.zeros(len(ij), bool)
    state = dict(ij=ij, accepted=accepted)
    if len(ij) < 12:
        return row, state
    _, hm = cv.findHomography(p, q, cv.RANSAC, 2., maxIters=3000, confidence=.999)
    E, em = cv.findEssentialMat(p, q, K, method=cv.RANSAC, prob=.999, threshold=1.,
                                maxIters=3000)
    h = hm.ravel().astype(bool) if hm is not None else accepted.copy()
    row["homographyInliers"] = int(h.sum())
    if E is None or E.shape != (3, 3):
        return row, state
    row["essentialInliers"] = int(np.count_nonzero(em))
    n, R, t, mask = cv.recoverPose(E, p, q, K, mask=em.copy())
    row["cheiral"] = n
    ix = np.flatnonzero(mask.ravel())
    if not len(ix):
        return row, state
    P1, P2 = K @ np.eye(3, 4), K @ np.column_stack((R, t))
    xh = cv.triangulatePoints(P1, P2, p[ix].T, q[ix].T).T
    X = xh[:, :3] / xh[:, 3:]
    c2 = (-R.T @ t).ravel()
    cos = np.sum(X*(X-c2), axis=1) / (np.linalg.norm(X, axis=1)*np.linalg.norm(X-c2, axis=1))
    angle = np.degrees(np.arccos(np.clip(cos, -1, 1)))
    u, d1 = project(X, np.eye(3), np.zeros(3), K)
    v, d2 = project(X, R, t, K)
    err = np.maximum(np.linalg.norm(u-p[ix], axis=1), np.linalg.norm(v-q[ix], axis=1))
    good = (err <= 1.5) & (angle >= 2) & (d1 > 0) & (d2 > 0)
    accepted[ix[good]] = True
    row.update(filtered=int(good.sum()), offHomography=int(np.count_nonzero(accepted & ~h)),
               medianParallaxDeg=rounded(np.median(angle)),
               medianMaxReprojectionPx=rounded(np.median(err)))
    row["seedEligible"] = (row["filtered"] >= 50 and row["offHomography"] >= 20 and
                           row["offHomography"] >= .15 * row["filtered"])
    state.update(X=X[good], R=R, t=t, offPlaneModel=~h[accepted])
    return row, state


def links(states, a, b):
    if a < b:
        s = states[a, b]
        return dict(s["ij"][s["accepted"]])
    return {v: k for k, v in links(states, b, a).items()}


def validate_triplet(rows, states, features, K):
    candidates = []
    for r in rows:
        if not r["seedEligible"]:
            continue
        a, b = r["frames"]
        s = states[a, b]
        for c in IDS:
            if c in (a, b):
                continue
            ac, bc = links(states, a, c), links(states, b, c)
            common = [(k, ac[i]) for k, (i, j) in enumerate(s["ij"][s["accepted"]])
                      if i in ac and ac[i] == bc.get(j)]
            if len(common) >= 30:
                candidates.append((len(common), a, b, c, common))
    for _, a, b, c, common in sorted(candidates, reverse=True):
        s = states[a, b]
        tracks = np.array(common)
        X, uv = s["X"][tracks[:, 0]], features[c][0][tracks[:, 1]]
        order = np.random.default_rng(SEED).permutation(len(X))
        train, test = order[::2], order[1::2]
        ok, rv, tv, _ = cv.solvePnPRansac(X[train], uv[train], K, None, iterationsCount=500,
                                         reprojectionError=2., confidence=.999, flags=cv.SOLVEPNP_EPNP)
        if not ok:
            continue
        R = cv.Rodrigues(rv)[0]
        proj, depth = project(X, R, tv, K)
        err = np.linalg.norm(proj-uv, axis=1)
        good = (err <= 2.) & (depth > 0)
        if np.count_nonzero(good[test]) < max(12, .7*len(test)):
            continue
        model = dict(frames=[a, b, c], tripleTracks=len(X), pnpFitCandidates=len(train),
                     heldOutFromPnP=len(test), heldOutWithin2Px=int(good[test].sum()),
                     heldOutMedianErrorPx=rounded(np.median(err[test])), points=int(good.sum()),
                     worldToCamera=[dict(frame=key, R=rot.tolist(), t=trans.ravel().tolist())
                                    for key, rot, trans in [(a, np.eye(3), np.zeros(3)),
                                                            (b, s["R"], s["t"]), (c, R, tv)]])
        selected = tracks[good, 0]
        ij = s["ij"][s["accepted"]][selected]
        model["exportedOutsideSeedHomography"] = int(s["offPlaneModel"][selected].sum())
        return model, X[good], ij
    return None, None, None


def diagnostic(images, features, a, b, ij, title):
    scale = .48
    canvas = np.hstack([cv.resize(images[k], None, fx=scale, fy=scale, interpolation=cv.INTER_AREA)
                        for k in (a, b)])
    count = min(32, len(ij))
    for n in np.linspace(0, len(ij)-1, count).astype(int):
        i, j = ij[n]
        p, q = [np.rint(features[k][0][idx]*scale).astype(int) for k, idx in [(a, i), (b, j)]]
        q[0] += canvas.shape[1]//2
        cv.line(canvas, p, q, (40, 219, 247), 1, cv.LINE_AA)
        for pt in (p, q):
            cv.circle(canvas, pt, 4, (10, 20, 20), 2, cv.LINE_AA)
            cv.circle(canvas, pt, 3, (47, 246, 213), 1, cv.LINE_AA)
    canvas = cv.copyMakeBorder(canvas, 45, 35, 0, 0, cv.BORDER_CONSTANT, value=(23, 23, 23))
    for x, text in [(12, f"RescueNet train / {a}.jpg"), (canvas.shape[1]//2+12, f"{b}.jpg")]:
        cv.putText(canvas, text, (x, 29), cv.FONT_HERSHEY_SIMPLEX, .7, (235, 235, 235), 1, cv.LINE_AA)
    cv.putText(canvas, f"{count} of {len(ij)} {title}", (12, canvas.shape[0]-11),
               cv.FONT_HERSHEY_SIMPLEX, .58, (235, 235, 235), 1, cv.LINE_AA)
    assert cv.imwrite(str(OUT/"correspondences.jpg"), canvas)


def main():
    cv.setNumThreads(1)
    cv.setRNGSeed(SEED)
    OUT.mkdir(exist_ok=True)
    images, features, sources, calibration, K = load_frames()
    rows, states = [], {}
    for a, b in itertools.combinations(IDS, 2):
        r, states[a, b] = pair_trial(a, b, features, K)
        rows.append(r)
    model, X, ij = validate_triplet(rows, states, features, K)
    if model:
        a, b, _ = model["frames"]
        seed = next(r for r in rows if r["frames"] == [a, b])
        assessment = (f"Local three-view geometry passed. A single homography explains "
                      f"{seed['homographyInliers']}/{seed['mutualDistinct']} seed matches; "
                      f"{model['exportedOutsideSeedHomography']}/{model['points']} exported tracks "
                      "lie outside its 2px consensus. Relief is weakly constrained in planar regions; "
                      "this is not a terrain or building surface.")
        xy = np.rint(features[a][0][ij[:, 0]]).astype(int)
        colors = images[a][xy[:, 1], xy[:, 0], ::-1]
        with (OUT/"sparse.ply").open("w") as out:
            out.write(f"ply\nformat ascii 1.0\nelement vertex {len(X)}\n")
            out.write("property float x\nproperty float y\nproperty float z\n")
            out.write("property uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n")
            np.savetxt(out, np.column_stack((X, colors)), fmt="%.7f %.7f %.7f %d %d %d")
        model["export"] = "sparse.ply"
        diagnostic(images, features, a, b, ij, "three-view supported tracks (third image not shown)")
    else:
        assessment = "No triplet passed the geometry and withheld reprojection gates. No 3D export."
        (OUT/"sparse.ply").unlink(missing_ok=True)
        best = max(rows, key=lambda r: (r["filtered"], r["mutualDistinct"]))
        a, b = best["frames"]
        s = states[a, b]
        diagnostic(images, features, a, b, s["ij"][s["accepted"]], "two-view filtered matches")
    report = dict(schemaVersion=1, status="three-view-local" if model else "no-accepted-triplet",
                  source="https://doi.org/10.6084/m9.figshare.22825511.v1", split="train", sources=sources,
                  run=dict(command="python adapters/rescue_sfm.py", opencv=cv.__version__, numpy=np.__version__,
                           seed=SEED, workingSize=SIZE, pairCount=len(rows)),
                  calibration=dict(nativeSize=[4000, 3000], nativeFocalCxCyPx=calibration, workingK=K.tolist(),
                                   source="DJI XMP focal length and optical center; square pixels/no skew assumed. "
                                          "No distortion correction or independently validated calibration."),
                  method="All pairs: SIFT 5000, reciprocal L2 Lowe ratio <0.75; deduplicate locations. "
                         "RANSAC essential 1px and homography 2px; max 3000 iterations, confidence 0.999. "
                         "Median angle/max two-view reprojection error over recoverPose cheirality mask. "
                         "Filter: positive depth, angle >=2 degrees, max error <=1.5px. Seed: >=50 filtered, "
                         ">=20 and >=15% filtered outside dominant homography. Rank triplets by closed track count; "
                         "third pose fits only half the tracks; require >=12 and >=70% held-out within 2px. "
                         "Export points within 2px in third view. All thresholds at working resolution.",
                  limits="Bounded triplet, not whole-strip SfM. Local OpenCV camera axes: x right, y down, z "
                         "forward; first baseline = 1 arbitrary unit. No GPS/gimbal constraints, bundle adjustment, "
                         "metric scale, survey control or absolute accuracy. Third-view residuals test image "
                         "consistency, not position accuracy; held-out tracks also passed pairwise geometric selection.",
                  assessment=assessment, pairs=rows, reconstruction=model,
                  diagnostic=dict(image="correspondences.jpg", frames=[a,b]))
    (OUT/"report.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    print(report["status"], model and (model["frames"], model["points"]))


if __name__ == "__main__":
    main()
