import unittest
from labscan.ocr.scan_core import Word,merge,day

def sample(code='WBC', v='8.3', time='08:00', day='2026-06-03'):
    return dict(dates=[day], times=[time], cells=[dict(label=code, value=v, column=1, date=day)])

def line(*t):
    return [Word(v,x,10,0.99,[]) for x,v in zip([.1,.4,.64,.88],t) if v]

grid=[0,.28,.52,.76,1]
head=line('项目','2026-06-01','2026-06-02','2026-06-03')
data=line('血钾','0','','<4.5')
class Alignment(unittest.TestCase):
    def test_no_header(self):
        self.assertFalse(merge([([data],grid)])['cells'])

    def test_reversed(self):
        a=merge([([data],grid),([head,data],grid)])
        self.assertEqual([(c['column'],c['value'],len(c['sources'])) for c in a['cells']],[(1,'0',2),(3,'<4.5',2)])

    def test_wrong_window(self):
        self.assertFalse(merge([([head,data],grid),([line('项目','2026-06-02')],grid)])['cells'])

    def test_crop(self):
        self.assertFalse(merge([([head],grid),([data],grid[:-1])])['cells'])

    def test_no_lines(self):
        r=merge([([head,data],[])])
        self.assertTrue(r['issues'] and len(r['cells'])==2 and all(c['review'] for c in r['cells']))

    def test_dates(self):
        self.assertIsNone(day('2025-02-29'))
        self.assertEqual(day('2024年2月29日'),'2024-02-29')

    def test_repeat(self):
        h=line('项目','2026-06-01','2026-06-01','2026-06-03')
        a=merge([([h,line('血钾','4.1','4.2','')],grid)])
        self.assertEqual(len(a['cells']),2)
        self.assertTrue(all(c['review'] for c in a['cells']))

if __name__=='__main__':
    unittest.main()
