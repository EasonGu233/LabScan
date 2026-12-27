from PySide6.QtWidgets import (QDialog,QTableWidget,QTableWidgetItem,QVBoxLayout,
    QHeaderView,QMessageBox,QAbstractItemView)
from PySide6.QtCore import Qt
from labscan.ui.review_ui import label,row,button,NAMES
from labscan.data.lab_export import CODES,GROUPS
from labscan.data.child_ranges import ORIGIN,default_rules,validate

class Ranges(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle('识别核对阈值')
        box=QVBoxLayout(self)
        box.addWidget(label('仅筛选 OCR 存疑提醒，不修改检验结果','section'))
        note=label('宽松阈值用于筛查明显的读数错误，不能用于判断临床异常。\n双击可改单位和上下限。两限留空表示不免核对。请以院方单位为准，修改单位不会自动换算。')
        note.setWordWrap(True)
        box.addWidget(note)
        t=self.table=QTableWidget(len(CODES),6)
        t.setHorizontalHeaderLabels(['代码','项目','假定单位','下限','上限','设置'])
        t.verticalHeader().hide()
        t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        t.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        for j in [2,3,4]:
            t.horizontalHeader().setSectionResizeMode(j,QHeaderView.ResizeMode.Interactive)
            t.setColumnWidth(j,110 if j==2 else 80)
        t.itemChanged.connect(self.modified)
        self.populate(parent.patient.rules)
        box.addWidget(t)
        box.addLayout(row(button('恢复默认',lambda:self.populate(default_rules())),
                          button('全部停用',self.disable_all),None,button('取消',self.reject),button('保存并应用',self.save,'main')))
        self.resize(860,620)

    def disable_all(self):
        for i in range(len(CODES)):
            for j in (3,4):
                self.table.item(i,j).setText('')

    def modified(self,item):
        i=item.row()
        if item.column() in (2,3,4):
            self.table.item(i,5).setText('自定义')
            if item.column()==2:
                for j in (3,4):
                    self.table.item(i,j).setText('')

    def populate(self,rules):
        self.table.blockSignals(True)
        defaults=default_rules()
        for i,c in enumerate(CODES):
            origin=ORIGIN.get(c,'宽松默认')
            for j,s in enumerate([c,NAMES[c],*rules[c],origin if rules[c]==defaults[c] else '自定义']):
                it=QTableWidgetItem(s)
                if j not in (2,3,4) or c=='HCO3-':
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(i,j,it)
        self.table.blockSignals(False)

    def save(self):
        data={c:[self.table.item(i,j).text().strip() for j in (2,3,4)] for i,c in enumerate(CODES)}
        try:
            self.rules=validate(data)
        except ValueError as e:
            QMessageBox.information(self,'请检查区间',f'{e} 的单位不能为空。两端需同时留空，或填写下限不超过上限的非负数。')
            return
        self.accept()

