from unittest import TestCase
from labscan.data.child_ranges import default_rules,validate,in_band,needs_check
from labscan.data.lab_export import CODES
from labscan.data.review_data import flags
from labscan.data.patient import Patient
from labscan.ocr.scan_core import merge
from labscan.ocr.screen_ocr import denoise,screen_rescue
from tests.test_alignment import line,head,grid
import numpy as np

class ChildChecks(TestCase):
    def test_rescue_gate(self):
        y,x=np.mgrid[:512,:512]
        gray=(140+56*np.cos(2*np.pi*(x*.16+y*.14))).astype(np.uint8)
        original=np.repeat(gray[:,:,None],3,axis=2)
        self.assertIsNone(screen_rescue(np.full_like(original,220)))
        self.assertLess(screen_rescue(original).std(),original.std()/3)

    def test_unit_mismatch(self):
        result=merge([([head,line('血钾','4.5mg/dL','','')],[])])
        self.assertEqual(result['cells'][0]['sources'][0]['unit'],'mg/dL')
        p=Patient()
        p.append({'bio':result})
        self.assertEqual(flags(p)['2026-06-01','K'],'存疑')

    def test_limits(self):
        rules=validate(default_rules())
        self.assertEqual(set(rules),set(CODES))
        for code,(unit,a,b) in rules.items():
            if a:
                self.assertTrue(in_band(dict(value=a,code=code),rules))
                self.assertTrue(in_band(dict(value=b,code=code),rules))
            else:
                self.assertTrue(needs_check(dict(code=code,value='25',review=True),rules))
        for v in ['<4.3','4.3%','1.99','7.51',None]:
            self.assertFalse(in_band(dict(value=v,code='K'),rules))
        self.assertFalse(in_band(dict(value='4.5',code='K',sources=[dict(unit='mg/dL')]),rules))
        rules['K']=['mmol/L','5.1','4.2']
        with self.assertRaises(ValueError):
            validate(rules)

    def test_queue_and_export(self):
        for v,suspect,expected in [('4.5',True,'区间内'),('5.2',True,'区间内'),('9.2',True,'存疑'),('5.2',False,None),('4.5',False,None)]:
            p=Patient()
            d='2026-07-01'
            p.append({'bio':dict(dates=[d],cells=[dict(label='血钾',column=1,date=d,value=v,review=suspect)])})
            self.assertEqual(flags(p).get((d,'K')),expected)
            self.assertEqual(bool(p.table().warnings),expected=='存疑')
            self.assertEqual(p.table().rows[0][13],v)
            p.revise(1,'K',v)
            self.assertEqual(flags(p)[d,'K'],'已核对')
            self.assertFalse(p.table().warnings)

    def test_conflict_even_when_inside(self):
        r=merge([([head,line('血钾','*4.3','',''),line('血钾','4.4','','')],grid)],separate_repeats=True)
        p=Patient()
        p.append({'bio':r})
        self.assertEqual(flags(p)['2026-06-01','K'],'冲突')
        self.assertEqual(p.table().rows[0][13],'-')

    def test_no_spillover(self):
        r=merge([([head,line('血钾','4.4','6.3',''),line('血氯','??8','','')],grid)],separate_repeats=True)
        self.assertTrue(r['issues'])
        self.assertFalse(any(c['review'] for c in r['cells']))

    def test_periodic_noise(self):
        y,x=np.mgrid[:64,:128]
        wave=np.cos(2*np.pi*(x*31/128+y*16/64))
        src=(150+55*wave).astype(np.uint8)
        out=denoise(np.repeat(src[:,:,None],3,axis=2))
        self.assertEqual(out.shape,(64,128,3))
        self.assertTrue(np.isfinite(out).all())

