import sys
if not (3, 10) <= sys.version_info[:2] < (3, 14):
    print('VoxLeaf needs Python 3.10–3.13; install Python 3.12 and recreate .venv. Your books and .env are separate and must be kept.')
    sys.exit(1)
