"""Offline QA with in-memory synthetic tables only."""
import time
from io import BytesIO
from openpyxl import load_workbook
from labscan.data.lab_export import workbook
from PySide6.QtCore import QTimer

def verify(w,app,snap=False,extra=None):
    w.resize(1240,790)
    def wait():
        start=time.monotonic()
        while w.job and time.monotonic()-start<75:
            app.processEvents()
            time.sleep(.02)
        app.processEvents()
        assert not w.job, "timeout"
    def shot(name):
        app.processEvents()
        if snap:
            w.grab().save('build/'+name+'.png')
    shot('initial')
    w.example()
    wait()
    assert len(w.days)==3, w.status.text()
    first,last=w.days[0],w.days[-1]
    w.focus_cell(first,'K')
    assert w.value.text()=='4.1' and w.lens.focus_box
    assert w.state.text()=='区间内'
    shot('lab')
    w.save_value()
    assert w.state.text()=='已核对'
    w.rollback()
    assert w.state.text()=='区间内'
    w.focus_cell(last,'NA')
    assert len(w.evidence)==2
    assert w.header_panel.isVisible() and w.header_lens.focus_box
    box=w.lens.focus_box
    w.src.setCurrentIndex(1)
    assert w.lens.focus_box!=box and not w.header_panel.isVisible()
    w.gas()
    w.value.setText('23')
    w.save_value()
    w.example()
    wait()
    assert len(w.days)==4, w.status.text()
    w.focus_cell(last,"WBC")
    assert w.report.count()==2
    w.report.setCurrentIndex(1)
    assert w.value.text()=='9.1' and w.evidence[0][:3]==(2,'cbc',1)
    w.choose()
    w.theme.setCurrentIndex(2)
    w.resize_text(1)
    w.resize(1050,700)
    shot('night')
    ws=load_workbook(BytesIO(workbook(w.patient.table()))).active
    assert ws['U5'].value==23 and ws['X5'].value==9.1 and ws['W5'].value=='-'
    assert ws.max_row==6 and ws.max_column==31 and ws.freeze_panes=='B3'
    w.example()
    w.begin()
    wait()
    assert w.patient.count==2
    if extra:
        extra(w,app)
    w.confirm_exit=lambda:True
    w.reset()
    assert not (w.days or w.pictures or w.history or w.lens.focus_box or w.current or w.reports)
    assert not (w.evidence or w.src.count() or w.report.count() or w.value.text() or w.grid.right.rowCount())
    assert w.px==15 and w.dark
    w.close()

