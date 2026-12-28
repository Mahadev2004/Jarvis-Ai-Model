"""Project compute queue, cost ledger and expiring hosted desktops."""
import os
import sys
import subprocess
import uuid
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from decimal import Decimal

def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

class Studio:
    def __init__(self,desk):
        self.desk=desk
        self.q=desk.q
        self.folder=desk.db.path.parent/'renders'
        self.q('''CREATE TABLE IF NOT EXISTS renders(
          id TEXT PRIMARY KEY,project TEXT,body TEXT,state TEXT,updated TEXT,output TEXT)''')
        self.q('''CREATE TABLE IF NOT EXISTS usage_detail(
          job TEXT PRIMARY KEY,project TEXT,stamp TEXT,provider TEXT,model TEXT,
          input INTEGER,output INTEGER,amount TEXT)''')

    def enqueue(self,p,body):
        key=uuid.uuid4().hex
        self.q("INSERT INTO renders VALUES(?,?,?,'Queued',?,'')",(key,p,body,stamp()))
        return key

    def report(self,p):
        return self.q('SELECT id,state,updated,output,substr(body,1,60) AS title FROM renders WHERE project=? ORDER BY rowid DESC LIMIT 100',(p,))

    def render(self,p):
        from PIL import Image,ImageDraw,ImageFont
        self.folder.mkdir(parents=True,exist_ok=True)
        def work(row):
            key=row['id']
            if not self.q("UPDATE renders SET state='Rendering',updated=? WHERE id=? AND state='Queued'",(stamp(),key)):
                return
            try:
                from textwrap import wrap
                lines=[]
                for line in row['body'].splitlines():
                    lines.extend(wrap(line,62) or [''])
                if len(lines)>300:raise ValueError("Maximum 300 lines per PDF")
                pages=[]
                for i in range(0,len(lines),25):
                    img=Image.new('RGB',(1440,1800),'#12152b')
                    draw=ImageDraw.Draw(img)
                    def font(sz):
                        for face in ['arial.ttf','DejaVuSans.ttf','/System/Library/Fonts/Supplemental/Arial.ttf']:
                            try:return ImageFont.truetype(face,sz)
                            except OSError:pass
                        return ImageFont.load_default(size=sz)
                    draw.text((80,82),'JARVIS   /   '+p[:45],font=font(32),fill='#a3d7ff')
                    draw.rounded_rectangle((68,187,1372,1640),radius=42,fill='#232548',outline='#655992',width=3)
                    for j,line in enumerate(lines[i:i+25]):
                        f=font(35)
                        width=draw.textlength(line,font=f)
                        if width>1160:f=font(max(11,int(35*1160/width)))
                        draw.text((125,235+54*j),line,font=f,fill='#f0efff')
                    draw.text((80,1690),str(1+i//25),font=font(30),fill='#b5abec')
                    pages.append(img)
                dest=self.folder/(key+'.pdf')
                pages[0].save(dest,save_all=True,append_images=pages[1:],resolution=150)
                status,message='Done',str(dest)
            except Exception as exc:
                status,message='Failed',type(exc).__name__
            self.q("UPDATE renders SET state=?,updated=?,output=? WHERE id=?",(status,stamp(),message,key))
        rows=self.q("SELECT * FROM renders WHERE project=? AND state='Queued' ORDER BY rowid LIMIT 20",(p,))
        with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(work,rows))
        return self.report(p)

    def meter(self,job,p,provider,model,used,generated):
        rates=self.desk.get(p,'rates',{}).get(provider+'/'+model)
        amount=None
        if rates and used is not None and generated is not None:
            amount=str((Decimal(rates[0])*used+Decimal(rates[1])*generated)/1000000)
        self.q('INSERT OR IGNORE INTO usage_detail VALUES(?,?,?,?,?,?,?,?)',
               (job,p,stamp(),provider,model,used,generated,amount))

    def costs(self,p):
        return self.q("""SELECT substr(stamp,1,10) AS day,provider,model,count(*) AS calls,
            sum(input) AS input_tokens,sum(output) AS output_tokens,sum(amount IS NULL) AS unpriced,
            sum(CAST(amount AS REAL)) AS estimated_USD FROM usage_detail WHERE project=?
            GROUP BY day,provider,model ORDER BY day DESC""",(p,))


class Desktop:
    def __init__(self):
        self.sandbox=None
        self.url=None

    def launch(self):
        if self.sandbox is not None:raise ValueError('Stop the previous session first.')
        if not os.getenv('E2B_API_KEY'):raise ValueError('Set E2B_API_KEY for a hosted session.')
        lib=Path(os.getenv('LOCALAPPDATA') or Path.home())/'JarvisAbhay'/('e2b-'+sys.implementation.cache_tag)
        if not (lib/'e2b_desktop').exists():
            subprocess.run([sys.executable,'-m','pip','install','--target',str(lib),
                            '--only-binary=:all:','e2b-desktop==2.7.2'],check=True,timeout=240)
        sys.path.append(str(lib))
        from e2b_desktop import Sandbox
        self.sandbox=Sandbox.create(resolution=(1280,800),dpi=96,timeout=300)
        try:
            self.sandbox.stream.start(require_auth=True)
            self.url=self.sandbox.stream.get_url(auth_key=self.sandbox.stream.get_auth_key())
        except Exception:
            self.stop()
            raise
        return 'Hosted desktop started for five minutes. Choose View cloud desktop.'

    def execute(self,code):
        if not self.sandbox:raise ValueError('Start a desktop first.')
        import shlex
        output=self.sandbox.commands.run('python3 -c '+shlex.quote(code),timeout=90)
        return {'stdout':output.stdout[:20000],'stderr':output.stderr[:6000]}

    def stop(self):
        if self.sandbox:
            try:self.sandbox.kill()
            finally:self.sandbox=None;self.url=None
        return 'Session closed.'


def render_cloud(studio,desktop,p,row):
    """Export the exact reviewed job in a hosted Python interpreter."""
    if not desktop.sandbox:raise ValueError('Start a cloud desktop first.')
    key=row['id']
    if not studio.q("UPDATE renders SET state='Rendering',updated=? WHERE project=? AND id=? AND body=? AND state='Queued'",
                    (stamp(),p,key,row['body'])):
        raise ValueError('The queued entry has changed.')
    try:
        import shlex
        remote='/tmp/'+uuid.uuid4().hex+'.pdf'
        source="""import textwrap,sys,base64
from pathlib import Path
title,body,target=sys.argv[1:]
body=base64.b64decode(body).decode()
from PIL import Image,ImageDraw,ImageFont
try:font=ImageFont.truetype('DejaVuSans.ttf',28)
except OSError:font=ImageFont.load_default(size=28)
lines=[s for line in body.splitlines() for s in (textwrap.wrap(line,55) or [''])]
assert 0<len(lines)<=300
pages=[]
for i in range(0,len(lines),25):
    page=Image.new('RGB',(1350,1750),'#14152b')
    draw=ImageDraw.Draw(page)
    draw.text((78,90),title[:50],font=font,fill='#8fddff')
    for j,line in enumerate(lines[i:i+25]):
        draw.text((78,225+j*55),line,font=font,fill='#eeeeff')
    pages.append(page)
pages[0].save(target,save_all=True,append_images=pages[1:])
"""
        import base64
        args=['python3','-c',source,p,base64.b64encode(row['body'].encode()).decode(),remote]
        desktop.sandbox.commands.run(shlex.join(args),timeout=85)
        pdf=desktop.sandbox.files.read(remote,format='bytes')
        if not pdf.startswith(b'%PDF-') or len(pdf)>30000000:raise ValueError('Unexpected remote output.')
        studio.folder.mkdir(parents=True,exist_ok=True)
        dest=studio.folder/(key+'.pdf')
        dest.write_bytes(pdf)
        status,message='Done',str(dest)
    except Exception as exc:
        status,message='Failed',type(exc).__name__+' · Check remote Python, Pillow and fonts.'
    studio.q('UPDATE renders SET state=?,updated=?,output=? WHERE id=?',(status,stamp(),message,key))
    return {'state':status,'result':message}
