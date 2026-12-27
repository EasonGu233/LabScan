"""Optional, read-only guided tour anchored to the live workstation."""
from PySide6.QtWidgets import QDialog,QFrame,QVBoxLayout,QProgressBar
from PySide6.QtCore import Qt,QPoint,QRect
from PySide6.QtGui import QPainter,QColor,QPen,QPainterPath
from labscan.ui.review_ui import button,label,row

class Tour(QDialog):
    def __init__(self,w):
        super().__init__(w,Qt.Dialog|Qt.FramelessWindowHint)
        self.setWindowTitle('新手教程')
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setObjectName('tour')
        self.setStyleSheet('QDialog#tour { background:transparent; }')
        self.setGeometry(QRect(w.mapToGlobal(QPoint()),w.size()))
        self.steps=[
            (w.demo,'先用模拟数据练习','跟着高亮区域熟悉操作。教程不会修改当前记录。空白会话中可点“模拟体验”练习，再点“下一位患者”退出模拟。'),
            (w.uploads['cbc'],'选择血常规照片','点击选择或拖入照片。首次扫描请包含完整日期行。同一时间段上下滚动拍的照片可以多选，顺序不限。'),
            (w.uploads['bio'],'单独导入生化检验','把生化照片放在这里。两类报告各自记忆表头，扫描后按自然日汇总。一次只处理一位患者。'),
            (w.start,'扫描与追加','首次点“扫描”，后续点“追加扫描”。单独追加无表头的续图时，先核对首末日期和列数。横向滚动过就要重新拍入日期行。'),
            (w.gallery,'查看原图与表头','选图后或扫描后，点“查看原图”浏览照片。核对续图时，读数上方同步显示对应日期。点“原图对照”会自动对齐日期列。滚轮缩放、左右拖动会同步，两图可各自上下移动。'),
            (w.gas_btn,'补录血气数据','在表格中点选对应日期，再点“血气分析”。在右侧输入 HCO₃⁻ 数值，按回车确认。'),
            (w.jump,'逐个查看待核对项',w.keys.caption+'。粉红底的“缺”提醒查漏扫，“查”提醒核实少数日期的读数是否误扫。正好一半时两种都提示。'),
            (w.side,'查看照片并确认','选中红格直接输入，再按确认键。切换格子会放弃未确认的修改。虚线框表示根据前后日期估计的位置。同日复查请先预览，再点“选用整份”。'),
            (w.copy,'把结果粘贴到 Excel','点“复制全部结果”，在 Excel 的首个日期单元格按 Ctrl+V。也可点旁边的“导出 Excel”。有提醒时可返回核对或继续输出。'),
            (w.save_record,'需要下次继续时','默认不保存。点“保存记录”可保存进度，附图前请逐张检查脱敏效果。下次点“打开记录”恢复，再提供一张带日期的照片来续扫。'),
            (w.next,'切换患者','先粘贴或保存所需结果，再点“下一位患者”清空当前数据和表头。以后可在左下角或按 F1 重看教程。'),
            (w.demo,'动手练习一次','点击“开始模拟实操”，在独立窗口扫描示例图、核对红色单元格并练习选择同日复查。关闭练习即可返回，当前患者和待扫描照片会保留。')]
        self.card=QFrame(self)
        self.card.setProperty('panel',True)
        self.card.setFixedWidth(min(w.width()-32,max(400,w.px*29)))
        layout=QVBoxLayout(self.card)
        layout.setContentsMargins(20,16,20,18)
        layout.setSpacing(12)
        self.counter=label('','live')
        layout.addLayout(row(self.counter,None,button('退出教程',self.reject,'quiet')))
        self.progress=QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(5)
        self.progress.setRange(0,len(self.steps))
        layout.addWidget(self.progress)
        self.heading=label('','title')
        self.body=label('','body')
        self.body.setWordWrap(True)
        layout.addWidget(self.heading)
        layout.addWidget(self.body)
        self.back=button('上一步',lambda:self.go(self.index-1))
        self.forward=button('下一步',lambda:self.go(self.index+1),'main')
        self.forward.setDefault(True)
        layout.addLayout(row(self.back,None,self.forward))
        self.go(0)

    def go(self,i):
        if i>=len(self.steps):
            return self.accept()
        self.index=max(0,i)
        target,title,description=self.steps[self.index]
        self.counter.setText(f'新手教程   {self.index+1} / {len(self.steps)}')
        self.progress.setValue(self.index+1)
        self.heading.setText(title)
        self.body.setText(description)
        self.back.setEnabled(self.index>0)
        self.forward.setText('开始模拟实操' if self.index==len(self.steps)-1 else '下一步  →')
        self.forward.setFocus()
        self.card.setFixedHeight(self.card.layout().totalHeightForWidth(self.card.width()))
        pos=target.mapTo(self.parentWidget(),QPoint())
        self.spot=QRect(pos,target.size()).adjusted(-4,-4,4,4)
        r=self.spot
        width,height=self.card.width(),self.card.height()
        x=r.center().x()-width//2
        y=r.bottom()+16
        if y+height>self.height()-12:
            y=r.top()-height-16
        if y<12:
            x=r.left()-width-16 if r.left()>width+24 else r.right()+16
            y=r.center().y()-height//2
        self.card.move(max(12,min(x,self.width()-width-12)),max(12,min(y,self.height()-height-12)))
        self.update()

    def keyPressEvent(self,event):
        if event.key() in (Qt.Key_Right,Qt.Key_Left):
            self.go(self.index+(1 if event.key()==Qt.Key_Right else -1))
        else:
            super().keyPressEvent(event)

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path=QPainterPath()
        path.addRect(self.rect())
        path.addRoundedRect(self.spot,10,10)
        p.fillRect(self.rect(),QColor(5,17,30,1))
        p.fillPath(path,QColor(5,17,30,170))
        p.setPen(QPen(QColor('#48e3c2'),3))
        p.drawRoundedRect(self.spot,10,10)
        p.end()

