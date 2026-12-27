from unittest import TestCase
import cv2
import numpy as np
from labscan.ocr.blank_cells import high_confidence_blanks
from labscan.data.patient import Patient
from labscan.data.review_data import flags
from tests.test_compare import rect

class VisualEmpty(TestCase):
    def setUp(self):
        self.image=np.full((200,400,3),245,np.uint8)
        self.days=['2026-10-19','2026-10-20','2026-10-21']
        self.result=dict(dates=self.days,cells=[])
        for i,code in enumerate(['PLT','WBC','HGB']):
            for j in [1,2,3]:
                if j==2 and not i: continue
                y=40+i*50
                cv2.putText(self.image,'6',(100*j-5,y+15),0,.5,(0,0,0))
                self.result['cells'].append(dict(label=code,value='6',date=self.days[j-1],column=j,
                    sources=[dict(page=1,box=rect(100*j,y),score=.99,value='6')]))

    def check(self):
        return high_confidence_blanks(self.result,'cbc',lambda _:self.image)

    def test_auto_empty_and_correction(self):
        self.result['empty_codes']=self.check()
        p=Patient()
        p.append({'cbc':self.result})
        key=(self.days[1],'PLT')
        self.assertEqual(flags(p)[key],'图像空白')
        self.assertFalse(p.table().gaps)
        self.assertEqual(p.table().rows[1][24],'-')
        p.revise(2,'PLT','210')
        self.assertEqual(p.table().rows[1][24],'210')
        self.assertEqual(flags(p)[key],'已核对')

    def test_missed_ink(self):
        for color in [(30,30,30),(182,182,182),(245,60,50)]:
            cv2.putText(self.image,'3',(225,55),0,.6,color,1)
            self.assertFalse(self.check())

    def test_weak_alignment(self):
        self.result['cells'][0]['sources'][0]['score']=.65
        self.assertFalse(self.check())

    def test_missing_column_support(self):
        self.result['cells']=self.result['cells'][:5]
        self.assertFalse(self.check())

