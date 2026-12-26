"""Local visual steps for explicit goals. Re-locate each label on the current frame."""
import asyncio, re, threading, hashlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import controle as win
from PIL import Image

pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='Leitura local')
_cache=threading.local()
@dataclass(frozen=True)
class Step:
    kind:str
    label:str
    text:str=''

def clean(s):
    return s.strip().strip('"“”«»‘’').strip()

def norm(s):
    return ' '.join(win.fold(clean(s)).strip(' :.?!…').split())

def steps(goal):
    # Only accept a fully parsed instruction. Leave open-ended requests to Terra.
    pieces=re.split(r'(?:\s*(?:,|;|\.)\s*|\s+e\s+|\s+)(?:e\s+)?(?:depois\s+|em seguida\s+)?(?=(?:clique|clicar|aponte|posicione|leve|passe|arraste|mova|preencha|preencher|digite|escreva|pressione|aperte|role|confira|verifique|aguarde)\b)',goal.strip().rstrip('.'),flags=re.I)
    if not 1<=len(pieces)<=8:return []
    result=[]
    for item in pieces:
        part=item.strip().strip(',;. ')
        m=re.fullmatch(r'(?:aponte|(?:posicione|leve|passe|mova) (?:o )?(?:mouse|ponteiro|cursor))\s+(?:(?:para|at[eé]|sobre|em|no|na)\s+)?(?:(?:o|a)\s+)?(?:bot[aã]o\s+|aba\s+)?(.+)',part,re.I)
        if m:
            dest=clean(m[1])
            if re.search(r'\b(onde|qual|que|para|como|opcao|item|mais|menos|cor|fundo|icone)\b',norm(dest)) or len(dest.split())>6:return []
            result.append(Step('move',dest));continue
        m=re.fullmatch(r'arraste (?:de )?(.+?) (?:at[eé]|para) (.+)',part,re.I)
        if m:
            if re.search(r'\d+\s*,\s*\d+',part):return []
            result.append(Step('drag',clean(m[1]),clean(m[2])));continue
        m=re.fullmatch(r'(?:clique|clicar)\s+(?:(?:no|na|em|o|a)\s+)?(?:bot[aã]o\s+|aba\s+|opç[aã]o\s+)?(.+)',part,re.I)
        if m:
            if re.search(r'^(?:duplo|direito|duas vezes|\d+\s*,)',m[1],re.I):return []
            result.append(Step('click',clean(m[1])));continue
        m=re.fullmatch(r'(?:preencha|preencher)\s+(?:o\s+)?(?:campo\s+)?(.+?)\s+com\s+(.+)',part,re.I)
        if m:
            result.append(Step('field',clean(m[1]),clean(m[2])));continue
        m=re.fullmatch(r'(?:digite|escreva)\s+(.+?)\s+no campo\s+(.+)',part,re.I)
        if m:
            result.append(Step('field',clean(m[2]),clean(m[1])));continue
        m=re.fullmatch(r'(?:confira|verifique|aguarde)\s+(?:se\s+)?(?:(?:apareceu|aparece|aparecer|mostra|o texto|a mensagem)\s+)?(.+)',part,re.I)
        if m:
            result.append(Step('check',clean(m[1])));continue
        try:a=win.parse(part)
        except ValueError:return []
        if a and a.kind in ('scroll','key','type'):
            if a.kind=='type' and re.search(r'\s(?:e|depois|então|em seguida)\s',a.value,re.I):return []
            result.append(Step(a.kind,a.kind,clean(a.value)))
        else:return []
    return result

def model_steps(obj,goal):
    if set(obj)!={'action','steps'} or not isinstance(obj['steps'],list) or not 2<=len(obj['steps'])<=6:
        raise win.ControlError('Plano visual inválido.')
    plan=[]
    for node in obj['steps']:
        if not isinstance(node,dict):raise win.ControlError('Passo inválido.')
        if set(node) == {"type"}:
            text = node["type"]
            if not isinstance(text, str) or not text.strip() or text not in goal:
                raise win.ControlError("O texto precisa constar no pedido.")
            plan.append(Step("type", "type", text))
            continue
        if node == {"key": "ctrl+a"}:
            if (not re.search(r"\b(?:(?:ctrl|control)\s*\+\s*a|selecion\w* tudo)\b", norm(goal))
                    or re.search(r"\b(nao|nunca|exceto|evite|sem)\b", norm(goal))):
                raise win.ControlError("A seleção de todo o texto precisa constar no pedido.")
            plan.append(Step("key", "key", "ctrl+a"))
            continue
        if set(node)=={'scroll'} and type(node['scroll']) is int and 0<abs(node['scroll'])<=8:
            plan.append(Step('scroll','scroll',str(node['scroll'])));continue
        if set(node)=={'key'} and isinstance(node['key'],str) and node['key'].lower() in ('tab','shift+tab','cima','baixo','esquerda','direita','home','end','pagedown','pageup'):
            plan.append(Step('key','key',node['key'].lower()));continue
        kind=next((k for k in ('click','field','check','move','drag') if k in node),None)
        if not kind or set(node)!=({kind,'text'} if kind=='field' else {kind,'to'} if kind=='drag' else {kind}):
            raise win.ControlError('Passo visual desconhecido.')
        if not all(isinstance(v,str) and 0<len(v.strip())<=120 and v.isprintable() for v in node.values()):
            raise win.ControlError('Rótulo inválido.')
        if kind=='field' and node['text'] not in goal:
            raise win.ControlError('O texto precisa constar no pedido.')
        if kind=='drag' and (not re.search(r'\b(arrast\w*|drag|mov[ae]\w*)\b',norm(goal)) or any(norm(node[k]) not in norm(goal) for k in ('drag','to'))):
            raise win.ControlError('Indique a origem e o destino no pedido.')
        plan.append(Step(kind,node[kind],node.get('text',node.get('to',''))))
    # A batch with direct typing is confined to one editor.
    if any(s.kind == "type" or (s.kind == "key" and s.text == "ctrl+a") for s in plan):
        for i, step in enumerate(plan):
            if step.kind == "type" or (step.kind == "check" and i == len(plan)-1):
                continue
            if step.kind == "key" and step.text == "ctrl+a" and i+1 < len(plan) and plan[i+1].kind == "type":
                continue
            raise win.ControlError("Separe a edição das outras ações.")
    return plan

def validate(plan,danger,restricted):
    for step in plan:
        label=norm(step.label+(' '+step.text if step.kind=='drag' else ''))
        if (not label or len(label)>100 or not step.label.isprintable() or danger.search(label)
                or restricted.search(label) or re.search(r'\b(enviar|entrar|instalar|confirmar|send|sign in|log in|login|autorizar|remover|remove|apagar|executar|aceitar|permitir|comprar|buy|install|save|salvar|ok|continuar|aceito|transferir|assinar|desligar|reiniciar|fechar|sair)\b',label)):
            raise win.ControlError('Etapa sensível ou ambígua. Continue manualmente.')
        if step.kind in ('type','field') and (not step.text or not step.text.isprintable() or len(step.text)>500
                or re.search(r'(?i)(?:javascript:|powershell|cmd\.exe|file://|data:|[<>]|^[@=]|https?://\S+@)',step.text)):
            raise win.ControlError('O modo rápido só aceita texto comum.')
        if step.kind=='key' and step.text not in ('tab','shift+tab','cima','baixo','esquerda','direita','home','end','pagedown','pageup','ctrl+f','ctrl+a'):
            return []
        if step.kind=='scroll' and not 1<=abs(int(step.text))<=8:return []
    return plan

def read(im):
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.graphics.imaging import BitmapPixelFormat,SoftwareBitmap
    from winrt.windows.storage.streams import Buffer
    if not getattr(_cache,'engine',None):
        _cache.engine=OcrEngine.try_create_from_user_profile_languages()
        _cache.loop=asyncio.new_event_loop()
    async def scan():
        data=im.convert('L').tobytes()
        buf=Buffer(len(data));buf.length=len(data)
        memoryview(buf)[:]=data
        bitmap=SoftwareBitmap(BitmapPixelFormat.GRAY8,im.width,im.height)
        try:
            bitmap.copy_from_buffer(buf)
            result=await _cache.engine.recognize_async(bitmap)
            lines=[]
            for line in result.lines:
                words=[w.bounding_rect for w in line.words]
                if not words:continue
                bounds=(min(r.x for r in words),min(r.y for r in words),max(r.x+r.width for r in words),max(r.y+r.height for r in words))
                lines.append((norm(line.text),tuple(map(round,bounds))))
            return lines
        finally:bitmap.close()
    return _cache.loop.run_until_complete(scan())

def find(lines,label):
    matches=[box for text,box in lines if text==norm(label)]
    return matches[0] if len(matches)==1 else None

def field(im,rect):
    # A blank light rectangle with a visible top and bottom directly below the label.
    l,t,r,b=rect
    x=min(im.width-1,l+max(24,(r-l)//2))
    g=im.convert('L');px=g.load()
    if x+36>=im.width:return None
    for top in range(b+1,min(g.height-20,b+36)):
        level=px[x,top]
        if level<228 or level-px[x,top-1]<20:continue
        if any(abs(px[j,top+5]-level)>7 or abs(px[j,top-1]-level)<10 for j in (x-12,x,x+32)):continue
        for bottom in range(top+17,min(top+82,g.height)):
            if level-px[x,bottom]<10:continue
            if any(abs(px[j,bottom]-level)<8 for j in (x-12,x+12,x+32)):break
            a,z=g.crop((x-12,top+3,x+32,bottom-2)).getextrema()
            if z-a<=8:return x,(top+bottom)//2
            break
    return None

def matches_value(im,lines,rect,expected):
    if not rect:return False
    target=norm(expected)
    for text,(x,y,r,b) in lines:
        if not (rect[3]<y<rect[3]+90 and abs(x-rect[0])<60):continue
        if text==target:return True
        if text not in {target+c for c in ('l','i','|','1','!')}:continue
        # A blinking caret extends far above and below the glyphs. Re-read
        # the field without that column, and require an exact OCR match.
        gray=im.convert('L')
        for col in range(min(r+2,im.width-1),max(x,r-5),-1):
            top=gray.crop((col,y,col+1,b))
            if b-y<15 or top.getextrema()[1]>110:continue
            left=col
            while left>col-3 and gray.getpixel((left-1,y))<110:left-=1
            if left<=x or col-left>=3:continue
            region=gray.crop((max(0,x-4),max(0,y-3),left,b+3))
            padded=Image.new('L',(region.width+24,region.height+16),255)
            padded.paste(region,(12,8))
            return find(read(padded),target) is not None
    return False

class FrameReader:
    """One task, one OCR worker. Retain just a digest and the last labels."""
    def __init__(self):
        self.last=None
        self.hits=0
    def __call__(self,im):
        key=(im.size,im.mode,hashlib.sha256(im.tobytes()).digest())
        if self.last and self.last[0]==key:
            self.hits+=1
            return self.last[1]
        lines=tuple(read(im))
        self.last=(key,lines)
        return lines

def locate(im,step,reader=None):
    lines=(reader or read)(im)
    rect=find(lines,step.label)
    if step.kind=='filled':
        return True if matches_value(im,lines,rect,step.text) else None
    if not rect:return None
    if step.kind=='check':return True
    if step.kind=='drag':
        other=find(lines,step.text)
        if not other or other==rect:return None
        return tuple(n for l,t,r,b in (rect,other) for n in ((l+r)//2,(t+b)//2))
    if step.kind in ('field','write'):return field(im,rect)
    l,t,r,b=rect
    return ((l+r)//2,(t+b)//2)


def warmup():
    # Initialize Windows OCR on a blank image before the first task.
    pool.submit(read,Image.new('L',(96,48),255))
