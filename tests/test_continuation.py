from unittest import TestCase
from labscan.data.patient import Patient
from labscan.data.review_data import merge_window,flags,sources
from tests.test_alignment import line,head,grid

class ContinuedScan(TestCase):
    def setUp(self):
        self.p=Patient()

    def add(self,rows,group='cbc',key=None):
        batch=merge_window([(rows,grid)],self.p.windows.get(group))
        self.p.append({group:batch},{group:(key or str(self.p.count).encode(),)})

    def test_separate_columns(self):
        self.add([head,line('WBC','4','5','6')])
        self.add([line('PLT','210','','220')],key=b'x')
        self.add([line('PLT','210','','220')],key=b'x')
        self.add([line('HGB','100','110','120')])
        self.assertFalse(self.p.pending)
        a,b,c=self.p.reports.values()
        self.assertNotIn('PLT',b.readings())
        self.assertEqual(c.readings()['HGB'],{'120'})
        self.assertEqual([s[:3] for s in sources(a,'PLT')],[(2,'cbc',1)])

    def test_header_only(self):
        self.add([head])
        self.assertFalse(self.p.reports)
        self.add([line('WBC','4','5','6')])
        self.add([line('HGB','110','111','112')])
        self.assertEqual(len(self.p.reports),3)

    def test_repeat_day(self):
        self.add([line('日期','2026-06-01','2026-06-01','2026-06-02'),line('WBC','4','5','6')])
        self.add([line('HGB','110','111','112')])
        self.assertEqual(len(self.p.pending),1)
        self.assertEqual(self.p.reports[2].readings()['HGB'],{'111'})

    def test_separate_groups_and_changed_date(self):
        self.add([head,line('WBC','4','5','6')])
        with self.assertRaises(ValueError): self.add([line('K','4','5','6')],'bio')
        self.p.move(1,'2026-05-31')
        with self.assertRaises(ValueError): self.add([line('HGB','4','5','6')])

    def test_new_window(self):
        self.add([head,line('WBC','4','5','6')])
        self.add([line('日期','2026-05-01','2026-05-02','2026-05-03'),line('WBC','3','4','5')])
        self.add([line('HGB','110','111','112')])
        self.assertNotIn('HGB',self.p.reports[1].readings())
        self.assertEqual(self.p.reports[4].readings()['HGB'],{'110'})

    def test_conflicting_data(self):
        self.add([head,line('WBC','4','5','6')])
        self.add([line('WBC','7','5','6')])
        self.assertEqual(flags(self.p)['2026-06-01','WBC'],'冲突')

