"""JARVIS project tools for locally launched stdio clients. No listening socket."""
import hashlib
import json
import secrets
import sys
import time
import sqlite3
from contextlib import closing

if __package__:
    from .project_hub import Notebook
    from .native_workspace import Desk, now
else:
    from project_hub import Notebook
    from native_workspace import Desk, now


def fingerprint(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue(desk,project,name,role="Contributor"):
    queue(desk)
    desk.q("DELETE FROM assignments WHERE project=? AND agent=?",(project,name))
    token=secrets.token_urlsafe(32)
    desk.put(project,'agent/'+name,{'digest':fingerprint(token),'role':role})
    return token


def tool(name,description,field=None):
    props={field:{'type':'string','minLength':1,'maxLength':6000}} if field else {}
    return {'name':name,'description':description,
            'inputSchema':{'type':'object','properties':props,'required':list(props),'additionalProperties':False}}


TOOLS=[tool('search','Find notes, tasks and business records in the authorized project.','query'),
       tool('open_tasks','List up to 30 open project tasks.'),
       tool('propose','Send a knowledge proposal for human review. No execution.','text')]


WORKER_TOOLS=[tool('claim','Lease one assigned task for ten minutes.'),
              tool('submit','Return a task result for owner approval.','text')]
WORKER_TOOLS[1]['inputSchema']['properties']['lease']={'type':'string','maxLength':64}
WORKER_TOOLS[1]['inputSchema']['required'].append('lease')


def queue(d):
    d.q("""CREATE TABLE IF NOT EXISTS assignments(
        project TEXT,ticket TEXT,agent TEXT,state TEXT,expires INTEGER,lease TEXT,
        PRIMARY KEY(project,ticket,agent))""")


def assign(d,row,agent):
    queue(d)
    grant=d.get(row['project'],'agent/'+agent,{})
    if not isinstance(grant,dict) or grant.get('role')!='Worker' or row['state']!='Open':
        raise ValueError('Choose an open task and a Worker agent.')
    if not d.q("INSERT OR IGNORE INTO assignments VALUES(?,?,?,'Waiting',0,'')",(row['project'],row['id'],agent)):
        raise ValueError('Already assigned. Cancel before reassigning.')


def worker(d,p,agent,method,args,token):
    queue(d)
    current=int(time.time())
    with closing(sqlite3.connect(d.db.path)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        grant=d.get(p,'agent/'+agent,{})
        if grant.get('role')!='Worker' or not secrets.compare_digest(grant['digest'],fingerprint(token)):
            raise ValueError('Access revoked')
        if method=='claim':
            row=db.execute("""SELECT r.id,r.body FROM assignments a JOIN records r ON a.ticket=r.id
                WHERE a.project=? AND r.project=? AND a.agent=? AND r.state='Open' AND a.expires<=?
                ORDER BY a.rowid LIMIT 1""",(p,p,agent,current)).fetchone()
            if not row:return {'status':'idle'}
            lease=secrets.token_hex(24)
            db.execute("UPDATE assignments SET state='Leased',lease=?,expires=? WHERE project=? AND ticket=? AND agent=?",
                       (lease,current+600,p,row[0],agent))
            return {'task':row[1],'lease':lease,'seconds':600}
        row=db.execute("""SELECT a.ticket FROM assignments a JOIN records r ON r.id=a.ticket
            WHERE a.project=? AND a.agent=? AND a.lease=? AND a.expires>? AND r.state='Open'""",
            (p,agent,args['lease'],current)).fetchone()
        if not row:raise ValueError('Invalid or expired lease')
        db.execute('INSERT INTO work VALUES(?,?,?,?,?,?,?,?,?)',
            (secrets.token_hex(16),p,row[0],agent,'MCP','Review',now(),'{}',args['text']))
        db.execute('DELETE FROM assignments WHERE project=? AND ticket=? AND agent=?',(p,row[0],agent))
        return {'status':'pending human review'}


class Session:
    def __init__(self,desk,p,agent,token):
        self.desk,self.project,self.agent,self.token=desk,p,agent,token

    def call(self,name,args):
        d,p=self.desk,self.project
        grant=d.get(p,'agent/'+self.agent,'')
        if isinstance(grant,str):grant={'role':'Contributor','digest':grant}
        rights={'Worker':('claim','submit'),'Reader':('search','open_tasks'),'Contributor':('search','open_tasks','propose'),'Tasks only':('open_tasks',)}
        if name not in rights.get(grant['role'],()) or not secrets.compare_digest(grant['digest'],fingerprint(self.token)):
            raise ValueError('Access revoked or invalid')
        spec=next((t for t in TOOLS+WORKER_TOOLS if t['name']==name),None)
        if not spec or not isinstance(args,dict) or set(args)!=set(spec['inputSchema']['required']):
            raise ValueError('Invalid tool arguments')
        if any(not isinstance(v,str) or not v.strip() or len(v)>6000 for v in args.values()):
            raise ValueError('Invalid input')
        if name in ('claim','submit'):
            return worker(d,p,self.agent,name,args,self.token)
        if name=='search':
            return d.find(p,args['query'])[:8]
        if name=='open_tasks':
            return d.q("SELECT id,body,updated FROM records WHERE project=? AND state='Open' ORDER BY updated DESC LIMIT 30",(p,))
        if d.q("SELECT count(*) AS n FROM work WHERE project=? AND engine='MCP' AND state='Review'",(p,))[0]['n']>=100:
            raise ValueError('Review inbox full')
        key=secrets.token_hex(16)
        d.q('INSERT INTO work VALUES(?,?,?,?,?,?,?,?,?)',
            (key,p,key,self.agent,'MCP','Review',now(),'{}',args['text']))
        return {'proposal':key,'status':'pending human review'}

    def respond(self,msg):
        if not isinstance(msg,dict) or 'id' not in msg:return None
        reply={'jsonrpc':'2.0','id':msg['id']}
        method=msg.get('method')
        if method=='initialize':
            reply['result']={'protocolVersion':'2025-06-18','capabilities':{'tools':{}},
                             'serverInfo':{'name':'JARVIS Projects','version':'1.0'}}
        elif method=='ping':
            reply['result']={}
        elif method=='tools/list':
            grant=self.desk.get(self.project,'agent/'+self.agent,{})
            role=grant.get('role') if isinstance(grant,dict) else 'Contributor'
            reply['result']={'tools':{'Reader':TOOLS[:2],'Tasks only':TOOLS[1:2],'Worker':WORKER_TOOLS}.get(role,TOOLS)}
        elif method=='tools/call':
            try:
                params=msg['params']
                result=self.call(params['name'],params.get('arguments',{}))
                reply['result']={'content':[{'type':'text','text':json.dumps(result,ensure_ascii=False)}]}
            except (ValueError,KeyError,TypeError,AttributeError):
                reply['result']={'isError':True,'content':[{'type':'text','text':'Check permission, input or inbox capacity.'}]}
        else:
            reply['error']={'code':-32601,'message':'Unknown method'}
        return reply


if __name__=='__main__':
    import os
    session=Session(Desk(Notebook()),sys.argv[1],sys.argv[2],os.environ['JARVIS_PROJECT_TOKEN'])
    while True:
        line=sys.stdin.buffer.readline(65537)
        if not line or len(line)>65536:break
        try:
            response=session.respond(json.loads(line))
        except (ValueError,RecursionError):
            response={'jsonrpc':'2.0','id':None,'error':{'code':-32700,'message':'Parse error'}}
        if response is not None:
            print(json.dumps(response),flush=True)
