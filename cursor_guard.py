"""Own cursor visibility until the parent closes its pipe, exits, or times out."""
import ctypes as c
import sys,time,threading,os

def run():
    # Loading the helper never changes the pointer before the session starts.
    if '--prepare' in sys.argv and os.read(0,1)!=b'1':return 0
    end=threading.Event()
    def watch():
        try:os.read(0,1)
        finally:end.set()
    threading.Thread(target=watch,daemon=True).start()
    mag=c.WinDLL('Magnification.dll',use_last_error=True)
    if not mag.MagInitialize():return 1
    ok=False
    try:
        if end.is_set() or not mag.MagShowSystemCursor(False):return 1
        os.write(1,b'1')
        end.wait(305)
    finally:
        for _ in range(4):
            if mag.MagShowSystemCursor(True):
                ok=True
                break
            time.sleep(.01)
        mag.MagUninitialize()
    return 0 if ok else 2

if __name__=='__main__':sys.exit(run())

