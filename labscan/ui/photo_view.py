"""Session-only links between source photos and their date headers."""
from pathlib import Path
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog,QVBoxLayout,QBoxLayout,QComboBox,QWidget
from labscan.ui.review_ui import Lens,button,label,row
from labscan.data.patient import TITLES
from labscan.ui.linked_photos import LinkedLens,ColumnLink,column_frame

def caption(key):
    batch,group,page=key
    return f'第 {batch} 批 · {TITLES[group]} · 图 {page}'

class PhotoIndex:
    def __init__(self):
        self.active={}
        self.dates={}
        self.centers={}
        self.links={}
        self.boxes={}
        self.masked=set()

    def add(self,batch,data,pictures):
        for group,result in data.items():
            headers=result.get('header_pages',{})
            for key in pictures:
                if key[:2]==(batch,group):
                    self.dates[key]=tuple(result.get('dates',()))
            for cell in result.get('cells',[]):
                for source in cell.get('sources',[]):
                    box=source.get('box')
                    if np.shape(box)==(4,2):
                        key=(batch,group,source['page'])
                        self.centers.setdefault(key,{}).setdefault(cell['column'],[]).append(
                            np.mean(box,axis=0).tolist())
            for page,boxes in headers.items():
                self.boxes[batch,group,page]=boxes
            if headers:
                self.active[group]=(batch,group,min(headers))
            elif 'origin' not in result:
                self.active.pop(group,None)
            target=self.active.get(group)
            if target:
                for key in pictures:
                    if key[:2]==(batch,group) and key not in self.boxes:
                        self.links[key]=target

    def date_box(self,key,col):
        boxes=self.boxes.get(key,[])
        return boxes[col-1] if col and 0<col<=len(boxes) else []

class HeaderStrip(Lens):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(76)
        self.setToolTip('表头原图局部 · 滚轮缩放，拖动查看。点击原图对照查看完整照片。')

    def fit(self,whole=False):
        if whole or not self.focus_box:
            return super().fit(whole)
        self.mode='crop'
        b=self.focus_box
        m=max(4,b.height()*.28)
        self.fitInView(b.adjusted(-m,-m,m,m),Qt.KeepAspectRatio)
        self.centerOn(b.center())

class PhotoPane(QWidget):
    def __init__(self):
        super().__init__()
        box=QVBoxLayout(self)
        box.setContentsMargins(0,0,0,0)
        self.name=label('','section')
        self.lens=LinkedLens()
        box.addWidget(self.name)
        box.addWidget(self.lens,1)
        self.locate=button('定位',self.focus)
        box.addLayout(row(button('适应窗口',lambda:self.lens.fit(True)),self.locate,None,
                          button('−',lambda:self.lens.zoom(.8)),button('＋',lambda:self.lens.zoom(1.25))))

    def focus(self):
        if self.box:
            self.lens.fit(False)

    def show_photo(self,name,raw,box=None,estimated=False):
        self.name.setText(name)
        self.raw,self.box,self.estimated=raw,box,estimated
        self.locate.setEnabled(bool(box))
        self.lens.load(raw,box,estimated)
        self.lens.fit(True)

class Gallery(QDialog):
    def __init__(self,w,active=False):
        super().__init__(w)
        self.setWindowTitle('照片浏览与对照')
        self.w=w
        self.paths={(0,g,i):path for g,paths in w.staged.items() for i,path in enumerate(paths,1)}
        self.items=list(self.paths)+sorted(w.pictures)
        self.resize(min(1370,w.screen().availableGeometry().width()-48),
                    min(870,w.screen().availableGeometry().height()-70))
        main=QVBoxLayout(self)
        self.picker=QComboBox()
        self.picker.setMinimumWidth(285)
        for key in self.items:
            if key in self.paths:
                text=f'待扫描 · {TITLES[key[1]]} · 图 {key[2]}'
            else:
                kind=('脱敏图' if key in w.photos.masked else '表头图' if key in w.photos.boxes
                      else '续图' if key in w.photos.links else '原图')
                text=caption(key)+' · '+kind
            self.picker.addItem(text)
        self.count=label('','live')
        self.toggle=button('左右对照',self.swap_layout)
        main.addLayout(row(self.picker,self.count,None,self.toggle,button('上一张',lambda:self.step(-1)),
                           button('下一张',lambda:self.step(1)),button('关闭',self.accept,'main')))
        self.source,self.header=PhotoPane(),PhotoPane()
        self.link=ColumnLink(self.source.lens,self.header.lens)
        self.views=QBoxLayout(QBoxLayout.TopToBottom)
        self.views.addWidget(self.header,1)
        self.views.addWidget(self.source,1)
        main.addLayout(self.views,1)
        main.addWidget(label('双图按日期列对齐，缩放和左右拖动同步，上下拖动独立。点击“定位”同时查看读数与日期。请注意屏幕隐私。'))
        self.picker.setCurrentIndex(self.items.index(w.current_photo) if (active or not self.paths) and w.current_photo in self.items else 0)
        self.picker.currentIndexChanged.connect(self.display)
        self.display(self.picker.currentIndex())

    def swap_layout(self):
        vertical=self.views.direction()==QBoxLayout.TopToBottom
        self.views.setDirection(QBoxLayout.LeftToRight if vertical else QBoxLayout.TopToBottom)
        self.toggle.setText('上下对照' if vertical else '左右对照')

    def step(self,by):
        self.picker.setCurrentIndex((self.picker.currentIndex()+by)%len(self.items))

    def display(self,i):
        self.link.clear()
        key=self.items[i]
        w=self.w
        self.count.setText(f'{i+1} / {len(self.items)}')
        self.header.hide()
        self.toggle.hide()
        try:
            raw=Path(self.paths[key]).read_bytes() if key in self.paths else w.pictures[key]
            active=key==w.current_photo
            self.source.show_photo('脱敏照片' if key in w.photos.masked else '原始照片',raw,
                                   w.photo_box if active else [],w.photo_estimated if active else False)
            header=w.photos.links.get(key)
            if header in w.pictures:
                self.header.show_photo('对应表头 · '+caption(header),w.pictures[header],
                                       w.photos.date_box(header,w.photo_col) if active else [])
                self.header.show()
                self.toggle.show()
                frame=column_frame(w.photos,key,header,
                    (self.source.lens.sceneRect().width(),self.header.lens.sceneRect().width()),
                    w.photo_col if active else None,w.photo_box if active else None)
                self.link.attach(frame)
        except (ValueError,OSError):
            self.source.name.setText('照片不可用')
            self.source.locate.setEnabled(False)
            self.source.lens.empty('无法读取照片，请检查本地文件。')

