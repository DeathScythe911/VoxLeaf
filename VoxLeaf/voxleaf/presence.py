"""Opt-in Discord IPC for the native reader. No server routes or user tokens."""
import ipaddress
import json
import os
import re
import socket
import struct
import sys
import time
import uuid
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def endpoints():
    if sys.platform == 'win32':
        for i in range(10):
            yield f'discord-ipc-{i}'
        return
    base = Path(os.getenv('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}')
    for folder in (base, base/'app/com.discordapp.Discord', base/'snap.discord',
                   Path(os.getenv('TMPDIR') or '/tmp')):
        for i in range(10):
            path = folder / f'discord-ipc-{i}'
            try:
                if path.is_socket() and path.stat().st_uid == os.getuid():
                    yield str(path)
            except OSError:
                continue


def frame(op, value):
    data = json.dumps(value, ensure_ascii=False).encode()
    return struct.pack('<II', op, len(data)) + data


def line(value):
    return ' '.join(str(value).split()).encode()[:126].decode(errors='ignore')


APP_ID = '1588578193512599615'


def poll_reader(page, status, address, callback):
    # PySide6 6.11 returns '' for JS objects. Cross the Qt boundary as JSON.
    args = json.dumps(status) + ',' + json.dumps(address)
    script = 'JSON.stringify(window.voxleafPresence?.(' + args + ') ?? null)'

    def receive(raw):
        try:
            decoded = json.loads(raw) if raw else None
        except (ValueError, TypeError, RecursionError):
            decoded = None
        callback(decoded if isinstance(decoded, dict) else None)
    page.runJavaScript(script, 0, receive)


def activity(info, started, client=APP_ID):
    listening = info['mode'] == 'listening'
    title = ('Listening to ' if listening else 'Reading ') + info['title']
    sub = ' · '.join(x for x in (info.get('chapter'), info.get('author')) if x)
    result = {'type': 2 if listening else 0, 'details': line(title),
              'timestamps': {'start': started}}
    if client == APP_ID:
        result['assets'] = {'large_image': 'voxleaf', 'large_text': 'VoxLeaf Studio'}
    if sub:
        result['state'] = line(sub) if len(line(sub)) >= 2 else 'Chapter ' + line(sub)
    return result


class Relay:
    def __init__(self):
        self.sock = self.key = self.latest = None
        self.last = 0

    def close(self):
        if self.sock:
            self.sock.close()
        self.__init__()

    def receive(self, packet):
        try:
            clear = AESGCM(self.key).decrypt(packet[:12], packet[12:], None)
            data = json.loads(clear)
            if (isinstance(data, dict) and type(data.get('at')) is int
                    and abs(time.time()*1000-data['at']) < 12000 and data['at'] > self.last
                    and data.get('mode') in ('reading', 'listening')
                    and all(isinstance(data.get(k), str) for k in ('title', 'chapter'))):
                self.latest, self.last = data, data['at']
                self.until = time.monotonic()+10
        except Exception:
            return  # Discard unauthenticated, malformed or stale datagrams.

    def poll(self, key):
        if not re.fullmatch('[0-9a-f]{32}', key):
            self.close()
            return
        if self.key != bytes.fromhex(key):
            self.close()
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.setblocking(False)
            self.sock.bind(('', 18766))
            self.key = bytes.fromhex(key)
        for _ in range(32):
            try:
                data, addr = self.sock.recvfrom(2048)
            except BlockingIOError:
                break
            if ipaddress.ip_address(addr[0]).is_private:
                self.receive(data)
        if self.latest and time.monotonic() < self.until:
            return self.latest


def activity_pid(use_launcher):
    if use_launcher and os.getenv('VOXLEAF_MANAGED') == 'yes':
        pid = os.getenv('VOXLEAF_LAUNCHER_PID', '')
        if re.fullmatch(r'[1-9][0-9]{0,9}', pid) and int(pid) < 2**32:
            return int(pid)
    return os.getpid()


class Presence:
    def __init__(self):
        from PySide6.QtNetwork import QLocalSocket
        self.pipe = QLocalSocket()
        self.pipe.setReadBufferSize(131072)
        self.pipe.readyRead.connect(self.read)
        self.pipe.connected.connect(self.handshake)
        self.relay = Relay()
        self.client = self.session = self.sent = None
        self.ready = False
        self.buffer = b''
        self.status = 'Off'
        self.retry = self.deadline = self.next_send = 0
        self.index = 0
        self.pid = os.getpid()

    def handshake(self):
        self.pipe.write(frame(0, {'v': 1, 'client_id': self.client}))

    def send(self, value):
        self.nonce = uuid.uuid4().hex
        self.pipe.write(frame(1, {'cmd': 'SET_ACTIVITY', 'args': {
            'pid': self.pid, 'activity': value}, 'nonce': self.nonce}))

    def read(self):
        self.buffer += bytes(self.pipe.readAll())
        while len(self.buffer) >= 8:
            op, n = struct.unpack_from('<II', self.buffer)
            if n > 65536:
                return self.reset()
            if len(self.buffer) < 8+n:
                break
            payload, self.buffer = self.buffer[8:8+n], self.buffer[8+n:]
            if op == 3:
                self.pipe.write(struct.pack('<II', 4, n)+payload)
                continue
            try:
                msg = json.loads(payload)
                if not isinstance(msg, dict):
                    raise ValueError
            except (ValueError, RecursionError):
                return self.reset()
            if op == 2 or msg.get('evt') == 'ERROR':
                self.reset()
                self.status = 'Discord rejected the request. Check the Application ID.'
                self.retry = time.monotonic()+15
                return
            if msg.get('evt') == 'READY':
                self.ready = True
            elif msg.get('cmd') == 'SET_ACTIVITY' and msg.get('nonce') == getattr(self,'nonce',None):
                self.status = 'Activity accepted by Discord'
                self.deadline = 0

    def reset(self):
        if self.ready and self.pipe.isValid():
            self.send(None)
            self.pipe.flush()
        self.pipe.abort()
        self.ready = False
        self.sent = None
        self.buffer = b''
        self.deadline = 0

    def close(self):
        self.reset()
        self.relay.close()
        self.client = self.session = None

    def update(self, data):
        if not isinstance(data, dict) or not re.fullmatch('[0-9]{17,20}', str(data.get('id',''))):
            self.close()
            self.status = 'Enter your Discord Application ID' if data else 'Off'
            return
        pid = activity_pid(data.get('launcher', False))
        if self.client != data['id'] or self.pid != pid:
            self.close()
            self.pid = pid
            self.client = data['id']
            self.retry = 0
        try:
            phone = self.relay.poll(data.get('key',''))
        except OSError:
            self.relay.close()
            phone = None
            self.status = 'Android connection unavailable. Check UDP port 18766.'
            if not data.get('book'):
                self.reset()
                return
        book = data.get('book') or phone
        if not book:
            self.reset()
            self.session = None
            self.status = 'Ready · open a book' + (' or connect Android' if self.relay.key else '')
            return
        now = time.monotonic()
        session = (book['title'], book['mode'], book is phone)
        if self.session != session:
            self.session, self.started = session, int(time.time())
            if self.ready and self.sent and not self.deadline:
                self.sent = None
            else:
                self.reset()
        if self.deadline and now > self.deadline:
            self.reset()
        if self.pipe.state() == self.pipe.LocalSocketState.UnconnectedState:
            if now < self.retry:
                return
            self.reset()
            self.status = 'Waiting for Discord · start the desktop app and sign in'
            paths = list(endpoints())
            self.retry = now + 3
            for i in range(len(paths)):
                path = paths[self.index % len(paths)]
                self.index += 1
                self.deadline = now+6
                self.pipe.connectToServer(path)
                if self.pipe.state() != self.pipe.LocalSocketState.UnconnectedState:
                    break
        if self.ready:
            value = activity(book, self.started, self.client)
            if value != self.sent and (not self.sent or now >= self.next_send):
                self.send(value)
                self.sent, self.next_send = value, now+5
                self.deadline = now+10
                self.status = 'Sharing with Discord…'
