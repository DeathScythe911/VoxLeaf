import os, pathlib, zipfile, subprocess
root=pathlib.Path(__file__).resolve().parent
os.chdir(root)
app=root.parent/'VoxLeaf'
with zipfile.ZipFile('payload.zip','w',zipfile.ZIP_DEFLATED) as z:
    for pattern in ['static/*','voxleaf/*.py','scripts/download-local-models.py','scripts/model-checksums.json','windows.lock']:
        for f in app.glob(pattern):
            z.write(f,f.relative_to(app))
    with zipfile.ZipFile(next(root.glob('uv-*-win_amd64.whl'))) as wheel:
        for name in wheel.namelist():
            if name.endswith('/uv.exe') or '/licenses/' in name:
                z.writestr(name.split('/')[-1],wheel.read(name))
subprocess.run(['rsrc','-arch','amd64','-ico',str(app/'static/VoxLeaf.ico'),'-o','icon.syso'],check=True)
subprocess.run(['go','build','-trimpath','-ldflags=-s -w -H=windowsgui','-o','../VoxLeaf-Studio-1.4.2.exe','.'],check=True,env=dict(os.environ,GOOS='windows',GOARCH='amd64',GO111MODULE='off',CGO_ENABLED='0'))
