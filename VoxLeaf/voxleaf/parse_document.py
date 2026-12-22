"""Resource-bounded parser subprocess. stdout is extracted JSON or a cover JPEG."""
import json
import sys,os
from dataclasses import asdict
try:
    import resource
    resource.setrlimit(resource.RLIMIT_CPU,(20,20))
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
except ImportError:
    pass  # Windows relies on wall-clock timeout and upload/archive limits.
from .processing import cover_thumbnail, extract, validate_file_bytes
try:
    limit=128 if os.environ.get('APP_ENV')=='desktop' else 21
    raw=sys.stdin.buffer.read(limit*1024*1024+1)
    if len(raw)>limit*1024*1024:sys.exit(2)
    validate_file_bytes(sys.argv[1],raw)
    if sys.argv[2].startswith('--image=') and sys.argv[1] in ('.cbz','.cbr'):
        from .processing import comic
        sys.stdout.buffer.write(comic(raw,sys.argv[1],int(sys.argv[2][8:])))
    elif sys.argv[2] == '--cover':
        thumbnail = cover_thumbnail(raw, sys.argv[1])
        if thumbnail is None:
            sys.exit(3)
        sys.stdout.buffer.write(thumbnail)
    else:
        result=extract(raw,sys.argv[1],sys.argv[2])
        print(json.dumps(asdict(result)))
except Exception:
    sys.exit(2)
