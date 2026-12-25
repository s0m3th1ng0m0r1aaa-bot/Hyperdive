"""Read only explicit local diagnostic directories. No discovery or changes to Skydive."""
import os, re, time, stat
from pathlib import Path
from bridge import MAX_BYTES

NAME=re.compile(r'frame-(\d+)-[^/\\]+\.(?:jpg|png)',re.I)
def latest(folder):
    result=None
    for p in folder.iterdir():
        match=NAME.fullmatch(p.name)
        if not match:continue
        try:info=p.lstat()
        except OSError:continue
        if not stat.S_ISREG(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400:continue
        if not 0<info.st_size<=MAX_BYTES:continue
        stamp=(info.st_mtime_ns,int(match[1]),p.name,info.st_size)
        if result is None or stamp>result:result=stamp
    return result

def watch(folder,seconds=0):
    """Yield latest stable snapshots only, no recursive lookups. Positive seconds starts at new files."""
    if not 0<=seconds<=3600:raise ValueError('intervalo inválido')
    if str(folder).startswith(('\\\\','//')):raise ValueError('use uma pasta local')
    folder=Path(folder).resolve(strict=True)
    if not folder.is_dir() or folder.suffix.lower()!='.frames':
        raise ValueError('Selecione uma pasta de diagnóstico *.frames')
    end=time.monotonic()+seconds
    seen=latest(folder) if seconds else None
    candidate=None
    while True:
        stamp=latest(folder)
        if stamp is not None and stamp==candidate and (seen is None or stamp>seen):
            p=folder/stamp[2]
            try:
                if p.resolve(strict=True).parent!=folder or p.is_symlink():raise ValueError('link inválido')
                with p.open('rb') as f:
                    raw=f.read(MAX_BYTES+1)
                    info=os.fstat(f.fileno())
                if len(raw)==stamp[3] and info.st_mtime_ns==stamp[0] and (
                    (raw.startswith(b'\xff\xd8') and raw.endswith(b'\xff\xd9')) or
                    (raw.startswith(b'\x89PNG\r\n\x1a\n') and raw.endswith(b'IEND\xaeB\x60\x82'))):
                    seen=stamp
                    yield raw
                    if not seconds:return
            except OSError:pass
        candidate=stamp
        if seconds and time.monotonic()>=end:return
        if not seconds and time.monotonic()>=end+1.5:raise ValueError('sem quadro estável')
        time.sleep(.08)

