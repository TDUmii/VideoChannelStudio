"""A cancel received after the engine's successful commit must not hide its result."""
import time
from PySide6.QtCore import QCoreApplication
from app import Worker

qt = QCoreApplication.instance() or QCoreApplication([])
done = []
errors = []
def committed_action(progress, cancel):
    cancel.set()  # Models a request arriving just after the engine committed successfully.
    return {'kind': 'render', 'output': 'committed-result.mp4'}
worker = Worker({'id': 'late-cancel'}, committed_action)
worker.succeeded.connect(lambda ident, result: done.append(result))
worker.failed.connect(lambda *error: errors.append(error))
worker.start()
deadline = time.monotonic() + 5
while time.monotonic() < deadline and not done and not errors:
    qt.processEvents()
    time.sleep(.01)
worker.wait()
qt.processEvents()
assert done and not errors
print('PASS: late cancellation does not discard a committed result.')

import tempfile
from pathlib import Path
from app import Controller
from store import Store

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    target = root / 'committed.mp4'
    target.write_bytes(b'fixture committed result')
    controller = Controller(Store(root / 'state'))
    ident = controller._enqueue('render', 'Commit while closing', lambda p, c: {
        'kind': 'render', 'source': 'fixture.mp4', 'output': str(target), 'summary': {}})
    controller._next()
    controller.worker.wait()  # Success is emitted but the GUI has not handled it yet.
    assert controller.jobs[ident]['status'] == 'running'
    assert controller.worker.outcome[0] == 'success'
    controller.shutdown()
    qt.processEvents()  # Late success signal must neither duplicate history nor touch closed DB.
    saved = Store(root / 'state')
    assert saved.get('jobs', ident)['status'] == 'completed'
    assert len(saved.all('history')) == 1
    assert saved.all('history')[0]['output'] == str(target)
    saved.close()
print('PASS: shutdown preserves an emitted-but-undelivered committed result and history.')
