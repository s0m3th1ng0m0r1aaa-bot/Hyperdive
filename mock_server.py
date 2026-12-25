"""Loopback-only test double. No images, prompt text or headers are logged."""
import base64, io, json, threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from PIL import Image, ImageDraw

def synthetic(offset=0,size=(320,180)):
    im=Image.new('RGB',size,'#112943')
    ImageDraw.Draw(im).rectangle((30+offset,40,95+offset,80),fill='orange')
    data=io.BytesIO()
    im.save(data,'PNG')
    return data.getvalue()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        try:
            if self.path!='/v1/responses' or 'Authorization' in self.headers:raise ValueError
            n=int(self.headers['Content-Length'])
            if not 0<n<8*1024*1024:raise ValueError
            payload=json.loads(self.rfile.read(n))
            a,b=payload['input'][0]['content']
            if (payload['stream'] is not True or payload['store'] is not False or
                payload['input'][0]['role']!='user' or a['type']!='input_text' or
                b['type']!='input_image' or not b['image_url'].startswith('data:image/jpeg;base64,')):raise ValueError
            raw=base64.b64decode(b['image_url'].split(',',1)[1],validate=True)
            with Image.open(io.BytesIO(raw),formats=['JPEG']) as im:
                im.load()
                self.server.trace.append(dict(source='synthetic-test' if self.server.testing else 'local',
                    route=self.path,bytes_jpeg=len(raw),size=im.size,authorization=False,mode=self.server.mode))
        except Exception:
            self.send_error(400)
            return
        self.server.entered.set()
        self.server.release.wait(3)
        if self.server.mode=='429':
            self.send_error(429)
            return
        self.send_response(200)
        self.send_header('Content-Type','text/event-stream')
        self.end_headers()
        kinds=[dict(type='response.created'),dict(type='response.output_text.delta',delta='Quadro '),
               dict(type='response.output_text.delta',delta='recebido')]
        if self.server.mode!='eof':kinds.append(dict(type=self.server.mode))
        for event in kinds:
            msg=('event: '+event['type']+'\r\ndata: '+json.dumps(event)+'\r\n\r\n').encode()
            try:
                self.wfile.write(msg[:9])
                self.wfile.flush()
                self.wfile.write(msg[9:])
                self.wfile.flush()
            except OSError:break

@contextmanager
def mock(mode='response.completed',hold=False,testing=False):
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as srv:
        srv.mode,srv.trace,srv.testing=mode,[],testing
        srv.entered,srv.release=threading.Event(),threading.Event()
        if not hold:srv.release.set()
        t=threading.Thread(target=srv.serve_forever,args=(0.03,),daemon=True)
        t.start()
        try:yield srv
        finally:
            srv.release.set()
            srv.shutdown()
            t.join()

