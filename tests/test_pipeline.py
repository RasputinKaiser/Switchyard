import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from switchyard.pipeline import pipeline, read_plan, check_cuda
from switchyard.run_report import make_run_report

PLAN=Path(__file__).resolve().parents[1]/"examples"/"training.json"

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)
        self.plan=read_plan(PLAN)
        self.out=self.p/"run"

    def test_preview_creates_nothing(self):
        with patch("subprocess.Popen") as spawn:
            self.assertEqual(pipeline(self.plan,self.out)["processes_started"],0)
            spawn.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_three_real_stages_and_auditable_checkpoint_chain(self):
        result=pipeline(self.plan,self.out,True)
        self.assertEqual(result["status"],"complete")
        self.assertEqual(len({r["checkpoint_sha256"] for r in result["stages"]}),3)
        for a,b in zip(result["stages"],result["stages"][1:]):
            self.assertEqual(a["checkpoint_sha256"],b["input_checkpoint_sha256"])
        rows=[json.loads(x) for x in (self.out/"events.jsonl").read_text().splitlines()]
        self.assertEqual(sum(r["event"]=="stage_finished" for r in rows),3)
        self.assertEqual(rows[-1]["event"],"run_finished")
        self.assertEqual(sorted(r["elapsed_seconds"] for r in rows),[r["elapsed_seconds"] for r in rows])
        p=make_run_report(self.out,self.p/"run.html")
        self.assertIn("Training metrics are not held-out",p.read_text())

    def test_failed_stage_skips_successors(self):
        d=copy.deepcopy(self.plan)
        d["stages"][0]["args"]=["-c","raise SystemExit(7)"]
        r=pipeline(d,self.out,True)
        self.assertEqual(r["status"],"failed")
        self.assertEqual(r["stages"][0]["exit_code"],7)
        self.assertFalse((self.out/"posttrain").exists())

    def test_deadline_stops_stage(self):
        d=copy.deepcopy(self.plan)
        d["stages"][0].update(args=["-c","import time;time.sleep(5)"],seconds=1)
        r=pipeline(d,self.out,True)
        self.assertIn("time limit",r["error"])
        self.assertFalse((self.out/"posttrain").exists())

    def test_gpu_guard_failure_is_fail_closed(self):
        d=copy.deepcopy(self.plan)
        d["device"]="cuda"
        with patch("switchyard.pipeline.sys.platform","darwin"),patch("subprocess.Popen") as spawn:
            r=pipeline(d,self.out,True)
            self.assertEqual(r["status"],"failed")
            spawn.assert_not_called()
        self.assertEqual(r["stages"],[])

if __name__ == "__main__":
    unittest.main()
