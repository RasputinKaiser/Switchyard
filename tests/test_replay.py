import copy
import pathlib
import unittest
from switchyard.replay import audit, read_receipt

EXAMPLE = pathlib.Path(__file__).resolve().parents[1] / 'examples' / 'yard.json'

class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.data = read_receipt(EXAMPLE)

    def test_matched(self):
        out = audit(self.data)
        self.assertTrue(out['qualified'])
        self.assertEqual(out['successful_branches'], ['left'])
        self.assertEqual(out['scores'][0]['delta_pp'], 25.0)

    def test_malformed_and_incomplete(self):
        for mutate in (
            lambda d: d['branches'].pop(),
            lambda d: d['branches'][0].update(status='incomplete'),
            lambda d: d['branches'][1]['frames'][0].update(view='0'*64),
            lambda d: d['branches'][1]['frames'][1].update(tick=0),
            lambda d: d['branches'][1]['frames'][-1].update(contacts=-1),
            lambda d: d['branches'][0]['frames'][-1].update(x=float('nan')),
            lambda d: d['branches'][0].update(completed='true'),
        ):
            data = copy.deepcopy(self.data)
            mutate(data)
            with self.assertRaises(ValueError):
                audit(data)

    def test_eval_denominator_and_split_must_both_match(self):
        for key, val in [('total',25),('split','f'*64)]:
            data = copy.deepcopy(self.data)
            data['scores'][0]['candidate'][key] = val
            with self.assertRaises(ValueError):
                audit(data)

    def test_contacts_do_not_convert_into_success(self):
        data = copy.deepcopy(self.data)
        data['branches'][0]['frames'][-1]['contacts'] = 2
        self.assertEqual(audit(data)['successful_branches'], [])

if __name__ == '__main__':
    unittest.main()
