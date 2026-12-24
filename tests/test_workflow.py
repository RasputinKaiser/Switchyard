import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from switchyard.demo import digest, make, tensorfile
from switchyard.pipeline import preflight, read_plan, recipe_fingerprint
from switchyard.review import review

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT/"examples"/"training.json"

class Reviews(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.p = Path(t.name)
        make(self.p)
        self.receipt = self.p/"yard.json"
        self.data = json.loads(self.receipt.read_text())
        self.policy = self.p/"policy.json"
        self.rule = dict(schema="switchyard.review-policy/v1",
                         gain=[dict(name="New recovery skill", split=digest("New recovery skill"),min_gain_pp=25)],
                         retain=[dict(name="Earlier return skill",split=digest("Earlier return skill"),max_loss_pp=5)])
        self.policy.write_text(json.dumps(self.rule))
        self.b, self.c = self.p/"baseline.safetensors", self.p/"candidate.safetensors"

    def run_review(self):
        self.receipt.write_text(json.dumps(self.data))
        return review(self.receipt,self.b,self.c,self.policy)

    def test_synthetic_and_scripted_cannot_pass(self):
        for kind in ("synthetic","simulator-scripted"):
            self.data["evidence"] = kind
            r = self.run_review()
            self.assertEqual(r["decision"],"hold")
            self.assertFalse(r["can_promote"])

    def test_ready_remains_read_only(self):
        self.data["evidence"] = "simulator-policy" # A mock label for checking gate mechanics only.
        a,b = self.b.read_bytes(), self.c.read_bytes()
        r=self.run_review()
        self.assertEqual(r["decision"],"ready_for_review")
        self.assertFalse(r["can_promote"])
        self.assertEqual((a,b),(self.b.read_bytes(),self.c.read_bytes()))
        self.assertEqual(self.run_review(),r)

    def test_bound_checkpoint_and_split_fail_closed(self):
        self.data["evidence"] = "simulator-policy"
        self.rule["gain"][0]["split"] = digest("the wrong split")
        self.policy.write_text(json.dumps(self.rule))
        r=self.run_review()
        self.assertEqual(r["decision"],"hold")
        self.assertIn("split",r["results"][0]["detail"])
        self.rule["gain"][0]["split"] = digest("New recovery skill")
        self.policy.write_text(json.dumps(self.rule))
        tensorfile(self.c, {"different":[0,1]})
        r=self.run_review()
        self.assertEqual(r["decision"],"hold")
        self.assertIn("exact checkpoint",r["results"][0]["detail"])

    def test_regression_veto(self):
        self.data["evidence"]="simulator-policy"
        self.data["scores"][1]["candidate"]["passed"]=20
        self.assertEqual(self.run_review()["decision"],"hold")

    def test_missing_metric_or_policy_cannot_pass(self):
        self.data["evidence"]="simulator-policy"
        self.data["scores"].pop()
        self.assertEqual(self.run_review()["decision"],"needs_evidence")
        self.assertEqual(review(self.receipt)["decision"],"needs_evidence")

    def test_duplicate_scores_rejected(self):
        self.data["scores"] += [self.data["scores"][0]]
        with self.assertRaisesRegex(ValueError,"duplicate score"):
            self.run_review()

    def test_cli_receipt(self):
        r=subprocess.run([sys.executable,"-m","switchyard","review",str(self.receipt),
                          "--baseline",str(self.b),"--candidate",str(self.c),"--policy",str(self.policy)],
                         cwd=ROOT,capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(r.stdout)["decision"],"hold")

class Preflights(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.out=Path(t.name)/"run"
        self.plan=read_plan(PLAN)

    def test_preview_safe_and_deterministic_recipe_identity(self):
        with patch("subprocess.Popen") as p, patch("subprocess.run") as r:
            report=preflight(self.plan,self.out)
            p.assert_not_called()
            r.assert_not_called()
        self.assertTrue(report["ready"])
        self.assertFalse(self.out.exists())
        self.assertEqual(report["recipe_sha256"],recipe_fingerprint(self.plan))
        self.assertEqual(report["recipe_sha256"],recipe_fingerprint(dict(reversed(list(self.plan.items())))))

    def test_existing_path_refused_in_preview(self):
        self.out.mkdir()
        self.assertFalse(preflight(self.plan,self.out)["ready"])

    def test_gpu_preview_defers_live_guard(self):
        self.plan["device"]="cuda"
        guard=self.out.with_suffix(".ps1")
        guard.write_text("throw 'never execute this in preview'")
        with patch("switchyard.pipeline.sys.platform","win32"),patch("shutil.which",return_value="mock.exe"),patch("subprocess.run") as proc:
            report=preflight(self.plan,self.out,guard)
            proc.assert_not_called()
        self.assertFalse(report["ready"])
        self.assertTrue(report["requires_live_guard"])

    def test_cli_expected_hash_prevents_launch(self):
        args=[sys.executable,"-m","switchyard","train",str(PLAN),"--out",str(self.out),
              "--expect-recipe-sha256","0"*64,"--execute"]
        r=subprocess.run(args,cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(r.returncode,2)
        self.assertIn("recipe changed",r.stderr)
        self.assertFalse(self.out.exists())

    def test_synthetic_cpu_run_uses_preview_identity(self):
        args=[sys.executable,"-m","switchyard"]
        out=subprocess.check_output([*args,"preflight",str(PLAN),"--out",str(self.out)],cwd=ROOT,text=True)
        source=json.loads(out)
        before=source["recipe_sha256"]
        self.assertFalse(self.out.exists())
        out=subprocess.check_output([*args,"train",str(PLAN),"--out",str(self.out),
                                     "--expect-recipe-sha256",before,"--execute"],cwd=ROOT,text=True)
        self.assertEqual(json.loads(out)["recipe_sha256"],before)
        self.assertEqual(json.loads((self.out/"run.json").read_text())["status"],"complete")

if __name__=="__main__":unittest.main()
