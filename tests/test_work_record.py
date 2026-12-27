import unittest
import cv2
import numpy as np
from labscan.data.work_record import masked,protect,restore,write_new
from labscan.data.review_data import decode
from tempfile import TemporaryDirectory
from pathlib import Path

class LocalRecord(unittest.TestCase):
    def test_whitelist(self):
        a=np.full((220,430,3),241,dtype='uint8')
        a[0:20,:]=124
        raw=cv2.imencode('.png',a)[1].tobytes()+b'private-tag'
        box=[[130,90],[205,90],[205,110],[130,110]]
        data,x,y=masked(raw,[box],False)
        self.assertNotIn(b'private-tag',data)
        out=decode(data)
        self.assertTrue((out[:90]==(41,49,53)).all())
        self.assertTrue((out[95,148]==241).all())
        data,x,y=masked(raw,[box],True)
        self.assertEqual((x,y),(130,90))
        self.assertEqual(decode(data).shape,(21,76,3))
        self.assertIsNone(masked(raw,[[],[[0,0],[429,0],[429,219],[0,219]]],True))

    def test_protected_record(self):
        raw=b'synthetic-data-only'
        data=protect(raw)
        self.assertNotIn(raw,data)
        self.assertEqual(protect(data,True),raw)
        with self.assertRaises(ValueError):
            restore(b'incomplete')

    def test_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            name=Path(tmp)/'demo.labscan'
            write_new(name,b'first')
            with self.assertRaises(FileExistsError):
                write_new(name,b'second')
            self.assertEqual(name.read_bytes(),b'first')

