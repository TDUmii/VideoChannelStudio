"""Check old settings and transaction rollback without touching the user's profile."""
import sqlite3
import tempfile
from store import Store

with tempfile.TemporaryDirectory() as folder:
    store = Store(folder)
    store.put('settings', {'id': 'main', 'output_dir': 'D:/preserved'})
    assert store.settings()['output_dir'] == 'D:/preserved'
    assert store.settings()['auto_import_outputs'] is True
    assert store.settings()['auto_compare_outputs'] is False
    store.db.execute("CREATE TRIGGER fail_balance BEFORE UPDATE ON records WHEN NEW.collection='channels' BEGIN SELECT RAISE(ABORT,'fixture failure'); END")
    try:
        store.record_points('channel-a', 5, 'test')
        raise AssertionError('Expected failed balance update')
    except sqlite3.IntegrityError:
        pass
    assert store.all('point_events') == []
    assert store.get('channels', 'channel-a')['points'] == 0
    store.db.execute('DROP TRIGGER fail_balance')
    store.record_points('channel-a', 5, 'test')
    assert len(store.all('point_events')) == 1
    assert store.get('channels', 'channel-a')['points'] == 5
    store.close()
print('PASS: old settings upgrade, atomic ledger rollback and committed balance.')
