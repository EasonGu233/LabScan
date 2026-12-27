from unittest import TestCase
from labscan.data.patient import Patient
from labscan.data.review_data import flags
from tests.test_alignment import sample

class Gaps(TestCase):
    def setUp(self):
        self.p=Patient()
        self.days=['2026-01-0'+str(i) for i in range(1,5)]
        for i,d in enumerate(self.days):
            self.p.append({'cbc':sample('WBC' if i<2 else 'PLT','0',day=d)})

    def test_half_and_zero(self):
        table=self.p.table()
        self.assertEqual(len(table.gaps),4)
        self.assertEqual(table.gaps[self.days[3],'WBC'],2)
        self.assertTrue(any('WBC 缺失' in msg for msg in table.warnings))
        self.assertNotIn('缺失',table.tsv())

    def test_less_than_half(self):
        self.p.append({'bio':sample('K','4',day='2026-01-05')})
        self.assertFalse(self.p.table().gaps)

    def test_gas_and_confirmation(self):
        a,b,c,d=self.days
        self.p.gas={a:'21',b:'22',c:'-'}
        self.assertNotIn((c,'HCO3-'),self.p.table().gaps)
        self.assertIn((d,'HCO3-'),self.p.table().gaps)
        self.p.checked_gaps.add(self.p.gap_key(d,'HCO3-'))
        self.assertNotIn((d,'HCO3-'),self.p.table().gaps)
        self.assertEqual(flags(self.p)[d,'HCO3-'],'已核对')

    def test_no_report(self):
        a,b,c,d=self.days
        for day in (a,b):
            self.p.append({'bio':sample('K','4',day=day)})
        self.assertIn((c,'K'),self.p.table().gaps)
        self.p.checked_gaps.add(self.p.gap_key(c,'K'))
        self.assertNotIn((c,'K'),self.p.table().gaps)
        self.p.append({'bio':sample('K','5',day=c)})
        self.assertNotIn((c,'K'),flags(self.p))

    def test_pending_first(self):
        d=self.days[2]
        self.p.append({'cbc':sample('HGB','120',day=d)})
        self.assertNotIn((d,'WBC'),self.p.table().gaps)
        self.assertEqual(flags(self.p)[d,'WBC'],'复查')

    def test_confirmed_empty(self):
        self.p.revise(3,'WBC','-')
        self.assertNotIn((self.days[2],'WBC'),self.p.table().gaps)
        self.assertEqual(flags(self.p)[self.days[2],'WBC'],'已核对')


    def test_exact_half_both_checks(self):
        t=self.p.table()
        self.assertEqual(len(t.sparse),4)
        self.assertEqual(len(t.gaps),4)
        self.assertEqual(flags(self.p)[self.days[0],'WBC'],'疑似误扫')
        self.assertTrue(any('误扫' in s for s in t.warnings))
        self.assertNotIn('误扫',t.tsv())

    def test_sparse_confirm_or_remove(self):
        self.p.append({'bio':sample('K','4',day='2026-01-05')})
        self.assertEqual(self.p.table().sparse['2026-01-05','K'],1)
        self.p.revise(5,'K','4')
        self.assertNotIn(('2026-01-05','K'),self.p.table().sparse)
        self.p.revise(5,'K','-')
        self.assertEqual(self.p.table().rows[-1][13],'-')
        self.assertNotIn(('2026-01-05','K'),self.p.table().sparse)
        self.p.revise(5,'K','')
        self.assertIn(('2026-01-05','K'),self.p.table().sparse)

    def test_not_sparse_after_append(self):
        self.p.append({'cbc':sample('WBC','8',day='2026-01-05')})
        self.assertNotIn((self.days[0],'WBC'),self.p.table().sparse)
        self.assertIn((self.days[3],'WBC'),self.p.table().gaps)
        self.p.gas[self.days[0]]='21'
        self.assertNotIn((self.days[0],'HCO3-'),self.p.table().sparse)
