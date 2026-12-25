"""Find local installation folders from Windows shortcuts and game libraries."""
import os
from pathlib import Path
import re
import winreg
from controle import fold
from arquivos import folder

def normalize(text):
    return ' '.join(re.findall(r'[a-z0-9]+',fold(text)))

def request(text):
    phrase=fold(text).strip(' .!?')
    phrase=re.sub(r'^(?:por favor,? |voce pode |pode |quero que voce |quero )+', '',phrase)
    if not re.match(r'^(?:localiz\w*|encontr\w*|ach\w*|bus\w*|procur\w*|pesquis\w*|vasculh\w*|abr\w*|acesse|mostr\w*|ir|va|entre|onde|me lev\w*|me mostr\w*|me dig\w*)\b',phrase):
        return None
    if not re.search(r'\b(?:pasta|diretorio|jogo|instalad[oa]|instalacao|local do arquivo|local de instalacao)\b',phrase):
        return None
    if re.search(r'\b(?:na|em|no|nos) (?:documentos|downloads|imagens|desktop|area de trabalho|disco)\b|[\\/:]',phrase):
        return None
    named=re.search(r'\b(?:pasta|diretorio|local do arquivo|local de instalacao|instalacao|instalad[oa]|jogo|onde fica|onde esta)\b',phrase)
    if not named:return None
    query=phrase[named.end():].strip()
    query=re.sub(r'^(?:(?:de|onde|esta|fica|foi|instalado|instalada|a|o|pasta|instalacao|da|do|meu|meus|jogo|aplicativo|programa|app|chamado|nome|com|steam|na|pela|no|pc|e abra|arquivos|dos)\s+)*','',query+' ').strip()
    query=re.sub(r'(?:(?:,? e (?:abra|mostre)(?: ela| a pasta| o local)?| (?:na|da|pela) steam| no (?:meu )?(?:pc|computador)| por favor| pra mim| para mim))+$','',query).strip(' "“”')
    if re.search(r'\b(?:e depois|e abra|e procure|e clique|e digite|e verifique|e me diga)\b',query):
        return None
    explicit=bool(re.search(r'\b(?:jogo|instalacao|instalad[oa]|programa|aplicativo)\b',phrase))
    if not query and not explicit:return None
    if query and (folder(query) or re.search(r'\.(txt|pdf|docx?|xlsx?|png|jpe?g|mp4|zip)$',query)):return None
    return query,explicit

def steam():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Valve\Steam') as key:
            root=Path(winreg.QueryValueEx(key,'SteamPath')[0])
    except OSError:
        root=Path(os.environ['ProgramFiles(x86)'])/'Steam'
    libraries={root}
    try:
        data=(root/'steamapps/libraryfolders.vdf').read_text(encoding='utf8',errors='replace')
        libraries.update(Path(p.replace('\\\\','\\')) for p in re.findall(r'"path"\s+"([^"]+)"',data) if re.match(r'^[A-Za-z]:',p))
    except OSError:pass
    for library in libraries:
        for manifest in (library/'steamapps').glob('appmanifest_*.acf'):
            try:
                text=manifest.read_text(encoding='utf8',errors='replace')
                fields=dict(re.findall(r'"(name|installdir)"\s+"([^"]+)"',text))
                if 'installdir' not in fields:continue
                name=fields['installdir']
                if Path(name).name!=name or name=='..':continue
                destination=library/'steamapps/common'/name
                yield fields.get('name',name),destination
                yield name,destination
            except OSError:continue

def shortcuts(match,cancel):
    import comtypes.client as client
    roaming=Path(os.environ['APPDATA'])/'Microsoft'
    paths=[roaming/'Internet Explorer/Quick Launch/User Pinned/TaskBar',folder('desktop'),
           Path(os.environ.get('PUBLIC',str(Path.home().parent/'Public')))/'Desktop',roaming/'Windows/Start Menu/Programs',
           Path(os.environ['PROGRAMDATA'])/'Microsoft/Windows/Start Menu/Programs']
    shell=client.CreateObject('WScript.Shell',dynamic=True)
    for root in paths:
        for link in root.glob('**/*.lnk' if root.name=='Programs' else '*.lnk'):
            if cancel.is_set():return
            if not match(link.stem):continue
            try:
                shortcut=shell.CreateShortcut(str(link))
                target=shortcut.TargetPath
                if target and re.match(r'^[A-Za-z]:',target):
                    path=Path(target)
                    if path.suffix.lower()=='.exe' and path.is_file():
                        yield link,path,shortcut.Arguments
            except (OSError,AttributeError):continue

def launch_request(text):
    match=re.fullmatch(
        r'(?:por favor,? )?(?:abra|abre|abrir|inicie|iniciar|rode|rodar|lance|jogar|jogue) '
        r'(?:(?:o|a|meu|minha) )?(?:jogo |game |aplicativo |app |programa )?'
        r'(?:port[e]?|jogo|game|aplicativo|app|programa|launcher|versao de pc) '
        r'(?:(?:de|do|da|do jogo|chamado|chamada) )?(.+?)'
        r'(?: pra mim| para mim| por favor| no pc)?',fold(text).strip(' .!'))
    if not match:return
    name=match[1].strip(' "“”')
    if not name or re.search(r'[\\/:]|\b(?:pasta|arquivo|depois|clique|digite|instale|baixar|apagar|excluir)\b',name):
        return
    return name


def score_name(query,label):
    key=normalize(label)
    if not key or not query:return 0
    if key==query or key.replace(' ','')==query.replace(' ',''):return 4
    initials=''.join(word[0] for word in query.split())
    if len(initials)>=3 and key==initials:return 3
    if len(query)>=3 and query==''.join(word[0] for word in key.split()):return 3
    if len(query)>=3 and set(query.split())<=set(key.split()):return 2
    return 0


def launchers(query,cancel):
    query=normalize(query.removesuffix('.exe'))
    matches={}
    for link,path,args in shortcuts(lambda name:score_name(query,name)>=3,cancel):
        if args or path.stem.lower() in ('cmd','powershell','pwsh','rundll32','wscript','cscript','mshta'):
            continue
        rank=score_name(query,link.stem)
        if path not in matches or rank>matches[path][0]:
            matches[path]=(rank,link)
    top=max((score for score,_ in matches.values()),default=0)
    return {path:link for path,(rank,link) in matches.items() if rank==top}


def folders(query,cancel):
    query=normalize(query.removesuffix('.exe'))
    if not query:return []
    def score(label):return score_name(query,label)
    results={}
    def collect(entries):
        for label,path in entries:
            if cancel.is_set():return
            rank=score(label)
            if rank and path.is_dir():
                results[path]=max(rank,results.get(path,0))
    collect(steam())
    collect((link.stem,path.parent) for link,path,_ in shortcuts(score,cancel))
    if not results:
        for base in [Path(os.environ['ProgramFiles']), Path(os.environ['ProgramFiles(x86)']),
                     Path(os.environ['LOCALAPPDATA'])/'Programs',Path('C:/XboxGames'),
                     folder('desktop'),folder('downloads'),folder('documentos')]:
            if cancel.is_set():return []
            try:
                collect((p.name,p) for p in base.iterdir())
            except OSError:continue
    best=max(results.values(),default=0)
    return [p for p,rank in results.items() if rank==best]
