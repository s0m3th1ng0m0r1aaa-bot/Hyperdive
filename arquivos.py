"""Local filename search. Only the chosen document is opened by Windows."""
from dataclasses import dataclass
from pathlib import Path
import os
import re
import subprocess
import winreg
from controle import fold, ControlError

HOME = Path.home()
KNOWN = {
    'documentos': ('Personal','Documents'), 'downloads': ('{374DE290-123F-4565-9164-39C4925E467B}','Downloads'),
    'area de trabalho': ('Desktop','Desktop'), 'imagens': ('My Pictures','Pictures'),
    'videos': ('My Video','Videos'), 'musicas': ('My Music','Music'),
}
ALIASES = {'desktop':'area de trabalho','documents':'documentos','pictures':'imagens',
           'music':'musicas','download':'downloads','meus documentos':'documentos'}
TYPES = {'pdf':'.pdf','planilha':'.xlsx','word':'.docx','texto':'.txt','excel':'.xlsx'}
DOCUMENTS = set(('.pdf .txt .rtf .doc .docx .ppt .pptx .xls .xlsx .csv .odt .ods .odp .md .png '
                 '.jpg .jpeg .bmp .webp .gif .heic .wav .mp3 .aac .flac .m4a .mp4 .mkv .webm .mov .avi').split())
SKIP = {'appdata','node_modules','__pycache__','$recycle.bin','system volume information',
        'windows','programdata','program files','program files (x86)'}
VERB = r'(?:procure|procurar|busque|buscar|pesquise|pesquisar|ache|achar|localize|localizar|encontre|encontrar|vasculhe|vasculhar|mostre|listar|liste)'
OPEN = r'(?:abra|abre|abrir|acesse|abrindo)'
ROOT = r'(?:area de trabalho|meus documentos|desktop|documentos|documents|downloads?|imagens|pictures|videos|musicas|music|meu pc|computador|pc|disco [a-z]|[a-z]:[\\/].*)'

def folder(label):
    key = fold(label).strip(' "“”')
    key = ALIASES.get(key,key)
    if key in KNOWN:
        name,default = KNOWN[key]
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as reg:
                return Path(os.path.expandvars(winreg.QueryValueEx(reg,name)[0]))
        except OSError:
            return HOME/default
    if re.fullmatch('disco [a-z]',key):
        return Path(key[-1]+':/')
    if key in ('pc','meu pc','computador'):
        return Path(HOME.anchor)
    if re.match(r'^[a-z]:[\\/]',key):
        return Path(label.strip(' "“”'))

@dataclass(frozen=True)
class Search:
    text: str
    root: Path | None
    kind: str
    open: bool
    newest: bool = False

def parse(text):
    raw=text.strip().rstrip('!.').strip()
    normalized=fold(raw)
    match=re.match(rf'^({VERB}(?: (?:e|para) {OPEN})?|{OPEN})\s+',normalized)
    if not match:return
    verb=match[1]
    opening=bool(re.search(rf'\b{OPEN}$',verb))
    searching=bool(re.match(VERB,verb))
    raw=raw[match.end():]
    if re.search(rf'\s+e\s+{OPEN}(?: (?:ele|ela|o arquivo|a pasta))?$',fold(raw)):
        raw=raw[:fold(raw).rfind(' e ')]
        opening=True
    prefix=re.match(r'^(?:(?:por |para mim |pra mim )?(?:o |os |a |as |um |uma |pelo |pela |meu |minha )?)',fold(raw))
    raw=raw[prefix.end():].strip()
    root=None
    location=re.match(rf'^(?:em |na |no |nos |nas |dentro (?:da |de |do )|)(?:pasta )?({ROOT}) (?:pelo |pela |por |o |a |um |uma )(.+)$',fold(raw))
    if location:
        root=folder(raw[location.start(1):location.end(1)])
        raw=raw[location.start(2):]
    scope=re.search(rf' (?:em|na|no|nos|nas|dentro da|dentro de) (?:pasta )?({ROOT})$',fold(raw))
    if scope:
        root=folder(raw[scope.start(1):])
        raw=raw[:scope.start()]
    latest=re.match(r'^(?:ultimo|ultima|mais recente|mais novo|mais nova)\s+',fold(raw))
    if latest:raw=raw[latest.end():]
    marker=re.match(r'^(arquivos?|pastas?|diretorio|documento|pdfs?|planilha|excel|word|texto)(?:\s+|$)',fold(raw))
    category=marker[1].rstrip('s') if marker else ''
    if marker:raw=raw[marker.end():]
    prefix=re.match(r'^(?:(?:com o nome|com nome|chamad[oa]s?|nomead[oa]s?|contendo|de nome|de|do|da|o|a)\s+)?',fold(raw))
    raw=raw[prefix.end():].strip(' "“”')
    recent=re.search(r'\b(?:mais recente|mais novo|mais nova|ultimo|ultima)\b',fold(raw))
    if recent:raw=(raw[:recent.start()]+raw[recent.end():]).strip()
    ext=TYPES.get(category)
    explicit=folder(raw)
    if explicit:
        return Search('',explicit,'direct',opening)
    if not (category or root or re.search(r'\.\w{1,8}$',raw) or (searching and re.search(r'\b(?:arquivo|pasta|pdf)\b',normalized))):
        return
    if not category and not root and re.search(r'\.(com|br|net|org|io|dev|ai|app|tv|gg|gov|edu|co|me)$',fold(raw)):
        return
    if not raw and not (ext or root or recent or latest):return
    kind='folder' if category in ('pasta','diretorio') else 'file' if category else 'any'
    if ext and not fold(raw).endswith(ext):raw+=ext
    return Search(raw,root,kind,opening,bool(recent or latest))

def search(request,cancel):
    if request.kind=='direct':
        return [request.root] if request.root.exists() else []
    roots=[request.root] if request.root else [folder(k) for k in KNOWN]+[HOME]
    needle=fold(request.text).strip()
    suffix=Path(needle).suffix
    if needle.startswith('.') and needle.count('.')==1:suffix=needle
    words=re.findall(r'[\w]+',needle[:-len(suffix)] if suffix else needle)
    matches=[]
    seen=set()
    for root in roots:
        stack=[root]
        while stack:
            current=stack.pop()
            if current in seen:continue
            seen.add(current)
            if cancel.is_set():return []
            try:
                with os.scandir(current) as entries:
                    for entry in entries:
                        if cancel.is_set():return []
                        if entry.name.startswith(('.','~$')):continue
                        try:
                            isdir=entry.is_dir(follow_symlinks=False)
                            if isdir:
                                if entry.name.lower() in SKIP or entry.stat(follow_symlinks=False).st_file_attributes & 0x406:continue
                                stack.append(Path(entry.path))
                            if (isdir and request.kind=='file') or (not isdir and request.kind=='folder'):continue
                            if suffix and not entry.name.lower().endswith(suffix):continue
                            name=fold(entry.name)
                            if not all(word in name for word in words):continue
                            stat=entry.stat(follow_symlinks=False)
                            if stat.st_file_attributes & 0x406:continue
                            rank=0 if name==needle else 1 if os.path.splitext(name)[0]==needle else 2
                            matches.append((rank,-stat.st_mtime,Path(entry.path)))
                            if len(matches)>100:matches=sorted(matches)[:50]
                        except OSError:continue
            except OSError:continue
    matches.sort()
    if not matches:return []
    best=matches[0][0]
    results=[item[2] for item in matches if item[0]==best]
    return results[:1] if request.newest else results[:30]

def show(path,opening):
    if not path.exists():
        raise ControlError('O arquivo mudou de lugar.')
    if path.is_dir():
        os.startfile(str(path))
    elif opening and path.suffix.lower() in DOCUMENTS:
        os.startfile(str(path))
    else:
        subprocess.Popen([str(Path(os.environ['WINDIR'])/'explorer.exe'),'/select,',str(path)])
        return 'Selecionado no Explorador'
    return 'Aberto'
