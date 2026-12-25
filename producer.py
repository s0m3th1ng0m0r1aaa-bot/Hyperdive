"""Send explicit PNG/JPEG files over an anonymous pipe to the local mock only."""
import argparse, struct, subprocess, sys, time
from pathlib import Path
from bridge import MAX_BYTES

def push(stream, data):
    if not 0<len(data)<=MAX_BYTES:raise ValueError('tamanho inválido')
    stream.write(struct.pack('>I',len(data)))
    stream.write(data)
    stream.flush()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('files',nargs='+',type=Path)
    args=parser.parse_args()
    with subprocess.Popen([sys.executable,str(Path(__file__).with_name('bridge.py')),'--stdin'],
                          stdin=subprocess.PIPE) as worker:
        for i,path in enumerate(args.files):
            if i:time.sleep(1)
            with path.open('rb') as src:push(worker.stdin,src.read(MAX_BYTES+1))
        worker.stdin.close()
        return worker.wait()

if __name__=='__main__':sys.exit(main())

