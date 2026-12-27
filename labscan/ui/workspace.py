"""Offline lab review workstation. Patient data is session-only in phase 4."""
import sys
import os
import json
from labscan.data.child_ranges import read_settings
if sys.stdout is None:
    sys.stdout=open(os.devnull,'w')
if sys.stderr is None:
    sys.stderr=open(os.devnull,'w')
from labscan.ocr.scan_core import block_network
sys.addaudithook(block_network)
from copy import deepcopy
from pathlib import Path
from PySide6.QtWidgets import (QMainWindow,QApplication,QWidget,QVBoxLayout,QHBoxLayout,QFrame,
    QSplitter,QComboBox,QLineEdit,QFileDialog,QMessageBox,QInputDialog,QProgressBar,QSizePolicy,
    QScrollArea,QStackedWidget,QStyleFactory,QDialog,QPlainTextEdit)
from PySide6.QtCore import Qt,QSettings,QTimer,QSize
from PySide6.QtGui import QKeySequence,QShortcut,QIcon,QPixmap,QPainter,QColor,QFont
from labscan.ui.review_ui import Upload,Lens,DailyGrid,skin,button,label,row,NAMES,REVIEW_MARK,REVIEW_NAMES,review_colors
from labscan.data.review_data import Scan,Reader,flags,sources,group_for,gap_images
from labscan.data.patient import Patient,TITLES
from labscan.ui.photo_view import PhotoIndex,Gallery,HeaderStrip,caption
from labscan.data.lab_export import CODES,GROUPS,numeric,export
from labscan.data.win_copy import copy_windows

def panel(m=13):
    card=QFrame()
    card.setProperty("panel",True)
    box=QVBoxLayout(card)
    box.setContentsMargins(m,m,m,m)
    box.setSpacing(9)
    return card,box

def combo(items=()):
    c=QComboBox()
    c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    c.setMinimumContentsLength(4)
    c.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
    c.addItems(items)
    return c

def refill(widget,options,index=0):
    widget.blockSignals(True)
    widget.clear()
    widget.addItems(options)
    widget.setCurrentIndex(index)
    widget.blockSignals(False)

def icon():
    p=QPixmap(64,64)
    p.fill(Qt.GlobalColor.transparent)
    a=QPainter(p)
    a.setRenderHint(QPainter.RenderHint.Antialiasing)
    a.setBrush(QColor('#00766b'))
    a.setPen(Qt.PenStyle.NoPen)
    a.drawRoundedRect(1,1,62,62,16,16)
    a.setBrush(QColor('white'))
    for x,y,w,h in [(15,14,34,6),(15,28,21,6),(15,42,12,6)]:
        a.drawRoundedRect(x,y,w,h,2,2)
    a.setPen(QColor('#b2f5e4'))
    from PySide6.QtGui import QPen
    a.setPen(QPen(QColor('#a2f6cf'),5))
    a.drawLine(34,44,40,50)
    a.drawLine(40,50,53,34)
    a.end()
    return QIcon(p)

class Desk(QMainWindow):
    def __init__(self,testing=False):
        super().__init__()
        if testing:
            from PySide6.QtGui import QFontDatabase
            for name in ('msyh','msyhbd'):
                QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+name+'.ttc')
        self.setWindowTitle("检验记录  ·  本地工作台")
        self.setWindowIcon(icon())
        self.testing=testing
        self.settings=None if testing else QSettings("LabScan","Display")
        pref=lambda k,v:self.settings.value(k,v,type=int) if self.settings else v
        self.px=max(13,min(18,pref('size',14)))
        self.reader=Reader()
        self.job=None
        self.new_state()
        page=QWidget()
        self.setCentralWidget(page)
        main=QVBoxLayout(page)
        main.setContentsMargins(16,10,16,12)
        main.setSpacing(10)
        logo=label('')
        logo.setPixmap(self.windowIcon().pixmap(34,34))
        self.theme=combo(["跟随系统","浅色","深色"])
        self.theme.setCurrentIndex(max(0,min(2,pref('skin',0))))
        self.theme.setAccessibleName("界面主题")
        self.theme.currentIndexChanged.connect(self.style_ui)
        self.font_label=button("",lambda:self.resize_text(0),'quiet')
        self.font_label.setToolTip('恢复默认字号')
        self.next=button("下一位患者  →",self.reset)
        self.demo=button("模拟体验",self.example,'quiet')
        main.addLayout(row(logo,label("检验记录","title"),label("本机离线","live"),None,self.demo,
                           self.theme,button("A−",lambda:self.resize_text(-1)),self.font_label,
                           button("A＋",lambda:self.resize_text(1)),self.next))
        imports=QHBoxLayout()
        self.uploads={}
        for group in ('cbc','bio'):
            u=Upload(TITLES[group] if group=='cbc' else '生化检验')
            u.clicked.connect(lambda checked=False,k=group:self.pick(k))
            u.paths.connect(lambda paths,k=group:self.stage(k,paths))
            imports.addWidget(u,1)
            self.uploads[group]=u
        gas=button("血气分析    ↗\n手填 HCO3- · 预留导入",self.gas,'upload')
        self.gas_btn=gas
        imports.addWidget(gas,1)
        self.start=button("扫描",self.begin,"main")
        self.start.setMinimumHeight(57)
        imports.addWidget(self.start)
        main.addLayout(imports)
        self.progress=QProgressBar()
        self.progress.hide()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(7)
        self.progress.setFixedWidth(165)
        self.split=QSplitter(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(10)
        main.addWidget(self.split,1)
        card,body=panel()
        self.split.addWidget(card)
        self.count=label("0 天")
        self.mode=combo(["全部指标","生化检验","血常规","血气分析"])
        self.mode.setAccessibleName("显示指标")
        self.mode.currentIndexChanged.connect(self.filter)
        self.gallery=button('查看原图',self.browse_photos)
        self.gallery.setToolTip('浏览本次选择和已扫描的照片')
        self.previous=button("上一处核对",self.previous_issue,"review")
        self.jump=button("下一处核对",self.next_issue,"review")
        body.addLayout(row(label("按日汇总","section"),self.count,None,self.gallery,self.mode,self.previous,self.jump))
        self.stack=QStackedWidget()
        body.addWidget(self.stack,1)
        self.grid=DailyGrid()
        self.grid.picked.connect(self.select)
        blank=QWidget()
        bl=QVBoxLayout(blank)
        bl.addStretch()
        for text,role in [('从一组检验照片开始','section'),('拖入同一患者、同一张长表的纵向照片','small'),
                          ('识别后可以更换日期范围，继续追加。','small')]:
            l=label(text,role)
            l.setAlignment(Qt.AlignmentFlag.AlignCenter)
            bl.addWidget(l)
        bl.addLayout(row(None,button("试用两批模拟数据",self.example),None))
        bl.addStretch()
        self.stack.addWidget(blank)
        self.stack.addWidget(self.grid)
        self.intervals=button('识别核对阈值',self.configure_ranges)
        self.intervals.setToolTip('仅筛选 OCR 存疑提醒，不用于临床判断。')
        self.swatches={k:label(v+'  '+REVIEW_NAMES[k]) for k,v in REVIEW_MARK.items()}
        self.legend=QFrame()
        self.legend.setObjectName('reviewGuide')
        legend_box=QVBoxLayout(self.legend)
        legend_box.setContentsMargins(12,9,12,9)
        legend_box.setSpacing(8)
        self.intervals.setProperty('kind','quiet')
        legend_box.addLayout(row(label('标记','hint'),*self.swatches.values(),None,self.intervals,spacing=5))
        self.keycaps=[label('','cap') for _ in range(4)]
        items=[label('按键','hint')]
        for cap,text in zip(self.keycaps,('上一处','下一处','确认','确认并继续')):
            cap.setAlignment(Qt.AlignCenter)
            cap.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)
            cap.setMinimumWidth(26)
            items.extend((cap,label(text,'small')))
        legend_box.addLayout(row(*items,None,spacing=6))
        footer=QHBoxLayout()
        footer.addWidget(self.legend,1)
        body.addLayout(footer)
        self.side=QScrollArea()
        self.side.setWidgetResizable(True)
        self.side.setFrameShape(QFrame.Shape.NoFrame)
        self.side.setMinimumWidth(332)
        self.split.addWidget(self.side)
        self.split.setSizes([820,390])
        self.split.setStretchFactor(0,1)
        self.split.setStretchFactor(1,0)
        pane,box=panel()
        self.side.setWidget(pane)
        box.setSpacing(6)
        self.title=label("核对读数","section")
        self.title.setWordWrap(True)
        self.state=label("等待导入","live")
        box.addLayout(row(self.title,None,self.state))
        self.context=label("选择单元格，查看对应报告。")
        self.context.setWordWrap(True)
        box.addWidget(self.context)
        self.report=combo()
        self.report.currentIndexChanged.connect(self.show_report)
        self.report.setAccessibleName("当前日期的报告")
        box.addWidget(self.report)
        self.accept=button("选用整份",self.choose)
        self.combine_btn=button("补充同份",self.combine)
        self.move_btn=button("改日期",self.move)
        box.addLayout(row(self.accept,self.combine_btn,self.move_btn))
        self.src=combo()
        self.src.setAccessibleName("照片与候选读数")
        self.src.currentIndexChanged.connect(self.show_source)
        box.addWidget(self.src)
        self.header_panel=QWidget()
        head=QVBoxLayout(self.header_panel)
        head.setContentsMargins(0,0,0,0)
        head.setSpacing(3)
        self.header_title=label('','small')
        head.addWidget(self.header_title)
        self.header_lens=HeaderStrip()
        head.addWidget(self.header_lens)
        self.header_panel.hide()
        box.addWidget(self.header_panel)
        self.lens=Lens()
        self.lens.setMinimumHeight(115)
        box.addWidget(self.lens,1)
        self.compare=button('原图对照',lambda:self.browse_photos(True))
        box.addLayout(row(button("局部",self.lens.fit),button("整图",lambda:self.lens.fit(True)),self.compare,None,
                          button("−",lambda:self.lens.zoom(.8)),button("＋",lambda:self.lens.zoom(1.25))))
        self.tips=label("可用滚轮缩放，按住鼠标拖动照片。")
        self.tips.setWordWrap(True)
        box.addWidget(self.tips)
        self.value=QLineEdit()
        self.value.setPlaceholderText("输入数值或 -")
        self.value.setAccessibleName("核对值")
        self.value.setMaxLength(24)
        self.save=button("确认读数",self.save_value,'main')
        self.value.textChanged.connect(self.update_save_label)
        self.value.textEdited.connect(self.mark_draft)
        self.candidate=button("采用图中值",self.use_source,"quiet")
        box.addLayout(row(self.value,self.save))
        self.undo=button("撤销上一步",self.rollback,'quiet')
        box.addLayout(row(self.candidate,None,self.undo))
        self.status=label("仅使用获准的脱敏资料。退出前请复制或导出。")
        self.status.setWordWrap(True)
        self.issues=button("核对提醒",self.warnings)
        self.xlsx=button("导出 Excel",lambda:self.output(True))
        self.copy=button("复制全部结果",lambda:self.output(False),'main')
        self.status.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        self.guide=button("新手教程",self.tutorial,"quiet")
        self.guide.setToolTip("分步查看操作方法 · F1")
        from labscan.ui.review_keys import ReviewKeys
        self.keys=ReviewKeys(self)
        self.key_settings=button('快捷键设置',self.keys.configure,'quiet')
        main.addLayout(row(self.progress,self.guide,self.key_settings,self.status,self.issues,self.xlsx,self.copy))
        for shortcut,slot in [('F1',self.tutorial),('Ctrl+Z',self.rollback),('Ctrl+Shift+C',lambda:self.output(False))]:
            key=QShortcut(QKeySequence(shortcut),self)
            key.setAutoRepeat(False)
            key.activated.connect(slot)
        self.style_ui()
        self.refresh()
        self.resize(1260,820)
        screen=QApplication.primaryScreen().availableGeometry()
        self.resize(min(screen.width()-14,1260),min(screen.height()-52,820))
        QApplication.styleHints().colorSchemeChanged.connect(self.style_ui)

    def tutorial(self):
        if not self.job:
            from labscan.ui.walkthrough import Tour
            tour=Tour(self)
            if tour.exec()==QDialog.Accepted:
                from labscan.ui.practice import Practice
                practice=Practice(self)
                practice.show()
            tour.deleteLater()

    def new_state(self):
        self.patient=Patient()
        self.patient.rules=read_settings(self.settings)
        self.pictures={}
        self.photos=PhotoIndex()
        self.current_photo=None
        self.photo_col=None
        self.photo_box=[]
        self.photo_estimated=False
        self.staged={}
        self.history=[]
        self.sim=False
        self.days=[]
        self.point=None
        self.current=None
        self.reports=[]
        self.evidence=[]
        self.alerts=[]
        self.states={}
        self.copied=None

    def configure_ranges(self):
        from labscan.ui.range_ui import Ranges
        dialog=Ranges(self)
        if dialog.exec():
            self.patient.rules=dialog.rules
            for old in self.history:
                old.rules=dialog.rules
            if self.settings is not None:
                self.settings.setValue('ocrLimits9',json.dumps(dialog.rules))
            self.refresh(self.point)
            self.status.setText('核对规则已更新，未更改原始读数。')
        dialog.deleteLater()

    def style_ui(self,*_):
        index=self.theme.currentIndex()
        self.dark=index==2 or (index==0 and QApplication.styleHints().colorScheme()==Qt.ColorScheme.Dark)
        if self.settings:
            self.settings.setValue("size",self.px)
            self.settings.setValue("skin",index)
        self.font_label.setText(str(self.px))
        self.theme.setFixedWidth(self.px*5+40)
        self.mode.setFixedWidth(self.px*5+42)
        self.setStyleSheet(skin(self.dark,self.px))
        for state,badge in self.swatches.items():
            bg,fg,_=review_colors(self.dark)[state]
            badge.setStyleSheet(f'background:{bg};color:{fg};border-radius:5px;padding:3px 6px;')
        self.grid.size_for(self.px)
        self.side.setMinimumWidth(354+max(self.px-14,0)*14)
        if self.days:
            self.refresh(self.point)

    def resize_text(self,by):
        self.px=max(13,min(18,self.px+by)) if by else 14
        self.style_ui()

    def pick(self,k):
        if self.sim:
            return self.info('请先切换患者，模拟数据与实际照片分开处理。')
        paths=QFileDialog.getOpenFileNames(self,TITLES[k]+" · 同一张长表的纵向照片",'',
            '照片 (*.jpg *.jpeg *.png *.bmp *.webp)',options=QFileDialog.Option.DontUseNativeDialog)[0]
        if paths:
            self.stage(k,paths)

    def stage(self,k,paths):
        if self.sim or self.job:
            return self.info("请结束模拟或等待本批扫描完成。")
        self.staged[k]=list(dict.fromkeys(paths))
        self.uploads[k].update_count(len(self.staged[k]))
        self.gallery.setEnabled(bool(self.pictures or any(self.staged.values())))
        self.status.setText('待扫描图片仅用于本次追加，点击入口可重选。')

    def example(self):
        if self.job:
            return
        if self.staged or (self.patient.count and not self.sim):
            return self.info('请先切换患者，避免混入模拟数据。')
        self.launch(2 if self.sim else 1)

    def begin(self):
        if self.job:
            self.job.stop.set()
            self.start.setEnabled(False)
            self.status.setText("正在取消，本批不会合入。")
        elif self.sim:
            self.example()
        elif not self.staged:
            self.info('请先选择照片或试用模拟数据。')
        else:
            self.launch(0)

    def launch(self,example):
        self.job=Scan(self.reader,dict(self.staged),self.patient.count+1,example,dict(self.patient.windows))
        self.job.progress.connect(self.update_progress)
        self.job.finished.connect(self.complete)
        self.start.setText("取消扫描")
        self.progress.setRange(0,0)
        self.progress.show()
        for w in [self.next,self.demo,*self.uploads.values()]:
            w.setEnabled(False)
        self.stack.setEnabled(False)
        self.side.setEnabled(False)
        self.copy.setEnabled(False)
        self.xlsx.setEnabled(False)
        self.status.setText("正在准备本机识别模型…")
        self.key_settings.setEnabled(False)
        self.guide.setEnabled(False)
        self.gallery.setEnabled(False)
        self.job.start()

    def update_progress(self,i,n):
        if not self.job or self.job.stop.is_set():
            return
        self.progress.setRange(0,n*4)
        self.progress.setValue(i)
        self.status.setText(f"本机扫描  {min(n,i//4+1)} / {n} 张   ·   {i*100//(n*4)}%")

    def complete(self):
        job=self.job
        self.job=None
        self.progress.hide()
        self.key_settings.setEnabled(True)
        self.guide.setEnabled(True)
        for w in [self.next,self.demo,self.start,self.stack,self.side,*self.uploads.values()]:
            w.setEnabled(True)
        try:
            if job.stop.is_set():
                self.status.setText("扫描已取消，原有结果未变。")
            elif job.error:
                self.status.setText(job.error)
            else:
                self.ingest(*job.result,example=job.example)
        except ValueError as exc:
            self.status.setText("本批未合入。"+str(exc))
        finally:
            job.result=None
            job.files.clear()
            job.deleteLater()
            self.controls()

    def ingest(self,data,ids,pictures,example=0):
        continuations=[f"{TITLES[k]}　{v['dates'][0]} 至 {v['dates'][-1]}，共 {len(v['dates'])} 列"
                       for k,v in data.items() if 'origin' in v]
        if continuations and QMessageBox.question(self,'确认续图日期',
                '本次未读到日期，是否按上次同类表头逐列补充？\n\n'+'\n'.join(continuations)+
                '\n\n仅适用于同一患者、只上下滚动的照片。若横向滚动过，请选“否”并补入新表头。',
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            self.status.setText('未合入续图，原有结果未变。请重新选择含对应表头的一组照片。')
            return
        self.patient.append(data,ids)
        self.photos.add(self.patient.count,data,pictures)
        self.pictures.update(pictures)
        self.history.clear()
        self.staged.clear()
        for u in self.uploads.values():
            u.update_count(0)
        self.sim=bool(example)
        self.refresh()
        self.status.setText(('模拟数据 · ' if self.sim else '')+f"第 {self.patient.count} 批已完成，当前 {len(self.days)} 个日期。")

        saved=[TITLES[k] for k,v in data.items() if not v['cells'] and 'header' in v]
        if saved:
            self.status.setText('、'.join(saved)+'仅记住了日期表头，未提取数值。可继续导入同一时间段的照片。')
        elif continuations:
            self.status.setText('已按上次表头逐列补充，请抽查日期和数值。')

    def controls(self):
        self.gallery.setEnabled(bool(self.pictures or any(self.staged.values())) and not self.job)
        self.intervals.setEnabled(not self.job)
        self.start.setText("取消扫描" if self.job else "追加模拟批次" if self.sim else "追加扫描" if self.patient.count else "扫描")
        self.demo.setText("模拟下一批" if self.sim else "模拟体验")
        for w in [self.copy,self.xlsx,self.issues]:
            w.setEnabled(bool(self.days) and not self.job)
        self.undo.setEnabled(bool(self.history))
        self.previous.setEnabled(bool(self.alerts))
        self.jump.setEnabled(bool(self.alerts))
        self.issues.setText(f"核对提醒  {len(self.patient.table().warnings)}")

    def refresh(self,point=None):
        table=self.patient.table()
        self.preview_table=table
        self.states=flags(self.patient,table)
        self.gaps=table.gaps
        self.sparse=table.sparse
        self.days=[r[0] for r in table.rows]
        self.count.setText(f"{self.patient.count} 批 · {len(self.days)} 天")
        self.alerts=[]
        pending=set()
        for d in self.days:
            for c in CODES:
                state=self.states.get((d,c))
                if state=='复查':
                    key=(d,group_for(c))
                    if key not in pending:
                        pending.add(key)
                        self.alerts.append((d,c))
                elif state in ('冲突','存疑','缺失待核对','疑似误扫'):
                    self.alerts.append((d,c))
        self.grid.show_rows(table,self.states,self.dark)
        self.stack.setCurrentIndex(int(bool(self.days)))
        self.controls()
        if self.days:
            if not point or point[0] not in self.days:
                point=self.alerts[0] if self.alerts else (self.days[0],next((c for c,v in zip(CODES,table.rows[0][1:]) if v!='-'),CODES[0]))
            self.focus_cell(*point)
        else:
            self.point=None
            self.current=None
            self.reports=[]
            self.title.setText('核对读数')
            self.context.setText('点击结果表格中的数值，查看照片与来源。')
            self.state.setText('等待导入')
            refill(self.report,[])
            self.show_report()
            self.side.setEnabled(False)

    def filter(self,*_):
        index=self.mode.currentIndex()
        for j,c in enumerate(CODES):
            self.grid.right.setColumnHidden(j,bool(index) and group_for(c)!=['','bio','cbc','gas'][index])
        if self.days and self.point and self.grid.right.isColumnHidden(CODES.index(self.point[1])):
            self.focus_cell(self.point[0] if self.point[0] in self.days else self.days[0],CODES[self.grid.first()])

    def focus_cell(self,d,c):
        j=CODES.index(c)
        if self.grid.right.isColumnHidden(j):
            self.mode.setCurrentIndex(0)
        i=self.days.index(d)
        self.grid.right.setCurrentCell(i,j)
        self.grid.right.scrollToItem(self.grid.right.item(i,j))
        if self.point!=(d,c):
            self.select(d,c)

    def gas(self):
        if self.days and not self.job:
            self.focus_cell(self.point[0],'HCO3-')
            self.value.setFocus()
            self.value.selectAll()
        elif not self.job:
            self.info("请先扫描检验照片，再按日期手填碳酸氢盐。")

    def select(self,d,c):
        self.side.setEnabled(not self.job)
        self.point=(d,c)
        group=group_for(c)
        self.title.setText(NAMES[c]+"  ·  "+c)
        self.context.setText(d+'   /   '+TITLES.get(group,'血气分析'))
        self.reports=self.patient.groups().get((d,group),[])
        picked=self.patient.picks.get((d,group))
        ix=next((i for i,r in enumerate(self.reports) if r.uid==picked),0)
        refill(self.report,[("已选  " if r.uid==picked else "")+r.description() for r in self.reports],ix)
        self.show_report()

    def show_report(self,*_):
        self.grid.stop_edit()
        self.references=[]
        index=self.report.currentIndex()
        r=self.reports[index] if index>=0 else None
        self.current=r
        gas=self.point and self.point[1]=='HCO3-'
        self.accept.setEnabled(bool(r and len(self.reports)>1))
        self.combine_btn.setEnabled(self.accept.isEnabled())
        self.move_btn.setEnabled(bool(r))
        self.report.setEnabled(bool(r))
        self.value.setEnabled(bool(r or gas))
        self.save.setEnabled(bool(r or gas))
        self.save.setText("确认读数")
        self.evidence=[]
        self.value.clear()
        self.tips.setText("该日未导入此类报告。" if self.point else "滚轮缩放 · 拖动查看")
        if gas:
            self.state.setText("手填")
            self.tips.setText("按日期输入碳酸氢盐，留空表示缺失。")
            self.value.setText(self.patient.gas.get(self.point[0],''))
        elif r:
            code=self.point[1]
            values=r.readings().get(code,set())
            v=r.edits.get(code,next(iter(values)) if len(values)==1 else None)
            self.value.setText(v or '')
            self.evidence=sources(r,code)
            state=self.states.get(self.point,'已识别' if v else '缺项')
            if self.patient.picks.get(r.key)!=r.uid:
                state='预览中'
            self.state.setText(state)
            self.tips.setText('确认读数不会切换报告，请另点“选用整份”。' if state=='预览中' else '橙框定位读数。滚轮缩放，拖动查看。')
            if state=='图像空白':
                self.tips.setText('原图对应区域清晰且为空，已自动标为 -。仍可手动补录。')
            if state=='疑似误扫':
                self.tips.setText(f'仅 {self.sparse[self.point]}/{len(self.days)} 个日期有值。请对照原图，正确则确认读数，误扫请改为 - 并确认。')
            if state in ('存疑','区间内','已识别'):
                unit,low,high=self.patient.rules[code]
                band=f'{low}–{high} {unit}' if low else f'未设区间 · {unit}'
                self.tips.setText(('存疑值在阈值内，跳过提醒' if state=='区间内' else '识别核对阈值')+' · '+band)
        elif self.point:
            self.state.setText("缺项")
        if self.point in self.sparse and self.state.text()=='存疑':
            self.tips.setText(self.tips.text()+f' · 仅 {self.sparse[self.point]}/{len(self.days)} 个日期有值，也请检查是否误扫。')
        if self.point in self.gaps and (not r or self.patient.picks.get(r.key)==r.uid):
            self.state.setText("缺失待核对")
            hint="有值请补录，无值直接确认缺失。" if r or gas else "当日无此类报告，可补录或确认缺失。"
            self.tips.setText(f"该指标有 {self.gaps[self.point]}/{len(self.days)} 个日期有值。"+hint)
            self.save.setEnabled(True)
            self.value.setEnabled(True)
            self.save.setText("确认缺失")
        elif self.point and self.states.get(self.point)=='已核对' and not self.value.text() and (not r or self.patient.picks.get(r.key)==r.uid):
            self.state.setText("已核对")
            self.tips.setText("已确认缺失，导出时保留 -。")
        if r and any(s.get('minus_removed') for cell in r.cells if cell['code']==self.point[1] for s in cell.get('sources',[])):
            self.tips.setText(self.tips.text()+' · 已去负号')
        if self.point and not self.evidence and self.state.text() not in ('预览中','复查'):
            self.references=gap_images(self.patient,self.preview_table,self.point,self.pictures,self.photos,self.current)
        options=[f"批 {b} · 图 {p} · 第 {col} 列    {v}" for b,g,p,v,box,col in self.evidence]
        refill(self.src,options or [ref[2] for ref in self.references])
        self.show_source()
        if self.point and self.value.isEnabled() and self.states.get(self.point) in REVIEW_MARK:
            self.grid.edit_cell(self.value)
            if self.grid.editor:
                self.grid.editor.textEdited.connect(self.mark_draft)

    def browse_photos(self,active=False):
        if self.job or not (self.pictures or any(self.staged.values())):
            return
        dialog=Gallery(self,active)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def display_photo(self,key,box,col=None,estimated=False):
        self.current_photo=key
        self.photo_col=col
        self.photo_box=box
        self.photo_estimated=estimated
        self.lens.load(self.pictures[key],box,estimated)
        self.compare.setEnabled(True)
        header=self.photos.links.get(key)
        if header in self.pictures:
            rect=self.photos.date_box(header,col)
            self.header_title.setText('对应表头 · '+caption(header)+(f' · 第 {col} 列' if rect else ''))
            self.header_panel.show()
            self.header_lens.load(self.pictures[header],rect)

    def show_source(self,*_):
        self.current_photo=None
        self.photo_col=None
        self.photo_box=[]
        self.photo_estimated=False
        self.compare.setEnabled(False)
        self.header_panel.hide()
        self.header_lens.empty('')
        self.header_title.clear()
        i=self.src.currentIndex()
        self.src.setEnabled(i>=0)
        self.candidate.setEnabled(i>=0 and bool(self.evidence))
        if i>=0 and self.references:
            key,box,_,estimated,col=self.references[i]
            self.display_photo(key,box,col,estimated)
            if estimated and self.state.text()=='图像空白':
                self.tips.setText('已自动标为 -。虚线框按实际列距估算，仍可手动补录。')
            else:
                self.tips.setText('虚线框按前后日期的实际列距估算，已考虑同日复查。请对照图片确认。' if estimated else '当前显示相邻日期的原图，无法确定缺失格位置，请勿照抄。')
            return
        if i>=0:
            b,g,p,v,box,col=self.evidence[i]
            raw=self.pictures.get((b,g,p))
            if raw:
                self.display_photo((b,g,p),box,col)
                return
        self.lens.empty('暂无来源照片' if self.point else '照片核对区')

    def use_source(self):
        if self.evidence:
            self.value.setText(self.evidence[self.src.currentIndex()][3])
            self.value.setFocus()

    def push(self):
        self.history=(self.history+[deepcopy(self.patient)])[-20:]

    def changed(self,point):
        self.refresh(point)
        self.status.setText("已更新预览 · 可撤销本批内的修改。")

    def mark_draft(self,*_):
        if self.grid.editor:
            self.save.setText('确认缺失' if self.value.text().strip() in ('','-') and self.point in self.gaps else '确认修改')
            self.save.setToolTip(self.keys.caption+' · 未确认的修改不会保存，Esc 可还原。')

    def update_save_label(self,*_):
        editor=self.grid.editor
        if editor is not None and editor.text()!=self.value.text():
            editor.setText(self.value.text())
        if self.state.text()=='缺失待核对':
            self.save.setText('确认缺失' if self.value.text().strip() in ('','-') else '确认读数')

    def confirm_next(self):
        if self.job or not self.point or not self.save.isEnabled():
            return
        old=self.point
        if not self.save_value() or not self.alerts or old in self.alerts:
            return
        order=lambda p:(p[0],CODES.index(p[1]))
        target=next((p for p in self.alerts if order(p)>order(old)),self.alerts[0])
        self.focus_cell(*target)
        if self.grid.editor is None and self.value.isEnabled():
            self.value.setFocus()
            self.value.selectAll()

    def save_value(self):
        if self.job or not self.point:
            return
        d,c=self.point
        raw=self.value.text().strip()
        try:
            if raw and raw!='-':
                raw=numeric(raw,c)
            self.push()
            gap=self.patient.gap_key(d,c)
            if self.state.text()=='缺失待核对' and raw in ('','-'):
                self.patient.checked_gaps.add(gap)
                self.changed((d,c))
                return True
            self.patient.checked_gaps.discard(gap)
            if c=='HCO3-':
                self.patient.gas[d]=raw
            elif self.current:
                self.patient.revise(self.current.uid,c,raw)
            elif raw and raw!='-' and (d,c) in self.gaps:
                self.patient.supplement(d,group_for(c),c,raw)
            self.changed((d,c))
            return True
        except ValueError:
            self.info('请输入数值或 - 。清空后确认可恢复识别结果。')

    def choose(self):
        self.push()
        self.patient.choose(self.current.uid)
        self.changed(self.point)

    def move(self):
        r=self.current
        d,ok=QInputDialog.getText(self,"修正报告日期","只移动当前报告，手填值保留在原日期。",text=r.day)
        if ok and d!=r.day:
            self.push()
            try:
                self.patient.move(r.uid,d)
            except ValueError:
                self.history.pop()
                return self.info("请输入有效日期 YYYY-MM-DD。")
            self.changed((d,self.point[1]))

    def combine(self):
        r=self.current
        options=[x for x in self.reports if x.uid!=r.uid]
        labels=[x.description() for x in options]
        item,ok=QInputDialog.getItem(self,'补充同一份报告','请只选择同一次检验的另一部分。',labels,0,False)
        if ok:
            self.push()
            try:
                self.patient.combine(r.uid,options[labels.index(item)].uid)
            except ValueError as exc:
                self.history.pop()
                return self.info(str(exc))
            self.changed(self.point)

    def rollback(self):
        if self.history and not self.job:
            self.patient=self.history.pop()
            self.refresh(self.point)
            self.status.setText("已撤销上一步修改。")

    def next_issue(self):
        self.navigate_issue(1)

    def previous_issue(self):
        self.navigate_issue(-1)

    def navigate_issue(self,step):
        if not self.alerts or self.job: return
        order=lambda p:(p[0],CODES.index(p[1]))
        items=self.alerts if step>0 else self.alerts[::-1]
        current=order(self.point)
        def ahead(point):
            return order(point)>current if step>0 else order(point)<current
        target=next((p for p in items if ahead(p)),items[0])
        self.focus_cell(*target)

    def info(self,text):
        QMessageBox.information(self,"检验记录",text)

    def warnings(self):
        items=self.patient.table().warnings
        if not items:
            return self.info('暂无提醒。仍请对照原图检查日期和数值。')
        dlg=QDialog(self)
        dlg.setWindowTitle('核对提醒')
        lay=QVBoxLayout(dlg)
        view=QPlainTextEdit()
        view.setReadOnly(True)
        view.setPlainText('\n'.join(items))
        lay.addWidget(view)
        lay.addWidget(button("关闭",dlg.accept))
        dlg.resize(500,360)
        dlg.exec()

    def excel_path(self):
        return QFileDialog.getSaveFileName(self,'另存为新文件','','Excel (*.xlsx)',options=QFileDialog.Option.DontConfirmOverwrite|QFileDialog.Option.DontUseNativeDialog)[0]

    def output(self,save):
        if self.job or not self.days:
            return
        data=self.patient.table()
        if data.warnings:
            msg=QMessageBox(self)
            msg.setWindowTitle("核对提醒")
            msg.setText(f"仍有 {len(data.warnings)} 条提醒。按当前表格输出？")
            msg.setInformativeText("存疑值按预览保留。无唯一读数或未选择的报告填 - 。")
            msg.setDetailedText('\n'.join(data.warnings))
            go=msg.addButton("继续导出" if save else "继续复制",QMessageBox.ButtonRole.AcceptRole)
            back=msg.addButton("返回核对",QMessageBox.ButtonRole.RejectRole)
            msg.setDefaultButton(back)
            msg.exec()
            if msg.clickedButton()!=go:
                return
        try:
            if save:
                name=self.excel_path()
                if not name:
                    return
                export(data,name if name.lower().endswith('.xlsx') else name+'.xlsx')
                self.status.setText("已导出 Excel · 两行表头，数据从 A3 开始。")
            else:
                from ctypes import windll
                copy_windows(int(self.winId()),data.tsv())
                self.copied=windll.user32.GetClipboardSequenceNumber()
                self.status.setText(f"已复制 {len(data.rows)} 行 × 31 列。AC 列为 MXD%，请核对表头。")
        except (ValueError,OSError):
            self.info("操作未完成。请检查文件名是否已存在或剪贴板是否被占用。")

    def clear_clip(self):
        if self.copied is not None:
            import ctypes as ct
            u=ct.windll.user32
            if u.OpenClipboard(ct.c_void_p(int(self.winId()))):
                try:
                    if self.copied==u.GetClipboardSequenceNumber():
                        u.EmptyClipboard()
                finally:
                    u.CloseClipboard()
            self.copied=None

    def confirm_exit(self):
        return not (self.staged or self.days) or QMessageBox.question(self,"清空当前患者",
            "当前照片和未保存结果将清空，已导出的文件保留。请先完成粘贴或导出。继续吗？",
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes

    def reset(self):
        if self.job or not self.confirm_exit():
            return
        self.clear_clip()
        self.reader=Reader()
        self.new_state()
        for u in self.uploads.values():
            u.update_count(0)
        self.mode.setCurrentIndex(0)
        self.refresh()
        self.status.setText("已清空，可以导入下一位患者的资料。")

    def closeEvent(self,e):
        if self.job:
            self.job.stop.set()
            self.status.setText("正在取消，请在任务结束后关闭。")
            e.ignore()
        elif self.confirm_exit():
            self.clear_clip()
            e.accept()
        else:
            e.ignore()

if __name__=='__main__':
    import os
    test='--self-test' in sys.argv
    if test:
        os.environ['QT_QPA_PLATFORM']='offscreen'
    app=QApplication(sys.argv)
    app.setStyle('Fusion')
    win=Desk(test)
    win.show()
    if test:
        from labscan.diagnostics.workspace_check import verify
        try:
            verify(win,app)
        except Exception:
            import traceback
            Path("phase4-check.txt").write_text(traceback.format_exc(),encoding='utf-8')
            sys.exit(1)
        Path("phase4-check.txt").write_text("PASS: simulated two batches, sources, selection, edits, themes, Excel and reset",encoding="utf-8")
    else:
        sys.exit(app.exec())

