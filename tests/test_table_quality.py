import unittest
from tests.test_alignment import line,grid
from labscan.ocr.scan_core import merge
from labscan.data.patient import Patient
from labscan.data.review_data import flags

class DailyReview(unittest.TestCase):
    def test_repeat_is_independent_of_confidence(self):
        h=line('项目','2026-06-01','2026-06-01','2026-06-03')
        page=([h,line('血钾','4.1','4.2','4.3')],grid)
        batch=merge([page],separate_repeats=True)
        self.assertFalse(any(c['review'] for c in batch['cells']))
        p=Patient()
        p.append({'bio':batch},{'bio':(b'a',)})
        self.assertEqual(flags(p)['2026-06-01','K'],'复查')
        self.assertEqual(flags(p)['2026-06-03','K'],'疑似误扫')
        p.choose(p.groups()['2026-06-01','bio'][0].uid)
        self.assertNotIn(('2026-06-01','K'),flags(p))
        another=([h,line('血钾','4.9','','')],grid)
        conflict=merge([page,another],separate_repeats=True)
        self.assertTrue(conflict['cells'][0]['review'])
        self.assertIsNone(conflict['cells'][0]['value'])

