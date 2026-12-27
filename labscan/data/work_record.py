"""Explicit, local Windows-user records. No pickle, raw paths or original image streams."""
import base64
import ctypes as ct
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from datetime import date
from dataclasses import asdict
from collections import defaultdict
import numpy as np
import cv2
from labscan.data.patient import Patient,Report
from labscan.data.lab_export import GROUPS
from labscan.data.review_data import decode

MAGIC=b"LabScan-5\x00"
LIMIT=256*1024**2

class Blob(ct.Structure):
    _fields_=[('size',ct.c_uint32),('ptr',ct.c_void_p)]

def protect(raw,opening=False):
    buf=ct.create_string_buffer(raw)
    src=Blob(len(raw),ct.addressof(buf))
    dest=Blob()
    dll=ct.windll.crypt32
    call=dll.CryptUnprotectData if opening else dll.CryptProtectData
    if not call(ct.byref(src),None,None,None,None,1,ct.byref(dest)):
        raise ValueError('记录不可用')
    try:
        return ct.string_at(dest.ptr,dest.size)
    finally:
        ct.windll.kernel32.LocalFree(ct.c_void_p(dest.ptr))

def regions(patient):
    areas=defaultdict(list)
    for r in patient.reports.values():
        for c in r.cells:
            for s in c['sources']:
                areas[c['batch'],r.group,s['page']].append(s['box'])
    return areas

def masked(raw,boxes,crop):
    arr=decode(raw)
    h,w=arr.shape[:2]
    mask=np.zeros((h,w),np.uint8)
    for box in boxes:
        poly=np.asarray(box,np.int32)
        if poly.shape!=(4,2):
            continue
        x,y,bw,bh=cv2.boundingRect(poly)
        if bw>w*.55 or bh>h*.4 or bw*bh>w*h*.09:
            continue
        cv2.fillConvexPoly(mask,poly,255)
    if not mask.any():
        return None
    arr[mask==0]=(41,49,53)
    x=y=0
    if crop:
        x,y,bw,bh=cv2.boundingRect(mask)
        arr=arr[y:y+bh,x:x+bw]
    ok,png=cv2.imencode('.png',arr)
    if not ok:
        raise ValueError()
    return png.tobytes(),x,y

def package(p,sim,approved):
    records=[]
    for r in p.reports.values():
        d=asdict(r)
        d['sources']=[[[v.hex() for v in hashes],col] for hashes,col in r.sources]
        for c in d['cells']:
            c['label']=c['code']
            for s in c['sources']:
                key=(c['batch'],r.group,s['page'])
                if key in approved:
                    _,x,y=approved[key]
                    s['box']=[[a-x,b-y] for a,b in s['box']]
                else:
                    s['box']=[]
        records.append(d)
    obj=dict(reports=records,checked_gaps=list(p.checked_gaps),sim=sim,confirmed=list(p.confirmed),pending=list(p.pending),
             picks=list(p.picks.values()),gas=p.gas,warnings=p.warnings,count=p.count,serial=p.serial,
             images=[[list(k),base64.b64encode(v[0]).decode('ascii')] for k,v in approved.items()])
    data=json.dumps(obj,allow_nan=False,separators=(',',':')).encode()
    if len(data)>LIMIT-65536:
        raise ValueError('记录过大')
    return MAGIC+protect(data)

def restore(raw):
    if not raw.startswith(MAGIC) or len(raw)>LIMIT:
        raise ValueError()
    obj=json.loads(protect(raw[len(MAGIC):],True))
    p=Patient()
    p.gas=obj['gas']
    p.checked_gaps=set(map(tuple,obj.get('checked_gaps',[])))
    p.count,p.serial=obj['count'],obj['serial']
    p.warnings=obj['warnings']
    for d in obj['reports']:
        d['sources']={(tuple(bytes.fromhex(v) for v in hashes),col) for hashes,col in d['sources']}
        r=Report(**d)
        if date.fromisoformat(r.day).isoformat()!=r.day or r.uid in p.reports or r.group not in GROUPS:
            raise ValueError()
        p.reports[r.uid]=r
    p.picks={p.reports[v].key:v for v in obj['picks']}
    p.pending=set(map(tuple,obj['pending']))
    p.confirmed=set(obj['confirmed'])
    if any('MONO%' in r.edits or any(c['code']=='MONO%' for c in r.cells) for r in p.reports.values()):
        msg='旧记录的 MONO% 已保留在记录内，不填入 MXD% 栏。'
        if msg not in p.warnings:
            p.warnings.append(msg)
    p.table().checked()
    pics={}
    for key,s in obj['images']:
        img=base64.b64decode(s,validate=True)
        if not img.startswith(b'\x89PNG\r\n\x1a\n'):
            raise ValueError()
        decode(img)
        pics[tuple(key)]=img
    return p,bool(obj['sim']),pics

def write_new(path,data):
    path=Path(path)
    if path.exists() or path.suffix.lower()!='.labscan':
        raise FileExistsError()
    with NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
    try:
        tmp.write_bytes(data)
        os.rename(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)

