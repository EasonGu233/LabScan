from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import load_workbook
from labscan.diagnostics.workspace_check import verify as base_check
from labscan.data.work_record import package,restore,write_new
from labscan.data.lab_export import export
from labscan.data.review_data import decode

def extra(w,app):
    from labscan.ui.range_ui import Ranges
    from labscan.data.lab_export import CODES
    from labscan.data.review_data import flags
    from labscan.data.child_ranges import default_rules
    w.focus_cell('2026-06-01','K')
    assert w.state.text()=='疑似误扫' and w.point in w.alerts
    dlg_rules=Ranges(w)
    dlg_rules.table.item(CODES.index('K'),3).setText('4.2')
    dlg_rules.save()
    w.patient.rules=dlg_rules.rules
    w.refresh(w.point)
    assert w.state.text()=='存疑' and w.point in w.alerts
    assert any('2026-06-01 K ' in msg for msg in w.patient.table().warnings)
    w.patient.rules=default_rules()
    w.refresh(w.point)
    from labscan.app import LocationDialog,Preview,Options
    assert Options(w).mode.currentIndex()==0
    table=w.patient.table()
    w.confirm_exit=lambda:True
    with TemporaryDirectory() as tmp:
        dlg=LocationDialog(w)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(250,dlg.reject)
        dlg.exec()
        assert dlg.quick['桌面'].isEnabled()
        for name,b in dlg.quick.items():
            if b.isEnabled():
                b.click()
                assert dlg.folder==Path(b.toolTip()),name
        dlg.setDirectory(tmp)
        dlg.name.setText('检验导出')
        dlg.submit()
        path=dlg.path
        assert path==Path(tmp)/'检验导出.xlsx',path
        dlg.close()
        export(table,path)
        assert load_workbook(path).active['X5'].value==9.1
        bare=package(w.patient,True,{})
        p,sim,pics=restore(bare)
        assert sim and not pics and p.table()==table
        assert p.reports.keys()==w.patient.reports.keys()
        for crop in (False,True):
            preview=Preview(w,crop)
            preview.show()
            app.processEvents()
            assert preview.more
            while preview.isVisible():
                preview.keep()
            assert len(preview.approved)>=4
            for k,(img,x,y) in preview.approved.items():
                orig=decode(w.pictures[k])
                out=decode(img)
                assert (out.shape!=orig.shape)==crop
                if not crop:
                    assert tuple(out[0,0])==(41,49,53)
            data=package(w.patient,True,preview.approved)
            file=Path(tmp)/('crop.labscan' if crop else 'full.labscan')
            write_new(file,data)
            state=restore(file.read_bytes())
            assert state[0].table()==table
            if crop:
                w.apply_record(state)
                w.focus_cell('2026-06-03','WBC')
                assert w.lens.focus_box and w.lens.sceneRect().intersects(w.lens.focus_box)
                assert w.value.text()=='9.1'
        w.apply_record((p,sim,pics))
        w.focus_cell('2026-06-03','WBC')
        assert not w.lens.focus_box and w.value.text()=='9.1'
        assert w.patient.gas['2026-06-03']=='23'
        assert not w.history

def verify(w,app):
    # Exercise the same file paths as a click selection, with synthetic pixels only.
    import cv2,time
    from labscan.data.review_data import samples
    from PySide6.QtCore import QTimer
    from labscan.ui.walkthrough import Tour
    tour=Tour(w)
    tour.show()
    app.processEvents()
    for i in range(len(tour.steps)):
        tour.go(i)
        app.processEvents()
        assert tour.card.height()>100 and tour.body.height()>=tour.body.heightForWidth(tour.body.width())
    tour.forward.click()
    assert not tour.isVisible() and not w.days
    assert w.start.text()=='扫描'
    def enter_practice():
        guide=app.activeModalWidget()
        guide.go(len(guide.steps)-1)
        guide.forward.click()
    QTimer.singleShot(80,enter_practice)
    w.guide.click()
    app.processEvents()
    practice=app.activeModalWidget()
    assert practice is not None and practice.start.text()=='扫描'
    for n in (1,2):
        practice.start.click()
        assert practice.progress.isVisible() and practice.progress.y()>practice.height()//2
        begin=time.monotonic()
        while practice.job and time.monotonic()-begin<90:
            app.processEvents()
            time.sleep(.02)
        assert not practice.progress.isVisible()
        assert practice.patient.count==n,practice.status.text()
        if n==1:
            assert practice.start.text()=='追加扫描'
            practice.focus_cell('2026-06-02','PLT')
            assert practice.point not in practice.alerts and practice.state.text()=='图像空白'
            assert practice.grid.right.currentItem().text()=='-'
        else:
            practice.focus_cell('2026-06-03','WBC')
            practice.accept.click()
            assert not practice.patient.pending
    practice.next.click()
    app.processEvents()
    assert not w.days and not w.patient.count
    with TemporaryDirectory() as tmp:
        paths=[]
        for n,img in enumerate(samples(False)['cbc']):
            path=Path(tmp)/f'检验示例{n}.png'
            path.write_bytes(cv2.imencode('.jpg',img)[1].tobytes())
            paths.append(str(path))
        (Path(tmp)/'skip.xlsx').touch()
        (Path(tmp)/'subfolder').mkdir()
        def select():
            dlg=app.activeModalWidget()
            dlg.setDirectory(tmp)
            dlg.files.selectAll()
            dlg.submit()
            if dlg.isVisible():
                dlg.reject()
        for group in ('bio','cbc'):
            QTimer.singleShot(80,select)
            w.pick(group)
            assert sorted(w.staged[group])==sorted(paths)
        from labscan.ui.photo_view import Gallery
        gallery=Gallery(w)
        assert len(gallery.items)==4 and not gallery.source.lens.sceneRect().isEmpty()
        gallery.step(1)
        gallery.close()
        w.staged.pop('bio')
        QTimer.singleShot(80,lambda:app.activeModalWidget().reject())
        w.pick('cbc')
        assert sorted(w.staged['cbc'])==sorted(paths)
        w.begin()
        start=time.monotonic()
        while w.job and time.monotonic()-start<100:
            app.processEvents()
            time.sleep(.02)
        assert not w.job and len(w.days)==3 and not w.sim,w.status.text()
        w.confirm_exit=lambda: True
        w.reset()
        assert w.photo_folder is None and not w.patient.windows
        from PySide6.QtWidgets import QMessageBox
        for i in [1,0]:
            w.stage('cbc',[paths[i]])
            w.begin()
            timer=QTimer()
            def confirm():
                dlg=app.activeModalWidget()
                if isinstance(dlg,QMessageBox):
                    dlg.button(QMessageBox.Yes).click()
            timer.timeout.connect(confirm)
            timer.start(80)
            start=time.monotonic()
            while w.job and time.monotonic()-start<100:
                app.processEvents()
                time.sleep(.02)
            timer.stop()
            assert not w.job and len(w.patient.reports)==3,w.status.text()
        assert w.patient.count==2 and not w.patient.pending,w.status.text()
        assert w.start.text()=='追加扫描'
        gap=(w.days[1],'PLT')
        assert gap not in w.alerts
        w.focus_cell(*gap)
        assert w.state.text()=='图像空白'
        assert w.references and w.references[0][3] and w.lens.focus_box
        assert not w.candidate.isEnabled()
        # Verify ordinary missing-data review too, without pixel evidence.
        w.current.empty_codes.clear()
        w.refresh(gap)
        assert gap in w.alerts and w.grid.editor is not None
        w.save.click()
        assert gap not in w.alerts and w.state.text()=='已核对'
        assert restore(package(w.patient,False,{}))[0].checked_gaps==w.patient.checked_gaps
        w.rollback()
        assert gap in w.alerts
        w.value.setText('200')
        assert w.save.text()=='确认读数'
        w.save.click()
        assert gap not in w.alerts
        w.focus_cell(w.days[0],'RBC')
        assert w.value.text()=='4.2' and w.evidence[0][:3]==(2,'cbc',1)
        assert w.header_panel.isVisible() and w.header_lens.focus_box
        assert w.photos.links[w.current_photo]==(1,'cbc',1)
        gallery=Gallery(w,True)
        gallery.show()
        app.processEvents()
        assert gallery.header.isVisible() and gallery.header.locate.isEnabled()
        from PySide6.QtCore import QPointF
        assert gallery.source.lens.link is gallery.link
        gallery.header.focus()
        gallery.source.lens.zoom(1.25)
        bar=gallery.source.lens.horizontalScrollBar()
        bar.setValue(bar.value()+48)
        x1,x2=[v.mapFromScene(v.focus_box.center()).x() for v in gallery.link.views]
        assert abs(x1-x2)<=2,(x1,x2)
        gallery.swap_layout()
        app.processEvents()
        gallery.header.focus()
        assert gallery.header.lens.focus_box==w.header_lens.focus_box
        gallery.step(1)
        assert not gallery.header.isVisible() and gallery.source.lens.link is None
        gallery.close()
        w.focus_cell(w.days[0],'WBC')
        assert not w.header_panel.isVisible()
        w.reset()
        assert not w.patient.windows and w.start.text()=='扫描'
        assert not w.gallery.isEnabled() and not w.photos.links and not w.header_lens.focus_box
    base_check(w,app,extra=extra)

