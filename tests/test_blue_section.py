from types import SimpleNamespace
from unittest import TestCase
import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from labscan.ocr.scan_core import Word,VALUE
from labscan.ocr.screen_ocr import blue_section,retry

def image_of(symbol,color='blue',with_value=False):
    img=Image.new('RGB',(140,70),'white')
    pen=ImageDraw.Draw(img)
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',40)
    pen.text((6,4),symbol,font=font,fill=color)
    if with_value:
        pen.text((44,4),'5.2',font=font,fill='black')
    img=cv2.cvtColor(np.array(img),cv2.COLOR_RGB2BGR)
    return cv2.GaussianBlur(img,(5,5),1)

def read_icon(text,reread,with_value=True):
    image=image_of('§',with_value=with_value)
    label=Word('WBC',.1,20,1,[])
    w=Word(text,.5,20,.99,[[0,0],[139,0],[139,69],[0,69]])
    ocr=SimpleNamespace(recognize_txt=lambda p:SimpleNamespace(txts=reread,scores=[.99,.99]))
    retry(image,[[label,w]],ocr,VALUE)
    return w

class StatusGlyph(TestCase):
    def test_color_and_shape(self):
        self.assertTrue(blue_section(image_of('§')))
        for digit in '0123456789S':
            self.assertFalse(blue_section(image_of(digit)),digit)
        for color in ('red','black'):
            self.assertFalse(blue_section(image_of('§',color)))

    def test_alone(self):
        self.assertEqual(read_icon('5',[],False).text,'')

    def test_adjacent_value(self):
        for text in ('55.2','§5.2','S5.2','$5.2','5.2'):
            self.assertEqual(read_icon(text,['5.2','5.2']).text,'5.2')

    def test_ambiguous_digit(self):
        self.assertEqual(read_icon('55.2',['5.2','52']).text,'55.2')
        self.assertEqual(read_icon('§55.2',['5.2','5.2']).text,'55.2')

