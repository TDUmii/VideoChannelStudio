from pathlib import Path
import json,time,sys,tempfile
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from PySide6.QtCore import QObject,Signal,Qt
from PySide6.QtWidgets import QApplication,QLineEdit,QPlainTextEdit,QPushButton,QCheckBox,QComboBox,QDoubleSpinBox,QTableWidget,QTableWidgetItem,QTabWidget,QScrollArea
from ui import MainWindow

class Fake(QObject):
    library_changed=Signal(list);job_changed=Signal(dict);history_changed=Signal(list);channels_changed=Signal(list)
    analysis_ready=Signal(dict);comparison_ready=Signal(dict);notice=Signal(str,str);settings_changed=Signal(dict)
    transcription_ready=Signal(dict);voice_ready=Signal(dict);translation_ready=Signal(dict)
    def __init__(self):super().__init__();self.calls=[];self.job_number=0
    def get_state(self):
        return {'version':'1.6.0','library':[{'id':'sample','path':str(ROOT/'tests_output'/'sample.mp4'),'name':'Video mẫu kiểm thử.mp4','size':1000000,'duration':13.44,'width':540,'height':960,'fps':25,'video_codec':'h264','audio_codec':'aac'}],
          'channels':[{'id':'channel-a','name':'Kênh A (mẫu kiểm thử)','recipe':{},'points':0,'point_limit':15},{'id':'channel-b','name':'Kênh B (mẫu kiểm thử)','recipe':{},'points':0,'point_limit':15}],
          'jobs':[],'history':[],'settings':{'output_dir':str(ROOT/'Exports')},'point_events':[],
          'tool_status':{'ffmpeg':{'available':True},'ffprobe':{'available':True}},
          'speech_status':{'asr_available':True,'tts_available':True,'voices':[{'id':'vi','name':'Tiếng Việt (mẫu kiểm thử)'}]}}
    def rework_downloads(self,*args):self.calls.append(('rework',args));return ['job1']
    def transcribe(self,*args):self.calls.append(('transcribe',args));self.job_number+=1;return [f'transcribe{self.job_number}']
    def synthesize(self,*args):self.calls.append(('synthesize',args));self.job_number+=1;return f'voice{self.job_number}'
    def translate_script(self,*args):self.calls.append(('translate',args));self.job_number+=1;return f'translate{self.job_number}'
    def open_path(self,*args):self.calls.append(('open',args))
    def __getattr__(self,name):
        if name.startswith('_'):raise AttributeError(name)
        return lambda *args:self.calls.append((name,args))

qt=QApplication([]);qt.setStyle('Fusion')
c=Fake();w=MainWindow(c);w.show()
out=ROOT/'tests_output'/'v1_6_ui'/'manual'
out.mkdir(parents=True,exist_ok=True)
def pump():
    for _ in range(4):qt.processEvents();time.sleep(.03)
pump();w.resize(1280,840);pump();w.grab().save(str(out/'library_desktop.png'))
w.resize(1050,700);pump();w.grab().save(str(out/'library_minimum.png'))
assert not w.rework_button.icon().isNull() and not w.nav.item(0).icon().isNull()
assert w.analyze_button.objectName()=='analyzeButton' and w.clean_button.objectName()=='cleanButton'
d=w._make_rework_dialog(['sample']);d.show();pump()
tabs=d.findChild(QTabWidget,'reworkSteps')
assert tabs.count()==3
assert d.findChild(QComboBox,'reworkLayout').currentData()=='blur_background'
assert d.findChild(QComboBox,'reworkQuality').currentData()=='high'
assert d.findChild(QComboBox,'reworkResolution').currentData()=='keep'
assert d.findChild(QDoubleSpinBox,'reworkSourceGain').value()==1
d.grab().save(str(out/'picture_desktop.png'))
tabs.setCurrentIndex(1);pump();d.grab().save(str(out/'audio_desktop.png'))
d.findChild(QPushButton,'transcribeButton').click();assert c.calls[-1][0]=='transcribe'
c.transcription_ready.emit({'job_id':'unrelated','transcript':'Không được thay nội dung.'})
assert d.findChild(QPlainTextEdit,'reworkTranscript').toPlainText()==''
c.transcription_ready.emit({'job_id':next(iter(d._speech['transcribe_jobs'])),'transcript':'Lời đọc tiếng Việt cần kiểm tra.'})
assert d.findChild(QPlainTextEdit,'reworkTranscript').toPlainText()=='Lời đọc tiếng Việt cần kiểm tra.'
d.findChild(QPushButton,'synthesizeButton').click();assert c.calls[-1][0]=='synthesize'
c.voice_ready.emit({'job_id':'unrelated','output':'D:/unrelated.wav'})
assert d.findChild(QLineEdit,'reworkVoicePath').text()==''
c.voice_ready.emit({'job_id':d._speech['voice_job'],'output':'D:/voice.wav'})
assert d.findChild(QLineEdit,'reworkVoicePath').text()=='D:/voice.wav'
assert d.findChild(QCheckBox,'reworkUseVoice').isChecked()
assert d.findChild(QDoubleSpinBox,'reworkSourceGain').value()==0
mix=d.findChild(QTableWidget,'reworkMixTable');mix.insertRow(0)
for col,val in enumerate(['D:/music.wav','.2','0','Có','.3','.5']):mix.setItem(0,col,QTableWidgetItem(val))
tabs.setCurrentIndex(2);pump();d.grab().save(str(out/'export_desktop.png'))
mix.item(0,1).setText('nan');d.findChild(QPushButton,'reworkSubmit').click();assert c.calls[-1][0]=='synthesize'
mix.item(0,1).setText('.2')
d.resize(700,650);tabs.setCurrentIndex(0);pump();d.grab().save(str(out/'picture_minimum.png'))
tabs.setCurrentIndex(1);pump();d.grab().save(str(out/'audio_minimum.png'))
area=tabs.currentWidget();area.verticalScrollBar().setValue(area.verticalScrollBar().maximum());pump();d.grab().save(str(out/'audio_minimum_bottom.png'))
tabs.setCurrentIndex(2);pump();d.grab().save(str(out/'export_minimum.png'))
d.findChild(QPushButton,'reworkSubmit').click()
assert c.calls[-1][0]=='rework'
options=c.calls[-1][1][2]
assert options['voice_path']=='D:/voice.wav' and options['source_audio_gain']==0 and options['quality']=='high'
assert options['audio_mix']==[{'path':'D:/music.wav','gain':.2,'start':0.,'loop':True,'fade_in':.3,'fade_out':.5}]
assert options['layout']=='blur_background'
assert w.nav.currentRow()==4
assert w._active_rework_dialog is None
previous=w._make_rework_dialog(['sample'])
previous.findChild(QPlainTextEdit,'reworkTranscript').setPlainText('Kịch bản A')
previous.findChild(QPushButton,'transcribeButton').click()
old_asr=next(iter(previous._speech['transcribe_jobs']))
previous.findChild(QPushButton,'synthesizeButton').click()
old_voice=previous._speech['voice_job']
previous.reject()
current=w._make_rework_dialog(['sample'])
script=current.findChild(QPlainTextEdit,'reworkTranscript')
voice=current.findChild(QLineEdit,'reworkVoicePath')
enabled=current.findChild(QCheckBox,'reworkUseVoice')
script.setPlainText('Kịch bản B')
c.transcription_ready.emit({'job_id':old_asr,'transcript':'Kết quả cũ của A'})
c.voice_ready.emit({'job_id':old_voice,'output':'D:/old-A.wav'})
assert script.toPlainText()=='Kịch bản B' and voice.text()==''
current.findChild(QPushButton,'transcribeButton').click()
pending_asr=next(iter(current._speech['transcribe_jobs']))
script.setPlainText('Người dùng đang sửa B')
c.transcription_ready.emit({'job_id':pending_asr,'transcript':'Không được đè bản đang sửa'})
assert script.toPlainText()=='Người dùng đang sửa B'
current.findChild(QPushButton,'synthesizeButton').click()
pending_voice=current._speech['voice_job']
script.appendPlainText('Câu mới sau khi yêu cầu giọng')
c.voice_ready.emit({'job_id':pending_voice,'output':'D:/stale-script.wav'})
assert voice.text()=='' and not enabled.isChecked()
current.findChild(QPushButton,'synthesizeButton').click()
pending_voice=current._speech['voice_job']
voice.setText('D:/manual.wav')
c.voice_ready.emit({'job_id':pending_voice,'output':'D:/stale-choice.wav'})
assert voice.text()=='D:/manual.wav'
current.findChild(QPushButton,'synthesizeButton').click()
c.voice_ready.emit({'job_id':current._speech['voice_job'],'output':'D:/current.wav'})
assert voice.text()=='D:/current.wav' and enabled.isChecked()
script.appendPlainText('Thay đổi sau khi đã gắn giọng')
assert not enabled.isChecked()
current.findChild(QPushButton,'transcribeButton').click()
superseded=next(iter(current._speech['transcribe_jobs']))
current.findChild(QPushButton,'transcribeButton').click()
latest=next(iter(current._speech['transcribe_jobs']))
c.transcription_ready.emit({'job_id':superseded,'transcript':'Bản cũ'})
assert script.toPlainText()!='Bản cũ'
c.transcription_ready.emit({'job_id':latest,'transcript':'Bản mới để duyệt'})
assert script.toPlainText()=='Bản mới để duyệt'
current.reject()
w.speech_status['voices'].append({'id':'google_tl','name':'Google Filipino / Tagalog (online)','language':'tl','provider':'google_translate_tts','online':True})
ph=w._make_rework_dialog(['sample']);ph.show();pump()
ph.findChild(QTabWidget,'reworkSteps').setCurrentIndex(1)
assert ph.findChild(QComboBox,'reworkVoiceCombo').currentData()=='google_tl'
ph.findChild(QPushButton,'transcribeButton').click()
c.transcription_ready.emit({'job_id':next(iter(ph._speech['transcribe_jobs'])),'transcript':'Điện thoại mẫu, giá 123.'})
assert ph.findChild(QPlainTextEdit,'reworkSourceTranscript').toPlainText()=='Điện thoại mẫu, giá 123.'
target=ph.findChild(QPlainTextEdit,'reworkTranscript')
assert target.toPlainText()==''
ph.findChild(QPushButton,'translateFilipinoButton').click()
assert c.calls[-1]==('translate',('Điện thoại mẫu, giá 123.',{'source_language':'auto','target_language':'tl'}))
translation=ph._speech['translation_job']
c.translation_ready.emit({'job_id':'unrelated','text':'Must not apply'})
assert not target.toPlainText()
c.translation_ready.emit({'job_id':translation,'text':'Halimbawang telepono, presyo 123.'})
assert target.toPlainText()=='Halimbawang telepono, presyo 123.'
ph.findChild(QPushButton,'synthesizeButton').click()
assert c.calls[-1]==('synthesize',(target.toPlainText(),{'voice_id':'google_tl','speed':1.0}))
ph.findChild(QPushButton,'translateFilipinoButton').click()
pending=ph._speech['translation_job'];target.appendPlainText('Sariling pagwawasto.')
c.translation_ready.emit({'job_id':pending,'text':'Must not replace edited translation'})
assert 'Sariling pagwawasto.' in target.toPlainText()
source=ph.findChild(QPlainTextEdit,'reworkSourceTranscript')
ph.findChild(QPushButton,'translateFilipinoButton').click()
pending=ph._speech['translation_job']
source.setPlainText('Nguồn đã sửa: giá 124.')
c.translation_ready.emit({'job_id':pending,'text':'Must not replace after source changed'})
assert target.toPlainText()!='Must not replace after source changed'
before=len(c.calls);ph.findChild(QPushButton,'synthesizeButton').click();assert len(c.calls)==before
ph.findChild(QPushButton,'translateFilipinoButton').click()
c.translation_ready.emit({'job_id':ph._speech['translation_job'],'text':'Bagong presyo: 124.'})
assert target.toPlainText()=='Bagong presyo: 124.'
ph.findChild(QPushButton,'synthesizeButton').click()
assert c.calls[-1]==('synthesize',('Bagong presyo: 124.',{'voice_id':'google_tl','speed':1.0}))
ph.resize(700,650);pump();ph.grab().save(str(out/'filipino_manual_minimum.png'))
ph.reject()
with tempfile.TemporaryDirectory(prefix='vcs-ui-history-') as temp:
    output=Path(temp)/'synthetic.mp4'
    output.write_bytes(b'UI fixture only, not playable media')
    for kind in ('voice','transcription','analysis','compare','render','clean','auto_export'):
        w._history_changed([{'id':'history-sample','kind':kind,'output':str(output),'status':'ready'}])
        allowed=kind in ('render','clean','auto_export')
        assert w.import_output_button.isEnabled()==allowed
        count=len(c.calls)
        w._import_history_output()
        assert len(c.calls)==count+(1 if allowed else 0)
    output.unlink()
    w._selected_history_changed()
    assert not w.import_output_button.isEnabled()
    count=len(c.calls);w._import_history_output();assert len(c.calls)==count
w.close()
verification={'pass':True,'fixture':'synthetic, labelled in UI','icons':True,'three_step_flow':True,'speech_callbacks':True,'speech_job_scope':True,'speech_preserves_edits':True,'stale_voice_not_attached':True,'history_import_video_only':True,'voice_ducks_source':True,'mix_validation_and_options':True,'filipino_manual_translation_and_voice':True,'translation_job_scope_and_edits':True,'minimum_dialog':'700x650','screenshots':[p.name for p in out.glob('*.png')]}
(out/'ui_verification.json').write_text(json.dumps(verification,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(verification,ensure_ascii=True))
