from unittest import TestCase
from labscan.ui.photo_view import PhotoIndex
from labscan.data.review_data import merge_window
from labscan.ocr.scan_core import Word,split_header,day
from labscan.ocr.table_geometry import wrapped_dates
from tests.test_alignment import line,grid,head
import numpy as np

class PhotoLinks(TestCase):
    def test_unordered_and_chained(self):
        idx=PhotoIndex()
        result=merge_window([([line('WBC','3','4','5')],grid),([head],grid)])
        idx.add(1,{'cbc':result},[(1,'cbc',1),(1,'cbc',2)])
        self.assertEqual(idx.links[(1,'cbc',1)],(1,'cbc',2))
        self.assertNotIn((1,'cbc',2),idx.links)
        idx.add(2,{'bio':{'header_pages':{1:[]}}},[(2,'bio',1)])
        for n in (3,4):
            idx.add(n,{'cbc':{'origin':None}},[(n,'cbc',1)])
            self.assertEqual(idx.links[n,'cbc',1],(1,'cbc',2))
        idx.add(5,{'cbc':{'header_pages':{1:[]}}},[(5,'cbc',1)])
        idx.add(6,{'cbc':{'origin':None}},[(6,'cbc',1)])
        self.assertEqual(idx.links[6,'cbc',1],(5,'cbc',1))
        self.assertEqual(idx.links[3,'cbc',1],(1,'cbc',2))

    def test_multiple_headers(self):
        idx=PhotoIndex()
        idx.add(1,{'bio':{'header_pages':{1:[],3:[]}}},[(1,'bio',i) for i in range(1,4)])
        self.assertEqual(idx.links,{(1,'bio',2):(1,'bio',1)})

    def test_split_stamp_geometry(self):
        box=np.array([[40,5],[240,5],[240,25],[40,25]])
        words=split_header('2026-06-0108:302026-06-0211:30',box,300,.98)
        self.assertEqual(words[0].header_box[1][0],140)
        self.assertEqual(words[1].header_box[0][0],140)

    def test_wrapped_header_box(self):
        rows=[[Word(t,x,y,1,[[x*100,y],[x*100+15,y],[x*100+15,y+10],[x*100,y+10]])
               for x in (.3,.6)] for t,y in [('2026-05-',10),('0112:30',21)]]
        wrapped_dates(rows,day)
        self.assertEqual(rows[0][0].header_box[2][1],31)

