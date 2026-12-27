"""One patient in memory. A day groups reports, never identifies a measurement."""
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date
from collections import defaultdict
from labscan.data.lab_export import CODES, GROUPS, identify, numeric, project
from labscan.data.child_ranges import default_rules,needs_check

TITLES={'bio':'生化','cbc':'血常规'}

@dataclass
class Report:
    uid:int
    batch:int
    group:str
    day:str
    time:str
    column:int
    cells:list
    sources:set=field(default_factory=set)
    edits:dict=field(default_factory=dict)
    empty_codes:list=field(default_factory=list)

    @property
    def key(self):
        return self.day,self.group

    def readings(self):
        slots=defaultdict(set)
        for c in self.cells:
            try:
                val=numeric(c['value'],c['code'])
            except ValueError:
                val=None
            slots[c['code']].add(val)
        return slots

    def selected_cells(self):
        cells=[dict(c,date=self.day) for c in self.cells if c['code'] not in self.edits]
        for code,val in self.edits.items():
            if val!='-':
                cells.append(dict(label=code,value=val,date=self.day,review=False))
        return cells

    def description(self):
        if not self.column: return "手动补录"
        return f"第{self.batch}批 · 第{self.column}列 · {self.time or '时间未识别'}"

class Patient:
    def __init__(self):
        self.reports={}
        self.windows={}
        self.checked_gaps=set()
        self.picks={}
        self.confirmed=set()
        self.pending=set()
        self.gas={}
        self.warnings=[]
        self.count=0
        self.serial=0
        self.rules=default_rules()

    def groups(self):
        groups=defaultdict(list)
        for report in self.reports.values():
            groups[report.key].append(report)
        return groups

    def choose(self,uid):
        report=self.reports[uid]
        self.picks[report.key]=uid
        self.confirmed.add(uid)
        self.pending.discard(report.key)

    def _sync(self):
        groups=self.groups()
        self.picks={k:v for k,v in self.picks.items() if k in groups and self.reports[v].key==k}
        self.pending.intersection_update(groups)
        for key,items in groups.items():
            if len(items)==1:
                self.picks[key]=items[0].uid
                self.pending.discard(key)
            elif key not in self.picks:
                self.pending.add(key)

    def append(self,data,ids=None):
        # Work on a copy so a malformed second category cannot commit a partial batch.
        trial=deepcopy(self)
        trial.count+=1
        before=len(trial.reports)
        for group,batch in data.items():
            identity=(ids or {}).get(group,trial.count)
            origin=batch.get('origin')
            if 'header' in batch:
                # Keep header geometry in this session only. A header-only photo
                # establishes a window without creating empty duplicate reports.
                if not batch['cells'] and 'origin' not in batch and not any(
                        '暂未合并' in msg for msg in batch['issues']):
                    trial.windows[group]=(batch['header'],None)
                    continue
                trial.windows[group]=(batch['header'],origin or identity)
            if not batch['dates'] or not batch['cells']:
                reason=next(iter(batch.get('issues',[])),'缺少表头或可用结果，请重新选图。')
                raise ValueError(TITLES[group]+' · '+reason)
            seen=set()
            for msg in batch.get('issues',[]):
                if '同日多列' not in msg:
                    trial.warnings.append(f'批{trial.count} {TITLES[group]} · {msg}')
            for j,d in enumerate(batch['dates'],1):
                date.fromisoformat(d)
                cells=[]
                for c in batch['cells']:
                    if c['column']!=j:
                        continue
                    code=identify(c['label'],group)
                    if code:
                        cells.append(dict(c,code=code,batch=trial.count))
                if not cells:
                    trial.warnings.append(f'{d} {TITLES[group]} 第{j}列没有匹配项')
                tm=batch.get('times',['']*len(batch['dates']))[j-1]
                empty=batch.get("empty_codes",{}).get(j,[])
                token=(identity,j)
                if origin is not None:
                    matches=[r for r in trial.reports.values() if r.group==group and (origin,j) in r.sources]
                    if len(matches)!=1 or matches[0].day!=d:
                        raise ValueError('原报告日期或列对应关系已改变，请重新导入表头。')
                    r=matches[0]
                    if token not in r.sources:
                        r.empty_codes=sorted(set(r.empty_codes).union(empty))
                    if cells and token not in r.sources:
                        r.cells.extend(cells)
                        r.sources.add(token)
                    continue
                trial.serial+=1
                new=Report(trial.serial,trial.count,group,d,tm,j,cells,{token},empty_codes=list(empty))
                existing=[r for r in trial.reports.values() if r.group==group and token in r.sources]
                if existing:
                    seen.add(existing[0].uid)
                    continue
                matches=[]
                for r in trial.groups()[new.key]:
                    if r.uid in seen or not tm or tm!=r.time:
                        continue
                    a,b=r.readings(),new.readings()
                    common=a.keys() & b.keys()
                    if common and all(a[k]==b[k] and len(a[k])==1 and None not in a[k] for k in common):
                        matches.append(r)
                if len(matches)==1:
                    r=matches[0]
                    r.cells.extend(cells)
                    r.empty_codes=sorted(set(r.empty_codes).union(empty))
                    r.sources.add(token)
                    seen.add(r.uid)
                    continue
                if trial.groups()[new.key]:
                    trial.pending.add(new.key)
                    if trial.picks.get(new.key) not in trial.confirmed and not any(r.edits for r in trial.groups()[new.key]):
                        trial.picks.pop(new.key,None)
                trial.reports[new.uid]=new
                seen.add(new.uid)
        trial._sync()
        self.__dict__.update(trial.__dict__)
        return len(self.reports)-before

    def combine(self,target,other):
        a,b=self.reports[target],self.reports[other]
        if a.key!=b.key or target==other or (a.time and b.time and a.time!=b.time):
            raise ValueError("只能补充同一天、同类、时间不冲突的报告。")
        if any(k in a.edits and a.edits[k]!=v for k,v in b.edits.items()):
            raise ValueError("两份报告存在相互冲突的手工修改，请先核对。")
        a.cells.extend(b.cells)
        a.empty_codes=sorted(set(a.empty_codes).union(b.empty_codes))
        a.sources.update(b.sources)
        a.edits.update(b.edits)
        a.time=a.time or b.time
        del self.reports[other]
        self.confirmed.discard(other)
        self.picks.pop(a.key,None)
        self._sync()
        if len(self.groups()[a.key])==1:
            self.choose(target)

    def move(self,uid,d):
        if date.fromisoformat(d).isoformat()!=d:
            raise ValueError("日期格式应为 YYYY-MM-DD")
        r=self.reports[uid]
        if d==r.day:
            return
        self.windows.pop(r.group,None)
        old=r.day
        r.day=d
        if len(self.groups()[r.key])>1:
            self.pending.add(r.key)
        if self.gas.get(old):
            self.warnings.append(f'{old} 的 HCO₃⁻ 保留在原日期，请核对。')
        self._sync()

    def supplement(self,d,group,code,raw):
        if (d,group) in self.groups() or not any(r.day==d for r in self.reports.values()) and d not in self.gas:
            raise ValueError('请在已有日期补录')
        val=numeric(raw,code)
        self.serial+=1
        self.reports[self.serial]=Report(self.serial,self.count,group,d,'',0,[],edits={code:val})
        self._sync()

    def revise(self,uid,code,raw):
        r=self.reports[uid]
        if code not in GROUPS[r.group]:
            raise ValueError('项目不属于该报告')
        if not raw:
            r.edits.pop(code,None)
        else:
            r.edits[code]='-' if raw=='-' else numeric(raw,code)

    def view(self):
        out={}
        for day,group in sorted(self.groups()):
            slot=out.setdefault(group,dict(dates=[],cells=[],issues=[]))
            slot['dates'].append(day)
            uid=self.picks.get((day,group))
            if uid:
                for cell in self.reports[uid].selected_cells():
                    if cell.get('code')=='MONO%':
                        continue
                    if cell.get('review'):
                        cell['review']=needs_check(cell,self.rules)
                    slot['cells'].append(cell)
            if (day,group) in self.pending:
                status="沿用已选报告，请确认新增项" if uid else "未选择，本组暂填 -"
                slot['issues'].append(f"{day} {TITLES[group]} · {status}")
        if out:
            first=next(iter(out.values()))
            first['dates'].extend(d for d,v in self.gas.items() if v and d not in first['dates'])
            first['issues'].extend(self.warnings)
        return out

    def gap_key(self,d,code):
        group='bio' if code in GROUPS['bio'] else 'cbc'
        return d,code,None if code=='HCO3-' else self.picks.get((d,group))

    def table(self):
        table=project(self.view(),self.gas)
        n=len(table.rows)
        for j,code in enumerate(CODES,1):
            count=sum(row[j]!='-' for row in table.rows)
            if 0<count and 2*count<=n and code!='HCO3-':
                group='bio' if code in GROUPS['bio'] else 'cbc'
                for row in table.rows:
                    d=row[0]
                    if row[j]=='-' or (d,group) in self.pending:
                        continue
                    report=self.reports.get(self.picks.get((d,group)))
                    if report and code not in report.edits:
                        table.sparse[d,code]=count
                        table.warnings.append(f'{d} {code} 仅 {count}/{n} 个日期有值，请核查是否误扫')
            if 2*count<n or count==n:
                continue
            for row in table.rows:
                if row[j]!='-':
                    continue
                d=row[0]
                key=self.gap_key(d,code)
                if code=='HCO3-':
                    if self.gas.get(d)=='-': continue
                else:
                    group='bio' if code in GROUPS['bio'] else 'cbc'
                    r=self.reports.get(key[2])
                    if (d,group) in self.pending or (r and (code in r.edits or code in r.empty_codes or
                            any(c['code']==code for c in r.cells))):
                        continue
                if key in self.checked_gaps:
                    continue
                table.gaps[d,code]=count
                table.warnings.append(f'{d} {code} 缺失，已有 {count}/{n} 个日期有值，请核对')
        return table

