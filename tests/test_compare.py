import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
import cv2
import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication
from labscan.ui.linked_photos import LinkedLens,ColumnLink,column_frame
from labscan.ui.photo_view import PhotoIndex
from labscan.data.patient import Patient
from labscan.data.review_data import gap_images

def rect(x,y=40):
    return [[x-10,y],[x+10,y],[x+10,y+20],[x-10,y+20]]

class RepeatGap(unittest.TestCase):
    def test_morning_only(self):
        for descending in (True,False):
            days=['2026-10-19','2026-10-19','2026-10-20','2026-10-21']
            times=['08:00','15:00','10:00','11:00']
            if descending:
                days.reverse()
                times.reverse()
            cells=[]
            for i,t in enumerate(times,1):
                for code in (['WBC','PLT'] if t in ('08:00','11:00') else ['WBC']):
                    cells.append(dict(column=i,label=code,value='100',date=days[i-1],
                                      sources=[dict(page=1,box=rect(i*100),value='100')]))
            data={'cbc':dict(dates=days,times=times,cells=cells)}
            p=Patient()
            p.append(data)
            idx=PhotoIndex()
            pics={(1,'cbc',1):True}
            idx.add(1,data,pics)
            d='2026-10-20'
            for phase in ('unresolved','afternoon'):
                if phase=='afternoon':
                    p.choose(times.index('15:00')+1)
                table=p.table()
                before=table.tsv()
                self.assertEqual(table.rows[0][24],'-')
                for photos in (idx,None):
                    result=gap_images(p,table,(d,'PLT'),pics,photos)
                    self.assertTrue(result[0][3])
                    target=days.index(d)+1
                    self.assertEqual(result[0][4],target)
                    np.testing.assert_allclose(result[0][1],rect(100*target))
                self.assertEqual(before,p.table().tsv())

class Alignment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_offset_scale_and_drag(self):
        idx=PhotoIndex()
        src=(2,'cbc',1)
        head=(1,'cbc',1)
        idx.boxes[head]=[rect(x) for x in [250,450,650,850]]
        idx.centers[src]={1:[[100,200]],3:[[400,200]],4:[[550,200]]}
        frame=column_frame(idx,src,head,(800,1050),3,rect(400,190))
        self.assertEqual(frame,((400,150),(650,200)))
        s,h=LinkedLens(),LinkedLens()
        link=ColumnLink(s,h)
        for view,width,box in [(s,800,rect(400,190)),(h,1050,rect(650))]:
            view.resize(500,240)
            view.show()
            view.load(cv2.imencode('.png',np.zeros((350,width,3),np.uint8))[1].tobytes(),box)
        link.attach(frame)
        self.app.processEvents()
        def aligned():
            for j in [-2,-1,0,1]:
                x=s.mapFromScene(QPointF(400+150*j,200)).x()
                u=h.mapFromScene(QPointF(650+200*j,50)).x()
                self.assertLessEqual(abs(x-u),2)
        aligned()
        h.fit(False)
        aligned()
        for view in (s,h):
            view.zoom(1.25)
            aligned()
            bar=view.horizontalScrollBar()
            bar.setValue(bar.value()+80)
            aligned()
            link.zoom(view,.8,35,-15)
            aligned()
        y=h.verticalScrollBar().value()
        s.verticalScrollBar().setValue(s.verticalScrollBar().value()+30)
        self.assertEqual(y,h.verticalScrollBar().value())
        link.clear()
        s.close()
        h.close()

