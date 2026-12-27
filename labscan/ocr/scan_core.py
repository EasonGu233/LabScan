"""One vertical batch, one test category. No network or file output."""
import hashlib
import re
import sys
from datetime import date
from pathlib import Path
from dataclasses import dataclass
import cv2
import numpy as np
from labscan.data.lab_export import unsigned
from labscan.ocr.report_edge import attach_codes,split_references
from labscan.ocr.table_geometry import straighten,wrapped_dates,fit_columns,incompatible_spacing
from labscan.ocr.screen_ocr import clean,retry,row_axis,target,screen_rescue

MODELS = {
    "det":"4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae",
    "rec":"5825fc7ebf84ae7a412be049820b4d86d77620f204a041697b0494669b1742c5"}
DATE = re.compile(r"(20\d{2})[-./年](\d{1,2})[-./月](\d{1,2})(?!\d)")
VALUE = re.compile(r"[<>≤≥]?[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?%?")
LABEL = re.compile(r"[\u4e00-\u9fffA-Za-z]")
UNIT=re.compile(r'(?:[μµu]mol/L|mmol/L|mg/dL|mg/L|g/dL|g/L|U/L|fL|L/L|10⁹/L|10¹²/L)$',re.I)

def block_network(event, args):
    if event in ("socket.connect", "socket.getaddrinfo","socket.sendto"):
        raise RuntimeError("离线模式禁止联网")

def engine():
    from rapidocr import RapidOCR, ModelType, OCRVersion
    cfg={"Global.use_cls":False,"Global.text_score":0.25,
         "Global.max_side_len":3200,"Det.limit_side_len":1280,
         "EngineConfig.onnxruntime.intra_op_num_threads":4,
         "EngineConfig.onnxruntime.inter_op_num_threads":1}
    for tag,sha in MODELS.items():
        path=Path(__file__).resolve().parent/"models"/f"ch_PP-OCRv5_{tag}_mobile.onnx"
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
            raise RuntimeError("请修复离线模型 "+tag)
        key=tag.capitalize()
        cfg[key+".model_path"]=str(path)
        cfg[key+".model_type"]=ModelType.MOBILE
        cfg[key+".ocr_version"]=OCRVersion.PPOCRV5
    return RapidOCR(params=cfg)

def line_angles(lines):
    # HoughLinesP returns (N,1,4) or (N,4) depending on the OpenCV build.
    if lines is None:
        return []
    segments=np.asarray(lines,dtype=np.float64).reshape(-1,4)
    return [np.degrees(np.arctan2(v-t,u-s)) for s,t,u,v in segments
            if u>s and abs(v-t)<(u-s)*.2]

def rectify(im):
    h,w=im.shape[:2]
    gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
    edges=cv2.Canny(gray,45,140)
    contours,_=cv2.findContours(cv2.dilate(edges,np.ones((3,3),np.uint8)),
                                cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
    for cnt in sorted(contours,key=cv2.contourArea,reverse=True)[:10]:
        if cv2.contourArea(cnt)<.32*h*w:
            break
        poly=cv2.approxPolyDP(cnt,.017*cv2.arcLength(cnt,True),True)
        if len(poly)!=4 or not cv2.isContourConvex(poly):
            continue
        p=poly.reshape(4,2).astype(np.float32)
        a,b=p.sum(1),p[:,0]-p[:,1]
        ix=[a.argmin(),b.argmax(),a.argmax(),b.argmin()]
        if len(set(ix))!=4:
            continue
        p=p[ix]
        widths=np.linalg.norm(p-np.roll(p,-1,axis=0),axis=1)
        x,y=int(max(widths[::2])),int(max(widths[1::2]))
        dst=np.float32([[0,0],[x-1,0],[x-1,y-1],[0,y-1]])
        mat=cv2.getPerspectiveTransform(p,dst)
        return cv2.warpPerspective(im,mat,(x,y)),np.linalg.inv(mat)
    # Without a reliable outline, estimate rotation from long table rules.
    lines=cv2.HoughLinesP(edges,1,np.pi/720,80,minLineLength=w*.3,maxLineGap=15)
    angles=line_angles(lines)
    if len(angles)>=2 and abs(np.median(angles))<=3:
        rot=cv2.getRotationMatrix2D((w/2,h/2),float(np.median(angles)),1)
        return cv2.warpAffine(im,rot,(w,h),borderMode=cv2.BORDER_REPLICATE),np.linalg.inv(np.vstack((rot,[0,0,1])))
    return im,np.eye(3)

@dataclass
class Word:
    text:str
    x:float
    y:float
    score:float
    box:list
    alternative:str=''
    reread:bool=False
    header_box:list=None

STAMP=re.compile(r"20\d{2}[-./]\d{2}[-./]\d{2}(?:[01]\d|2[0-3]):[0-5]\d")

def split_header(text,box,width,score):
    compact=re.sub(r'\s+','',text).replace('：',':')
    stamps=STAMP.findall(compact)
    # A stray final digit makes the last time unusable. Keep only complete
    # date fields when multiple fixed-width stamps cover the rest of the box.
    uncertain=len(stamps)>=2 and compact[:-1]==''.join(stamps) and compact[-1:].isdigit()
    if not stamps or (not uncertain and ''.join(stamps)!=compact.strip('|丨,，;；')):
        return []
    if not all(day(t[:10]) for t in stamps):
        return []
    left,right=np.min(box[:,0]),np.max(box[:,0])
    step=(right-left)/len(stamps)
    y=float(box[:,1].mean())
    top,bottom=float(box[:,1].min()),float(box[:,1].max())
    return [Word(t[:10] if uncertain else t[:10]+' '+t[10:],float((left+(j+.5)*step)/width),y,
                 min(float(score),.84) if len(stamps)>1 else float(score),[],
                 header_box=[[left+j*step,top],[left+(j+1)*step,top],
                             [left+(j+1)*step,bottom],[left+j*step,bottom]])
            for j,t in enumerate(stamps)]

def read_page(im,ocr,progress=None):
    base=_page(im,ocr,progress)
    dates=lambda p:sum(bool(day(s.text)) for row in p[0] for s in row)
    count=lambda p:sum(bool(r and target(r[0].text)) for r in p[0])
    if dates(base) or max(im.shape[:2])<1800:
        return base
    cleaned=screen_rescue(im)
    if cleaned is not None:
        other=_page(cleaned,ocr)
        if dates(other) and count(other)>0 and count(other)>=count(base):
            for row in other[0]:
                for word in row:
                    word.score=min(word.score,.84)
            return other
    return base

def _page(im,ocr,progress=None):
    im,back=rectify(im)
    h,w=im.shape[:2]
    g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
    vertical=np.flatnonzero((g<195).mean(axis=0)>.64)
    rules=[np.mean(v)/w for v in np.split(vertical,np.where(np.diff(vertical)>4)[0]+1) if len(v)]
    if progress: progress(2)
    out=ocr(im,use_cls=False)
    if progress: progress(3)
    if out.boxes is None:
        return [],rules
    words=[]
    for box,t,sc in zip(out.boxes,out.txts,out.scores):
        stamps=split_header(t,box,w,sc)
        if stamps:
            words.extend(stamps)
            continue
        x,y=box.mean(0)
        words.append(Word(t.strip(),float(x/w),float(y),float(sc),box.tolist()))
    tol=max(4,np.median([np.ptp(b[:,1]) for b in out.boxes])*.52)
    straighten(words,tol)
    rows=[]
    for word in sorted(words,key=lambda t:t.y):
        if not rows or word.y-rows[-1][0].y>tol:
            rows.append([])
        rows[-1].append(word)
    rows=[sorted(r,key=lambda t:t.x) for r in rows]
    wrapped_dates(rows,day)
    attach_codes(rows)
    split_references(im,rows,ocr)
    retry(im,rows,ocr,VALUE)
    for word in words:
        if word.header_box:
            word.header_box=cv2.perspectiveTransform(np.float32([word.header_box]),back)[0].round().astype(int).tolist()
        if word.box:
            word.box=cv2.perspectiveTransform(np.float32([word.box]),back)[0].round().astype(int).tolist()
    return rows,rules

def day(t):
    m=DATE.search(t) or DATE.search(t.replace(" ",""))
    if m:
        try:
            return date(*map(int,m.groups())).isoformat()
        except ValueError:
            pass

def header_times(rows,cols):
    """Read a time in the same box or on a nearby line below each date."""
    clock=re.compile(r"(?<!\d)([01]?\d|2[0-3])[:：]([0-5]\d)(?!\d)")
    result=[]
    for col in cols:
        width=min((abs(other.x-col.x) for other in cols if other is not col),default=.24)
        height=max(p[1] for p in col.box)-min(p[1] for p in col.box) if col.box else 24
        hits=set()
        for row in rows:
            for w in row:
                if abs(w.x-col.x)<width*.45 and -height*.5<=w.y-col.y<=height*1.8:
                    m=clock.search(w.text)
                    if m:
                        hits.add(f"{int(m[1]):02}:{m[2]}")
        result.append(hits.pop() if len(hits)==1 else "")
    return result

def merge(pages, *, separate_repeats=False):
    headers=[]
    issues=[]
    for n,(rows,rules) in enumerate(pages):
        for row in rows:
            cols=[s for s in row if day(s.text)]
            if cols:
                headers.append((n,cols))
    if not headers:
        return dict(dates=[],cells=[],issues=["未定位日期行，需补表头"])
    n,cols=max(headers,key=lambda x:len(x[1]))
    dates=[day(c.text) for c in cols]
    centers=np.array([c.x for c in cols])
    def hold(msg):
        return dict(dates=dates,cells=[],issues=[msg])
    if any(re.fullmatch(r'20\d\d[-./]\d\d[-./]',s.text.strip()) for row in pages[n][0] if any(day(w.text) for w in row) for s in row):
        return hold("日期表头不完整，需核对")
    if any([day(c.text) for c in r]!=dates for _,r in headers):
        return hold("表头不一致，请拆分批次或核对日期")
    if any(c.score<.85 for _,r in headers for c in r):
        issues.append("请复核低置信日期")
    if len(set(dates))<len(dates):
        issues.append("同日多列，保留独立列号")
    if len(centers)>1 and np.diff(centers).max()>1.45*np.diff(centers).min():
        return hold("日期列间距异常，可能漏列")
    rules=pages[n][1]
    slots=np.searchsorted(rules,centers)
    grid=len(rules)>=len(cols)+1 and slots.min()>0 and slots.max()<len(rules)
    if grid and np.any(np.diff(slots)!=1):
        # Dense screen borders can look like numerous rules outside the table.
        if len(cols)>=4 and len(np.unique(slots))<=len(cols)//2:
            grid=False
        else:
            return hold("列边界与日期不符")
    if not grid:
        issues.append("缺少完整格线，按表头位置暂配，需核对")
    values={}
    unread=set()
    for i,(rows,lines) in enumerate(pages):
        if not rows:
            issues.append(f"图{i+1}未读到文字")
            continue
        if grid:
            if len(lines)!=len(rules) or max(abs(np.subtract(lines,rules)))>.055:
                issues.append(f"图{i+1}格线不符，暂未合并")
                continue
            left,right=np.array(lines)[slots-1],np.array(lines)[slots]
            axis=(left+right)/2
            limit=(right-left)*.46
        else:
            if i!=n and incompatible_spacing(rows,centers):
                issues.append(f"图{i+1}与表头列距不符，暂未合并")
                continue
            axis=centers
            limit=np.full(len(axis),.43*(min(np.diff(axis)) if len(axis)>1 else .27))
            fitted=fit_columns(rows,centers)
            if fitted is not None:
                axis,limit=fitted
        original_axis,original_limit=axis,limit
        for row in rows:
            if any(day(s.text) for s in row):
                continue
            if not grid:
                axis,limit=row_axis(row,original_axis,original_limit)
            labels=[s for s in row if s.x<axis[0]-limit[0] and LABEL.search(s.text)]
            if not labels:
                continue
            label=labels[0]
            key="".join(s.text for s in labels if not UNIT.fullmatch(s.text))
            key=re.sub(r"\s+","",key).upper()
            code=target(key)
            if separate_repeats and not code:
                continue
            units=[u.text for u in row if UNIT.fullmatch(u.text)]
            for s in row:
                if s.x<axis[0]-limit[0] or s.x>axis[-1]+limit[-1]:
                    continue
                j=int(np.argmin(abs(axis-s.x)))
                raw=clean(s.text)
                val=unsigned(raw)
                unit=UNIT.search(val)
                if unit:
                    val=val[:unit.start()].strip()
                    if not val:
                        continue
                if abs(axis[j]-s.x)>limit[j] or not VALUE.fullmatch(val):
                    if code and any(ch.isdigit() for ch in val):
                        unread.add((i+1,code))
                    continue
                for reading in (val,unsigned(s.alternative)):
                    if reading:
                        values.setdefault((key,j),[]).append(dict(value=reading,minus_removed=raw!=unsigned(raw),page=i+1,box=s.box,
                            reread=s.reread or reading!=val,unit=unit.group() if unit else (units[0] if units else ''),
                            score=round(min(s.score,label.score,1 if separate_repeats else cols[j].score),4)))
    cells=[]
    needs_review=bool(issues) and not separate_repeats
    issues.extend(f'图{n} {code} 有无法定位或解析的读数' for n,code in sorted(unread))
    for (name,j),src in sorted(values.items()):
        unique={x["value"] for x in src}
        value=next(iter(unique)) if len(unique)==1 else None
        cells.append(dict(label=name,column=j+1,date=dates[j],value=value,sources=src,
                      review=needs_review or value is None or min(x["score"] for x in src)<.90))
    if not cells:
        issues.append("没有可定位的读数")
    return dict(dates=dates,times=header_times(pages[n][0],cols),cells=cells,issues=issues)

