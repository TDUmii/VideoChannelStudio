"""Native planning, review and queue controls, without network or real user data."""
import os
from pathlib import Path
import tempfile
import time

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
if os.name == 'nt':
    os.environ.setdefault('QT_QPA_FONTDIR',str(Path(os.environ['WINDIR'])/'Fonts'))

from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtCore import QTimer, QUrl
from store import Store
from app import Controller
from ui import MainWindow
from review_ui import ReviewDialog, PlanDialog
import engine


def pump(c):
    until = time.monotonic() + 80
    while time.monotonic() < until:
        app.processEvents()
        if not c.pending and not c.worker:
            return
        time.sleep(.015)
    raise TimeoutError('Controller did not settle')


app = QApplication.instance() or QApplication([])
with tempfile.TemporaryDirectory(prefix='vcs_plan_ui_') as td:
    root = Path(td)
    video = root / ('a' * 64 + '.mp4')
    engine.run_command(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=216x384:rate=24:duration=3',
                        '-an','-c:v','libx264','-y',video])
    digest = engine._sha(video)
    c = Controller(Store(root/'profile'))
    c.update_settings({'output_dir':str(root/'edited'), 'auto_import_outputs':False})
    w = MainWindow(c)
    w.resize(1050,700)
    w.show()
    try:
        c.add_files([str(video)])
        pump(c)
        w.library_table.selectRow(0)
        app.processEvents()
        assert w.library_duration_policy.currentData() == 'keep'
        assert w.library_goal.currentData() == 'smart'
        assert w.pair_button.isEnabled()
        assert w.library_table.width() >= 300
        plan = PlanDialog(w, 1, True)
        plan.b.setCurrentIndex(0)
        plan.submit.click()
        assert plan.result() != QDialog.Accepted and plan.error.text()
        plan.b.setCurrentIndex(1)
        plan.fields.facts.setText('Note without a product')
        plan.submit.click()
        assert plan.result() != QDialog.Accepted
        plan.fields.name.setText('Hydrogel film')
        plan.submit.click()
        assert plan.result()==QDialog.Accepted and plan.a.currentData()!=plan.b.currentData()
        # A silent file with no title needs product input, never two identical exports.
        def submit():
            dialog = app.activeModalWidget()
            dialog.submit.click()
        QTimer.singleShot(50, submit)
        w.pair_button.click()
        pump(c)
        assert len(c.drafts)==2
        ds=list(c.drafts.values())
        assert all(d['status']=='ready' and 'missing' in d['review']['issues'] for d in ds)
        assert all(not w._auto_exportable(d) for d in ds)
        assert not c.export_auto([d['id'] for d in ds],'channel-a',
                                 {'planned_channels':True,'reviewed_ids':list(c.drafts)})
        assert not w.auto_review.isEnabled()
        w.auto_status_filter.setCurrentIndex(w.auto_status_filter.findData('reused'))
        assert w._auto_visible_ids()==[ds[1]['id']]
        w.auto_search.setText('kênh b')
        assert w._auto_current_id==ds[1]['id']
        dialog = ReviewDialog(w,ds[1])
        assert dialog.tabs.count()==5
        dialog.fields.name.setText('Hydrogel film')
        assert 'hydrogel' in dialog.suggest.toPlainText().lower()
        dialog.trim_a.setValue(1.8)
        dialog.trim_b.setValue(.9)
        dialog.apply_changes()
        assert not dialog.request
        dialog.trim_a.setValue(.5)
        dialog.trim_b.setValue(2.5)
        dialog.apply_changes()
        assert dialog.request[0]=='rebuild'
        assert dialog.request[1]['target_channel_id']=='channel-b'
        assert dialog.request[1]['clip_start']==.5 and dialog.request[1]['clip_end']==2.5
        # Reprocess a single silent segment offline to verify the actual trim and persistence.
        jobs=c.reprocess_auto([ds[1]['id']],{'clip_start':.5,'clip_end':2.5,'market':'vn','use_ai':False})
        pump(c)
        assert c.jobs[jobs[0]]['status']=='completed',c.jobs[jobs[0]]['message']
        d=c.drafts[ds[1]['id']]
        assert d['original_duration']==3 and d['source_duration']==2
        assert abs(engine._duration(engine.probe(d['preview_path']))-2)<.05
        assert c.store.get('drafts',d['id'])['options']['clip_start']==.5
        assert c.drafts[ds[0]['id']]['revision']==1
        assert engine._sha(video)==digest
        print('PASS planning, isolated review dialog, missing-product gate, filtered batch, persisted real trim.')
    finally:
        w.auto_player.stop()
        w.player.stop()
        w.auto_player.setSource(QUrl())
        w.player.setSource(QUrl())
        for _ in range(12):
            app.processEvents()
            time.sleep(.025)
        w.close()
        c.shutdown()
