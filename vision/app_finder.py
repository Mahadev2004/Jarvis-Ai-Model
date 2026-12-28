"""Local app discovery. Launch targets originate in OS inventories, never speech."""
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from dataclasses import dataclass

if __package__:from .desk_tools import Desk,norm
else:from desk_tools import Desk,norm

@dataclass(frozen=True)
class Entry:
    name:str
    kind:str
    target:str

cache=[]
stamp=0
lock=threading.RLock()
ALIASES={'vs code':'visual studio code','v s code':'visual studio code','vscode':'visual studio code',
    'ms word':'word','ms excel':'excel','power point':'powerpoint','brave':'brave browser',
    'chrome':'google chrome','calc':'calculator','claude desktop':'claude','claude pro':'claude'}
EXCLUDE=re.compile(r'\b(uninstall(er)?|setup|update(r)?|crashpad|helper|remove|repair|installer|maintenance|unins[0-9]*|unins)\b',re.I)


def windows():
    import winreg
    system=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'
    script='[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress'
    try:
        data=subprocess.run([str(system/'WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-NonInteractive','-Command',script],
            capture_output=True,timeout=14,creationflags=subprocess.CREATE_NO_WINDOW)
        items=json.loads(data.stdout.decode('utf-8-sig'))
        for item in items if isinstance(items,list) else [items]:
            if isinstance(item,dict) and item.get('Name') and item.get('AppID') and not re.match('https?:',item['AppID'],re.I):
                yield Entry(item['Name'],'Start',item['AppID'])
    except (OSError,ValueError,subprocess.SubprocessError):pass
    for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(hive,r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths',0,winreg.KEY_READ|view) as root:
                    for i in range(winreg.QueryInfoKey(root)[0]):
                        try:
                            name=winreg.EnumKey(root,i)
                            with winreg.OpenKey(root,name) as key:
                                path=Path(os.path.expandvars(winreg.QueryValueEx(key,None)[0].strip('"')))
                            if path.is_absolute() and path.suffix.lower()=='.exe' and path.is_file():
                                yield Entry(path.stem,'Registered',str(path))
                        except (OSError,ValueError,TypeError):pass
            except OSError:pass
    for env in ('APPDATA','ProgramData'):
        if os.getenv(env):
            folder=Path(os.environ[env])/'Microsoft/Windows/Start Menu/Programs'
            for file in folder.rglob('*.lnk'):yield Entry(file.stem,'Shortcut',str(file))
    for base in [Path.home(),Path(os.getenv('PUBLIC',str(Path.home()))),Path(os.getenv('OneDrive',str(Path.home())))]:
        for shortcut in (base/'Desktop').glob('*.lnk'):yield Entry(shortcut.stem,'Shortcut',str(shortcut))


def files(folder,depth=3):
    root=Path(folder)
    count=0
    for parent,dirs,items in os.walk(root):
        count+=1
        if count>6000:break
        for name in items:
            if name.lower().endswith('.exe') and os.name=='nt':
                path=Path(parent)/name
                if not path.is_symlink():yield Entry(path.stem,'Program',str(path))
        if sys.platform=='darwin':
            for name in dirs:
                if name.endswith('.app'):yield Entry(name[:-4],'Mac',str(Path(parent)/name))
        dirs[:]=[x for x in dirs if not x.startswith('.') and not x.endswith('.app')
                and x not in ('node_modules','WindowsApps','Common Files','resources','__pycache__')
                and not (Path(parent)/x).is_symlink() and not getattr(os.path,'isjunction',lambda _:False)(Path(parent)/x)]
        if len(Path(parent).relative_to(root).parts)>=depth:dirs.clear()


def scan(settings):
    if os.name=='nt':
        yield from windows()
        for env in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'):
            if os.getenv(env):
                base=Path(os.environ[env])
                yield from files(base/'Programs' if env=='LOCALAPPDATA' else base)
    elif sys.platform=='darwin':
        for folder in ['/Applications','/System/Applications',Path.home()/'Applications']:yield from files(folder)
    else:
        for folder in [Path('/usr/share/applications'),Path('/usr/local/share/applications'),Path.home()/'.local/share/applications']:
            for item in folder.glob('*.desktop'):
                try:
                    data=item.read_text(errors='replace')
                    if 'NoDisplay=true' in data or 'Hidden=true' in data:continue
                    m=re.search('^Name=(.+)$',data,re.M)
                    if m:yield Entry(m[1],'Linux',str(item))
                except OSError:pass
    for folder in settings.get('app_roots',[]):yield from files(folder,5)


def catalog(desk,refresh=False):
    global cache,stamp
    with lock:
        if refresh or not cache or time.monotonic()-stamp>300:
            seen={}
            for item in scan(desk.settings):
                k=norm(item.name)
                if not k or EXCLUDE.search(k):continue
                seen.setdefault((k,item.kind,item.target),item)
            cache=list(seen.values())
            stamp=time.monotonic()
        return list(cache)


def rank(query,items):
    key=norm(query)
    key=ALIASES.get(key,key)
    if not key or len(key)>100:return []
    compact=key.replace(' ','')
    best={}
    for app in items:
        name=norm(app.name)
        if not name:continue
        flat=name.replace(' ','')
        if compact==flat:score=1
        elif len(compact)>=3 and name.startswith(key+' '):score=.92
        elif len(compact)>=3 and compact in flat:score=.83
        elif len(compact)>=2 and compact==''.join(w[0] for w in name.split()):score=.81
        else:score=difflib.SequenceMatcher(None,compact,flat).ratio()*.88
        if score<.52:continue
        # Prefer the OS launcher over its duplicate shortcut or raw executable.
        if name in best and best[name][1].kind in ('Start','Mac','Linux','Registered') and app.kind in ('Program','Shortcut','Registered'):continue
        if name in best and best[name][1].target!=app.target:
            name+=' '+app.target
        best[name]=(score,app)
    return sorted(best.values(),key=lambda pair:(-pair[0],len(pair[1].name),pair[1].name.casefold()))


def launch(app):
    if app.kind=='Start':
        explorer=Path(os.environ['SystemRoot'])/'explorer.exe'
        subprocess.Popen([str(explorer),'shell:AppsFolder\\'+app.target])
    elif app.kind=='Shortcut' and Path(app.target).suffix.lower()=='.lnk':os.startfile(app.target)
    elif app.kind in ('Program','Registered') and Path(app.target).suffix.lower()=='.exe':
        subprocess.Popen([app.target],cwd=str(Path(app.target).parent))
    elif app.kind=='Mac':subprocess.Popen(['/usr/bin/open',app.target])
    elif app.kind=='Linux':subprocess.Popen(['gio','launch',app.target])
    else:raise ValueError('Unsupported application type.')


def open_named(query,desk,approve,pick=None):
    q=norm(query)
    if not q or len(q)>100:raise ValueError('Say a short application name.')
    saved=desk.settings.get('app_aliases',{}).get(q)
    for refresh in (False,True):
        items=catalog(desk,refresh)
        previous=next((a for a in items if saved==[a.name,a.kind,a.target]),None)
        matches=rank(query,items)
        if previous:target=previous
        elif matches and matches[0][0]==1 and (len(matches)==1 or matches[1][0]<1):
            target=matches[0][1]
        else:
            if not refresh:continue
            options=[a for _,a in matches[:6]]
            if not options and pick:options=sorted(items,key=lambda x:x.name.casefold())
            if not options:
                return 'No close match yet. Use F10 → Local tools → App folder for portable apps, or Browse apps to choose a different name.'
            if pick is None:
                for app in options:
                    if approve('Did you mean '+app.name+'?',app.target):
                        target=app
                        break
                else:return 'No selection made.'
            else:
                target=pick(options)
                if target not in options:return 'No selection made.'
        if (not previous and target.kind in ('Program','Shortcut')) or re.search(r'\b(cmd|powershell|terminal|bash|regedit|command prompt)\b',norm(target.name)):
            if not approve('Launch '+target.name+'?',target.target):return 'Cancelled.'
        try:launch(target)
        except OSError:
            if not refresh:continue
            return 'The shortcut may have moved. Choose Browse apps to select a different entry.'
        aliases=desk.settings.get('app_aliases',{})
        aliases[q]=[target.name,target.kind,target.target]
        desk.save('app_aliases',aliases)
        return 'Requested launch of '+target.name+'.'
