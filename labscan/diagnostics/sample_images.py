import sys
from labscan.ocr.scan_core import block_network
sys.addaudithook(block_network)
import argparse
import time
import numpy as np
import cv2
from labscan.ocr.scan_core import engine, read_page, merge

def sample(names,vals,header,tilt,dates=None):
    from PIL import Image,ImageDraw,ImageFont
    h=(len(names)+int(header))*96
    img=Image.new('RGB',(1340,h),'white')
    pen=ImageDraw.Draw(img)
    font=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",32)
    for x in (1,320,660,1000,1338):
        pen.line((x,0,x,h),fill='#828282',width=3)
    for y in range(0,h+1,96):
        pen.line((0,min(y,h-2),1340,min(y,h-2)),fill='#828282',width=3)
    data=list(zip(names,vals))
    if header:
        data.insert(0,('检验项目',dates or ['2026-06-01','2026-06-02','2026-06-03']))
    for i,(name,line) in enumerate(data):
        for x,v in zip((160,490,830,1170),[name,*line]):
            pen.text((x,i*96+45),v,anchor='mm',fill='#152030',font=font)
    src=np.float32([[0,0],[1339,0],[1339,h-1],[0,h-1]])
    dst=src+np.float32([[35,15],[10,36],[32,14],[16,38]]) if tilt else src+20
    a=cv2.warpPerspective(np.asarray(img)[:,:,::-1],cv2.getPerspectiveTransform(src,dst),(1400,h+60),borderValue=(240,240,240))
    return cv2.imdecode(cv2.imencode('.jpg',a)[1],1)

def test(ocr):
    total=correct=0
    for names,vals in [
        (['白蛋白','血钾','血钠','尿素','血糖'],[['38','39','40'],['4.1','','4.3'],['140','139','141'],['4.9','5.1','4.8'],['5.2','5.3','5.4']]),
        (['白细胞','血红蛋白','血小板','红细胞','红细胞压积'],[['6.1','7.2','8.3'],['120','125','130'],['220','','218'],['4.2','4.4','4.5'],['40','41','42']])]:
        pages=[read_page(sample(names[2:],vals[2:],False,True),ocr),
               read_page(sample(names[:3],vals[:3],True,False),ocr)]
        result=merge(pages)
        actual={(c['label'],c['date']):c['value'] for c in result['cells']}
        expected={(name,'2026-06-0'+str(j+1)):v for name,line in zip(names,vals) for j,v in enumerate(line) if v}
        hits=sum(actual.get(k)==v for k,v in expected.items())
        print(names[0],hits,'/',len(expected),result['issues'],flush=True)
        if actual!=expected:
            print('diff',expected.items()^actual.items())
            for rows,lines in pages:
                print(lines,[[s.text for s in r] for r in rows])
        if actual!=expected or any(len(c['sources'])!= (2 if c['label']==names[2] else 1) for c in result['cells']):
            raise RuntimeError("模拟读数或重叠去重未通过")
        assert not merge(pages[:1])['cells']
        assert actual=={(c['label'],c['date']):c['value'] for c in merge(pages[::-1])['cells']}
        pages[0][0][0][1].text="999"
        assert any(c['review'] and c['value'] is None for c in merge(pages)['cells'])
        total+=len(expected)
        correct+=hits
    print(f"PASS {correct}/{total}  合成图，非真实准确率")

def main():
    p=argparse.ArgumentParser(description="第一阶段，单次仅输入同一张长表的纵向照片")
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--preview",action="store_true",help="在本机终端显示未脱敏候选，仅用于模拟图")
    p.add_argument("files",nargs="*")
    args=p.parse_args()
    start=time.perf_counter()
    ocr=engine()
    if args.self_test or not args.files:
        test(ocr)
    else:
        pages=[]
        for i,f in enumerate(args.files):
            try:
                im=cv2.imdecode(np.fromfile(f,np.uint8),1)
                if im is None:
                    raise ValueError()
            except (ValueError,OSError,cv2.error):
                print("无法读取第",i+1,"张")
                continue
            pages.append(read_page(im,ocr))
        r=merge(pages)
        print("日期列",len(r['dates']),"读数",len(r['cells']),"待核对",sum(c['review'] for c in r['cells']),r['issues'])
        if args.preview:
            for c in r['cells']:
                print(c['column'],c['date'],c['label'],c['value'],'?' if c['review'] else '')
    print("耗时 %.2f s"%(time.perf_counter()-start))
if __name__=="__main__":
    main()
