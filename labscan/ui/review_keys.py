"""Local, single-chord review bindings scoped to one workstation."""
from PySide6.QtCore import QObject,QEvent,Qt,QKeyCombination
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication,QWidget,QDialog,QVBoxLayout,QFormLayout,QLineEdit
from labscan.ui.review_ui import label,button,row

DEFAULT=('Right','Return','Ctrl+Return','Left')
TITLES=('下一处核对','确认当前项','确认并切换下一处','上一处核对')
PREF='reviewKeys95'

def chord(event):
    key=event.key()
    if key in (0,Qt.Key_unknown,Qt.Key_Control,Qt.Key_Shift,Qt.Key_Alt,Qt.Key_Meta):
        return ''
    mods=event.modifiers() & ~Qt.KeypadModifier
    if key==Qt.Key_Enter: key=Qt.Key_Return
    return QKeySequence(QKeyCombination(mods,Qt.Key(key))).toString()

def display(value):
    return value.replace('Right','→').replace('Left','←').replace('Return','回车')

def error(keys):
    if len(keys)!=4 or not all(keys): return '请为每个操作指定一个按键。'
    if len(set(keys))!=4: return '两个操作使用了同一快捷键，请重新设置。'
    for key in keys:
        if key in ('F1','Ctrl+Z','Ctrl+Shift+C','Ctrl+C','Ctrl+V','Ctrl+X','Ctrl+A','Esc','Tab','Backtab','Backspace','Del','Alt+F4') or (len(key)==1 and key in '0123456789.+-<>%Ee'):
            return display(key)+' 已用于其他操作或数值输入，请换一个键。'
    return ''

class Capture(QLineEdit):
    def __init__(self,key):
        super().__init__()
        self.setReadOnly(True)
        self.assign(key)
    def assign(self,key):
        self.key=key
        self.setText(display(key))
    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape:
            return super().keyPressEvent(event)
        value=chord(event)
        if value: self.assign(value)
        event.accept()

class KeyDialog(QDialog):
    def __init__(self,parent,keys):
        super().__init__(parent)
        self.setWindowTitle('快捷键设置')
        box=QVBoxLayout(self)
        box.setContentsMargins(22,20,22,18)
        box.setSpacing(14)
        box.addWidget(label('核对快捷键','title'))
        box.addWidget(label('点击输入框，再按一次希望使用的按键或组合键。'))
        form=QFormLayout()
        self.fields=[Capture(key) for key in keys]
        for name,field in zip(TITLES,self.fields):
            field.setAccessibleName(name)
            form.addRow(name,field)
        box.addLayout(form)
        self.message=label('主键盘与数字键盘的回车通用。')
        box.addWidget(self.message)
        box.addLayout(row(button('恢复默认',self.defaults,'quiet'),None,button('取消',self.reject),button('保存',self.save,'main')))
    def defaults(self):
        for field,value in zip(self.fields,DEFAULT):
            field.assign(value)
        self.message.setText('点击保存后生效。')
    def save(self):
        self.keys=tuple(f.key for f in self.fields)
        msg=error(self.keys)
        if msg:
            self.message.setText(msg)
        else:
            self.accept()

class ReviewKeys(QObject):
    def __init__(self,w):
        super().__init__(w)
        self.w=w
        keys=tuple(w.settings.value(PREF,[],type=list)) if w.settings else DEFAULT
        if w.settings and not keys:
            old=tuple(w.settings.value('reviewKeys94',[],type=list))
            if len(old)==3:
                keys=old+(next(k for k in ('Left','F3','F6','F7') if k not in old),)
        self.apply(DEFAULT if error(keys) else keys)
        QApplication.instance().installEventFilter(self)
    def apply(self,keys):
        self.keys=keys
        jump,save,both,back=map(display,keys)
        self.caption=f'{back} 上一处    {jump} 下一处    {save} 确认    {both} 确认并继续'
        for cap,text in zip(self.w.keycaps,(back,jump,save,both)):
            cap.setText(text.replace('回车','Enter'))
            cap.setToolTip(text)
        self.w.previous.setToolTip(back+' · 上一处核对')
        self.w.jump.setToolTip(jump+' · 下一处核对')
        self.w.save.setToolTip(save+' 确认当前项 · '+both+' 确认并继续')
    def configure(self):
        dlg=KeyDialog(self.w,self.keys)
        if dlg.exec():
            self.apply(dlg.keys)
            if self.w.settings:
                self.w.settings.setValue(PREF,list(self.keys))
                self.w.settings.sync()
        dlg.deleteLater()
    def eventFilter(self,obj,event):
        if event.type() not in (QEvent.ShortcutOverride,QEvent.KeyPress):
            return False
        w=self.w
        if not isinstance(obj,QWidget) or obj.window()!=w or w.job or not w.point or QApplication.activePopupWidget():
            return False
        key=chord(event)
        if key=='Esc' and w.grid.editor is not None and obj in (w.grid.editor,w.value):
            event.accept()
            if event.type()==QEvent.KeyPress:
                w.show_report()
            return True
        if key not in self.keys:
            return False
        index=self.keys.index(key)
        if not (w.jump if index in (0,3) else w.save).isEnabled():
            return False
        event.accept()
        if event.type()==QEvent.KeyPress and not event.isAutoRepeat():
            (w.next_issue,w.save.click,w.confirm_next,w.previous_issue)[index]()
        return True

