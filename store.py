"""Local records. All SQLite writes happen on the GUI thread."""
import json
import os
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path


def now():
    return datetime.now().astimezone().isoformat(timespec='seconds')


class Store:
    def __init__(self, directory=None):
        self.directory = Path(directory or os.environ.get('VCS_DATA_DIR') or Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'VideoChannelStudio')
        self.directory.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.directory / 'studio.db')
        self.db.execute('CREATE TABLE IF NOT EXISTS records (collection TEXT, id TEXT, data TEXT, PRIMARY KEY(collection,id))')
        self.db.commit()
        if not self.all('channels'):
            for ident, name in [('channel-a', 'Kênh A'), ('channel-b', 'Kênh B')]:
                self.put('channels', {'id': ident, 'name': name, 'points': 0, 'point_limit': 15, 'recipe': {}})

    def all(self, collection):
        return [json.loads(row[0]) for row in self.db.execute('SELECT data FROM records WHERE collection=? ORDER BY rowid', (collection,))]

    def get(self, collection, ident):
        row = self.db.execute('SELECT data FROM records WHERE collection=? AND id=?', (collection, ident)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, collection, value):
        value = self._write(collection, value)
        self.db.commit()
        return value

    def _write(self, collection, value):
        value = dict(value)
        value.setdefault('id', uuid.uuid4().hex)
        self.db.execute('INSERT INTO records(collection,id,data) VALUES(?,?,?) ON CONFLICT(collection,id) DO UPDATE SET data=excluded.data', (collection, value['id'], json.dumps(value, ensure_ascii=False, allow_nan=False)))
        return value

    def remove(self, collection, ident):
        self.db.execute('DELETE FROM records WHERE collection=? AND id=?', (collection, ident))
        self.db.commit()

    def settings(self):
        defaults = {'id': 'main', 'output_dir': str(Path.home() / 'Videos' / 'VideoChannel Studio'),
                    'ffmpeg': '', 'ffprobe': '', 'auto_import_outputs': True, 'auto_compare_outputs': False}
        return {**defaults, **(self.get('settings', 'main') or {})}

    def record_points(self, channel_id, amount, note):
        channel = self.get('channels', channel_id)
        if channel is None:
            raise ValueError('Không tìm thấy kênh.')
        amount = int(amount)
        if not -100 <= amount <= 100:
            raise ValueError('Điểm điều chỉnh phải nằm từ -100 đến 100.')
        channel['points'] = max(0, int(channel.get('points', 0)) + amount)
        # Save the event and its balance together so a failed write cannot split the ledger.
        with self.db:
            event = self._write('point_events', {'channel_id': channel_id, 'amount': amount, 'note': note, 'created_at': now()})
            self._write('channels', channel)
        return event

    def close(self):
        self.db.close()


if __name__ == '__main__':
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        s = Store(folder)
        assert len(s.all('channels')) == 2
        s.record_points('channel-a', 5, 'Kiểm tra')
        assert s.get('channels', 'channel-a')['points'] == 5
        assert len(s.all('point_events')) == 1
        s.close()
        s = Store(folder)
        assert s.get('channels', 'channel-a')['points'] == 5
        s.close()
    print('Store persistence check passed.')
