"""Windows desktop panel for selecting a single frame and using the ChatGPT plan."""
import tkinter as tk
from tkinter import filedialog
from pathlib import Path
import threading
from queue import Queue,Empty
from bridge import prepare,MAX_BYTES
from PIL import Image,ImageTk
from mock_server import synthetic
from diagnostic_input import watch
from chatgpt_plan import ChatGPTPlan,PlanError,connected,sign_in

BG='#eff3f7'
INK='#122b42'
DIM='#486078'
TEAL='#006b5b'
WHITE='#ffffff'
FONT='Segoe UI'

class Panel:
    def __init__(self,root):
        self.root=root
        self.jobs=Queue()
        self.busy=False
        self.online=False
        self.frame=None
        root.title('Skydive  •  Ponte ChatGPT')
        root.geometry('900x620')
        root.minsize(800,560)
        root.configure(bg=BG)
        head=tk.Frame(root,bg=INK)
        head.pack(fill='x')
        self.label(head,'Skydive   /   ChatGPT',18,WHITE,True).pack(side='left',padx=24,pady=17)
        self.auth=self.button(head,'Entrar com ChatGPT',self.login,WHITE,INK)
        self.auth.pack(side='right',padx=(12,22))
        self.state=self.label(head,'Verificando conta…',10,'#adf4df',True)
        self.state.pack(side='right')
        body=tk.Frame(root,bg=BG)
        body.pack(fill='both',expand=True,padx=22,pady=(18,12))
        body.grid_columnconfigure(0,weight=1,uniform='panels')
        body.grid_columnconfigure(1,weight=1,uniform='panels')
        body.grid_rowconfigure(0,weight=1)
        left=tk.Frame(body,bg=WHITE,padx=18,pady=16)
        right=tk.Frame(body,bg=WHITE,padx=18,pady=16)
        left.grid(row=0,column=0,sticky='nsew',padx=(0,7))
        right.grid(row=0,column=1,sticky='nsew',padx=(7,0))
        self.label(left,'Prévia do quadro',14,INK,True).pack(anchor='w')
        self.origin=self.label(left,'',10,DIM)
        self.origin.pack(anchor='w',pady=(3,12))
        row=tk.Frame(left,bg=WHITE)
        row.pack(side='bottom',fill='x',pady=(12,0))
        self.choose=self.button(row,'Abrir imagem',self.file)
        self.choose.pack(side='left',fill='x',expand=True,padx=(0,4))
        self.folder=self.button(row,'Pasta .frames',self.directory)
        self.folder.pack(side='left',fill='x',expand=True,padx=(4,0))
        self.preview=tk.Canvas(left,bg='#e9eff5',bd=0,highlightthickness=0,width=280,height=170)
        self.preview.pack(fill='both',expand=True)
        self.preview.bind('<Configure>',lambda _:self.draw())
        self.label(right,'Resposta do ChatGPT',14,INK,True).pack(anchor='w')
        self.label(right,'Pelo Codex, com a conta conectada neste PC',10,DIM).pack(anchor='w',pady=(3,12))
        self.send=self.button(right,'Analisar com meu plano',self.analyze,TEAL,WHITE)
        self.send.pack(side='bottom',fill='x',pady=(12,0))
        self.result=tk.Text(right,wrap='word',width=28,height=6,relief='flat',bg=WHITE,
            fg=INK,font=(FONT,12),spacing3=6,padx=0,pady=6,highlightthickness=0)
        self.result.pack(fill='both',expand=True)
        self.info=self.label(root,'',10,TEAL,True)
        self.info.pack(anchor='w',padx=24)
        self.label(root,'Somente o quadro da prévia será enviado ao clicar em Analisar. Cada análise usa a cota do Codex.',
                   10,DIM).pack(anchor='w',padx=24,pady=(4,17))
        self.set_preview((prepare(synthetic(),None),'Imagem de teste'))
        self.root.after(80,self.poll)
        self.check()

    def label(self,parent,value,size,fg,bold=False):
        return tk.Label(parent,text=value,bg=parent['bg'],fg=fg,anchor='w',
                        font=(FONT,size,'bold' if bold else 'normal'))

    def button(self,parent,name,cmd,bg='#e2ebf3',fg=INK):
        return tk.Button(parent,text=name,command=cmd,bd=0,bg=bg,fg=fg,
            activebackground='#c6e9e3',activeforeground=INK,padx=10,pady=10,
            font=(FONT,10,'bold'),cursor='hand2',disabledforeground='#7793a2')

    def show(self,s):
        self.result.config(state='normal')
        self.result.delete('1.0','end')
        self.result.insert('1.0',s)
        self.result.config(state='disabled')

    def set_preview(self,pair):
        self.frame,name=pair
        self.origin.config(text=f'{name}   ·   {self.frame.width} × {self.frame.height}')
        self.show('Confira a prévia e clique em Analisar com meu plano para receber a descrição.')
        self.draw()

    def draw(self):
        if self.frame is None:return
        w,h=self.preview.winfo_width(),self.preview.winfo_height()
        if min(w,h)<20:return
        small=self.frame.copy()
        small.thumbnail((w-16,h-16),Image.Resampling.LANCZOS)
        self.photo=ImageTk.PhotoImage(small)
        self.preview.delete('all')
        self.preview.create_image(w//2,h//2,image=self.photo)

    def controls(self):
        for btn in (self.auth,self.choose,self.folder):
            btn.config(state='disabled' if self.busy else 'normal')
        self.send.config(state='normal' if self.online and not self.busy else 'disabled')

    def run(self,kind,message,fn):
        if self.busy:return
        self.busy=True
        self.controls()
        self.info.config(text=message,fg=TEAL)
        def task():
            try:self.jobs.put((kind,fn(),None))
            except PlanError as e:self.jobs.put((kind,None,str(e)))
            except Exception:self.jobs.put((kind,None,'Não consegui ler o quadro. Confira o arquivo ou a pasta selecionada.'))
        threading.Thread(target=task,daemon=False).start()

    def poll(self):
        try:kind,value,error=self.jobs.get_nowait()
        except Empty:pass
        else:
            self.busy=False
            if kind=='auth':
                self.online=bool(value)
                self.state.config(text='●  ChatGPT conectado' if value else 'Conta desconectada')
                self.auth.config(text='Verificar conta' if value else 'Entrar com ChatGPT')
                msg='Conexão verificada.' if value else 'Entre com o ChatGPT pelo navegador.'
            elif kind=='preview':
                if not error:self.set_preview(value)
                msg='Prévia carregada localmente.'
            else:
                self.show(error or value)
                msg='Análise concluída.'
            self.info.config(text=error or msg,fg='#a23832' if error else TEAL)
            self.controls()
        self.root.after(80,self.poll)

    def check(self):self.run('auth','Verificando a sessão do Codex…',connected)

    def login(self):
        if self.online:self.check()
        else:self.run('auth','Conclua o login do ChatGPT no navegador.',sign_in)

    def file(self):
        path=filedialog.askopenfilename(title='Selecionar imagem',filetypes=[('Imagens','*.png *.jpeg *.jpg')])
        if not path:return
        def load():
            with Path(path).open('rb') as f:raw=f.read(MAX_BYTES+1)
            return prepare(raw,None),'Imagem selecionada'
        self.run('preview','Preparando imagem…',load)

    def directory(self):
        path=filedialog.askdirectory(title='Selecione uma pasta .frames para carregar o quadro mais recente')
        if not path:return
        self.run('preview','Lendo o último quadro completo…',
                 lambda:(prepare(next(watch(path)),None),'Último quadro da pasta'))

    def analyze(self):
        if self.busy or not self.online or self.frame is None:return
        frozen=self.frame.copy()
        def ask():
            chunks=[]
            ChatGPTPlan().send(frozen,chunks.append)
            return ''.join(chunks)
        self.show('Analisando o quadro selecionado…')
        self.run('answer','Aguardando o ChatGPT…',ask)

if __name__=='__main__':
    root=tk.Tk()
    app=Panel(root)
    root.mainloop()

