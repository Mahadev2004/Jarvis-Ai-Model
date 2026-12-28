"""Explicit, read-only account connections. No tokens in project storage."""
import datetime as dt
import os
import time
import json
import threading
import webbrowser
from pathlib import Path
import httpx

SERVICE='Jarvis.Personal.v1'
GOOGLE='https://oauth2.googleapis.com/token'
MS='https://login.microsoftonline.com/common/oauth2/v2.0/'
GH='https://github.com/login/'
GSCOPES=['https://www.googleapis.com/auth/'+s for s in ('gmail.readonly','calendar.readonly','drive.metadata.readonly','spreadsheets.readonly')]
MSCOPE='offline_access User.Read Mail.Read Calendars.Read Files.Read'
ACCOUNTS=['Google','GitHub','Microsoft','Slack','Notion']
cache={}
lock=threading.RLock()


def vault():
    from features._mail_auth import secure_backend
    return secure_backend()


def saved(name):
    return json.loads(vault().get_password(SERVICE,name) or '{}')


def disconnect(name):
    with lock:
        if saved(name):vault().delete_password(SERVICE,name)
        cache.pop(name,None)
    return 'Local connection removed. Revoke the grant in your provider account to end provider access.'


def store(name,data):
    with lock:
        vault().set_password(SERVICE,name,json.dumps(data))
        cache.pop(name,None)


def connect(name,client,notice,stop):
    vault()
    if name=='Google':
        from google_auth_oauthlib.flow import InstalledAppFlow
        cfg=json.loads(Path(client).read_text(encoding='utf-8'))['installed']
        if not cfg['client_id'].endswith('.apps.googleusercontent.com'):raise ValueError('Choose a Google Desktop OAuth client.')
        cfg={k:cfg[k] for k in ('client_id','client_secret')}
        cfg.update(auth_uri='https://accounts.google.com/o/oauth2/auth',token_uri=GOOGLE,redirect_uris=['http://localhost'])
        flow=InstalledAppFlow.from_client_config({'installed':cfg},GSCOPES,autogenerate_code_verifier=True)
        creds=flow.run_local_server(host='127.0.0.1',port=0,authorization_prompt_message='',prompt='consent',timeout_seconds=150)
        if not creds.refresh_token or stop.is_set():return 'Connection cancelled.'
        store(name,{'refresh_token':creds.refresh_token,'client_id':cfg['client_id'],'client_secret':cfg['client_secret']})
    elif name in ('GitHub','Microsoft'):
        ms=name=='Microsoft'
        headers={'Accept':'application/json'}
        data={'client_id':client,'scope':MSCOPE if ms else 'read:user notifications'}
        response=httpx.post(MS+'devicecode' if ms else GH+'device/code',data=data,headers=headers,timeout=20)
        response.raise_for_status()
        code=response.json()
        url='https://microsoft.com/devicelogin' if ms else 'https://github.com/login/device'
        notice('Enter '+code['user_code']+' at '+url+' only for your own app.')
        webbrowser.open(url)
        end=time.monotonic()+min(900,int(code['expires_in']))
        delay=max(5,int(code.get('interval',5)))
        while time.monotonic()<end and not stop.wait(delay):
            result=httpx.post(MS+'token' if ms else GH+'oauth/access_token',
                data={'client_id':client,'device_code':code['device_code'],'grant_type':'urn:ietf:params:oauth:grant-type:device_code'},
                headers=headers,timeout=20).json()
            if result.get('error')=='slow_down':delay+=5;continue
            if result.get('error')=='authorization_pending':continue
            if 'access_token' not in result or stop.is_set():return 'Sign-in cancelled or declined.'
            key='refresh_token' if 'refresh_token' in result else 'access_token'
            store(name,{'client_id':client,key:result[key]})
            break
        else:return 'Sign-in cancelled or expired.'
    elif name in ('Slack','Notion'):
        headers={'x-api-key':os.environ['COMPOSIO_API_KEY']}
        r=httpx.post('https://backend.composio.dev/api/v3.1/connected_accounts/link',headers=headers,
            json={'auth_config_id':client,'user_id':os.environ['COMPOSIO_USER_ID']},timeout=20)
        r.raise_for_status()
        link=r.json()
        if not link['redirect_url'].startswith('https://'):raise ValueError('Invalid provider redirect.')
        webbrowser.open(link['redirect_url'])
        for _ in range(45):
            if stop.wait(4):return 'Cancelled.'
            check=httpx.get('https://backend.composio.dev/api/v3/connected_accounts/'+link['connected_account_id'],headers=headers,timeout=20)
            check.raise_for_status()
            if check.json().get('status')=='ACTIVE':
                store(name,{'account':link['connected_account_id']})
                break
        else:return 'Connection timed out.'
    else:raise ValueError('Unsupported provider.')
    return name+' connected.'


def token(name):
    with lock:
        if name in cache and cache[name][1]>time.time():return cache[name][0]
        data=saved(name)
        if not data:raise ValueError('Connect '+name+' first.')
        if 'access_token' in data:return data['access_token']
        url={'Google':GOOGLE,'Microsoft':MS+'token','GitHub':GH+'oauth/access_token'}[name]
        r=httpx.post(url,data=dict(data,grant_type='refresh_token'),headers={'Accept':'application/json'},timeout=20)
        r.raise_for_status()
        t=r.json()
        if t.get('refresh_token'):store(name,dict(data,refresh_token=t['refresh_token']))
        cache[name]=(t['access_token'],time.time()+int(t.get('expires_in',3600))-90)
        return t['access_token']


def get(name,url,**params):
    r=httpx.get(url,params=params,headers={'Authorization':'Bearer '+token(name)},timeout=15,follow_redirects=False)
    r.raise_for_status()
    return r.json()


def read(kind,value=''):
    google='https://www.googleapis.com/'
    ms='https://graph.microsoft.com/v1.0/me/'
    gh='https://api.github.com/'
    now=dt.datetime.now(dt.timezone.utc)
    if kind=='Gmail':
        items=get('Google','https://gmail.googleapis.com/gmail/v1/users/me/messages',q='is:unread in:inbox '+value,maxResults=5).get('messages',[])
        return [{'id':m['id'],'summary':get('Google','https://gmail.googleapis.com/gmail/v1/users/me/messages/'+m['id'],format='metadata',metadataHeaders='Subject').get('payload',{}).get('headers',[{}])[0].get('value','Unread mail')} for m in items]
    if kind=='Calendar':
        return [{'id':e['id'],'summary':str(e['start'].get('dateTime',e['start'].get('date')))+' '+e.get('summary','Event')} for e in get('Google',google+'calendar/v3/calendars/primary/events',singleEvents='true',timeMin=now.isoformat(),timeMax=(now+dt.timedelta(minutes=10 if value=='soon' else 1440)).isoformat(),maxResults=10,orderBy='startTime').get('items',[])]
    if kind=='Drive':return get('Google',google+'drive/v3/files',pageSize=15,orderBy='modifiedTime desc',q='trashed=false').get('files',[])
    if kind=='Sheets':
        import re
        if not re.fullmatch('[A-Za-z0-9_-]+',value):raise ValueError('Enter the spreadsheet ID.')
        return get('Google','https://sheets.googleapis.com/v4/spreadsheets/'+value+'/values/A1:K20').get('values',[])
    if kind=='GitHub':
        return [{'id':r['id']+r['updated_at'],'summary':r['subject']['title']} for r in get('GitHub',gh+'notifications',per_page=15)]
    if kind=='CI failure':
        import re
        if not re.fullmatch(r'[\w.-]+/[\w.-]+',value):raise ValueError('Use owner/repo.')
        return [{'id':str(x['id']),'summary':x['name']+' failed · '+x['html_url']} for x in get('GitHub',gh+'repos/'+value+'/actions/runs',status='failure',per_page=1)['workflow_runs']]
    if kind=='Outlook':
        return [{'id':m['id'],'summary':m['subject']} for m in get('Microsoft',ms+'messages',**{'$select':'subject,id','$filter':'isRead eq false','$top':10})['value']]
    if kind=='OneDrive':return [x['name'] for x in get('Microsoft',ms+'drive/root/children',**{'$select':'name','$top':15})['value']]
    if kind=='Outlook calendar':return [x['subject'] for x in get('Microsoft',ms+'calendarView',startDateTime=now.isoformat(),endDateTime=(now+dt.timedelta(days=1)).isoformat())['value']]
    raise ValueError('Use Run connector for Slack and Notion.')


def event(kind,value):
    rows=read(kind,'soon' if kind=='Calendar' else value)
    return (str(rows[0]['id']),rows[0]['summary']) if rows else ('empty',None)
