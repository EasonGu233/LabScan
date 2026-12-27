from unittest import TestCase
from types import SimpleNamespace
import cv2
import numpy as np
from labscan.ocr.scan_core import Word
from labscan.ocr.report_edge import attach_codes,split_references
from labscan.ocr.screen_ocr import target

def word(text,x,y=45):
    return Word(text,x,y,.99,[[0,y-15],[90,y-15],[90,y+15],[0,y+15]])

class ReportEdge(TestCase):
    def test_label(self):
        row=[word('天门冬氨酸氨基',.06),word('20.00',.4),word('35.00',.6),word('42.00',.8)]
        lower=word('转移酶(AST)',.06,80)
        attach_codes([row,[lower]])
        self.assertEqual(target(row[0].text),'AST')

    def test_not_a_wrapped_label(self):
        for name in ('天门冬氨酸氨基','血清白蛋白'):
            row=[word(name,.06),word('20.00',.4),word('35.00',.6),word('42.00',.8)]
            attach_codes([row,[word('转移酶(AST)',.06,140)]])
            self.assertEqual(row[0].text,name)

    def run_edge(self,text,reads,with_gap=True):
        img=np.full((80,1000,3),255,np.uint8)
        for x in ([820,835,850,865,920,935,950,965] if with_gap else range(820,976,15)):
            cv2.rectangle(img,(x,24),(x+9,48),(0,0,0),-1)
        item=Word(text,.90,35,.99,[[810,15],[990,15],[990,60],[810,60]])
        row=[word('GLU',.05),word('3.45',.55),word('4.20',.72),item]
        ocr=SimpleNamespace(recognize_txt=lambda patches:SimpleNamespace(txts=reads,scores=[.99]*3))
        split_references(img,[row],ocr)
        return item

    def test_split_and_evidence(self):
        item=self.run_edge('4.503.5-6.1',['4.50','4.50','3.5-6.1'])
        self.assertEqual(item.text,'4.50')
        self.assertTrue(item.reread)
        self.assertLess(item.box[1][0],920)
        self.assertLess(item.x,.9)

    def test_no_guessing(self):
        raw='4.503.5-6.1'
        for reads in [('4.50','4.58','3.5-6.1'),('4.50','4.50','3.8-6.1')]:
            self.assertEqual(self.run_edge(raw,reads).text,raw)
        self.assertEqual(self.run_edge(raw,['4.50','4.50','3.5-6.1'],False).text,raw)
        self.assertEqual(self.run_edge('3.50-6.1',['3.5','3.5','0-6.1']).text,'3.50-6.1')
        self.assertEqual(self.run_edge('23.4510-30',['23.45','23.45','10-30']).text,'23.45')

