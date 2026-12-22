# VoxLeaf Desktop

Start with START-DESKTOP.txt. Each installation runs independently. Qt opens the
existing reader in a desktop window and starts its Python backend automatically.
The backend binds only to 127.0.0.1:18764. Each launch generates an access token
and the embedded browser attaches it to loopback requests. The token is not put
in page JavaScript, the URL, or logs. The backend rejects requests without it.
Desktop mode disables metered cloud speech and Google sign-in.

Library files are private to the operating system profile that owns the data
directory. VoxLeaf guest and account sessions stay local to the installation.
Keep using the same guest or account to return to the same library. Sign out
only if you intend to switch profiles.

## Storage and existing libraries

- Windows uses %LOCALAPPDATA%\VoxLeaf.
- Linux uses ~/.local/share/VoxLeaf unless XDG_DATA_HOME is set.
- Back up the directory while VoxLeaf is closed. Keep backups private.
- To reuse an existing library on the same computer, close the old web server,
  back up its data directory, then launch desktop with its original absolute
  directory via --data-dir or the VOXLEAF_DATA_DIR environment variable.
  Use the original directory because old file references can be absolute.
  Sign into your existing local account to see its library. A guest session
  from your old browser cannot automatically transfer into the desktop profile.
- When installing to a custom directory, set VOXLEAF_DATA_DIR before running
  setup so the installer and app use the same model directory.

## Troubleshooting

On Windows, rerun the installer from an open PowerShell window if setup
fails. Use Install-VoxLeaf.ps1 with -SkipAI only when you intend to install
the models later. On Linux, sh install-voxleaf.sh --skip-ai has the same effect.
Browser voices in the embedded Qt window depend on the host speech system.
Kokoro is the supported default for offline audiobook use.

If the desktop app says the reader could not start, close other VoxLeaf
windows, then check desktop.log in the data folder. To see startup errors
directly, run the following from the extracted folder:

Windows:
    .\.venv\Scripts\python.exe -m voxleaf.desktop

Linux:
    sh start-desktop.sh

Microphone recording requires OS and in-app permissions. Qt asks for microphone
access only when the local reader requests it. Real desktop microphone recording
and playback through physical devices have not been tested in this workspace.

To remove shortcuts, delete VoxLeaf from your Windows Programs folder or remove
voxleaf.desktop from the Linux applications directory. Remove the extracted
program separately. Keep your data directory if you plan to reinstall.

## Verification

- Test suite: python -m pytest -q
- Linux desktop smoke test on Debian 13 x86-64:
  QT_QPA_PLATFORM=offscreen python -m voxleaf.desktop --data-dir /tmp/voxleaf-desktop-test --smoke-test
- Real inference integration test:
  LOCAL_SPEECH_MODEL_DIR=/path/to/models python scripts/verify-real-ai.py
- The Linux smoke test checks the real Qt WebEngine window can load the guarded
  reader. It does not check visible rendering, speakers or microphones.
- The inference integration exercises actual Kokoro and Whisper using the shared
  backend. Windows execution requires a separate test machine.
