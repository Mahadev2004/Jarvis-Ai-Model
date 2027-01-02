"""On-demand provider routing, app activity and private inbox helpers."""
import os
import time
import json
from pathlib import Path
from urllib.parse import urlencode
import httpx


def model_for(engine):
    if engine=="OmniRoute":
        model=os.getenv("OMNIROUTE_MODELS","").split(",")[0].strip()
        if not model:raise ValueError("Set OMNIROUTE_MODELS to the combo you configured.")
        return model
    if engine=="NVIDIA":
        if not os.getenv("NVIDIA_API_KEY"):raise ValueError("NVIDIA_API_KEY missing. Choose Local only or configure your own key.")
        model=os.getenv("JARVIS_NVIDIA_MODEL","").strip()
        if not model:raise ValueError("Set JARVIS_NVIDIA_MODEL to an available model ID.")
        return model
    raise ValueError("Unknown provider")


def generate(engine,model,task):
    if model!=model_for(engine):raise ValueError("Provider changed. Review again.")
    local=engine=="OmniRoute"
    url="http://127.0.0.1:20128/v1/chat/completions" if local else "https://integrate.api.nvidia.com/v1/chat/completions"
    token=os.getenv("OMNIROUTE_API_KEY" if local else "NVIDIA_API_KEY")
    headers={"Authorization":"Bearer "+token} if token else {}
    with httpx.Client(timeout=100,trust_env=False,follow_redirects=False) as client:
        response=client.post(url,headers=headers,json={"model":model,"stream":False,
            "messages":[{"role":"user","content":task}],"max_tokens":1800})
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]


def draft(kind,subject,description):
    if kind=="Email":
        return "https://mail.google.com/mail/?"+urlencode(dict(view="cm",fs=1,su=subject,body=description))
    if kind=="Calendar":
        return "https://calendar.google.com/calendar/render?"+urlencode(dict(action="TEMPLATE",text=subject,details=description))
    raise ValueError("Unsupported draft")


def ownership(message,owner):
    return (message.get('chat',{}).get('type')=='private' and
            str(message.get('chat',{}).get('id'))==owner and
            str(message.get('from',{}).get('id'))==owner)


def relay(stop,notice,automatic=False):
    if __package__:from . import connections,personal
    else:import connections,personal
    try:
        owner=connections.env('JARVIS_TELEGRAM_CHAT')
        if not owner.isdecimal():raise ValueError()
        start=int(time.time())
        offset=None
        while not stop.is_set():
            query={'timeout':15,'limit':30}
            if offset is not None:query['offset']=offset
            updates=connections.telegram('getUpdates',query)
            for item in updates:
                if stop.is_set():return
                offset=item['update_id']+1
                m=item.get("message",{})
                if not ownership(m,owner) or m.get("date",0)<start:continue
                try:text=(transcribe_note(m["voice"]) if m.get("voice") else m.get("text","")).strip()
                except Exception:
                    notice("Could not transcribe. Check offline speech, FFmpeg and 90-second limit.")
                    continue
                if stop.is_set():return
                if not text:continue
                if not automatic:
                    notice("Telegram · "+text[:1000])
                    continue
                try:
                    engine,model,_=personal.route(text[:2000],"Local only")
                    answer=personal.answer(text[:2000],engine,model)
                    if not stop.is_set() and answer:connections.reply(answer[:3500])
                    notice("Telegram · local reply processed")
                except Exception:
                    notice("Check local Ollama and Telegram. Reply unconfirmed.")
            if not updates:stop.wait(1)
    except Exception:notice("Telegram stopped · check token, private chat ID and network.")


def usage():
    import psutil
    rows=[]
    for proc in psutil.process_iter(["name","memory_info","cpu_times"]):
        try:
            info=proc.info
            rows.append((info["memory_info"].rss//1048576,info["name"],int(info["cpu_times"].user+info["cpu_times"].system)))
        except (AttributeError,TypeError,psutil.Error):continue
    return "Memory · app · cumulative CPU seconds\n"+"\n".join(f"{mb} MB · {name} · {cpu}s" for mb,name,cpu in sorted(rows,reverse=True)[:20])


def controls():
    """Names and centers of visible foreground Windows buttons. No text fields."""
    if os.name!="nt":return []
    import win32gui
    root=win32gui.GetForegroundWindow()
    out=[]
    def collect(hwnd,_):
        if len(out)>=40 or not win32gui.IsWindowVisible(hwnd) or not win32gui.IsWindowEnabled(hwnd):return
        if win32gui.GetClassName(hwnd).lower()!="button":return
        name=win32gui.GetWindowText(hwnd).replace("&","").strip()
        l,t,r,b=win32gui.GetWindowRect(hwnd)
        if 0<len(name)<=60 and r>l and b>t:out.append((name,(l+r)//2,(t+b)//2))
    if root:win32gui.EnumChildWindows(root,collect,None)
    return out


def transcribe_note(voice):
    import shutil
    import subprocess
    import numpy as np
    from stt.offline import OfflineSpeech
    if __package__:from . import connections
    else:import connections
    ffmpeg=shutil.which("ffmpeg")
    if not ffmpeg or not 0<voice.get("duration",0)<=90 or not 0<voice.get("file_size",0)<=4500000:
        raise ValueError("Check FFmpeg and voice note limits.")
    info=connections.telegram("getFile",{"file_id":voice["file_id"]})
    with httpx.stream("GET","https://api.telegram.org/file/bot"+connections.env('JARVIS_TELEGRAM_TOKEN')+"/"+info["file_path"],timeout=30) as response:
        response.raise_for_status()
        content=bytearray()
        for chunk in response.iter_bytes():
            content.extend(chunk)
            if len(content)>4500000:raise ValueError("Audio too large.")
    pcm=subprocess.run([ffmpeg,"-loglevel","error","-protocol_whitelist","pipe","-f","ogg","-i","pipe:0","-t","90","-ar","16000","-ac","1","-f","s16le","pipe:1"],
                       input=bytes(content),capture_output=True,timeout=30,check=True)
    speech=OfflineSpeech()
    speech.load()
    return speech.transcribe_file(np.frombuffer(pcm.stdout,dtype="<i2").astype("f")/32768)


def trace(jobs,key,step):
    jobs.q("CREATE TABLE IF NOT EXISTS pilot_trace(job TEXT, stamp INTEGER, step TEXT)")
    jobs.q("INSERT INTO pilot_trace VALUES(?,?,?)",(key,int(time.time()),step))


def report(jobs,project):
    jobs.q("CREATE TABLE IF NOT EXISTS pilot_trace(job TEXT, stamp INTEGER, step TEXT)")
    rows=jobs.q("SELECT route,model,state,count(*) AS total FROM personal_jobs WHERE project=? GROUP BY route,model,state",(project,))
    actions=jobs.q("SELECT t.stamp,t.step FROM pilot_trace t JOIN personal_jobs j ON t.job=j.id WHERE j.project=? ORDER BY t.rowid DESC LIMIT 30",(project,))
    return "\n".join(["Task counts"]+[f"{r['route']} {r['model']} · {r['state']} · {r['total']}" for r in rows]+
        ["","Recent Pilot actions"]+[time.strftime("%H:%M:%S",time.localtime(r['stamp']))+" · "+r["step"] for r in actions])
