"""Conservative, local visual checks for empty table cells."""
from collections import defaultdict
import cv2
import numpy as np
from labscan.data.lab_export import identify

def clear_patch(image,x,y,pitch,height):
    # Inspect most of the column, including the right-aligned digit positions.
    hx,hy=round(pitch*.43),round(height*.55)
    x,y=round(x),round(y)
    h,w=image.shape[:2]
    if min(hx,hy)<8 or x-hx<0 or y-hy<0 or x+hx>=w or y+hy>=h:
        return False
    patch=image[y-hy:y+hy+1,x-hx:x+hx+1]
    smooth=cv2.GaussianBlur(patch,(3,3),.7)
    paper=np.median(smooth,axis=(0,1))
    if min(paper)<155 or np.ptp(paper)>45: return False
    # Dark, coloured, or faint local strokes veto suppression, even if OCR
    # returned no box. Strong glare and image boundaries also fail this check.
    delta=np.max(np.abs(smooth.astype('float32')-paper),axis=2)
    return bool(delta.max()<29 and np.percentile(delta,95)<12)

def high_confidence_blanks(result,group,read_image):
    by_page=defaultdict(lambda:defaultdict(dict))
    occupied=set()
    for cell in result['cells']:
        code=identify(cell['label'],group)
        if not code: continue
        j=cell['column']
        occupied.add((code,j))
        if cell['value'] is None: continue
        for s in cell['sources']:
            if s['score']>=.90 and np.shape(s['box'])==(4,2):
                by_page[s['page']][code][j]=np.asarray(s['box'],float)
    checks=defaultdict(list)
    for number,rows in by_page.items():
        image=None
        for code,cols in rows.items():
            order=sorted(cols)
            for a,b in zip(order,order[1:]):
                if not 2<=b-a<=5: continue
                start,end=cols[a].mean(0),cols[b].mean(0)
                pitch,slope=(end-start)/(b-a)
                height=max(np.ptp(cols[a][:,1]),np.ptp(cols[b][:,1]))
                if height<14 or pitch<height*1.4 or abs(slope)>pitch*.12: continue
                for j in range(a+1,b):
                    if (code,j) in occupied: continue
                    # Two independent rows must corroborate the target column.
                    anchors=[other[j][:,0].mean() for other in rows.values() if j in other]
                    x,y=start+(end-start)*((j-a)/(b-a))
                    if len(anchors)<2 or abs(np.median(anchors)-x)>pitch*.12: continue
                    if image is None: image=read_image(number)
                    checks[code,j].append(clear_patch(image,x,y,pitch,height))
    blanks=defaultdict(list)
    for (code,col),evidence in checks.items():
        if all(evidence): blanks[col].append(code)
    return dict(blanks)

