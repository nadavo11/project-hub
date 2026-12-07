import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from split_audit import audit


class MembershipAudit(unittest.TestCase):
    def test_shared_parent_even_when_units_are_distinct(self):
        rows = [{"split": role, "unit": role, "parent": parents, "event": "Ian"}
                for role, parents in (("train", ["mosaic-a", "mosaic-b"]),
                                      ("val", ["mosaic-b"]), ("test", ["mosaic-c"]))]
        r = audit(rows, ["unit", "parent"])
        self.assertEqual(r["identity_gate"], "conflict")
        self.assertEqual(r["pairs"]["train:val"]["parent"]["examples"],
                         [{"id": "mosaic-b", "train": "train", "val": "val"}])
        self.assertEqual(r["pairs"]["val:test"]["modality"]["status"], "unknown")
        self.assertEqual(audit(rows, ["unit"])["identity_gate"], "passed on listed identities")

    def test_empty_split_or_missing_ids_never_establish_disjointness(self):
        rows = [{"split": role, "unit": role} for role in ("train", "test")]
        r = audit(rows, ["unit", "parent"])
        self.assertEqual(r["identity_gate"], "incomplete")
        self.assertEqual(r["pairs"]["train:val"]["unit"]["status"], "unknown")
        self.assertEqual(r["pairs"]["train:test"]["parent"]["missing_rows"], [1, 1])

    def test_grouped_manifest_must_agree_with_row_roles(self):
        groups = {role: [{"split": role, "unit": role}] for role in ("train", "val", "test")}
        self.assertEqual(audit({"splits": groups}, ["unit"])["identity_gate"], "passed on listed identities")
        groups["test"][0]["split"] = "train"
        with self.assertRaisesRegex(ValueError, "enclosing test"):
            audit({"splits": groups}, ["unit"])
