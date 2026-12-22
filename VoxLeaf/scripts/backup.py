"""Run with web container STOPPED to preserve a consistent DB + file snapshot.
Models are reproducible and excluded. Output contains private data: encrypt offsite.
"""
import argparse
import sqlite3
import tarfile
import tempfile
from pathlib import Path
parser=argparse.ArgumentParser()
parser.add_argument('data',type=Path)
parser.add_argument('output',type=Path)
args=parser.parse_args()
source=args.data.resolve();output=args.output.resolve()
if source in output.parents:raise SystemExit('Backup must be outside the data directory.')
if output.exists():raise SystemExit('Refusing to overwrite existing backup.')
with tempfile.TemporaryDirectory() as temp:
    snapshot=Path(temp)/'voxleaf.db'
    with sqlite3.connect(source/'voxleaf.db') as db,sqlite3.connect(snapshot) as backup:
        db.backup(backup)
    with tarfile.open(output,'x:gz') as archive:
        archive.add(snapshot,arcname='voxleaf.db')
        for folder in ('uploads','audio'):
            if (source/folder).exists():archive.add(source/folder,arcname=folder)
output.chmod(0o600)
print(output)
