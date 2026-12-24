import pathlib
import tempfile
import unittest

from switchyard import demo
from switchyard.atlas import compare
from switchyard.replay import audit, read_receipt
from switchyard.report import bundle, render

class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = pathlib.Path(self.tmp.name)
        demo.make(self.p)

    def test_report_escapes_script_terminator_and_refuses_overwrite(self):
        r = read_receipt(self.p/"yard.json")
        r["scenario"] = "</script><script>unexpected()</script>"
        out = self.p/"preview.html"
        render(bundle(audit(r),None),out)
        s = out.read_text(encoding="utf-8")
        self.assertNotIn("<script>unexpected()",s)
        self.assertIn(r"\u003c/script>",s)
        self.assertIn("connect-src 'none'",s)
        with self.assertRaises(FileExistsError):
            render(bundle(audit(r),None),out)

    def test_reversed_checkpoint_claim_is_not_linked(self):
        r = audit(read_receipt(self.p/"yard.json"))
        a = compare(self.p/"candidate.safetensors",self.p/"baseline.safetensors")
        self.assertEqual(bundle(r,a)["score_matches"],[False,False])

if __name__ == "__main__":
    unittest.main()
