"""Local, non-generative reread for screen photographs. Never uses clinical ranges."""
import cv2
import numpy as np
import re
from labscan.data.lab_export import identify

def screen_rescue(image):
    """Require a strong off-axis periodic component before full-frame fallback."""
    h,w=image.shape[:2]
    if min(h,w)<256:
        return None
    n=min(h,w,512)
    patch=image[(h-n)//2:(h-n)//2+n,(w-n)//2:(w-n)//2+n]
    patch=cv2.cvtColor(patch,cv2.COLOR_BGR2GRAY).astype(np.float32)
    power=np.abs(np.fft.fftshift(np.fft.fft2((patch-patch.mean())*cv2.createHanningWindow((n,n),cv2.CV_32F))))
    y,x=np.ogrid[:n,:n]
    dy,dx=abs(y-n//2),abs(x-n//2)
    power[(dx<5)|(dy<5)|(dx*dx+dy*dy<(.085*n)**2)]=0
    if power.max()/(n*n)<.75:
        return None
    # Only used when primary localization failed. Preserve geometry for source boxes.
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    smooth=cv2.GaussianBlur(gray,(9,9),1.8)
    return cv2.cvtColor(smooth,cv2.COLOR_GRAY2BGR)

def denoise(block):
    # Smooth colour subpixels, attenuate isolated periodic peaks, keep axes/DC.
    gray=cv2.cvtColor(block,cv2.COLOR_BGR2GRAY).astype(np.float32)
    h,w=gray.shape
    if min(h,w)>=24:
        window=cv2.createHanningWindow((w,h),cv2.CV_32F)
        log=np.log1p(np.abs(np.fft.fftshift(np.fft.fft2((gray-gray.mean())*window))))
        y,x=np.ogrid[:h,:w]
        u,v=abs(x-w//2),abs(y-h//2)
        prominence=log-cv2.GaussianBlur(log,(9,9),2)
        peaks=(log==cv2.dilate(log,np.ones((5,5),np.uint8))) & (prominence>2.7)
        peaks &= (v>2)&(u>2)&((u/w)**2+(v/h)**2>.025)
        if peaks.any() and peaks.sum()<=18:
            peaks=cv2.dilate(peaks.astype(np.float32),np.ones((3,3),np.uint8))
            mask=1-.80*cv2.GaussianBlur(peaks,(5,5),.75)
            gray=np.fft.ifft2(np.fft.fft2(gray)*np.fft.ifftshift(mask)).real
    gray=cv2.GaussianBlur(gray,(5,5),.85)
    lo,hi=np.percentile(gray,[2,95])
    enhanced=np.clip((gray-lo)*240/max(hi-lo,40)+8,0,255).astype(np.uint8)
    return cv2.cvtColor(enhanced,cv2.COLOR_GRAY2BGR)

def clean(text):
    return text.strip(' *＊★↑↓⇧⇩').replace('−','-')

def target(text):
    return identify(text,'cbc') or identify(text,'bio')

def glyph(block):
    gray=cv2.cvtColor(block,cv2.COLOR_BGR2GRAY)
    ink=np.maximum(0,np.percentile(gray,85)-gray).astype(np.float32)
    yy,xx=np.where(ink>42)
    if not len(yy): return np.zeros(512,np.float32)
    crop=ink[yy.min():yy.max()+1,xx.min():xx.max()+1]
    v=cv2.resize(crop,(16,32),interpolation=cv2.INTER_AREA).ravel()
    return v/max(1,np.linalg.norm(v))

# Median stroke pattern of 25 isolated section signs in screen photos.
_SECTION=np.array([int(v) for v in (
    '11344443212257667642357656776347853345424796322222'
    '35986421114578876421775568875288423589758852124887'
    '78852126874788633687136886577511257877631112478852'
    '22111368634543225863477645676324777776421235555321'
)],np.float32).reshape(20,10)
_SECTION-=_SECTION.mean()
_SECTION/=np.linalg.norm(_SECTION)

def blue_section(block):
    h,w=block.shape[:2]
    if w<5 or h<10: return False
    gray=cv2.cvtColor(block,cv2.COLOR_BGR2GRAY)
    mask=gray.astype(float)<np.percentile(gray,85)-42
    ys,xs=np.where(mask)
    if len(ys)<18: return False
    ratio=(np.ptp(xs)+1)/(np.ptp(ys)+1)
    if not .29<ratio<.72: return False
    b,g,r=block[mask].mean(0)
    if b-max(g,r)<12: return False
    v=cv2.resize(glyph(block).reshape(32,16),(10,20),interpolation=cv2.INTER_AREA)
    v-=v.mean()
    return float((v*_SECTION).sum())>.71*np.linalg.norm(v)

def symbol_crop(patch,blue=None):
    """Trim a separated tall coloured status glyph, never an ordinary leading digit."""
    h,w=patch.shape[:2]
    g=cv2.GaussianBlur(cv2.cvtColor(patch,cv2.COLOR_BGR2GRAY),(3,3),.8)
    ink=g<np.percentile(g,80)-42
    spans=np.flatnonzero(np.diff(np.r_[0,ink.sum(axis=0)>h*.09,0])).reshape(-1,2)
    parts=[]
    for a,b in spans:
        if b-a<3:
            continue
        fg=ink[:,a:b]
        height=np.ptp(np.flatnonzero(fg.any(axis=1)))+1
        chroma=np.ptp(patch[:,a:b][fg].mean(0))
        parts.append((a,b,height,chroma))
    if blue is not None and parts:
        for side,(a,b,ht,color) in [('left',parts[0]),('right',parts[-1])]:
            if ht>=.30*h and color>12 and blue_section(patch[:,a:b]):
                blue.add(side)
        if len(parts)==1 and blue:
            return patch,{}
    digits=[p[2] for p in parts if p[2]>.32*h]
    if len(digits)<2:
        return patch,{}
    base=min(digits)
    left,right=0,w
    a,b,ht,color=parts[0]
    if color>27 and ht>1.10*base and parts[1][0]-b>.17*h and b-a<.36*h:
        left=(b+parts[1][0])//2
    a,b,ht,color=parts[-1]
    if color>27 and ht>1.1*base and a-parts[-2][1]>.38*h and b-a<.36*h:
        right=(a+parts[-2][1])//2
    if blue:
        if 'left' in blue: left=(parts[0][1]+parts[1][0])//2
        if 'right' in blue: right=(parts[-2][1]+parts[-1][0])//2
        if left>=right: return patch,{}
    icons={}
    if left: icons['left']=glyph(patch[:,parts[0][0]:parts[0][1]])
    if right: icons['right']=glyph(patch[:,parts[-1][0]:parts[-1][1]])
    return patch[:,left:right],icons

def remove_icons(text,icons,anchors):
    # Only remove a possible digit if its image matches status symbols on
    # at least two distinct rows in this photograph.
    for side,vec in icons.items():
        if len({row for row,ref in anchors if vec@ref>.90})<2:
            continue
        if side=='left':
            text=re.sub(r'^[S$\d]\s*[*°-]?\s*(?=\d)','',text)
        else:
            text=re.sub(r'(?<=\d)\s*[S$\d]$','',text)
    return text

def retry(image,rows,ocr,pattern):
    # Use original boxes. Never infer a missing digit or decimal from a range.
    if not hasattr(ocr,'recognize_txt'):
        return
    patches=[]
    words=[]
    anchors=[]
    for row in rows:
        if not row or not target(row[0].text):
            continue
        marked=sum(bool(re.match(r'^[S$]|\d\*',s.text)) for s in row[1:])>=2
        for s in row[1:]:
            value=clean(s.text)
            if not s.box or not re.search('[0-9S$§]',value) or len(value)>16:
                continue
            x,y,w,h=cv2.boundingRect(np.int32(s.box))
            if h<12 or w<8 or w>h*8 or h>300 or x<0 or y<0:
                continue
            patch=image[y:y+h,x:x+w]
            if not patch.size:
                continue
            blue=set()
            patch,trimmed=symbol_crop(patch,blue)
            if blue and not trimmed:
                if len(blue)==2 and re.fullmatch(r'[S$§\d]{1,2}',value):
                    s.text=''
                continue
            explicit=set()
            if blue:
                if 'left' in blue and re.match(r'^[§S$]',value): explicit.add('left')
                if 'right' in blue and re.search(r'[§S$]$',value): explicit.add('right')
                if 'left' in blue: value=re.sub(r'^[§S$]+\s*','',value)
                if 'right' in blue: value=re.sub(r'\s*[§S$]+$','',value)
                s.text=clean(value)
                s.reread=True
            elif max(image.shape[:2])<1800 or (not marked and pattern.fullmatch(value) and s.score>=.9 and s is not row[-1]):
                continue
            if 'left' in trimmed and re.match(r'^[S$]',value):
                anchors.append((id(row),trimmed['left']))
            if not trimmed and pattern.fullmatch(value) and s.score>=.9:
                continue
            patches.extend([denoise(patch),cv2.GaussianBlur(patch,(3,3),.65)])
            words.append((s,trimmed,blue,explicit))
    if not words:
        return
    try:
        out=ocr.recognize_txt(patches)
    except Exception:
        return
    for i,(s,trimmed,blue,explicit) in enumerate(words):
        a,b=map(clean,out.txts[2*i:2*i+2])
        if a!=b or not pattern.fullmatch(a) or min(out.scores[2*i:2*i+2])<.82:
            continue
        before=clean(s.text)
        if blue:
            # OCR may have already ignored either edge. Only consume a
            # digit if both independent readings agree on the exact remainder.
            choices={before}
            if 'left' in blue-explicit:
                choices|={re.sub(r'^[\d§S$]\s*[*°-]?\s*(?=\d)','',v) for v in choices}
            if 'right' in blue-explicit:
                choices|={re.sub(r'(?<=\d)\s*[\d§S$]$','',v) for v in choices}
            if a in choices:
                s.text=a
                s.score=min(s.score,.84)
                continue
        stripped=remove_icons(before,{k:v for k,v in trimmed.items() if k not in explicit},anchors)
        if stripped!=before and stripped==a:
            s.text=a
            s.score=min(s.score,.84)
            s.reread=True
            continue
        if pattern.fullmatch(before):
            if a!=before:
                s.alternative=a
            continue
        if trimmed and re.match(r'^\d\*',before):
            before=before[2:]
        if re.findall(r'[0-9]',before)!=re.findall(r'[0-9]',a) or re.findall(r'[.<>≤≥%+-]',before)!=re.findall(r'[.<>≤≥%+-]',a):
            continue
        s.text=a
        s.score=min(s.score,.84)
        s.reread=True

def row_axis(row,axis,limit):
    # Dense screen rows often have right-aligned values and left-aligned times.
    if len(axis)<4 or len(row)<len(axis)+1 or not target(row[0].text):
        return axis,limit
    gap=float(np.median(np.diff(axis)))
    if gap<=0 or not np.allclose(np.diff(axis),gap,rtol=.14):
        return axis,limit
    items=[s.x for s in row[1:] if re.search('[0-9]',s.text)]
    if len(items)!=len(axis):
        return axis,limit
    offsets=np.array(items)-axis
    if abs(offsets).max()>.50*gap or np.ptp(offsets)>.28*gap:
        return axis,limit
    return axis+np.median(offsets),np.full(len(axis),.33*gap)

