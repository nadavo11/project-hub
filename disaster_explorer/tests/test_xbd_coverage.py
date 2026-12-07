import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adapters"))
from xbd import CLASSES, coverage, rasterize


def rect(left, top, right, bottom):
    return [(left, top), (right, top), (right, bottom), (left, bottom), (left, top)]


class FootprintTest(unittest.TestCase):
    def test_holes_nested_duplicate_and_conflicting_grades(self):
        masks = {c:[0]*8 for c in CLASSES}
        rasterize(masks["no-damage"], [rect(-1,-1,6,6), rect(2,2,4,4)], 8)
        rasterize(masks["no-damage"], [rect(0,0,1,1)], 8)  # already inside the outer footprint
        rasterize(masks["major-damage"], [rect(2,2,5,4)], 8)
        rasterize(masks["destroyed"], [rect(2,2,3,3)], 8)  # nested damage stays one damaged pixel
        rasterize(masks["un-classified"], [rect(0,0,1,1)], 8)
        a=coverage(masks,8,4)
        self.assertEqual(a["exclusivePixels"], dict(noDamage=29,damaged=4,unclassified=0,conflict=3,unlabeled=28))
        self.assertEqual(a["classUnionPixels"]["no-damage"],32)
        self.assertEqual(a["cells"][0],[11,4,0,1])

    def test_empty_and_half_pixel_edges(self):
        masks = {c:[0]*4 for c in CLASSES}
        self.assertEqual(coverage(masks,4,2)["exclusivePixels"]["unlabeled"],16)
        rasterize(masks["minor-damage"],[rect(.5,.5,1.5,1.5)],4)
        self.assertEqual(coverage(masks,4,2)["cells"],[[0,1,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0]])


if __name__ == "__main__":
    unittest.main()
