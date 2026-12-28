"""Bounded background reads, approved agent coordination and project reminders."""
import json
import sqlite3
from contextlib import closing
import os
import re
import subprocess
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
if __package__:
    from . import project_hub as hub
else:
    import project_hub as hub


def parallel(jobs):
    def run(pair):
        name, fn = pair
        try:
            return name, fn()
        except Exception:
            return name, {'unavailable': True, 'note': 'Check access and remote status before retrying.'}
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(pool.map(run,jobs.items()))


def targets(text):
    # One agent ID per service, so a duplicate service cannot overwrite a job.
    agents={}
    for part in text.split(','):
        service,_,agent=part.strip().partition(':')
        if service not in ('demarly','ultron') or service in agents:
            raise ValueError('Use demarly:UUID, ultron:ID for the two agents.')
        agents[service] = str(uuid.UUID(agent)) if service=='demarly' else hub.agent_id(agent)
    if len(agents)!=2:
        raise ValueError('Enter one Demarly and one OpenUltron agent.')
    return agents


def delegate(db,row,agents):
    # Claim the parent only once. Each child has an independent durable receipt.
    for service in (hub.DEMARLY,hub.ULTRON):
        hub.endpoint(service)
    children={name:str(uuid.uuid4()) for name in agents}
    with closing(sqlite3.connect(db.path)) as conn, conn:
        changed=conn.execute("UPDATE records SET state='Delegated',updated=?,receipt=? WHERE id=? AND state='Open'",
                             (hub.now(),json.dumps(children),row['id']))
        if not changed.rowcount:
            raise ValueError('Choose an open task.')
        for name,ident in children.items():
            conn.execute("INSERT INTO records VALUES(?,?, 'Task',?, 'Open',?,NULL,NULL,NULL)",
                         (ident,row['project'],row['body'],hub.now()))
    jobs={}
    for name,target in [('demarly',hub.SEND[0]),('ultron',hub.SEND[3])]:
        jobs[name]=lambda t=children[name],d=target,a=agents[name]:db.send(t,d,a)
    return parallel(jobs)


def status(db,row):
    ref=json.loads(row['receipt'] or '{}')
    if row['state']=='Delegated':
        children={name:db.query('SELECT * FROM records WHERE id=?',(child,))[0] for name,child in ref.items()}
        replies=parallel({name:lambda c=child:status(db,c) for name,child in children.items()})
        states=[db.query('SELECT state FROM records WHERE id=?',(child,))[0]['state'] for child in ref.values()]
        if states and all(st=='Done remotely' for st in states):
            db.query("UPDATE records SET state='Done remotely',updated=? WHERE id=?",(hub.now(),row['id']))
        return replies
    target=row['destination']
    identifier=ref.get('id') or ref.get('public_id') or ref.get('task_id')
    if not identifier:
        raise ValueError('No remote receipt. Inspect the service directly.')
    ident=hub.agent_id(identifier)
    if target==hub.SEND[0]:
        result=hub.request(hub.DEMARLY,'/handoffs/'+ident)
    elif target==hub.SEND[3]:
        result=hub.request(hub.ULTRON,'/v1/managed-agents/'+hub.agent_id(row['agent'])+'/tasks/'+ident)
    else:
        raise ValueError('Select a submitted handoff or managed task.')
    state=str(result.get('state') or result.get('status') or '').lower()
    mapped={'done':'Done remotely','completed':'Done remotely','failed':'Failed remotely',
            'cancelled':'Cancelled remotely','expired':'Expired','needs_input':'Needs input',
            'working':'Working','running':'Working','queued':'Queued','accepted':'Accepted'}
    if state in mapped:
        ref['state']=state
        db.query('UPDATE records SET state=?,receipt=?,updated=? WHERE id=?',
                 (mapped[state],json.dumps(ref),hub.now(),row['id']))
    return result


def recover(db):
    return db.query("""SELECT project,kind,state,updated,substr(body,1,150) AS title FROM records
      WHERE state NOT IN ('Saved','Done','Cancelled','Done remotely','Cancelled remotely')
      ORDER BY updated DESC LIMIT 60""")


def schedule(db,row,due,repeat):
    db.query('''CREATE TABLE IF NOT EXISTS reminders(
        ticket TEXT PRIMARY KEY, due INTEGER NOT NULL, period INTEGER NOT NULL)''')
    db.query('INSERT OR REPLACE INTO reminders VALUES(?,?,?)',(row['id'],due,repeat))


def due_now(db,now):
    rows=db.query("""SELECT r.ticket,r.due,r.period,t.project,t.body FROM reminders r
        JOIN records t ON r.ticket=t.id WHERE r.due<=? AND t.state='Open'""",(now,))
    for row in rows:
        if row['period']:
            next_due=row['due']+((now-row['due'])//row['period']+1)*row['period']
            changed=db.query('UPDATE reminders SET due=? WHERE ticket=? AND due=?',
                             (next_due,row['ticket'],row['due']))
        else:
            changed=db.query('DELETE FROM reminders WHERE ticket=? AND due=?',(row['ticket'],row['due']))
        if changed:
            yield row


def repo_report(folder):
    root=Path(folder).resolve(strict=True)
    if not (root/'.git').exists():
        raise ValueError('Choose a Git repository root.')
    def git(*args):
        cmd=['git','--no-pager','-c','core.fsmonitor=false','-c','core.hooksPath='+os.devnull,*args]
        r=subprocess.run(cmd,cwd=root,stdin=subprocess.DEVNULL,capture_output=True,timeout=20,
                         env={**os.environ,'GIT_TERMINAL_PROMPT':'0','GIT_OPTIONAL_LOCKS':'0'})
        if r.returncode:
            raise RuntimeError('Git inspection failed. Check the repository and access.')
        return r.stdout[:12000].decode('utf-8','replace')
    return {'repository':root.name,'branch and changes':git('status','-sb','--untracked-files=normal'),
            'recent commits':git('log','-5','--format=%h %s'),
            'change summary':git('diff','--no-ext-diff','--no-textconv','--stat','HEAD'),
            'whitespace checks':check_lines(root)}


def check_lines(root):
    r=subprocess.run(['git','-c','core.fsmonitor=false','diff','--no-ext-diff','--no-textconv','--check','HEAD'],
                     cwd=root,stdin=subprocess.DEVNULL,capture_output=True,timeout=20)
    if r.returncode==0:
        return 'Passed'
    return [line[:180] for line in r.stdout.decode(errors='replace').splitlines()
            if re.search(r':\d+: ',line)][:30] or ['Check failed']


def pilot_switch(on):
    response=hub.request(hub.ULTRON,'/v1/ultron/pilot?on='+str(on).lower(),{})
    if response.get('on') is not on:
        raise RuntimeError('Pilot state not confirmed. Check desktop control in OpenUltron.')
    return response


def pilot_command(text,session):
    if not 1<=len(text.strip())<=1200:
        raise ValueError('Enter an instruction of up to 1,200 characters.')
    return hub.request(hub.ULTRON,'/v1/ultron/reply',{
        'conversation_id':session,'messages':[{'role':'user','content':text}],'spoken':False},timeout=90)


def verify_repo(folder, action):
    """Only run user-selected fixed commands, with the project's own permissions."""
    import shutil
    root=Path(folder).resolve(strict=True)
    if not (root/'.git').exists():
        raise ValueError('Select a Git project root.')
    programs={'Python tests':['python','-m','unittest','discover'],
              'GitHub checks':['gh','run','list','--limit','8','--json','name,headBranch,status,conclusion,url'],
              'GitHub PRs':['gh','pr','list','--limit','12','--json','number,title,state,url']}
    args=programs[action]
    binary=shutil.which(args[0])
    if not binary:
        raise RuntimeError('Install '+args[0]+' on PATH to use this command.')
    result=subprocess.run([binary,*args[1:]],cwd=root,stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=150,
                          env={k:v for k,v in os.environ.items() if not k.startswith('JARVIS_')})
    output=result.stdout.decode(errors='replace')
    return {'command':args,'exit':result.returncode,
            'tests_found':bool(re.search(r'Ran [1-9][0-9]* tests?',output)) if action=='Python tests' else None,
            'output':output[-12000:]}
