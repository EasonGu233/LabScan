from unittest import TestCase
from io import BytesIO
from openpyxl import load_workbook
from labscan.ocr.scan_core import merge
from labscan.data.lab_export import identify,numeric,workbook
from tests.test_alignment import head,grid,line
from labscan.data.patient import Patient
from labscan.data.review_data import flags

class ReportLabels(TestCase):
    def test_english_first(self):
        for label in ['Y-谷氨酰转肽酶(GGT)','γ-谷氨酰转肽酶','酶（ggt）','误识别GGT','【GGT】']:
            self.assertEqual(identify(label,'bio'),'GGT')
        self.assertEqual(identify('肌配(CRES)','bio'),'CRES')
        self.assertEqual(identify('氢(CL)','bio'),'CL')
        self.assertEqual(identify('误识别(LYM%)','cbc'),'LYMP%')
        for label in ['单核细胞百分比(MONO%)','LYM#','RDW-CV','RDW','RDW%','NEUT#']:
            self.assertIsNone(identify(label,'cbc'))
        for label in ['肌酸激酶同工酶(CK-MB)','AST/ALT','(M-TP)','GGTX','白细胞(WBC)']:
            self.assertIsNone(identify(label,'bio'))

    def test_minus(self):
        for s in ['−4.2','-4.2','－4.2','— 4.2']:
            self.assertEqual(numeric(s,'K'),'4.2')
        self.assertEqual(numeric('<-2e-3','K'),'<2e-3')
        self.assertEqual(numeric('1e-4','K'),'1e-4')
        with self.assertRaises(ValueError):
            numeric('5-8','K')

    def test_sheet(self):
        page=([head,line('误字(GGT)','-43','−65','-')],grid)
        batch=merge([page],separate_repeats=True)
        self.assertTrue(all(c['sources'][0]['minus_removed'] for c in batch['cells']))
        p=Patient()
        p.append({'bio':batch})
        t=p.table()
        self.assertEqual([r[1] for r in t.rows],['43','65','-'])
        s=load_workbook(BytesIO(workbook(t))).active
        self.assertEqual(s['B2'].value,'γ-谷氨酰转肽酶\n(GGT)')
        self.assertEqual(s['B3'].value,43)
        self.assertEqual(s['B5'].value,'-')
        self.assertIn('RDW-SD',s['AA2'].value)

