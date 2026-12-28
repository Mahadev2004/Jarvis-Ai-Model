"""JARVIS project tools for locally launched stdio clients. No listening socket."""
import hashlib
import json
import secrets
import sys

if __package__:
    from .project_hub import Notebook
    from .native_workspace import Desk, now
else:
    from project_hub import Notebook
    from native_workspace import Desk, now


def fingerprint(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue(desk,project,name,role="Contributor"):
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


class Session:
    def __init__(self,desk,p,agent,token):
        self.desk,self.project,self.agent,self.token=desk,p,agent,token

    def call(self,name,args):
        d,p=self.desk,self.project
        grant=d.get(p,'agent/'+self.agent,'')
        if isinstance(grant,str):grant={'role':'Contributor','digest':grant}
        rights={'Reader':('search','open_tasks'),'Contributor':('search','open_tasks','propose'),'Tasks only':('open_tasks',)}
        if name not in rights.get(grant['role'],()) or not secrets.compare_digest(grant['digest'],fingerprint(self.token)):
            raise ValueError('Access revoked or invalid')
        spec=next((t for t in TOOLS if t['name']==name),None)
        if not spec or not isinstance(args,dict) or set(args)!=set(spec['inputSchema']['required']):
            raise ValueError('Invalid tool arguments')
        if any(not isinstance(v,str) or not v.strip() or len(v)>6000 for v in args.values()):
            raise ValueError('Invalid input')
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
            reply['result']={'tools':TOOLS}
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
