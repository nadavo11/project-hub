"""Offline verification against the retained, unmodified author release files."""
import json
import unittest
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from adapters import aero


class InstalledSourceTest(unittest.TestCase):
    def test_geometry_and_semantic_round_trip(self):
        root = Path(__file__).resolve().parents[1]
        manifest = root / "data" / "aero" / "manifest.json"
        if not manifest.exists():
            self.skipTest("No locally installed release")
        scenes = json.loads(manifest.read_text())["scenes"]
        tested = 0
        for s in scenes:
            if not all(p.get("localUrl") for p in s["raw"]):
                continue
            with self.subTest(scene=s["id"]):
                raw = []
                for meta in s["raw"]:
                    f = root / meta["localUrl"].lstrip("/")
                    arr, details = aero.read(f)
                    self.assertEqual(meta["sha256"], details["sha256"])
                    raw.append(arr)
                g, labels = raw
                count = s["levels"][-1]["total"]
                rows = np.random.default_rng(s["sampleSeed"]).choice(len(g),count,replace=False)[:9]
                p = (root / s["levels"][0]["url"].lstrip("/")).read_bytes()[:9*20]
                records = np.frombuffer(p,np.dtype([("xyz","<f4",3),("rgb","u1",3),("cls","u1"),("normal","i1",3),("valid","u1")]))
                xyz = aero.columns(g[rows],"xyz")
                np.testing.assert_allclose(records["xyz"],xyz-np.array(s["origin"]),rtol=1e-6,atol=1e-6)
                np.testing.assert_array_equal(records["rgb"],aero.columns(g[rows],("red","green","blue")))
                tree = cKDTree(aero.columns(labels,"xyz"))
                _,indices = tree.query(xyz)
                rgb = aero.columns(labels[indices],("red","green","blue"))
                nearest = ((rgb[:,None,:] - np.array(aero.PALETTE))**2).sum(axis=2).argmin(axis=1)
                np.testing.assert_array_equal(records["cls"],nearest)
                if s["normalSource"]:
                    src = g[rows] if s["normalSource"]==s["raw"][0]["file"] else labels[indices]
                    normal = aero.columns(src,("nx","ny","nz"))
                    lengths = np.linalg.norm(normal,axis=1)
                    valid = np.isfinite(lengths) & (lengths>1e-8)
                    np.testing.assert_array_equal(records["valid"].astype(bool),valid)
                    np.testing.assert_allclose(records["normal"][valid]/127,normal[valid]/lengths[valid,None],atol=.004)
                tested += 1
        if not tested:
            self.skipTest("No retained PLY pairs")


if __name__ == "__main__":
    unittest.main()
