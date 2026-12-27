"""Local record manager and file locations for the review workstation."""
import os,sys
from pathlib import Path
from labscan.ui.workspace import Desk,button,label,row,Reader,QApplication,QDialog,QFileDialog,QVBoxLayout,Qt,QPixmap
from PySide6.QtWidgets import QComboBox,QGraphicsView,QGraphicsScene,QPushButton,QWidget
from PySide6.QtCore import QStandardPaths
from labscan.data.work_record import regions,masked,package,restore,write_new,LIMIT
from labscan.data.patient import TITLES

from PySide6.QtWidgets import QLineEdit,QListWidget,QStyle,QListWidgetItem,QAbstractItemView
from PySide6.QtCore import QDir

class LocationDialog(QDialog):
    photos={'.jpg','.jpeg','.png','.webp','.bmp'}
    def __init__(self,parent,kind='xlsx',opening=False,initial=None):
        self.multi=kind in TITLES
        title=('导入'+TITLES[kind]+'照片' if self.multi else
               '打开工作记录' if opening else '导出 Excel' if kind=='xlsx' else '保存工作记录')
        super().__init__(parent)
        self.setWindowTitle(title)
        self.suffix='.'+kind
        self.opening=opening
        box=QVBoxLayout(self)
        box.setSpacing(12)
        self.quick={}
        bar=QWidget()
        layout=row(label('快速选择','section'))
        bar.setLayout(layout)
        for name,loc in [('桌面','Desktop'),('文档','Documents'),('下载','Download'),('图片','Pictures'),('用户目录','Home')]:
            path=QStandardPaths.writableLocation(getattr(QStandardPaths.StandardLocation,loc+'Location'))
            b=button(name,lambda p=path:self.setDirectory(p))
            b.setToolTip(path)
            b.setEnabled(bool(path) and Path(path).is_dir())
            layout.addWidget(b)
            self.quick[name]=b
        layout.addStretch()
        box.addWidget(bar)
        drives=QComboBox()
        drives.addItem('磁盘')
        drives.addItems([x.absoluteFilePath() for x in QDir.drives()])
        drives.textActivated.connect(lambda s:self.setDirectory(s) if s!='磁盘' else None)
        self.address=QLineEdit()
        self.address.returnPressed.connect(lambda:self.setDirectory(self.address.text()))
        box.addLayout(row(drives,button('上一级',lambda:self.setDirectory(self.folder.parent)),self.address,
                          button('前往',lambda:self.setDirectory(self.address.text()))))
        self.files=QListWidget()
        if self.multi:
            self.files.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            self.files.itemSelectionChanged.connect(self.selected)
        self.files.setSpacing(3)
        self.files.itemClicked.connect(self.pick)
        self.files.itemActivated.connect(self.activate)
        box.addWidget(self.files)
        self.name=QLineEdit()
        self.name.setReadOnly(self.multi)
        self.name.setPlaceholderText('输入文件名，自动补全 '+self.suffix)
        self.name.returnPressed.connect(self.submit)
        if self.multi:
            self.name.setPlaceholderText('按 Ctrl 或 Shift 多选同一张长表的纵向照片')
        box.addLayout(row(label('已选择' if self.multi else '文件名'),self.name,
                          label('JPG / PNG / BMP / WEBP' if self.multi else self.suffix)))
        self.tip=label('')
        box.addLayout(row(self.tip,None,button('取消',self.reject),button('导入所选' if self.multi else '打开' if opening else '保存',self.submit,'main')))
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self.folder=Path.home()
        default=self.quick['图片' if self.multi else '文档']
        self.setDirectory(initial or (default.toolTip() if default.isEnabled() else self.folder))
        self.resize(830,530)

    def setDirectory(self,path):
        try:
            folder=Path(path)
            if not folder.is_absolute():
                folder=self.folder/folder
            folder=Path(os.path.abspath(folder))
            extensions=self.photos if self.multi else {self.suffix}
            with os.scandir(folder) as items:
                entries=sorted((not p.is_dir(),p.name) for p in items if not p.name.startswith('.')
                               and (p.is_dir() or Path(p.name).suffix.lower() in extensions))
        except (OSError,ValueError):
            self.tip.setText('目录不可用，请选择其他位置。')
            self.address.setText(str(self.folder))
            return
        self.files.clear()
        self.folder=folder
        self.address.setText(str(folder))
        if self.opening:
            self.name.clear()
        icons=[self.style().standardIcon(i) for i in (QStyle.StandardPixmap.SP_DirIcon,QStyle.StandardPixmap.SP_FileIcon)]
        for file,name in entries:
            item=QListWidgetItem(icons[file],name,self.files)
            item.setData(Qt.ItemDataRole.UserRole,file)
        self.tip.setText('可按 Ctrl+A 全选照片。横向滚动后请另起一批。' if self.multi else
                         '双击文件夹进入。' if self.opening else '仅保存新文件，不覆盖已有文件。')

    def selected(self):
        names=[i.text() for i in self.files.selectedItems() if i.data(Qt.ItemDataRole.UserRole)]
        self.name.setText(names[0] if len(names)==1 else f'{len(names)} 张照片' if names else '')

    def pick(self,item):
        if self.multi:
            return
        if (self.folder/item.text()).is_file():
            self.name.setText(item.text())

    def activate(self,item):
        path=self.folder/item.text()
        if path.is_dir():
            self.setDirectory(path)
        else:
            self.pick(item)
            self.submit()

    def submit(self):
        if self.address.text()!=str(self.folder):
            self.setDirectory(self.address.text())
            return
        if self.multi:
            self.paths=[str(self.folder/i.text()) for i in self.files.selectedItems() if i.data(Qt.ItemDataRole.UserRole)]
            if not self.paths or not all(Path(p).is_file() for p in self.paths):
                self.tip.setText('请选中可读取的照片。')
                return
            return self.accept()
        name=self.name.text().strip()
        if not name or name.endswith('.') or any(c in name for c in '<>:"/\\|?*'):
            self.tip.setText('请输入有效文件名。')
            return
        if not name.lower().endswith(self.suffix):
            name+=self.suffix
        self.path=self.folder/name
        if self.opening and not self.path.is_file():
            self.tip.setText('请选择已有的工作记录。')
        elif not self.opening and self.path.exists():
            self.tip.setText('文件已存在，请换一个名称。')
        else:
            self.accept()

def choose_file(parent,kind,opening=False):
    dlg=LocationDialog(parent,kind,opening)
    try:
        if dlg.exec():
            return str(dlg.path)
        return ''
    finally:
        dlg.deleteLater()

class Options(QDialog):
    def __init__(self,w):
        super().__init__(w)
        self.setWindowTitle('保存工作记录')
        box=QVBoxLayout(self)
        box.setSpacing(15)
        box.addWidget(label('保留报告、复查选择、已确认的修改和手填值','section'))
        self.mode=QComboBox()
        self.mode.addItems(['仅保存数据（默认）','附脱敏整图 · 保留原尺寸','附脱敏裁图 · 仅保留读数范围'] if w.pictures else ['仅保存数据 · 当前无照片'])
        box.addWidget(self.mode)
        box.addWidget(label('附图会遮住读数框外的内容，请逐张核对。未扫描照片不会保存。\n使用当前 Windows 账户加密，建议在原电脑同一账户下打开。'))
        box.addLayout(row(None,button('取消',self.reject),button('继续',self.accept,'main')))

class Preview(QDialog):
    def __init__(self,w,crop):
        super().__init__(w)
        self.setWindowTitle('核对脱敏照片')
        self.approved={}
        self.items=iter(sorted(w.pictures))
        self.areas=regions(w.patient)
        self.crop=crop
        self.w=w
        self.resize(840,580)
        box=QVBoxLayout(self)
        self.name=label('','section')
        box.addWidget(self.name)
        box.addWidget(label('请检查是否仍可见姓名、编号或其他身份信息。如有疑问，请跳过本图。'))
        self.view=QGraphicsView()
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setScene(QGraphicsScene(self.view))
        self.view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        box.addWidget(self.view)
        box.addLayout(row(button('取消保存',self.reject),button('适应窗口',self.fit),
                          button('－',lambda:self.view.scale(.8,.8)),button('＋',lambda:self.view.scale(1.25,1.25)),
                          None,button('跳过本图',self.advance),button('确认保留本图',self.keep,'main')))
        self.n=0
        self.more=self.advance()
    def showEvent(self,e):
        super().showEvent(e)
        self.fit()
    def fit(self):
        self.view.fitInView(self.view.sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)
    def keep(self):
        self.approved[self.key]=self.result_image
        self.advance()
    def advance(self):
        for k in self.items:
            self.n+=1
            img=masked(self.w.pictures[k],self.areas[k],self.crop)
            if img is None:
                continue
            self.key,self.result_image=k,img
            self.name.setText(f'{self.n} / {len(self.w.pictures)}   第 {k[0]} 批 · {TITLES[k[1]]} · 图 {k[2]}')
            pix=QPixmap()
            if not pix.loadFromData(img[0]):
                raise ValueError()
            self.view.scene().clear()
            self.view.scene().addPixmap(pix)
            self.view.setSceneRect(0,0,pix.width(),pix.height())
            self.fit()
            return True
        self.accept()
        return False

class Workbench(Desk):
    def new_state(self):
        super().new_state()
        self.photo_folder=None

    def pick(self,k):
        if self.job or self.sim:
            return self.info('请先结束模拟或等待扫描完成。')
        dlg=LocationDialog(self,k,True,self.photo_folder)
        try:
            if dlg.exec():
                self.photo_folder=dlg.folder
                self.stage(k,dlg.paths)
        finally:
            dlg.deleteLater()

    def __init__(self,testing=False):
        super().__init__(testing)
        self.setWindowTitle('LabScan 9.8 · 离线检验工作台')
        self.open_record=button('打开记录',self.load_record)
        self.save_record=button('保存记录',self.store_record)
        header=self.centralWidget().layout().itemAt(0).layout()
        header.insertWidget(4,self.open_record)
        header.insertWidget(5,self.save_record)
        self.status.setText('默认不保存。宽松核对模式 · 英文代码优先 · 扫描数值自动去负号。')
        self.controls()

    def controls(self):
        super().controls()
        if hasattr(self,'open_record'):
            self.open_record.setEnabled(not self.job)
            self.save_record.setEnabled(bool(self.days) and not self.job)

    def launch(self,*a):
        super().launch(*a)
        self.controls()

    def excel_path(self):
        return choose_file(self,'xlsx')

    def store_record(self):
        if self.job or not self.days:
            return
        opt=Options(self)
        try:
            if not opt.exec():
                return
            mode=opt.mode.currentIndex()
        finally:
            opt.deleteLater()
        approved={}
        try:
            if mode:
                preview=Preview(self,mode==2)
                try:
                    if preview.more and not preview.exec():
                        return
                    approved=preview.approved
                finally:
                    preview.deleteLater()
            path=choose_file(self,'labscan')
            if not path:
                return
            write_new(path,package(self.patient,self.sim,approved))
            self.status.setText(f'已保存工作记录，含 {len(approved)} 张脱敏照片。')
        except FileExistsError:
            self.info('请使用新的 .labscan 文件名，已有文件不会覆盖。')
        except Exception:
            self.info('保存未完成。请检查磁盘空间、文件权限或尝试仅保存数据。')

    def apply_record(self,state):
        p,sim,pics=state
        self.clear_clip()
        self.reader=Reader()
        self.new_state()
        for u in self.uploads.values():
            u.update_count(0)
        self.mode.setCurrentIndex(0)
        p.rules=self.patient.rules
        self.patient,self.sim,self.pictures=p,sim,pics
        self.photos.masked=set(pics)
        self.refresh()
        self.status.setText(('模拟数据 · ' if sim else '')+f'已恢复 {len(self.days)} 天，含 {len(pics)} 张脱敏照片。')

    def load_record(self):
        if self.job:
            return
        name=choose_file(self,'labscan',True)
        if not name:
            return
        try:
            path=Path(name)
            if path.stat().st_size>LIMIT:
                raise ValueError()
            state=restore(path.read_bytes())
        except Exception:
            return self.info('无法打开。请检查文件是否完整，并使用保存时的电脑和 Windows 账户。当前数据未更改。')
        if self.confirm_exit():
            self.apply_record(state)

def main():
    test='--self-test' in sys.argv
    if test:
        os.environ['QT_QPA_PLATFORM']='offscreen'
    app=QApplication(sys.argv)
    app.setStyle('Fusion')
    win=Workbench(test)
    win.show()
    if test:
        from labscan.diagnostics.application_check import verify
        try:
            verify(win,app)
        except Exception:
            import traceback
            Path('phase5-check.txt').write_text(traceback.format_exc(),encoding='utf-8')
            sys.exit(1)
        Path('phase5-check.txt').write_text('PASS: wide OCR limits, multi-photo picker, locations, Excel, OCR, masks, protected records, restore and reset',encoding='utf-8')
    else:
        sys.exit(app.exec())

