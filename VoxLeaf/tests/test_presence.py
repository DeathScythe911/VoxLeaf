import json
import struct
import time

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from voxleaf import presence as rpc


def test_android_packets_expire_and_reject_wrong_key_and_replay():
    relay = rpc.Relay()
    relay.key = bytes(range(16))
    now = int(time.time()*1000)
    entry = dict(at=now, title='Test', chapter='First', mode='reading')

    def packet(at, key=relay.key):
        nonce = __import__('os').urandom(12)
        return nonce + AESGCM(key).encrypt(nonce, json.dumps(dict(entry,at=at)).encode(), None)

    relay.receive(packet(now, bytes(16)))
    relay.receive(packet(now-13000))
    assert relay.latest is None
    relay.receive(packet(now))
    assert relay.latest == entry
    relay.latest = None
    relay.receive(packet(now))
    assert relay.latest is None
    relay.close()
    assert relay.key is None


def test_ipc(tmp_path, monkeypatch):
    qt = pytest.importorskip('PySide6.QtCore')
    net = pytest.importorskip('PySide6.QtNetwork')
    app = qt.QCoreApplication.instance() or qt.QCoreApplication([])
    path = str(tmp_path / 'discord')
    server = net.QLocalServer()
    if not server.listen(path):
        # Some CI sandboxes block AF_UNIX. Exercise Qt framing over loopback.
        server = net.QTcpServer()
        assert server.listen(net.QHostAddress.SpecialAddress.LocalHost, 0)
        class Pipe(net.QTcpSocket):
            LocalSocketState = net.QAbstractSocket.SocketState
            def connectToServer(self, name):
                self.connectToHost("127.0.0.1",server.serverPort())
        monkeypatch.setattr(net, "QLocalSocket", Pipe)
    monkeypatch.setattr(rpc, 'endpoints', lambda: [path])
    reader = rpc.Presence()
    reader.update(None)
    reader.update({'id':'bad'})
    assert not server.hasPendingConnections()
    data = dict(id='123456789123456789', book=dict(title='Leaf', mode='reading', chapter='One'))
    reader.update(data)
    def spin(check):
        until = time.monotonic()+2
        while not check():
            app.processEvents()
            assert time.monotonic() < until
    spin(server.hasPendingConnections)
    peer = server.nextPendingConnection()
    def read():
        spin(lambda: peer.bytesAvailable() >= 8)
        op, n = struct.unpack('<II',bytes(peer.read(8)))
        spin(lambda: peer.bytesAvailable() >= n)
        return op, json.loads(bytes(peer.read(n)))
    assert read() == (0, dict(v=1, client_id=data['id']))
    ready = rpc.frame(1, dict(evt='READY'))
    peer.write(ready[:4])
    app.processEvents()
    peer.write(ready[4:])
    spin(lambda: reader.ready)
    reader.update(data)
    op, msg = read()
    assert op == 1 and msg['args']['activity']['details'] == 'Reading Leaf'
    peer.write(rpc.frame(1, dict(cmd='SET_ACTIVITY', nonce=msg['nonce'])))
    spin(lambda: 'accepted' in reader.status)
    reader.update(data)
    reader.update({'id':data['id']})
    assert read()[1]['args']['activity'] is None
    reader.close()
    server.close()


def test_metadata_allowlist():
    book = dict(title='猫'*100, author='Name', mode='listening', chapter='One', path='secret')
    value = rpc.activity(book, 123)
    assert len(value['details'].encode()) <= 128
    assert value['type'] == 2 and value['timestamps']['start'] == 123
    assert 'secret' not in str(value)


def test_voxleaf_artwork():
    book = dict(title='Leaves', mode='reading')
    assert rpc.activity(book, 123, rpc.APP_ID)['assets']['large_image'] == 'voxleaf'
    assert 'assets' not in rpc.activity(book, 123, '123456789123456789')


def test_qt_reader_bridge():
    pytest.importorskip('PySide6.QtWebEngineCore')
    import subprocess, os, sys
    # Isolate QApplication from the QCoreApplication in test_ipc.
    script = """
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtCore import QTimer
from voxleaf.presence import poll_reader, APP_ID
app = QApplication([])
page = QWebEnginePage()
results = []
def check(ok):
    poll_reader(page, 'Ready', 'local', results.append)
    poll_reader(page, 'Off', 'local', lambda obj: (results.append(obj),app.quit()))
page.loadFinished.connect(check)
page.setHtml('''<script>window.voxleafPresence = (s, addr) =>
    s === "Off" ? null : {id:"1588578193512599615", book:{title:"Leaves",mode:"reading"}};</script>''')
QTimer.singleShot(12000,app.quit)
app.exec()
assert results == [dict(id=APP_ID,book=dict(title="Leaves",mode="reading")),None], results
"""
    subprocess.run([sys.executable, '-c', script], timeout=25, check=True,
                   env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))


def test_launcher_pid_is_optional(monkeypatch):
    import os
    monkeypatch.setenv('VOXLEAF_LAUNCHER_PID', '21230')
    monkeypatch.delenv('VOXLEAF_MANAGED', raising=False)
    assert rpc.activity_pid(True) == os.getpid()
    monkeypatch.setenv('VOXLEAF_MANAGED', 'yes')
    assert rpc.activity_pid(False) == os.getpid()
    assert rpc.activity_pid(True) == 21230
    monkeypatch.setenv('VOXLEAF_LAUNCHER_PID', 'bad')
    assert rpc.activity_pid(True) == os.getpid()
