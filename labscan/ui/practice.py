"""Isolated practice window. Uses only the built-in synthetic scan batches."""
from PySide6.QtCore import Qt
from labscan.ui.workspace import Desk
from labscan.ui.review_ui import label

class Practice(Desk):
    def __init__(self,owner):
        super().__init__(testing=True)
        self.setParent(owner,Qt.Window)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowModality(Qt.WindowModal)
        self.setWindowTitle('模拟实操 · 仅使用示例数据')
        self.theme.setCurrentIndex(owner.theme.currentIndex())
        self.resize_text(owner.px-self.px)
        self.resize(owner.size())
        self.next.setText('结束练习')
        self.demo.hide()
        self.guide.hide()
        self.keys.apply(owner.keys.keys)
        self.key_settings.hide()
        self.copy.hide()
        self.xlsx.hide()
        self.instruction=label('','live')
        self.instruction.setWordWrap(True)
        self.centralWidget().layout().insertWidget(1,self.instruction)
        self.status.setText('练习不会修改原工作台。结束时自动清除模拟数据。')
        self.controls()

    def controls(self):
        super().controls()
        for u in self.uploads.values():
            u.setEnabled(False)
            u.setText(u.name+'\n内置模拟照片')
        if not hasattr(self,'instruction'):
            return
        if self.job:
            return
        if not self.patient.count:
            self.instruction.setText('1 / 3   示例照片已准备好。点击右侧“扫描”，查看第一批结果。')
        elif self.patient.count==1:
            self.start.setText('追加扫描')
            self.instruction.setText('2 / 3   点击数值查看原图，练习修改和确认。清晰空白已自动标为 -。然后点击“追加扫描”载入同日复查。')
        elif self.patient.pending:
            self.instruction.setText('3 / 3   点击标“择”的红格，在右侧切换报告进行比较，点击“选用整份”。')
        else:
            self.instruction.setText('已完成复查选择。可继续核对，也可点“结束练习”返回原工作台。')
        self.start.setEnabled(self.patient.count<2)

    def begin(self):
        if self.job:
            super().begin()
        else:
            self.example()

    def example(self):
        if not self.job and self.patient.count<2:
            self.launch(self.patient.count+1)

    def tutorial(self):
        self.instruction.setFocus()

    def output(self,save):
        self.status.setText('模拟练习不复制或导出数据。')

    def reset(self):
        self.close()

    def confirm_exit(self):
        return True

