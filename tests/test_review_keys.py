import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from unittest import TestCase
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt,QSettings,QTimer
from PySide6.QtWidgets import QApplication
from tempfile import TemporaryDirectory
from labscan.app import Workbench
from labscan.ui.review_keys import KeyDialog,DEFAULT,PREF
from tests.test_alignment import sample

class Bindings(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        w=self.w=Workbench(True)
        w.show()
        w.activateWindow()
        for i in range(4):
            w.patient.append({'cbc':sample('WBC' if i<2 else 'PLT','6',day='2026-06-0'+str(i+1))})
        w.refresh()
        self.app.processEvents()

    def tearDown(self):
        self.w.confirm_exit=lambda:True
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def test_defaults(self):
        w=self.w
        self.assertEqual(w.keys.keys,DEFAULT)
        w.value.setFocus()
        for key,mod in [(Qt.Key_Return,Qt.NoModifier),(Qt.Key_Right,Qt.NoModifier),
                        (Qt.Key_Return,Qt.ControlModifier),(Qt.Key_Enter,Qt.ControlModifier)]:
            QTest.keyClick(w.value,key,mod)
            self.app.processEvents()
        self.assertEqual(len(w.history),3)
        self.assertEqual(len(w.alerts),5)

    def test_configure_and_apply(self):
        w=self.w
        with TemporaryDirectory() as tmp:
            w.settings=QSettings(tmp+'/test.ini',QSettings.IniFormat)
            def configure():
                dlg=self.app.activeModalWidget()
                for field,k in zip(dlg.fields,[Qt.Key_F8,Qt.Key_F9,Qt.Key_F10]):
                    QTest.keyClick(field,k)
                dlg.save()
            QTimer.singleShot(40,configure)
            w.key_settings.click()
            self.assertEqual(w.settings.value(PREF,[],type=list),['F8','F9','F10','Left'])
            w.settings=None
            w.grid.right.setFocus()
            for k in (Qt.Key_F8,Qt.Key_F9,Qt.Key_F8,Qt.Key_F10):
                QTest.keyClick(w.grid.right,k)
            self.assertEqual(len(w.history),2)
            dlg=KeyDialog(w,w.keys.keys)
            dlg.fields[1].assign('F8')
            dlg.save()
            self.assertIn('同一',dlg.message.text())
            dlg.defaults()
            dlg.save()
            self.assertEqual(dlg.keys,DEFAULT)


    def test_back_and_draft(self):
        w=self.w
        w.focus_cell(*w.alerts[0])
        QTest.keyClick(w.grid.editor,Qt.Key_Left)
        self.assertEqual(w.point,w.alerts[-1])
        QTest.keyClick(w.grid.editor,Qt.Key_Right)
        self.assertEqual(w.point,w.alerts[0])
        before=w.patient.table().tsv()
        QTest.keyClicks(w.grid.editor,'7.5')
        self.assertEqual(w.value.text(),'7.5')
        self.assertEqual(w.patient.table().tsv(),before)
        QTest.keyClick(w.grid.editor,Qt.Key_Escape)
        self.assertEqual(w.value.text(),'6')
        QTest.keyClicks(w.grid.editor,'8.2')
        QTest.keyClick(w.grid.editor,Qt.Key_Return)
        self.assertEqual(w.patient.table().rows[0][23],'8.2')

    def test_midpoint(self):
        from labscan.data.review_data import gap_images
        from tests.test_alignment import head,grid,line
        from labscan.data.patient import Patient
        from labscan.ocr.scan_core import merge
        row=line('PLT','123','','125')
        for v,x in zip(row[1:],(100,300)):
            v.box=[[x,20],[x+40,20],[x+40,40],[x,40]]
        p=Patient()
        p.append({'cbc':merge([([head,row],grid)],separate_repeats=True)})
        point=('2026-06-02','PLT')
        pics={(1,'cbc',1):True,(1,'cbc',2):True}
        refs=gap_images(p,p.table(),point,pics)
        self.assertTrue(refs[0][3])
        self.assertEqual(refs[0][1],[[200,20],[240,20],[240,40],[200,40]])
        p.reports[3].cells[0]['sources'][0]['page']=2
        refs=gap_images(p,p.table(),point,pics)
        self.assertEqual(len(refs),2)
        self.assertFalse(any(x[3] for x in refs))
        self.assertFalse(gap_images(p,p.table(),point,{}))

    def test_layout_and_legend(self):
        w=self.w
        for size in (1260,1600,1920):
            w.resize(size,820)
            self.app.processEvents()
            self.assertAlmostEqual(w.side.width(),390,delta=3)
        for theme in (1,2):
            w.theme.setCurrentIndex(theme)
            self.assertEqual(len({x.styleSheet() for x in w.swatches.values()}),5)

    def test_missing_report(self):
        w=self.w
        for day in w.days[:2]:
            w.patient.append({'bio':sample('K','4',day=day)})
        w.refresh((w.days[2],'K'))
        QTest.keyClicks(w.grid.editor,'4.5')
        self.assertEqual(w.patient.table().rows[2][13],'-')
        QTest.keyClick(w.grid.editor,Qt.Key_Return)
        self.assertEqual(w.patient.table().rows[2][13],'4.5')
        w.rollback()
        self.assertEqual(w.patient.table().rows[2][13],'-')
