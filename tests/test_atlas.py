import math
import pathlib
import tempfile
import unittest

from switchyard.atlas import compare
from switchyard.replay import audit, read_receipt

from switchyard import demo

class AtlasTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)
        demo.make(self.root)
        self.a=self.root/"baseline.safetensors"
        self.b=self.root/"candidate.safetensors"

    def test_demo_matches_report_and_shapes(self):
        report=audit(read_receipt(self.root/"yard.json"))
        vals=compare(self.a,self.b)
        self.assertEqual(vals["baseline_checkpoint"],report["scores"][0]["baseline_checkpoint"])
        self.assertEqual(vals["candidate_checkpoint"],report["scores"][0]["candidate_checkpoint"])
        rows={r["name"]:r for r in vals["tensors"]}
        self.assertEqual(rows["encoder.weight"]["changed"],0)
        self.assertAlmostEqual(rows["recovery.weight"]["l2"],math.sqrt(.49+.16+.01+.09),places=6)
        self.assertEqual(rows["recovery.weight"]["changed"],4)

    def test_extra_or_truncated_data(self):
        original=self.b.read_bytes()
        for data in (original+b"x",original[:-1],b"x"*10):
            self.b.write_bytes(data)
            with self.assertRaises(ValueError): compare(self.a,self.b)

    def test_zero_base_and_shape_mismatch(self):
        demo.tensorfile(self.a,{"a":[0.,0.],"b":[1.],"c":[2.]})
        demo.tensorfile(self.b,{"a":[0.,1.],"b":[1.,2.],"d":[4.]})
        rows={row["name"]:row for row in compare(self.a,self.b)["tensors"]}
        self.assertIsNone(rows["a"]["relative_l2"])
        self.assertIsNone(rows["a"]["cosine"])
        self.assertEqual(rows["b"]["status"],"shape mismatch")
        self.assertEqual(rows["c"]["status"],"removed")
        self.assertEqual(rows["d"]["status"],"added")

    def test_nonfinite_is_not_a_number(self):
        demo.tensorfile(self.b,{"encoder.weight":[1.,2.,3.,float("nan")]})
        r=compare(self.a,self.b)["tensors"][0]
        self.assertIn("non-finite",r["status"])
        self.assertNotIn("l2",r)

if __name__=="__main__":
    unittest.main()
