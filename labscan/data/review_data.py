"""In-memory evidence and scan jobs. One immutable byte stream per source."""
import hashlib
from pathlib import Path
from collections import defaultdict
from threading import Event
import cv2
import numpy as np
from PySide6.QtCore import QThread, Signal
from labscan.ocr.scan_core import read_page, merge, engine, day, Word
import re
from labscan.data.lab_export import GROUPS, CODES
from labscan.data.child_ranges import needs_check
from labscan.ocr.blank_cells import high_confidence_blanks

def group_for(code):
    if code=='HCO3-':
        return 'gas'
    return 'bio' if code in GROUPS['bio'] else 'cbc'

def sources(report,code):
    return [(c["batch"],report.group,s["page"],s["value"],s["box"],c["column"])
            for c in report.cells if c['code']==code for s in c.get('sources',[])]

def gap_images(patient,table,point,pictures,photos=None,current=None):
    """All repeated reports may anchor a preview. Only the chosen one contributes data."""
    d,code=point
    if code=='HCO3-': return []
    days=[row[0] for row in table.rows]
    i=days.index(d)
    j=CODES.index(code)+1
    if i==0 or i+1>=len(days) or table.rows[i][j]!='-': return []
    group=group_for(code)
    groups=patient.groups()
    target=current or patient.reports.get(patient.picks.get((d,group)))
    adjacent=[]
    for k in (i-1,i+1):
        key=(days[k],group)
        reports=sorted(groups.get(key,[]),key=lambda r:r.uid!=patient.picks.get(key))
        choices=[]
        seen=set()
        for r in reports:
            if r.edits.get(code)=='-': continue
            for batch,g,page,_,box,col in sources(r,code):
                img=(batch,g,page)
                if img in pictures and np.shape(box)==(4,2) and (img,col) not in seen:
                    choices.append((img,col,np.asarray(box,float)))
                    seen.add((img,col))
        if not choices: return []
        adjacent.append(choices)
    estimates={}
    for img,c,a in adjacent[0]:
        for other,e,b in adjacent[1]:
            if img!=other or abs(c-e)<2: continue
            lo,hi=sorted((c,e))
            dates=photos.dates.get(img,()) if photos else ()
            if dates:
                if hi>len(dates) or dates[c-1]!=days[i-1] or dates[e-1]!=days[i+1]: continue
                candidates=[col for col in range(lo+1,hi) if dates[col-1]==d]
                if len(candidates)==1:
                    col=candidates[0]
                elif target and target.column in candidates and (target.batch==img[0] or
                        photos.links.get(img,(None,))[0]==target.batch or
                        any(cell['batch']==img[0] and cell['column']==target.column for cell in target.cells)):
                    col=target.column
                else: continue
            elif target and target.batch==img[0] and lo<target.column<hi:
                col=target.column
            else:
                # Restored records have no session photo index.
                cols={r.column for r in groups.get((d,group),[]) if r.batch==img[0] and lo<r.column<hi}
                if len(cols)!=1: continue
                col=cols.pop()
            height=max(np.ptp(a[:,1]),np.ptp(b[:,1]))
            dx,dy=abs(a.mean(0)-b.mean(0))
            if dx<1 or dy>height*.85+dx*.15: continue
            fraction=(col-c)/(e-c)
            center=(a+(b-a)*fraction).tolist()
            ref=(img,center,f'批 {img[0]} · 图 {img[2]} · 第 {col} 列 · 估计位置',True,col)
            rank=(abs(e-c),abs(dy)/dx)
            if img not in estimates or rank<estimates[img][0]:
                estimates[img]=(rank,ref)
    if estimates: return [ref for _,ref in sorted(estimates.values(),key=lambda item:item[0])]
    return [(img,box.tolist(),f'{days[k]} · 相邻日期参考图 · 第 {col} 列',False,col)
            for k,items in zip((i-1,i+1),adjacent) for img,col,box in items]

def flags(patient,table=None):
    states={}
    for key,reports in patient.groups().items():
        day,group=key
        if key in patient.pending:
            for code in GROUPS[group]:
                states[day,code]='复查'
            continue
        r=patient.reports[patient.picks[key]]
        readings=r.readings()
        for code in r.empty_codes:
            if code not in readings:
                states[day,code]='图像空白'
        for code,values in readings.items():
            if code=='MONO%': continue
            if len(values)>1 or None in values:
                states[day,code]='冲突'
            elif any(needs_check(c,patient.rules) for c in r.cells if c["code"]==code):
                states[day,code]='存疑'
            elif any(c.get('review') for c in r.cells if c['code']==code):
                states[day,code]='区间内'
        for code in r.edits:
            states[day,code]='已核对'
    for day,v in patient.gas.items():
        if v and v!='-':
            states[day,'HCO3-']='手填'
    table=table or patient.table()
    rows={r[0]:r for r in table.rows}
    for key in patient.checked_gaps:
        d,c,_=key
        if d in rows and c in CODES and rows[d][1+CODES.index(c)]=='-' and patient.gap_key(d,c)==key:
            states.setdefault((d,c),'已核对')
    for point in table.sparse:
        if states.get(point) not in ('复查','冲突','已核对','存疑'):
            states[point]='疑似误扫'
    for point in table.gaps:
        states.setdefault(point,'缺失待核对')
    return states

def samples(second):
    from labscan.diagnostics.sample_images import sample
    if second:
        return {'cbc':[sample(['白细胞','血红蛋白','血小板'],
            [['8.3','9.1','7.5'],['130','','135'],['218','212','222']],True,False,
            ['2026-06-03','2026-06-03','2026-06-04'])]}
    output={}
    for group,names,values in [
        ('bio',['白蛋白','血钾','血钠','尿素','血糖'],[['38','39','40'],['4.1','','4.3'],['140','139','141'],['4.9','5.1','4.8'],['5.2','5.3','5.4']]),
        ('cbc',['白细胞','血红蛋白','血小板','红细胞','红细胞压积'],[['6.1','7.2','8.3'],['120','125','130'],['220','','218'],['4.2','4.4','4.5'],['40','41','42']])]:
        output[group]=[sample(names[2:],values[2:],False,True),sample(names[:3],values[:3],True,False)]
    return output

def decode(raw):
    img=cv2.imdecode(np.frombuffer(raw,dtype=np.uint8),cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError('不能读取照片')
    return img

def merge_window(pages, previous=None):
    """Append only a synthetic date row, so photo numbers keep their original order."""
    result=merge(pages,separate_repeats=True)
    if not result['dates']:
        partial=any(re.search(r'20\d\d[-./年]\d{1,2}[-./月]',s.text)
                    for rows,_ in pages for row in rows for s in row)
        if not previous or partial:
            result['issues']=['日期不完整，请补入同一时间段的表头图。' if partial else
                              '请先导入同类带日期的照片，或将表头图与续图一起选中。']
            return result
        header,origin=previous
        result=merge([*pages,header],separate_repeats=True)
        if not result['cells'] or any('暂未合并' in msg for msg in result['issues']):
            raise ValueError('续图无法与上次表头对齐或没有可提取的指标，请与对应表头图一起导入。')
        result['origin']=origin
        result['header']=header
    elif 'times' in result:
        rows,rules=max(pages,key=lambda page:max((sum(bool(day(v.text)) for v in r)
                                                for r in page[0]),default=0))
        cols=next([v for v in row if day(v.text)] for row in rows
                  if sum(bool(day(v.text)) for v in row)==len(result['dates']))
        header=[Word(d+' '+t,v.x,0,v.score,[]) for d,t,v in zip(result['dates'],result['times'],cols)]
        result['header']=([header],rules)
        # Keep only the date polygons. Page numbers refer to the original import order.
        result['header_pages']={}
        for number,(page_rows,_) in enumerate(pages,1):
            for row in page_rows:
                words=[w for w in row if day(w.text)]
                if [day(w.text) for w in words]==result['dates']:
                    result['header_pages'][number]=[w.header_box or w.box for w in words]
                    break
    return result

class Reader:
    def __init__(self):
        self.ocr=None
        self.stage='准备扫描'

    def scan(self,files,batch,example,stop,progress,windows=None):
        if stop.is_set():
            return
        if self.ocr is None:
            self.stage='加载本地模型'
            self.ocr=engine()
        if example:
            files=samples(example==2)
        data,ids,pictures={},{},{}
        total=sum(map(len,files.values()))
        done=0
        for group,items in files.items():
            pages,hashes=[],[]
            for number,item in enumerate(items,1):
                if stop.is_set():
                    return
                progress(done*4,total)
                where=('血常规' if group=='cbc' else '生化')+f'第 {number} 张'
                self.stage=where+' · 读取文件'
                raw=cv2.imencode('.png',item)[1].tobytes() if example else Path(item).read_bytes()
                pictures[batch,group,number]=raw
                hashes.append(hashlib.sha256(raw).digest())
                self.stage=where+' · 解码图片'
                image=decode(raw)
                progress(done*4+1,total)
                self.stage=where+' · 校正与识别'
                pages.append(read_page(image,self.ocr,lambda stage:progress(done*4+stage,total)))
                del image
                done+=1
                progress(done*4,total)
            ids[group]=tuple(sorted(set(hashes)))
            self.stage=('血常规' if group=='cbc' else '生化')+' · 匹配日期与列'
            result=merge_window(pages,(windows or {}).get(group) if not example else None)
            if 'origin' in result:
                window=repr((result['dates'],result['times'])).encode('ascii')
                ids[group]+=(hashlib.sha256(window).digest(),)
            if example:
                result['times']=['08:00','15:30','08:10'] if example==2 else ['08:00']*3
                for c in result['cells']:
                    if c['label']=='血钾' and c['column']==1:
                        c['review']=True
            self.stage='核验空白单元格'
            result['empty_codes']=high_confidence_blanks(result,group,
                lambda number:decode(pictures[batch,group,number]))
            data[group]=result
        return data,ids,pictures

class Scan(QThread):
    progress=Signal(int,int)
    def __init__(self,reader,files,batch,example,windows=None):
        super().__init__()
        self.windows=windows
        self.stop=Event()
        self.reader,self.files,self.batch,self.example=reader,files,batch,example
        self.result=None
        self.error=''
    def run(self):
        try:
            self.result=self.reader.scan(self.files,self.batch,self.example,self.stop,self.progress.emit,self.windows)
        except ValueError as exc:
            self.error=(str(exc) if '匹配日期' in self.reader.stage else self.reader.stage+'失败，请检查图片格式。')
        except Exception as exc:
            stage=self.reader.stage
            hint=('请确认照片仍在本机且可读取。' if '读取文件' in stage else
                  '请转存为 JPEG 或 PNG 后重试。' if '解码图片' in stage else
                  '请检查程序目录内的模型文件。' if '模型' in stage else
                  '本批未合入，之前的结果已保留。')
            self.error=f'{stage}失败（{type(exc).__name__}）。{hint}'

