"""Meaningful controller persistence/cancellation checks using an isolated database."""
import json
from pathlib import Path
import tempfile
import time
import shutil

from PySide6.QtCore import QCoreApplication

from app import Controller
from store import Store


def settle(qt, controller, timeout=40):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qt.processEvents()
        if controller.worker is None and not controller.pending:
            return
        time.sleep(.01)
    raise AssertionError('Queue did not settle.')


def main():
    import engine
    qt = QCoreApplication.instance() or QCoreApplication([])
    with tempfile.TemporaryDirectory(prefix='vcs_controller_') as tmp:
        root = Path(tmp)
        media = root / 'nguồn thử.mp4'
        engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=144x256:rate=12:duration=1.2', '-c:v', 'libx264', '-preset', 'ultrafast', '-y', media])
        c = Controller(Store(root / 'state'))
        notices = []
        c.notice.connect(lambda level, message: notices.append((level, message)))
        c.update_settings({'output_dir': str(root / 'exports')})
        c.add_files([str(media), str(media)])
        assert len(c.library) == 1
        ident = next(iter(c.library))
        queued = next(iter(c.jobs))
        c.cancel_job(queued)
        assert not c.library[ident]['importing'] and c.library[ident]['error']
        c.add_files([str(media)])
        assert len(c.library) == 1
        settle(qt, c)
        assert c.library[ident]['width'] == 144 and not c.library[ident].get('error')
        c.clean([ident], {'verify': True, 'remove_sei': True})
        c.analyze([ident], deep=False)
        settle(qt, c)
        completed = [j for j in c.jobs.values() if j['kind'] in ('clean', 'analysis')]
        assert len(completed) == 2 and all(j['status'] == 'completed' for j in completed), completed
        assert len(c.store.all('history')) == 2
        c.record_points('channel-a', 5, 'Số điểm do người dùng ghi nhận')
        assert c.store.get('channels', 'channel-a')['points'] == 5
        c.save_channel({'id': 'channel-a', 'name': 'Kênh thử', 'point_limit': 'invalid'})
        assert notices[-1][0] == 'warning'
        c.shutdown()
        qt.processEvents()  # Queued lifecycle callbacks must not touch a closed database.
        c.shutdown()
        s = Store(root / 'state')
        item = s.get('library', ident)
        item['importing'] = True
        s.put('library', item)
        s.put('jobs', {'id': 'interrupted', 'kind': 'import', 'item_id': ident, 'status': 'running', 'progress': 20, 'label': 'Interrupted', 'message': ''})
        s.close()
        c = Controller(Store(root / 'state'))
        assert c.jobs['interrupted']['status'] == 'cancelled'
        assert not c.library[ident]['importing'] and c.library[ident]['error']
        c.add_files([str(media)])
        settle(qt, c)
        assert not c.library[ident].get('error')
        # Every source/profile pair is a separate export, then imported and compared.
        media_b = root / 'nguồn B.mp4'
        shutil.copyfile(media, media_b)
        c.add_files([str(media_b)])
        settle(qt, c)
        ids = [ident, next(x['id'] for x in c.library.values() if x['path'] == str(media_b.resolve()))]
        for channel in c.store.all('channels'):
            channel['recipe'] = {'title': 'Tiêu đề lưu sẵn', 'speed': 1, 'fps': 'keep', 'segments': [{'id': 'stale-id', 'start': 999}], 'mute': False}
            c.save_channel(channel)
        profiles_before = json.dumps(c.store.all('channels'), sort_keys=True)
        batch = c.render_batch(ids, ['channel-a', 'channel-b'], {'title_template': '{channel}: {name}', 'trim_start': .1, 'trim_end': .7, 'auto_compare': True})
        assert len(batch) == 4
        settle(qt, c, timeout=120)
        assert all(c.jobs[x]['status'] == 'completed' for x in batch), [c.jobs[x] for x in batch]
        assert json.dumps(c.store.all('channels'), sort_keys=True) == profiles_before
        assert len({c.jobs[x]['result']['output'] for x in batch}) == 4
        for job_id in batch:
            job = c.jobs[job_id]
            assert len(job['spec']['segments']) == 1 and job['spec']['segments'][0]['start'] == .1
            assert job['result']['output'] in {v['path'] for v in c.library.values()}
            followup = [j for j in c.jobs.values() if j.get('parent_job_id') == job_id]
            assert len(followup) == 1 and followup[0]['kind'] == 'comparison' and followup[0]['status'] == 'completed'
            assert 'Phạm vi đối chiếu' in followup[0]['result']['summary']
        # Invalid batch requests cannot enqueue a partial subset.
        count = len(c.jobs)
        for channels, opts in [(['channel-a', 'missing'], {}), (['channel-a'], {'trim_end': 99}),
                               (['channel-a'], {'title_template': '{name.__class__}'}),
                               (['channel-a'], {'trim_start': float('nan')}),
                               ([str(i) for i in range(101)], {})]:
            assert c.render_batch(ids, channels, opts) == []
            assert len(c.jobs) == count
        c.store.put('channels', {'id': 'bad-profile', 'name': 'Lỗi', 'points': 0, 'point_limit': 15, 'recipe': {'fps': 144}})
        assert c.render_batch(ids, ['channel-a', 'bad-profile'], {}) == [] and len(c.jobs) == count
        # Direct downloaded-source workflow ignores stale content fields from profiles.
        channel = c.store.get('channels', 'channel-a')
        channel['recipe'] = {'title': 'Cũ', 'caption': 'Chú thích cũ', 'resolution': '1080x1920', 'fps': 30,
                             'speed': 1, 'volume': .8, 'mute': True, 'audio_path': 'missing-old-audio.wav',
                             'subtitles_path': 'missing-old-subtitles.srt', 'segments': [{'id': 'stale-id', 'start': 999}]}
        c.save_channel(channel)
        saved_profile = json.dumps(c.store.get('channels', 'channel-a'), sort_keys=True)
        reworked = c.rework_downloads(ids, 'channel-a', {'title': 'Trải nghiệm sản phẩm', 'caption': 'Góc nhìn của tôi',
                                  'trim_start': .1, 'trim_end': .6, 'auto_compare': True})
        assert len(reworked) == 2
        for job_id in reworked:
            job = c.jobs[job_id]
            recipe = job['spec']['recipe']
            assert job['workflow'] == 'download_rework' and job['auto_compare']
            assert recipe['layout'] == 'caption_frame' and recipe['strip_encoder_sei'] is True
            assert recipe['resolution'] == 'keep' and recipe['fps'] == 'keep'
            assert recipe['audio_path'] == recipe['subtitles_path'] == '' and recipe['mute'] is False
            assert recipe['title'] == 'Trải nghiệm sản phẩm' and recipe['caption'] == 'Góc nhìn của tôi'
            assert len(job['spec']['segments']) == 1 and job['spec']['segments'][0]['start'] == .1
        settle(qt, c, timeout=120)
        assert all(c.jobs[x]['status'] == 'completed' for x in reworked), [c.jobs[x] for x in reworked]
        assert json.dumps(c.store.get('channels', 'channel-a'), sort_keys=True) == saved_profile
        for job_id in reworked:
            assert c.store.get('history', job_id)['workflow'] == 'download_rework'
            followup = [j for j in c.jobs.values() if j.get('parent_job_id') == job_id]
            assert len(followup) == 1 and followup[0]['status'] == 'completed'
            assert 'Bản sửa video tải về' in followup[0]['result']['summary']['Phạm vi đối chiếu']
        count = len(c.jobs)
        for source_ids, channel_id, options in [([], 'channel-a', {}), (ids, 'missing', {}),
                    (ids, 'channel-a', {'layout': 'invalid'}), (ids, 'channel-a', {'caption': 'a' * 501}),
                    (ids, 'channel-a', {'title': 'a' * 301}), (ids, 'channel-a', {'trim_end': 99}),
                    (ids, 'channel-a', {'trim_start': float('nan')}), (ids, 'channel-a', {'fps': 144}),
                    (ids, 'channel-a', {'strip_encoder_sei': 'false'}),
                    (ids, 'channel-a', {'audio_path': str(root / 'missing.wav')})]:
            assert c.rework_downloads(source_ids, channel_id, options) == []
            assert len(c.jobs) == count
        # An output not auto-imported can be sent back through history.
        c.update_settings({'auto_import_outputs': False, 'auto_compare_outputs': False})
        c.clean([ident], {'verify': True})
        settle(qt, c)
        history = c.store.all('history')[-1]
        assert history['output'] not in {v['path'] for v in c.library.values()}
        c.import_history_output(history['id'])
        settle(qt, c)
        assert history['output'] in {v['path'] for v in c.library.values()}
        # Retry survives restart: missing replacement audio is supplied later.
        audio = root / 'chưa có.wav'
        c.render([ident], {'segments': [{'id': ident, 'start': .1, 'end': .6}], 'audio_path': str(audio)})
        settle(qt, c)
        failed = list(c.jobs.values())[-1]
        assert failed['status'] == 'failed' and failed['spec']['kind'] == 'render'
        c.shutdown()
        qt.processEvents()
        engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=410:duration=1', '-y', audio])
        c = Controller(Store(root / 'state'))
        retry = c.retry_job(failed['id'])
        assert retry and c.jobs[retry]['retry_of'] == failed['id']
        settle(qt, c)
        assert c.jobs[retry]['status'] == 'completed', c.jobs[retry]
        # Retry validation fails clearly if an old task has no spec or lost source.
        c.jobs['legacy'] = {'id': 'legacy', 'kind': 'analysis', 'status': 'failed', 'label': 'Legacy'}
        count = len(c.jobs)
        assert c.retry_job('legacy') is None and len(c.jobs) == count
        c.jobs['malformed'] = {'id': 'malformed', 'kind': 'analysis', 'status': 'failed', 'label': 'Malformed',
                               'spec': {'version': 1, 'kind': 'analysis', 'path': str(media)}}
        count = len(c.jobs)
        assert c.retry_job('malformed') is None and len(c.jobs) == count
        c.jobs['lost'] = {'id': 'lost', 'kind': 'analysis', 'status': 'failed', 'label': 'Lost',
                          'spec': {'version': 1, 'kind': 'analysis', 'path': str(root / 'missing.mp4'), 'output_dir': str(root / 'exports'), 'deep': False}}
        count = len(c.jobs)
        assert c.retry_job('lost') is None and len(c.jobs) == count
        c.shutdown()
        qt.processEvents()
    print('PASS: lifecycle, 2x2 batch, direct downloaded-video edits, atomic preflight, unchanged profiles, auto-import/compare, history and restart retry.')


if __name__ == '__main__':
    main()
