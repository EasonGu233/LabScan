from unittest import TestCase
from io import BytesIO
import numpy as np
from openpyxl import load_workbook
from labscan.data.lab_export import identify,workbook
from labscan.data.patient import Patient
from tests.test_alignment import head,grid,line
from labscan.ocr.scan_core import Word,merge,day
from labscan.ocr.table_geometry import straighten,wrapped_dates
from labscan.ocr.screen_ocr import remove_icons

class ScreenTable(TestCase):
    def test_mxd(self):
        for text in ['MXD','单核细胞百分比（MXD%）']:
            self.assertEqual(identify(text,'cbc'),'MXD%')
        for text in ['MXD#','混合细胞计数(MXD)','单核细胞百分比','MONO%']:
            self.assertIsNone(identify(text,'cbc'))
        p=Patient()
        p.append({'cbc':merge([([head,line('MXD','5.1','5.2','5.3')],grid)],separate_repeats=True)})
        ws=load_workbook(BytesIO(workbook(p.table()))).active
        self.assertIn('MXD%',ws['AC2'].value)
        self.assertEqual(ws['AC3'].value,5.1)

    def test_wrapped(self):
        top=line('日期','2026-04-','2026-05-','2026-05-')
        base=line('','3008:10','0109:01','0211-20')
        wrapped_dates([top,base],day)
        r=merge([([top,base,line('MXD','3','4','5')],grid)])
        self.assertEqual(r['dates'],['2026-04-30','2026-05-01','2026-05-02'])
        self.assertEqual(r['times'],['08:10','09:01','11:20'])

    def test_partial_header(self):
        a=line('日期','2026-02-','2026-03-','2026-03-')
        b=line('','3008:10','0109:01','0208:11')
        wrapped_dates([a,b],day)
        self.assertFalse(merge([([a,b,line('MXD','3','4','5')],grid)])['cells'])

    def test_skew_and_boxes(self):
        words=[Word(str(i),x,50*i+30*x,.99,[[10,30]]) for i in range(5) for x in np.linspace(.1,.9,10)]
        straighten(words,18)
        self.assertLess(np.ptp([w.y for w in words[:10]]),2)
        self.assertEqual(words[0].box,[[10,30]])

    def test_shifted_continuation(self):
        for n in (10,20):
            header=[Word(f'2026-01-{j+1:02}',x,1,.99,[]) for j,x in enumerate(np.linspace(.20,.90,n))]
            def page(count):
                return [[Word(label,.05,i,.99,[])]+[Word(str(10*i+j),x,i,.99,[])
                        for j,x in enumerate(np.linspace(.18,.92,count)) if i!=3 or j!=4]
                        for i,label in enumerate(['WBC','PLT','HGB'],1)]
            r=merge([(page(n),[]),([header],[])],separate_repeats=True)
            got={(c['label'],c['column']):c['value'] for c in r['cells']}
            expected={(label,j+1):str(10*i+j) for i,label in enumerate(['WBC','PLT','HGB'],1)
                      for j in range(n) if i!=3 or j!=4}
            self.assertEqual(got,expected)
            self.assertFalse(merge([([header],[]),(page(30-n),[])])['cells'])

    def test_icon_evidence(self):
        a,b=np.eye(2)
        self.assertEqual(remove_icons('5123',{'left':a},[(1,a),(1,a),(2,b)]),'5123')
        self.assertEqual(remove_icons('5123',{'left':a},[(1,a),(2,a)]),'123')
        self.assertEqual(remove_icons('5.1',{'left':a},[(1,a),(2,a)]),'5.1')

