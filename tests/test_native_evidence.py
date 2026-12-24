import json
from pathlib import Path
import tempfile
import unittest

from switchyard.native_evidence import SCHEMA, STAGES, bundle, sha


class NativeEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for i, fixture in enumerate(("island-wing", "offset-side-cap"), 1):
            p = self.root / f"native-turn-timing-dec24-v1-family-{i}"
            p.mkdir()
            summary = dict(schema="cedar.turn-timing-witness/v1", fixture=fixture,
                           matched_prefix=True, timing_reversal_witnessed=True)
            for tag, ticks in (("early", 82), ("late", 88)):
                arm = p / str(ticks)
                arm.mkdir()
                success = (i == 1) == (tag == "late")
                # Valid artificial witness, not a claim of running the game.
                logical = [0, 58, 76, 96, 96, 146, 187, 146+ticks, 196+ticks, 284]
                blocked = [0, 0, 17, 17, 17, 17, 17, 17, 17 if success else 21, 17 if success else 21]
                z = [0, -1.35, -1.38, -.91, -.91, -.91, -1.87, -2.8, -2.8, -2.973 if success else -2.8]
                rows = [dict(stage=s, state=[0, z[j], 0, logical[j], blocked[j], 0],
                             frame=dict(pass_frame=j, hashes={k:"0"*64 for k in ("colour.png", "z.f32.zlib", "sensor.json")}))
                        for j,s in enumerate(STAGES)]
                data = json.dumps(rows).encode()
                (arm / "result.json").write_bytes(data)
                summary[tag] = dict(lane_ticks=ticks, goal_pass=success, evidence_sha256=sha(data),
                                    endpoint_error_m=0 if success else .173, contacts=[0,0,0,0 if success else 4,0])
            (p / "audit.json").write_text(json.dumps(summary))
            (p / "gpu-events.json").write_text("[]")

    def test_nonnative_bridge_flags_and_contact_semantics(self):
        value = bundle(self.root)
        self.assertEqual(value["schema"], SCHEMA)
        self.assertFalse(value["comparison"]["forkable"])
        self.assertTrue(value["comparison"]["plan_only"])
        self.assertEqual(value["visibility"], "private-local")
        self.assertEqual(len(value["pairs"]), 2)
        p = value["pairs"][0]
        self.assertEqual(p["frames"][2]["early"]["blocked_ticks"], 17)
        self.assertEqual(p["frames"][2]["early"]["contacts"], 0)
        self.assertEqual(p["frames"][8]["early"]["contacts"], 4)
        self.assertFalse(p["early"]["passed"])
        self.assertTrue(p["late"]["passed"])
        self.assertEqual(p["frames"][-1]["late"]["logical_ticks"], 284)
        self.assertNotIn("image", p["frames"][-1]["late"])
        self.assertNotIn(str(self.root), json.dumps(value))

    def test_tampered_result_rejected(self):
        f = self.root / "native-turn-timing-dec24-v1-family-1/82/result.json"
        f.write_bytes(f.read_bytes().replace(b"approach", b"changed"))
        with self.assertRaisesRegex(ValueError, "audit digest"):
            bundle(self.root)

    def test_gpu_review_rejected(self):
        (self.root / "native-turn-timing-dec24-v1-family-1/gpu-events.json").write_text("[1]")
        with self.assertRaisesRegex(ValueError, "GPU event"):
            bundle(self.root)

    def test_wrong_grade_rejected(self):
        f = self.root / "native-turn-timing-dec24-v1-family-1/audit.json"
        g = json.loads(f.read_text())
        g["early"]["contacts"] = [4, 0, 0, 0, 0]
        f.write_text(json.dumps(g))
        with self.assertRaisesRegex(ValueError, "movement accounting"):
            bundle(self.root)

    def test_missing_requested_camera_still_fails_closed(self):
        with self.assertRaises(FileNotFoundError):
            bundle(self.root, True)


if __name__ == "__main__":
    unittest.main()
