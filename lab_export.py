"""Phase 2: one vertical batch per category. All outputs share one validated matrix."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from collections import defaultdict, Counter
from io import BytesIO
from tempfile import NamedTemporaryFile
import os
import re
import unicodedata

# Keep the laboratory's abbreviations and column order. Match entire labels only.
SPEC="""GGT γ-谷氨酰转肽酶 γ-谷氨酰转移酶 Y-谷氨酰转肽酶 谷氨酰转肽酶 γ谷氨酰转肽酶 谷氨酰转移酶 γGT GGT1
ALB 白蛋白 血清白蛋白 白蛋白测定
AST 天门冬氨酸氨基转移酶 天冬氨酸氨基转移酶 谷草转氨酶 谷草转氨基酶 门冬氨酸氨基转移酶 GOT
ALT 丙氨酸氨基转移酶 谷丙转氨酶 丙氨酸转氨酶 GPT
CA 钙 血清总钙 总钙 血钙
GLU 葡萄糖 空腹/随机静脉血糖 血清葡萄糖 血糖 空腹血糖 随机血糖 空腹葡萄糖
ALP 碱性磷酸酶
CK 肌酸激酶 肌酸磷酸激酶 CPK
LDH 乳酸脱氢酶 LD
P 无机磷酸盐 血清无机磷 无机磷 血磷 磷 PHOS
CL 氯 血氯 氯离子 CL-
NA 钠 血钠 钠离子 NA+
K 钾 血钾 钾离子 K+
UA 尿酸 血尿酸 URIC
UREA 尿素 血尿素
TBIL 总胆红素 血清总胆红素 T-BIL
TP 总蛋白 血清总蛋白
CRES 肌酐 血清肌酐 血肌酐 CREA CRE SCR CR
BUN 血尿素氮 尿素氮
HCO3- 碳酸氢盐
RBC 红细胞计数 红细胞 红细胞数
HGB 血红蛋白量 血红蛋白 血红蛋白浓度 HB
WBC 白细胞计数 白细胞 白细胞数
PLT 血小板计数 血小板 血小板数
HCT 红细胞比积 红细胞压积 红细胞比容 红细胞压积比 PCV
RDW-SD 红细胞分布宽度标准差 红细胞体积分布宽度标准差 红细胞分布宽度SD 红细胞体积分布宽度SD RDWSD
LYMP% 淋巴细胞百分比 淋巴细胞百分率 淋巴细胞% LY% LYM% LYMPH%
MXD% 单核细胞百分比 MXD
NEUT% 中性粒细胞百分比 中性粒细胞百分率 中性粒细胞% NE% NEU%
EOS% 嗜酸性粒细胞百分比 嗜酸性粒细胞百分率 嗜酸性粒细胞% 嗜酸粒细胞百分比 EO% EOSIN%"""
FIELDS=[s.split() for s in SPEC.splitlines()]
# Keep the bare RDW name ambiguous on input. The display always includes SD and fL.
CODES=[s[0] for s in FIELDS]
GROUPS={"bio":CODES[:19],"cbc":CODES[20:]}
NUM=re.compile(r"[<>≤≥]?[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,2})?")

def norm(s):
    s=unicodedata.normalize("NFKC",s).upper().replace("−","-")
    return re.sub(r"\s+","",s).lstrip("*★")

ALIASES={norm(a):code for code,*names in FIELDS for a in [code,*names]}

FIELDS=[(code,'红细胞分布宽度' if code=='RDW-SD' else name,*aliases) for code,name,*aliases in FIELDS]

def identify(label,group):
    name=norm(label).replace('【','(').replace('】',')').replace('[','(').replace(']',')')
    name=re.sub(r'[‐‑–—－]','-',name)
    if '/' in name and name not in ALIASES:
        return None
    # Look for a whole code. Never take CK from CK-MB or P from M-TP.
    tokens=re.findall(r'[A-ZΓ]+[A-Z0-9Γ%#+\-]*',name)
    hits={ALIASES[t] for t in tokens if t in ALIASES}
    if 'MXD%' in hits and any(tag in name for tag in ('绝对','计数','#','MONO%','MON%')):
        return None
    if len(hits)>1:
        return None
    if hits:
        code=next(iter(hits))
        if code in GROUPS[group]:
            return code
        return None
    code=ALIASES.get(name)
    if code=="MXD%": return None  # Chinese label alone is ambiguous
    return code if code in GROUPS[group] else None

def unsigned(value):
    return re.sub(r'^([<>≤≥]?)[−﹣－–—-]\s*(?=\d|\.\d)',r'\1',value)

def numeric(raw,code):
    s=unicodedata.normalize("NFKC",str(raw)).replace("−","-")
    s=unsigned(s)
    if s.endswith("%") and (code.endswith("%") or code=="HCT"):
        s=s[:-1]
    if not NUM.fullmatch(s) or len(s)>24:
        raise ValueError("需要有效数值")
    return s

@dataclass
class Table:
    rows:list
    warnings:list
    gaps:dict=field(default_factory=dict)
    sparse:dict=field(default_factory=dict)

    def checked(self):
        if not self.rows:
            raise ValueError("没有可输出的日期")
        for r in self.rows:
            if len(r)!=31 or date.fromisoformat(r[0]).isoformat()!=r[0]:
                raise ValueError("日期或列数不正确")
            for code,s in zip(CODES,r[1:]):
                if s!="-" and numeric(s,code)!=s:
                    raise ValueError("数据格式异常")
        return self.rows

    def tsv(self):
        return "\r\n".join("\t".join(r) for r in self.checked())

def project(batches,gas=None):
    warnings=[]
    days=set()
    slots=defaultdict(list)
    for group,batch in batches.items():
        codes=GROUPS[group]
        dates=batch["dates"]
        days.update(dates)
        counts=Counter(dates)
        warnings.extend(group+" · "+x for x in batch.get("issues",[]))
        for d,n in counts.items():
            if n>1:
                warnings.append(f"{d} {group} 同日复查未选定，本组暂填 -")
        for c in batch["cells"]:
            d=c["date"]
            code=identify(c["label"],group)
            if not code or d not in counts or counts[d]>1:
                continue
            try:
                v=numeric(c["value"],code)
            except ValueError:
                v=None
            slots[d,code].append(v)
            if c.get("review") or v is None:
                warnings.append(f"{d} {code} 存疑或冲突")
        if not any(k in codes for _,k in slots):
            warnings.append(group+" 未得到可用目标项")
    rows=[]
    for d in sorted(days):
        row=[d]
        for code in CODES:
            vals=set(slots[d,code])
            if len(vals)>1:
                warnings.append(f"{d} {code} 读数不一致，暂填 -")
            val=next(iter(vals)) if len(vals)==1 else None
            if code=="HCO3-":
                s=(gas or {}).get(d,"").strip()
                val=numeric(s,code) if s and s!="-" else None
            row.append(val or "-")
        rows.append(row)
    return Table(rows,list(dict.fromkeys(warnings)))

def workbook(table):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment,PatternFill,Font
    from openpyxl.utils import get_column_letter
    wb=Workbook()
    ws=wb.active
    ws.title="检验记录"
    for ref in ("A1:T1","V1:AE1"):
        ws.merge_cells(ref)
    ws["A1"]="生化指标"
    ws["U1"]="检生-急症血气"
    ws["V1"]="血常规指标"
    ws["A2"]="时间"
    for j,(code,name,*_) in enumerate(FIELDS,2):
        abbr={"HGB":"Hgb","HCT":"Hct","RDW-SD":"RDW-SD, fL"}.get(code,code)
        ws.cell(2,j,name+"\n("+abbr+")")
    from openpyxl.comments import Comment
    ws['AC2'].comment=Comment('沿用示例报告的中文名称，仅采集 MXD 或 MXD%，不把 MONO% 转填至本列。','LabScan')
    ws.freeze_panes="B3"
    for i,h in enumerate((26,52),1):
        ws.row_dimensions[i].height=h
        for j in range(1,32):
            cell=ws.cell(i,j)
            ws.column_dimensions[get_column_letter(j)].width=18 if j!=27 else 23
            cell.fill=PatternFill("solid",fgColor="173B50" if i==1 else "10655D" if j<21 else "325981")
            cell.font=Font(name="Microsoft YaHei",size=11,bold=True,color="FFFFFF")
            cell.alignment=Alignment(horizontal="center",vertical="center",wrap_text=True)
    for i,row in enumerate(table.checked(),3):
        ws.row_dimensions[i].height=21
        for j,s in enumerate(row,1):
            cell=ws.cell(i,j)
            if j==1:
                cell.value=date.fromisoformat(s)
                cell.number_format="yyyy-mm-dd"
            elif s=="-" or s[0] in "<>≤≥" or len(s)>15:
                cell.value=s
                cell.data_type="s"
            else:
                cell.value=Decimal(s)
            cell.alignment=Alignment(horizontal="center",vertical="center")
            if i%2==0:
                cell.fill=PatternFill("solid",fgColor="EBF5F5")
    buf=BytesIO()
    wb.save(buf)
    return buf.getvalue()

def export(table,path):
    path=Path(path)
    if path.suffix.lower()!=".xlsx" or path.exists():
        raise ValueError("请使用新的 .xlsx 文件名，原文件不会覆盖")
    data=workbook(table)
    with NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
    try:
        tmp.write_bytes(data)
        os.rename(tmp,path)  # Windows refuses an existing destination
    finally:
        tmp.unlink(missing_ok=True)

