from PySide6.QtWidgets import (QStyledItemDelegate,QStyle,QLineEdit,QWidget,QLabel,QPushButton,QFrame,QHBoxLayout,QVBoxLayout,
    QGraphicsView,QGraphicsScene,QTableWidget,QTableWidgetItem,QAbstractItemView,QHeaderView)
from PySide6.QtGui import QColor,QImage,QPixmap,QPen,QPainter,QPolygonF,QBrush,QFont
from PySide6.QtCore import Qt,Signal,QPointF,QRectF,QTimer
from labscan.data.lab_export import CODES,FIELDS
from labscan.data.review_data import decode

NAMES=dict((c,n) for c,n,*a in FIELDS)
CENTER=Qt.AlignmentFlag.AlignCenter
def row(*items,spacing=8):
    layout=QHBoxLayout()
    layout.setSpacing(spacing)
    layout.setContentsMargins(0,0,0,0)
    for it in items:
        if it is None:
            layout.addStretch()
        else:
            layout.addWidget(it)
    return layout

def button(text,fn,role='normal'):
    b=QPushButton(text)
    b.setProperty('kind',role)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(lambda checked=False:fn())
    return b

def label(text,role='small'):
    l=QLabel(text)
    l.setProperty('kind',role)
    l.setTextFormat(Qt.TextFormat.PlainText)
    return l

def skin(dark,px):
    bg,paper,ink,mute,line,accent,tint,zebra,on=(
        ('#101b24','#192934','#e6eff4','#afc3cd','#354954','#60d9c0','#214541','#1d303d','#102b26') if dark else
        ('#eff4f6','#ffffff','#142f40','#536b7a','#d5e1e5','#006c60','#e1f4ef','#f6fafb','#ffffff'))
    return f"""
    QWidget {{ font-family:"Microsoft YaHei UI";font-size:{px}px;color:{ink}; }}
    QMainWindow,QDialog {{ background:{bg}; }}
    QFrame[panel="true"] {{ background:{paper}; border:1px solid {line}; border-radius:12px; }}
    QFrame#reviewGuide {{background:{'#111f29' if dark else '#f5f7fa'};border:1px solid {line};border-radius:10px;}}
    QLabel {{background:transparent;}}
    QLabel[kind="hint"] {{font-size:{px-2}px;color:{mute};font-weight:600;padding-right:4px;}}
    QLabel[kind="cap"] {{background:{paper};color:{ink};font:600 {px-1}px "Consolas","Microsoft YaHei UI";border:1px solid {line};border-bottom:2px solid {'#486170' if dark else '#bdcbd3'};border-radius:5px;padding:2px 5px;}}
    QLabel[kind="small"] {{color:{mute};font-size:{px-1}px;}}
    QLabel[kind="title"] {{font-size:{px+6}px;font-weight:700;}}
    QLabel[kind="section"] {{font-weight:600;font-size:{px+1}px;}}
    QLabel[kind="live"] {{color:{accent};background:{tint};font-weight:600;padding:5px 10px;border-radius:6px;}}
    QPushButton,QLineEdit,QComboBox {{background:{paper};border:1px solid {line};border-radius:7px;padding:6px 11px;min-height:{px+6}px;}}
    QPushButton:hover,QPushButton:focus,QLineEdit:focus,QComboBox:focus {{border-color:{accent};background:{tint};}}
    QPushButton:disabled,QLineEdit:disabled,QComboBox:disabled {{color:{mute};background:{bg};border-color:{line};}}
    QPushButton[kind="main"]:enabled {{background:{accent};color:{on};border-color:{accent};font-weight:600;}}
    QPushButton[kind="main"]:hover {{background:#118d80;color:white;}}
    QPushButton[kind="review"]:enabled {{background:{'#75394a' if dark else '#ffe1e3'};color:{'#ffe2e6' if dark else '#932e44'};border-color:{'#ac596b' if dark else '#f3a9b2'};font-weight:700;}}
    QPushButton[kind="review"]:hover:enabled {{background:{'#894459' if dark else '#ffced3'};border-color:#cb6577;}}
    QPushButton[kind="review"]:pressed {{background:#aa435b;color:white;}}
    QPushButton[kind="review"]:disabled {{background:{'#5c303b' if dark else '#f9e0e3'};color:{'#ffbdc8' if dark else '#994557'};border-color:{'#804253' if dark else '#efbec6'};}}
    QPushButton[kind="quiet"] {{color:{accent};background:transparent;border:0;padding:5px;}}
    QPushButton[kind="quiet"]:hover {{background:{tint};}}
    QPushButton[kind="upload"] {{text-align:left;min-height:{px*3+2}px;padding:8px 15px;border-radius:10px;font-weight:600;}}
    QPushButton[kind="upload"]:hover {{background:{tint};}}
    QTableWidget,QAbstractItemView {{background:{paper};alternate-background-color:{zebra};color:{ink};gridline-color:{line};border:none;selection-background-color:{tint};selection-color:{accent};}}
    QTableWidget::item {{padding:1px 3px;border-bottom:1px solid {line};}}
    QTableWidget::item:selected {{border:2px solid {accent};}}
    QHeaderView {{background:{bg};border:none;}}
    QHeaderView::section {{background:{bg};font-weight:600;border:0;border-bottom:1px solid {line};padding:4px;}}
    QGraphicsView {{background:{bg};border:1px solid {line};border-radius:6px;}}
    QToolTip {{color:{ink};background:{paper};border:1px solid {line};}}
    QScrollArea,QScrollArea>QWidget>QWidget {{background:{bg};}}
    QScrollBar:horizontal {{height:13px;background:{bg};}}
    QScrollBar:vertical {{width:13px;background:{bg};}}
    QScrollBar::handle {{background:{mute};border-radius:4px;min-height:20px;min-width:20px;}}
    QScrollBar::add-line,QScrollBar::sub-line {{height:0px;width:0px;}}
    QScrollBar::add-page,QScrollBar::sub-page {{background:transparent;}}
    QSplitter::handle {{background:{bg};}}
    QProgressBar {{background:{line};border:none;max-height:7px;border-radius:3px;}}
    QProgressBar::chunk {{background:{accent};border-radius:3px;}}
    """

class Upload(QPushButton):
    paths=Signal(list)
    def __init__(self,name):
        super().__init__()
        self.name=name
        self.setProperty("kind","upload")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAcceptDrops(True)
        self.update_count(0)
    def update_count(self,n):
        self.setText(self.name+"    ＋\n"+(f"已选 {n} 张 · 点击重选" if n else "点击选择或拖入照片"))
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls() and all(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()
    def dropEvent(self,e):
        self.paths.emit([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
        e.acceptProposedAction()

class Lens(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        # fitInView during resize must not toggle scrollbars and cause a resize loop.
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setDragMode(self.DragMode.ScrollHandDrag)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setMinimumSize(205,120)
        self.setTransformationAnchor(self.ViewportAnchor.AnchorUnderMouse)
        self.focus_box=None
        self.mode='crop'
    def empty(self,message):
        self.scene().clear()
        self.focus_box=None
        self.resetTransform()
        msg=self.scene().addText(message)
        msg.setDefaultTextColor(self.palette().text().color())
        self.setSceneRect(msg.boundingRect())
    def load(self,raw,box,estimated=False):
        arr=decode(raw)
        h,w=arr.shape[:2]
        img=QImage(arr.data,w,h,arr.strides[0],QImage.Format.Format_BGR888).copy()
        scene=self.scene()
        scene.clear()
        scene.addPixmap(QPixmap.fromImage(img))
        self.setSceneRect(0,0,w,h)
        if not box:
            self.focus_box=self.sceneRect()
            self.fit(True)
            return
        polygon=QPolygonF([QPointF(x,y) for x,y in box])
        pen=QPen(QColor('#e66500'),3)
        if estimated: pen.setStyle(Qt.DashLine)
        pen.setCosmetic(True)
        scene.addPolygon(polygon,pen)
        self.focus_box=polygon.boundingRect()
        self.fit()
    def fit(self,whole=False):
        if not self.focus_box:
            return
        self.mode='whole' if whole else 'crop'
        b=self.focus_box
        margin=max(30,b.height()*1.8)
        view=self.sceneRect() if whole else b.adjusted(-margin*1.9,-margin,margin*1.9,margin)
        self.fitInView(view,Qt.AspectRatioMode.KeepAspectRatio)
        self.centerOn(view.center())
    def zoom(self,factor):
        if self.focus_box and .015<self.transform().m11()*factor<25:
            self.mode='zoom'
            self.scale(factor,factor)
    def wheelEvent(self,event):
        self.zoom(1.25 if event.angleDelta().y()>0 else .8)
        event.accept()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if getattr(self,'mode','zoom')!='zoom':
            self.fit(self.mode=='whole')

REVIEW_MARK={'存疑':'？','缺失待核对':'缺','疑似误扫':'查','复查':'择','冲突':'!'}
REVIEW_NAMES={'存疑':'存疑','缺失待核对':'漏扫？','疑似误扫':'误扫？','复查':'复查','冲突':'冲突'}
REVIEW_LIGHT={
    '存疑':('#ffdad1','#91331c','#cd6045'),
    '缺失待核对':('#fce2e3','#902f43','#cf596b'),
    '疑似误扫':('#f6cce2','#892051','#c94a88'),
    '复查':('#efd4e8','#772859','#b15290'),
    '冲突':('#f5acb3','#741628','#b62b45')}
REVIEW_DARK={
    '存疑':('#65392e','#ffdbca','#fa9a78'),
    '缺失待核对':('#52313e','#ffced3','#f6939e'),
    '疑似误扫':('#642943','#ffd6eb','#ef87b7'),
    '复查':('#503049','#f3c7e6','#d38ec4'),
    '冲突':('#812b3b','#ffe4e4','#ff8290')}

def review_colors(dark):
    return REVIEW_DARK if dark else REVIEW_LIGHT

class ReviewDelegate(QStyledItemDelegate):
    def paint(self,painter,option,index):
        if not index.data(Qt.UserRole):
            return super().paint(painter,option,index)
        # Keep alerts red even under the selection and alternate-row styles.
        painter.save()
        r=option.rect.adjusted(1,1,-1,-1)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(index.data(Qt.BackgroundRole))
        painter.drawRoundedRect(r,6,6)
        if option.state & QStyle.State_Selected:
            painter.setPen(QPen(QColor(index.data(Qt.UserRole)),2))
            painter.drawRoundedRect(r.adjusted(1,1,-1,-1),6,6)
        painter.setPen(index.data(Qt.ForegroundRole).color())
        painter.setFont(option.font)
        painter.drawText(r,CENTER,option.fontMetrics.elidedText(str(index.data()),Qt.ElideRight,r.width()-10))
        painter.restore()

class DailyGrid(QWidget):
    picked=Signal(str,str)
    def __init__(self):
        super().__init__()
        self.left=QTableWidget(0,1)
        self.editor=None
        self.right=QTableWidget(0,30)
        self.right.setItemDelegate(ReviewDelegate(self.right))
        self.left.setHorizontalHeaderLabels(['检验日期'])
        self.right.setHorizontalHeaderLabels([c+'\n'+NAMES[c] for c in CODES])
        for t in (self.left,self.right):
            t.verticalHeader().hide()
            t.setAlternatingRowColors(True)
            t.setShowGrid(False)
            t.setWordWrap(False)
            t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
            t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            t.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            t.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            t.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
            t.setMinimumHeight(95)
        self.left.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.left.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.left.verticalScrollBar().valueChanged.connect(self.right.verticalScrollBar().setValue)
        self.right.verticalScrollBar().valueChanged.connect(self.left.verticalScrollBar().setValue)
        self.right.currentCellChanged.connect(self.current)
        self.left.cellClicked.connect(lambda i,_:self.right.setCurrentCell(i,self.first()))
        self.setLayout(row(self.left,self.right,spacing=1))
        self.days=[]
    def resizeEvent(self,event):
        super().resizeEvent(event)
        QTimer.singleShot(0,self.reveal)
    def reveal(self):
        if self.right.currentItem():
            self.right.scrollToItem(self.right.currentItem())
    def first(self):
        return next(j for j in range(30) if not self.right.isColumnHidden(j))
    def current(self,i,j,*args):
        if i>=0 and j>=0 and i<len(self.days):
            self.left.setCurrentCell(i,0)
            self.picked.emit(self.days[i],CODES[j])
    def size_for(self,px):
        self.left.setFixedWidth(px*8+24)
        for t in (self.left,self.right):
            t.horizontalHeader().setFixedHeight(px*3+14)
            t.verticalHeader().setDefaultSectionSize(px*2+13)
        for j,c in enumerate(CODES):
            self.right.setColumnWidth(j,max(95,(len(NAMES[c])+1)*px+20))
    def stop_edit(self):
        if self.editor is not None:
            old=self.editor
            self.editor=None
            self.right.removeCellWidget(*self.edit_pos)
            old.deleteLater()

    def edit_cell(self,field):
        self.stop_edit()
        i,j=self.right.currentRow(),self.right.currentColumn()
        item=self.right.item(i,j)
        if item is None or not item.data(Qt.UserRole):
            return
        self.edit_pos=(i,j)
        self.editor=editor=QLineEdit(field.text())
        editor.setMaxLength(field.maxLength())
        editor.setAlignment(CENTER)
        editor.setPlaceholderText('输入数值')
        editor.setAccessibleName('待确认读数')
        editor.setToolTip('直接输入后确认。按 Esc 还原，离开单元格不会保存未确认的修改。')
        editor.setStyleSheet('QLineEdit {padding:0;min-height:0;background:%s;color:%s;border:2px solid %s;border-radius:6px;}' %
                             (item.background().color().name(),item.foreground().color().name(),item.data(Qt.UserRole)))
        editor.textEdited.connect(field.setText)
        self.right.setCellWidget(i,j,editor)
        editor.setFocus()
        editor.selectAll()

    def show_rows(self,table,states,dark):
        self.stop_edit()
        self.right.blockSignals(True)
        self.days=[r[0] for r in table.rows]
        colors={'手填':('填','#dbeafa','#194a78'),
                '已核对':('已','#d9f4eb','#135e49')}
        for t in (self.left,self.right):
            t.setCurrentCell(-1,-1)
            t.setRowCount(len(table.rows))
        for i,r in enumerate(table.rows):
            d=r[0]
            dateitem=QTableWidgetItem(d)
            dateitem.setTextAlignment(CENTER)
            self.left.setItem(i,0,dateitem)
            for j,v in enumerate(r[1:]):
                c=CODES[j]
                status=states.get((d,c))
                it=QTableWidgetItem(v)
                it.setTextAlignment(CENTER)
                it.setToolTip(f"{d}  {NAMES[c]}  {v}  {status or ('未检出' if v=='-' else '已识别')}")
                if status in REVIEW_MARK:
                    bg,fg,border=review_colors(dark)[status]
                    it.setData(Qt.UserRole,border)
                    it.setText(REVIEW_MARK[status]+' '+v)
                    it.setBackground(QColor(bg))
                    it.setForeground(QColor(fg))
                elif status in colors:
                    mark,bg,fg=colors[status]
                    it.setText(mark+' '+v)
                    it.setBackground(QColor(fg if dark else bg))
                    it.setForeground(QColor(bg if dark else fg))
                elif v=='-':
                    it.setForeground(QColor('#808f9a'))
                self.right.setItem(i,j,it)
        self.right.blockSignals(False)

