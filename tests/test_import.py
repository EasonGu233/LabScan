import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
import cv2
import numpy as np
from labscan.ocr.scan_core import line_angles,rectify,split_header,merge
from tests.test_alignment import line,grid
from labscan.data.review_data import Scan,Reader

class ImportRegression(unittest.TestCase):
    def test_joined_times(self):
        box=np.float32([[28,0],[100,0],[100,20],[28,20]])
        h=split_header("2026-06-0108:302026-06-0211:302026-06-0313:00",box,100,.99)
        result=merge([([h,line('血钾','4.1','4.2','4.3')],grid)])
        self.assertEqual(result['dates'],['2026-06-01','2026-06-02','2026-06-03'])
        self.assertEqual(result['times'],['08:30','11:30','13:00'])
        self.assertTrue(all(c['review'] for c in result['cells']))
        self.assertFalse(split_header('2026-06-0108:302026-06-',box,100,.99))
        badtime=split_header('2026-06-0108:302026-06-0209:303',box,100,.99)
        self.assertEqual([s.text for s in badtime],['2026-06-01','2026-06-02'])

    def test_false_rules(self):
        box=np.float32([[20,0],[100,0],[100,20],[20,20]])
        h=split_header(''.join(f'2026-06-0{i}08:30' for i in range(1,5)),box,100,.99)
        row=line('血钾','4.1','','')
        row[1].x=.3
        result=merge([([h,row],[0,.01,.02,.03,.98])])
        self.assertTrue(result['cells'][0]['review'])

    def test_hough_shapes(self):
        lines=np.int32([[0,10,200,12],[0,20,200,22],[5,0,5,200]])
        for arr in (lines,lines[:,None,:]):
            with patch.object(cv2,'HoughLinesP',return_value=arr):
                image=np.zeros((200,220,3),np.uint8)
                out,mat=rectify(image)
                self.assertEqual(image.shape,out.shape)
                self.assertFalse(np.allclose(mat,np.eye(3)))
        self.assertEqual(line_angles(None),[])
        self.assertEqual(line_angles(lines[:0]),[])

    def test_file_import(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'本地图片.png'
            reader=Reader()
            reader.ocr=object()
            job=Scan(reader,{'cbc':[str(path)]},1,False)
            job.run()
            self.assertIn('第 1 张 · 读取文件',job.error)
            self.assertNotIn(str(path),job.error)
            path.write_bytes(b'bad image')
            job.run()
            self.assertIn('解码图片',job.error)

