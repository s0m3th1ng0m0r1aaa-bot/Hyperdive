import io, json, struct, time, unittest, threading
from pathlib import Path
from bridge import Bridge, Responses, read_frames, prepare, events, MAX_BYTES
from mock_server import mock,synthetic
trace=[]

class Cases(unittest.TestCase):
    def test_stream_roi_rate_latest(self):
        output=[];times=[]
        with mock(hold=True,testing=True) as s:
            class Timed(Responses):
                def send(self,frame,delta):
                    times.append(time.monotonic())
                    super().send(frame,delta)
            b=Bridge(Timed('mock',s.server_port),lambda *x:output.append(x),roi=(20,30,120,70),hz=4)
            try:
                b.submit(synthetic())
                self.assertTrue(s.entered.wait(3))
                b.submit(synthetic(9))
                b.submit(synthetic(15))
            finally:
                s.release.set()
                b.close()
            self.assertEqual((b.sent,b.replaced,b.failed),(2,1,0))
            self.assertGreaterEqual(times[1]-times[0],.235)
            self.assertEqual([i for i,e,_ in output if e=='completed'],[1,3])
            self.assertEqual(''.join(v for _,e,v in output if e=='delta'),'Quadro recebido'*2)
            self.assertEqual([r['size'] for r in s.trace],[(120,70)]*2)
            trace.append(dict(test='ROI and latest',requests=s.trace,interval_ms=round(1000*(times[1]-times[0])),replaced=b.replaced,events=output))

    def test_diff_outside_roi(self):
        with mock(hold=True,testing=True) as s:
            b=Bridge(Responses('mock',s.server_port),lambda *x:None,roi=(0,0,20,20),hz=5)
            try:
                b.submit(synthetic())
                self.assertTrue(s.entered.wait(3))
                b.submit(synthetic(20))
            finally:
                s.release.set()
                b.close()
            self.assertEqual((b.sent,b.skipped,b.failed),(1,1,0))
            trace.append(dict(test='diff',requests=s.trace,skipped=b.skipped))

    def test_errors_do_not_commit(self):
        for mode in ['eof','error','response.incomplete','response.failed','429']:
            with self.subTest(mode=mode),mock(mode,testing=True) as s:
                output=[]
                b=Bridge(Responses('mock',s.server_port),lambda *x:output.append(x))
                b.submit(synthetic())
                b.close()
                self.assertEqual((len(s.trace),b.sent,b.failed,b.last),(1,0,1,None))
                self.assertEqual(output[-1][1],'failed')
                trace.append(dict(test=mode,requests=s.trace,terminal=output[-1]))

    def test_timeout(self):
        with mock(hold=True,testing=True) as s:
            b=Bridge(Responses('mock',s.server_port,timeout=.2),lambda *x:None)
            b.submit(synthetic())
            b.close()
            self.assertEqual(b.failed,1)
            self.assertIsNone(b.last)
            trace.append(dict(test='timeout',requests=s.trace,failed=b.failed))

    def test_ipc(self):
        a=synthetic()
        framed=struct.pack('>I',len(a))+a
        self.assertEqual(list(read_frames(io.BytesIO(framed*2))),[a,a])
        for raw in [b'\0',b'\0'*4,struct.pack('>I',MAX_BYTES+1),framed[:-1]]:
            with self.assertRaises(ValueError):list(read_frames(io.BytesIO(raw)))

    def test_invalid_and_scaling(self):
        with self.assertRaises(ValueError):prepare(synthetic(),(300,150,22,60))
        with self.assertRaises(OSError):prepare(b'not a png',None)
        self.assertEqual(prepare(synthetic(size=(2560,1440)),None).size,(1280,720))
        with self.assertRaises(ValueError):Responses('mock')
        with self.assertRaises(ValueError):Bridge(None,None,hz=0)

    def test_process_pipe(self):
        import subprocess,sys
        raw=synthetic()
        args=[sys.executable,str(Path(__file__).with_name('bridge.py')),'--stdin','--roi','20','30','120','70']
        done=subprocess.run(args,input=struct.pack('>I',len(raw))+raw,capture_output=True,timeout=10,check=True)
        rows=[json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([x['event'] for x in rows[:-1]],['delta','delta','completed'])
        self.assertEqual(rows[-1],dict(completed=1,replaced=0,skipped=0,failed=0))
        trace.append(dict(test='subprocess IPC',length=len(raw),output=rows))

    def test_frames_folder(self):
        from diagnostic_input import watch
        import tempfile
        with tempfile.TemporaryDirectory(suffix='.frames') as folder:
            p=Path(folder)
            (p/'frame-1-before.png').write_bytes(synthetic())
            (p/'frame-2-now.png').write_bytes(synthetic(5))
            (p/'other.png').write_bytes(synthetic(15))
            self.assertEqual(list(watch(p)),[synthetic(5)])

    def test_new_frames_while_writing(self):
        from diagnostic_input import watch
        import tempfile
        from PIL import Image
        with tempfile.TemporaryDirectory(suffix='.frames') as folder:
            p=Path(folder)
            (p/'frame-1-old.png').write_bytes(synthetic())
            jpeg=io.BytesIO()
            Image.open(io.BytesIO(synthetic(20))).save(jpeg,'JPEG')
            data=jpeg.getvalue()
            def write():
                time.sleep(.2)
                f=p/'frame-2-example.jpg'
                f.write_bytes(data[:50])
                time.sleep(.25)
                f.write_bytes(data)
            t=threading.Thread(target=write)
            t.start()
            try:self.assertEqual(list(watch(p,1.3)),[data])
            finally:t.join()

    def test_frames_reject_remote(self):
        import subprocess,sys
        proc=subprocess.run([sys.executable,str(Path(__file__).with_name('bridge.py')),'--frames','a.frames','--openai','--model','unused'],capture_output=True,timeout=10)
        self.assertEqual(proc.returncode,2)
        self.assertIn(b'destinos locais',proc.stderr)

    def test_sse(self):
        event=b': ping\n\ndata: {"type":\ndata: "response.completed"}\n\n'
        self.assertEqual(list(events(io.BytesIO(event))),[dict(type='response.completed')])
        with self.assertRaises(ValueError):list(events(io.BytesIO(b'data: '+b'x'*65536)))

if __name__=='__main__':
    result=unittest.main(exit=False,verbosity=2)
    if not result.result.wasSuccessful():raise SystemExit(1)
    p=Path(__file__).resolve().parents[1]/'traces/local_loopback'
    p.mkdir(parents=True,exist_ok=True)
    (p/'synthetic.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in trace),encoding='utf8')

