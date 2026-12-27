"""Geometric registration only. No dates or values inferred from medical ranges."""
import re
import numpy as np

def straighten(words,tol):
    # Estimate residual skew by looking for collinear words across a line.
    # Only change grouping coordinates. Source polygons stay on the original image.
    if len(words)<16:
        return
    x=np.array([v.x for v in words])
    y=np.array([v.y for v in words])
    ii,jj=np.where((x[:,None]-x[None,:]>.23)&(x[:,None]-x[None,:]<.92)&
                   (abs(y[:,None]-y[None,:])<tol*5)) if len(x)<1200 else ([],[])
    if len(ii)<12:
        return
    dx=x[ii]-x[jj]
    dy=y[ii]-y[jj]
    slopes=np.linspace(-4*tol,4*tol,81)
    scores=np.array([np.maximum(0,1-np.square((dy-m*dx)/(.6*tol))).sum() for m in slopes])
    best=scores.argmax()
    if scores[best]<max(8,1.12*scores[40]):
        return
    for v in words:
        v.y-=float(slopes[best])*(v.x-.5)

def wrapped_dates(rows,day):
    # e.g. "2026-05-" over "1412:30". Do not fill missing digits.
    for top,bottom in zip(rows,rows[1:]):
        starts=[s for s in top if re.fullmatch(r'20\d\d[-./]\d\d[-./]',s.text.strip())]
        if len(starts)<2:
            continue
        pitch=float(np.median(np.diff([s.x for s in starts])))
        for s in starts:
            matches=[v for v in bottom if abs(s.x-v.x)<pitch*.32]
            if len(matches)!=1: continue
            b=matches[0]
            if s.box and b.y-s.y>1.65*np.ptp(np.array(s.box)[:,1]): continue
            m=re.fullmatch(r'(\d{2})[^\d]?((?:[01]\d|2[0-3])[:\-][0-5]\d)?',re.sub(r'\s+','',b.text).replace('：',':'))
            if not m: continue
            d=day(s.text.strip()+m[1])
            if d:
                s.text=d+' '+(m[2] or '').replace('-',':')
                s.score=min(s.score,b.score,.84)
                if s.box and b.box:
                    points=np.array(s.box+b.box)
                    x,y=points.min(0)
                    u,v=points.max(0)
                    s.header_box=[[x,y],[u,y],[u,v],[x,v]]
                b.text=''

def fit_columns(rows,centers):
    """Find recurring x locations, requiring support at both ends of the window."""
    n=len(centers)
    if n<5: return None
    step=float(np.median(np.diff(centers)))
    if step<=0: return None
    xs=np.array([v.x for row in rows for v in row if v.x>centers[0]-step*.9
                 and re.search(r'\d',v.text) and ':' not in v.text and len(v.text)<=13])
    if len(xs)<n*1.4: return None
    # Pick a full-width regular lattice with a bounded camera shift.
    options=[]
    index=np.arange(n)
    for pitch in step*np.linspace(.91,1.115,32):
        starts=centers[0]+step*np.linspace(-.82,.82,42)
        residual=(xs[None,:]-starts[:,None])/pitch
        cols=np.rint(residual)
        weight=np.maximum(0,1-((residual-cols)/.24)**2)*((cols>=0)&(cols<n))
        k=weight.sum(1).argmax()
        options.append((weight[k].sum(),starts[k],pitch))
    score,first,gap=max(options)
    fitted=first+index*gap
    if fitted[-1]>1 or abs(fitted[-1]-centers[-1])>.87*step: return None
    distances=abs(xs[:,None]-fitted)
    counts=(distances<gap*.25).sum(0)
    if min(counts[0],counts[-1])<2 or (counts>0).sum()<n*.7 or score<len(xs)*.48:
        return None
    return fitted,np.full(n,.365*gap)


def incompatible_spacing(rows,centers):
    """Reject repeated dense rows from a different zoom or time window."""
    if len(centers)<5: return False
    pitch=np.median(np.diff(centers))
    bad=0
    for row in rows:
        xs=[v.x for v in row if re.search(r'\d',v.text) and ':' not in v.text]
        if len(xs)<5 or xs[-1]-xs[0]<.68*(centers[-1]-centers[0]): continue
        gaps=np.diff(xs)
        step=np.median(gaps)
        if step<=0 or np.mean(abs(gaps-step)<step*.2)<.8: continue
        if (step<.75*pitch or step>1.32*pitch) and abs(len(xs)-len(centers))>=2:
            bad+=1
    return bad>=2
