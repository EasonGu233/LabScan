"""Register the two views by original report column, without changing image pixels."""
from PySide6.QtCore import QPointF,QTimer
from PySide6.QtGui import QTransform
from PySide6.QtWidgets import QGraphicsView
import numpy as np
from labscan.ui.review_ui import Lens

def column_frame(index,key,header,widths,active=None,box=None):
    # Prefer the selected row over a global estimate when the photo is skewed.
    dates={i:float(np.mean(poly,axis=0)[0]) for i,poly in
           enumerate(index.boxes.get(header,[]),1) if np.shape(poly)==(4,2)}
    center=np.mean(box,axis=0) if np.shape(box)==(4,2) else None
    points={}
    for col,hits in index.centers.get(key,{}).items():
        pts=np.asarray(hits)
        if center is not None:
            nearby=pts[abs(pts[:,1]-center[1])<max(12,np.ptp(np.asarray(box)[:,1])*.8)]
            if len(nearby): pts=nearby
        points[col]=float(np.median(pts[:,0]))
    if active and center is not None:
        points[active]=float(center[0])
    def spacing(xs):
        cols=sorted(xs)
        if len(cols)<2: return None
        return float(np.median([(xs[b]-xs[a])/(b-a) for i,a in enumerate(cols) for b in cols[i+1:]]))
    sw,hw=widths
    hp=spacing(dates)
    if not hp or hp<=0: hp=hw/max(len(index.dates.get(key,[])),1)
    sp=spacing(points)
    expected=hp*sw/hw
    if not sp or not .65*expected<sp<1.5*expected: sp=expected
    # The centers and pitch are expressed in each photo's own pixel coordinates.
    common=sorted(set(dates)&set(points))
    if active in common:
        return ((points[active],sp),(dates[active],hp))
    if common:
        mid=common[len(common)//2]
        return ((float(np.median([points[c]-(c-mid)*sp for c in common])),sp),
                (dates[mid],hp))
    return ((sw/2,sp),(hw/2,hp))

class LinkedLens(Lens):
    link=None
    def fit(self,whole=False):
        if self.link:
            self.link.fit(whole)
        else:
            super().fit(whole)

    def zoom(self,factor):
        if self.link:
            self.link.zoom(self,factor,0,0)
        else:
            super().zoom(factor)

    def wheelEvent(self,event):
        if not self.link:
            return super().wheelEvent(event)
        offset=event.position()-QPointF(self.viewport().rect().center())
        self.link.zoom(self,1.25 if event.angleDelta().y()>0 else .8,offset.x(),offset.y())
        event.accept()

    def resizeEvent(self,event):
        if self.link:
            QGraphicsView.resizeEvent(self,event)
            self.link.resized()
        else:
            super().resizeEvent(event)

class ColumnLink:
    def __init__(self,source,header):
        self.views=(source,header)
        self.busy=False
        self.mode='whole'
        self.timer=QTimer(source)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.layout)
        for v in self.views:
            v.horizontalScrollBar().valueChanged.connect(lambda _,view=v:self.pan(view))

    def clear(self):
        self.timer.stop()
        for v in self.views: v.link=None

    def attach(self,frame):
        self.frame=frame
        self.bounds=[v.sceneRect() for v in self.views]
        self.busy=True
        try:
            for v,r in zip(self.views,self.bounds):
                # Extra canvas lets a column near either edge stay aligned while zoomed.
                v.link=self
                v.setSceneRect(r.adjusted(-3*r.width(),-3*r.height(),3*r.width(),3*r.height()))
        finally:
            self.busy=False
        self.fit(True)
        self.resized()

    def resized(self):
        self.timer.start(0)

    def layout(self):
        if self.views[0].link is not self: return
        if self.mode=='zoom':
            self.render()
        else:
            self.fit(self.mode=='whole')

    def vertical(self):
        return [v.mapToScene(v.viewport().rect().center()).y() for v in self.views]

    def pan(self,v):
        if self.busy or v.link is not self or not hasattr(self,'scale'): return
        i=self.views.index(v)
        origin,pitch=self.frame[i]
        self.position=(v.mapToScene(v.viewport().rect().center()).x()-origin)/pitch
        self.mode='zoom'
        self.ys=self.vertical()
        self.busy=True
        try:
            other=self.views[1-i]
            x,p=self.frame[1-i]
            other.centerOn(x+self.position*p,self.ys[1-i])
        finally:
            self.busy=False

    def fit(self,whole):
        self.mode='whole' if whole else 'focus'
        if whole:
            left=min(-x/p for x,p in self.frame)
            right=max((r.width()-x)/p for r,(x,p) in zip(self.bounds,self.frame))
            self.position=(left+right)/2
            self.scale=min(min((v.viewport().width()-10)/(right-left),
                               (v.viewport().height()-10)*pitch/r.height())
                           for v,r,(_,pitch) in zip(self.views,self.bounds,self.frame))
            self.ys=[r.center().y() for r in self.bounds]
        else:
            self.position=0
            self.scale=min(v.viewport().width()/2.7 for v in self.views)
            self.ys=[v.focus_box.center().y() for v in self.views]
        self.scale=max(.01,self.scale)
        self.render()

    def render(self):
        self.busy=True
        try:
            for v,(x,p),y in zip(self.views,self.frame,self.ys):
                v.setTransform(QTransform.fromScale(self.scale/p,self.scale/p))
                v.centerOn(x+self.position*p,y)
        finally:
            self.busy=False

    def zoom(self,v,factor,dx,dy):
        old=self.scale
        new=old*factor
        if any(not .012<new/p<30 for _,p in self.frame): return
        self.mode='zoom'
        self.ys=self.vertical()
        self.position+=dx*(1/old-1/new)
        self.ys[self.views.index(v)]+=dy*self.frame[self.views.index(v)][1]*(1/old-1/new)
        self.scale=new
        self.render()

