"""Launch the existing reader in a native Qt window with a private local API."""
import argparse
import logging
import os
from pathlib import Path
import secrets
import socket
import sys
import threading
import time

from starlette.responses import PlainTextResponse

HOST = '127.0.0.1'
PORT = 18764
ACCESS_HEADER = b'x-voxleaf-desktop'


def data_directory():
    if sys.platform == 'win32':
        base = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local')
    else:
        base = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share')
    return (base / 'VoxLeaf').resolve()


def guarded_app(app, token):
    expected = token.encode('ascii')

    async def guarded(scope, receive, send):
        if scope['type'] == 'http':
            supplied = dict(scope['headers']).get(ACCESS_HEADER, b'')
            if not secrets.compare_digest(expected, supplied):
                await PlainTextResponse('Open VoxLeaf from its desktop launcher.', 403)(scope, receive, send)
                return
        await app(scope, receive, send)

    return guarded


def configure(data):
    os.environ.update(DATA_DIR=str(data), APP_ENV='desktop', COOKIE_SECURE='false',
                      ENABLE_GOOGLE_CLOUD='false', ENABLE_GUEST='true')


def run_window(data, smoke_test=False):
    os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    import uvicorn
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QIcon
    from PySide6.QtWebEngineCore import (
        QWebEnginePage, QWebEnginePermission, QWebEngineProfile, QWebEngineSettings,
        QWebEngineUrlRequestInterceptor,
    )
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication, QMessageBox

    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('VoxLeaf.Desktop')

    qt_app = QApplication([sys.argv[0]])
    static_dir = Path(__file__).resolve().parent.parent / 'static'
    icon_path = static_dir / 'VoxLeaf.ico'
    icon = QIcon(str(icon_path if icon_path.is_file() else static_dir / 'favicon.svg'))
    qt_app.setWindowIcon(icon)
    qt_app.setApplicationName('VoxLeaf')
    from PySide6.QtCore import QSettings, QByteArray
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    settings=QSettings(str(data/'window.ini'),QSettings.Format.IniFormat)
    instance=QLocalServer(qt_app)
    if not smoke_test:
        import hashlib
        channel='VoxLeaf-Reader-'+hashlib.sha256(str(data).encode()).hexdigest()[:20]
        instance.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        peer=QLocalSocket()
        peer.connectToServer(channel)
        if peer.waitForConnected(350):
            peer.disconnectFromServer()
            return 0
        if not instance.listen(channel):
            if sys.platform=='win32' or peer.error()!=QLocalSocket.LocalSocketError.ConnectionRefusedError:
                return 1
            QLocalServer.removeServer(channel)
            if not instance.listen(channel):return 1
    token = secrets.token_urlsafe(32)

    def local(url):
        return url.scheme() == 'http' and url.host() == HOST and url.port() == PORT

    class LocalRequests(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, request):
            url = request.requestUrl()
            if local(url):
                request.setHttpHeader(ACCESS_HEADER, token.encode('ascii'))
            elif url.scheme() not in ('blob', 'data', 'about'):
                request.block(True)

    uninstall_key=os.environ.pop('VOXLEAF_REMOVE_KEY','')
    def confirm_removal():
        answer=QMessageBox.question(view, 'Uninstall VoxLeaf?',
            'Close VoxLeaf and remove Studio 1.4.4? The shared Python runtime will stay installed.\n\n'
            'Your books, bookmarks, audio, AI models and settings will stay on this computer. '
            'The downloaded installer will remain for reinstallation.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if answer==QMessageBox.StandardButton.Yes:
            try:
                Path('.remove-confirmed').write_text(uninstall_key,encoding='ascii')
            except OSError:
                QMessageBox.warning(view,'VoxLeaf','Could not start uninstall. No files were removed.')
                return
            try:startup(True)
            except OSError:logging.warning('Cannot remove startup entry')
            qt_app.exit(73)

    from PySide6.QtWidgets import QFileDialog, QSystemTrayIcon, QMenu
    from PySide6.QtCore import Qt,QUrlQuery
    from PySide6.QtGui import QDesktopServices,QShortcut,QKeySequence
    tray=QSystemTrayIcon(icon,qt_app)
    menu=QMenu()
    def restore():
        view.showNormal()
        view.raise_()
        view.activateWindow()
    menu.addAction('Open VoxLeaf',restore)
    menu.addAction('Quit',lambda:view.close())
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason:restore() if reason==QSystemTrayIcon.Trigger else None)
    def save_download(item):
        name=Path(item.suggestedFileName()).name
        if not name.lower().endswith(('.mp3','.json','.m4b')):return
        target,_=QFileDialog.getSaveFileName(view,'Save export',str(Path.home()/name))
        if target:
            item.setDownloadDirectory(str(Path(target).parent))
            item.setDownloadFileName(Path(target).name)
            item.accept()
    def startup(remove=False):
        import subprocess
        launcher=os.environ.get('VOXLEAF_LAUNCHER')
        if sys.platform=='win32':
            if not launcher:
                QMessageBox.information(view,'Startup','Open the managed EXE to configure login startup.')
                return
            import winreg
            key=winreg.CreateKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run')
            with key:
                try:existing=winreg.QueryValueEx(key,'VoxLeafStudio')[0]
                except FileNotFoundError:existing=''
                wanted=subprocess.list2cmdline([launcher,'--minimized'])
                if remove and existing!=wanted:return
                enable=not remove and existing!=wanted
                if not remove and QMessageBox.question(view,'VoxLeaf startup',
                    ('Open VoxLeaf minimized at login using '+launcher+'?' if enable else 'Disable launch at login?'))!=QMessageBox.StandardButton.Yes:return
                if enable:winreg.SetValueEx(key,'VoxLeafStudio',0,winreg.REG_SZ,wanted)
                elif existing:winreg.DeleteValue(key,'VoxLeafStudio')
        else:
            directory=Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')/'autostart'
            target=directory/'voxleaf-studio.desktop'
            if remove or target.exists():
                if remove or QMessageBox.question(view,'VoxLeaf startup','Disable launch at login?')==QMessageBox.StandardButton.Yes:target.unlink(missing_ok=True)
                return
            if QMessageBox.question(view,'VoxLeaf startup','Launch minimized at login?')!=QMessageBox.StandardButton.Yes:return
            directory.mkdir(parents=True,exist_ok=True)
            def quote(value):
                return '"'+''.join(('\\'+c if c in '\\"$`' else c) for c in str(value)).replace('%','%%').replace('\\','\\\\')+'"'
            exe=Path(__file__).resolve().parents[1]/'start-desktop.sh'
            target.write_text('[Desktop Entry]\nType=Application\nName=VoxLeaf Studio\nExec=/bin/sh '+quote(exe)+' --data-dir '+quote(data)+' --minimized\n',encoding='utf8')
    def command(url):
        action=url.path()[9:]
        if action=='source':
            from .discover import allowed_link
            target=QUrlQuery(url).queryItemValue('url', QUrl.ComponentFormattingOption.FullyDecoded)
            if allowed_link(target):
                QDesktopServices.openUrl(QUrl(target))
        elif action=='inbox':
            import re
            from .discover import inbox
            uid=QUrlQuery(url).queryItemValue('uid')
            if re.fullmatch('[a-f0-9]{32}',uid) and (data/'Imports'/uid).is_dir():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(inbox(uid))))
        elif action=='startup':
            try:startup()
            except OSError as e:QMessageBox.warning(view,'Startup',str(e))
        elif action=='mini':
            enable=not bool(view.windowFlags() & Qt.WindowStaysOnTopHint)
            if enable:view.normal_size=view.size()
            view.setWindowFlag(Qt.WindowStaysOnTopHint,enable)
            view.setMinimumSize(540,160) if enable else view.setMinimumSize(640,520)
            view.showNormal()
            view.resize(640,180) if enable else view.resize(view.normal_size)
            page.runJavaScript("document.documentElement.classList.toggle('mini',"+str(enable).lower()+")")
        elif action=='tray':
            if tray.isSystemTrayAvailable():
                tray.show()
                view.hide()
            else: view.showMinimized()
        elif action=='focus':
            enable=not view.isFullScreen()
            view.showFullScreen() if enable else view.showNormal()
            page.runJavaScript("document.documentElement.classList.toggle('immersed',"+str(enable).lower()+")")
        elif action=='define':
            from urllib.parse import quote
            word=QUrlQuery(url).queryItemValue('word')
            if word and len(word)<=45:
                QDesktopServices.openUrl(QUrl('https://en.wiktionary.org/wiki/'+quote(word,safe='')))

    class ReaderPage(QWebEnginePage):
        def acceptNavigationRequest(self, url, kind, is_main_frame):
            if is_main_frame and local(url) and url.path()=='/desktop-uninstall':
                if uninstall_key and kind==QWebEnginePage.NavigationType.NavigationTypeLinkClicked:
                    QTimer.singleShot(0,confirm_removal)
                return False
            if is_main_frame and local(url) and url.path().startswith('/desktop-'):
                QTimer.singleShot(0,lambda:command(url))
                return False
            return local(url) or url.toString() == 'about:blank'

    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server = None
    thread = None
    try:
        if sys.platform == 'win32':
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((HOST, PORT))
        listener.listen()
        from .main import app
        server = uvicorn.Server(uvicorn.Config(
            guarded_app(app, token), host=HOST, port=PORT, access_log=False,
            proxy_headers=False, log_config=None, lifespan='on', timeout_graceful_shutdown=15,
        ))
        thread = threading.Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
        thread.start()
        deadline = time.monotonic() + 12
        while not server.started:
            if not thread.is_alive() or time.monotonic() >= deadline:
                raise RuntimeError('The local reader did not start.')
            time.sleep(.05)

        profile = QWebEngineProfile('VoxLeaf', qt_app)
        profile.downloadRequested.connect(save_download)
        profile.setPersistentStoragePath(str(data / 'browser-profile'))
        profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.NoCache)
        interceptor = LocalRequests(profile)
        profile.setUrlRequestInterceptor(interceptor)
        view = QWebEngineView()
        page = ReaderPage(profile, view)
        view.setPage(page)
        page.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)

        page.settings().setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
        previous_state = view.windowState()
        def fullscreen(request):
            nonlocal previous_state
            if request.toggleOn():
                if not local(page.url()):
                    request.reject()
                    return
                previous_state = view.windowState()
                request.accept()
                view.showFullScreen()
            else:
                request.accept()
                view.setWindowState(previous_state)
                view.show()
        page.fullScreenRequested.connect(fullscreen)
        def permission_requested(permission):
            if (local(permission.origin()) and
                    permission.permissionType() == QWebEnginePermission.PermissionType.MediaAudioCapture and
                    QMessageBox.question(view, 'VoxLeaf microphone',
                                         'Allow microphone access for local voice commands?') == QMessageBox.StandardButton.Yes):
                permission.grant()
            else:
                permission.deny()

        page.permissionRequested.connect(permission_requested)
        view.setWindowTitle('VoxLeaf Studio 1.4.4')
        view.setWindowIcon(icon)
        view.resize(1220, 820)
        view.setMinimumSize(640, 520)
        if not smoke_test:
            view.restoreGeometry(settings.value('geometry',QByteArray()))
            def activate():
                while instance.hasPendingConnections():
                    instance.nextPendingConnection().deleteLater()
                restore()
            instance.newConnection.connect(activate)
            if instance.hasPendingConnections():activate()
            try:
                from PySide6.QtMultimedia import QMediaDevices
                devices=QMediaDevices(qt_app)
                outputs={bytes(x.id()) for x in devices.audioOutputs()}
                def changed():
                    current={bytes(x.id()) for x in devices.audioOutputs()}
                    if outputs-current:page.runJavaScript("window.dispatchEvent(new Event('voxleaf-output-removed'))")
                    outputs.clear()
                    outputs.update(current)
                devices.audioOutputsChanged.connect(changed)
            except ImportError:
                logging.warning("Audio output monitoring unavailable")
            def save_geometry():
                if not view.isFullScreen() and not view.windowFlags() & Qt.WindowStaysOnTopHint:
                    settings.setValue('geometry',view.saveGeometry())
                    settings.sync()
            qt_app.aboutToQuit.connect(save_geometry)

        edition_test = ("document.documentElement.dataset.studioReady==='1.4.4' && "
                        "Boolean(document.querySelector('#studio-library-tools .studio-version')) && "
                        "typeof Discover.open==='function' && typeof Ease.tick==='function' && typeof Studio.tools==='function' && Boolean(document.querySelector('#audio-element'))")
        if smoke_test:
            def check_page(success):
                if not success:
                    qt_app.exit(1)
                    return
                page.runJavaScript(
                    edition_test,
                    0, lambda loaded: qt_app.exit(0 if loaded else 1),
                )

            view.loadFinished.connect(check_page)
            QTimer.singleShot(20000, lambda: qt_app.exit(1))

        else:
            def verify_release(success):
                if not local(view.url()) or view.url().path().startswith('/desktop-'):
                    return
                def checked(ready):
                    if not ready:
                        logging.error('Studio 1.4.4 interface failed its startup check')
                        QMessageBox.warning(view,'VoxLeaf Studio 1.4.4',
                            'Studio controls failed to load. Close all VoxLeaf windows and reopen VoxLeaf-Studio-1.4.4.exe. Your library is unchanged.')
                if success:
                    page.runJavaScript(edition_test,0,checked)
            view.loadFinished.connect(verify_release)
        view.load(QUrl(f'http://{HOST}:{PORT}/?studio=1.4.4'))
        if '--minimized' in sys.argv and not smoke_test:
            view.showMinimized()
        else:view.show()
        from .presence import Presence
        import json
        presence = Presence()
        from .bridge import address
        try:
            lan_address = address()
        except (ValueError, OSError):
            lan_address = 'Check your Wi-Fi settings' 
        monitor = QTimer(view)
        last_reply = time.monotonic()

        def poll_activity():
            nonlocal last_reply
            if not local(page.url()) or time.monotonic()-last_reply > 8:
                presence.close()
            if local(page.url()):
                script = 'window.voxleafPresence?.(' + json.dumps(presence.status) + ',' + json.dumps(lan_address) + ')'
                page.runJavaScript(script, 0, received)

        def received(data):
            nonlocal last_reply
            if not monitor.isActive():
                return
            last_reply = time.monotonic()
            try:
                presence.update(data if local(page.url()) else None)
            except Exception:
                presence.close()
                presence.status = 'Could not connect to Discord'

        monitor.timeout.connect(poll_activity)
        monitor.start(1200)
        result = qt_app.exec()
        monitor.stop()
        presence.close()
        view.close()
        from shiboken6 import delete
        delete(view)  # Release the page while its WebEngine profile still exists.
        return result
    except Exception as error:
        logging.exception('VoxLeaf desktop could not start')
        message = f'{error}\n\nClose any other running VoxLeaf window and try again.\nLog: {data / "desktop.log"}'
        if smoke_test:
            print(message, file=sys.stderr)
        else:
            QMessageBox.critical(None, 'VoxLeaf could not start', message)
        return 1
    finally:
        if server is not None:
            server.should_exit = True
        if thread is not None:
            thread.join(timeout=18)
        listener.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path,
                        default=Path(os.environ['VOXLEAF_DATA_DIR']) if os.environ.get('VOXLEAF_DATA_DIR') else data_directory())
    parser.add_argument('--print-data-dir', action='store_true')
    parser.add_argument('--minimized',action='store_true')
    parser.add_argument('--smoke-test', action='store_true', help=argparse.SUPPRESS)
    options = parser.parse_args()
    data = options.data_dir.expanduser().resolve()
    if options.print_data_dir:
        print(data)
        return 0
    data.mkdir(parents=True, exist_ok=True, mode=0o700)
    configure(data)
    logging.basicConfig(filename=data / 'desktop.log', level=logging.INFO, encoding='utf-8')
    try:
        return run_window(data, options.smoke_test)
    except ImportError:
        logging.exception('Desktop dependencies are missing')
        print(f'Desktop dependencies are missing. Rerun the desktop setup. Log: {data / "desktop.log"}',
              file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
