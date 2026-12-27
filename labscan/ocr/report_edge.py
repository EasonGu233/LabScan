"""Separate visibly joined result / reference cells before column assignment."""
import re
import cv2
import numpy as np
from labscan.ocr.screen_ocr import target,clean,denoise

def attach_codes(rows):
    # Some labels wrap within the first column. A lower line must carry a
    # complete, recognized code and cannot have measurements of its own.
    for upper,lower in zip(rows,rows[1:]):
        if not upper or len(lower)!=1 or len(upper)<4: continue
        name,suffix=upper[0],lower[0]
        if max(name.x,suffix.x)>.14 or abs(name.x-suffix.x)>.045: continue
        if not name.box or target(name.text) or '/' in name.text: continue
        if len(re.findall(r'[\u4e00-\u9fff]',name.text))<3: continue
        if not re.search(r'[(（][A-Za-z][A-Za-z0-9%\-]*[)）]$',suffix.text): continue
        code=target(suffix.text)
        if not code or target(name.text+suffix.text)!=code: continue
        if not 0<suffix.y-name.y<=1.55*np.ptp(np.asarray(name.box)[:,1]): continue
        if sum(bool(re.search(r'\d',v.text)) for v in upper[1:])<3: continue
        name.text+=suffix.text
        name.score=min(name.score,suffix.score)

def edge_cut(patch):
    # Require two distinct blocks of ink separated by a wide vertical gutter.
    h,w=patch.shape[:2]
    if h<14 or w<2.3*h or w>9*h: return None
    g=cv2.GaussianBlur(cv2.cvtColor(patch,cv2.COLOR_BGR2GRAY),(3,3),.8)
    ink=g<np.percentile(g,85)-43
    cols=np.flatnonzero(ink.sum(0)>h*.07)
    if len(cols)<8: return None
    gaps=np.diff(cols)
    i=int(gaps.argmax())
    left,right=cols[i],cols[i+1]
    if gaps[i]<max(.38*h,.085*w) or not .19*w<left<.73*w: return None
    if left-cols[0]<.65*h or cols[-1]-right<.7*h: return None
    if np.count_nonzero(gaps>.78*gaps[i])!=1: return None
    return int((left+right)//2)

def split_references(image,rows,ocr):
    if not hasattr(ocr,'recognize_txt'): return
    patches=[]
    work=[]
    width=image.shape[1]
    for row in rows:
        if len(row)<4 or not target(row[0].text): continue
        item=row[-1]
        if item.x<.82 or not item.box: continue
        raw=re.sub(r'\s+','',clean(item.text)).replace('–','-').replace('－','-')
        if not re.fullmatch(r'\d+\.[\d.]+-\d+(?:\.\d+)?',raw): continue
        x,y,w,h=cv2.boundingRect(np.int32(item.box))
        if min(x,y)<0 or w<30 or h<14: continue
        patch=image[y:y+h,x:x+w]
        if patch.size==0: continue
        cut=edge_cut(patch)
        if not cut: continue
        value=patch[:,:cut]
        reference=patch[:,cut:]
        patches.extend([value,denoise(value),reference])
        work.append((item,raw,x,y,cut,patch.shape[0],row))
    if not work: return
    try:
        out=ocr.recognize_txt(patches)
    except (ValueError,RuntimeError,cv2.error):
        # An optional local reread must not discard other valid cells.
        return
    if len(out.txts)!=len(patches) or len(out.scores)!=len(patches): return
    for i,(item,raw,x,y,cut,h,row) in enumerate(work):
        n=i*3
        first,second,interval=(re.sub(r'\s+','',clean(v)) for v in out.txts[n:n+3])
        if first!=second or min(out.scores[n:n+2])<.88: continue
        if not re.fullmatch(r'\d+\.\d+',first): continue
        if not re.fullmatch(r'\d+(?:\.\d+)?-\d+(?:\.\d+)?',interval): continue
        if first+interval!=raw or out.scores[n+2]<.80: continue
        # A single decimal point before the dash can also occur in an
        # ordinary reference range. Require matching precision in that row.
        if raw.split('-')[0].count('.')==1:
            precision=len(first.split('.')[1])
            peers=[clean(s.text) for s in row[1:-1]]
            if sum(bool(re.fullmatch(r'\d+\.\d{'+str(precision)+'}',p)) for p in peers)<2: continue
        center=(x+cut/2)/width
        if center<=row[-2].x: continue
        item.text=first
        item.x=center
        item.box=[[x,y],[x+cut-1,y],[x+cut-1,y+h-1],[x,y+h-1]]
        item.score=float(min(item.score,*out.scores[n:n+2],.89))
        item.reread=True

