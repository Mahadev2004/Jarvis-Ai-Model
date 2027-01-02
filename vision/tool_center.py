"""Local app settings and shared voice command entry."""
from pathlib import Path
import re
import json
from PyQt6.QtCore import QStandardPaths,Qt
from PyQt6.QtWidgets import QCheckBox,QLineEdit,QFileDialog,QInputDialog,QComboBox,QLabel
import desk_tools as tools
import personal
import app_finder


def setup(ui,page,row,btn):
    tab=page('Local tools')
    ui.localdesk=tools.Desk(ui.jobs.db)
    desk=ui.localdesk
    default=QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    if default and 'output' not in desk.settings:desk.save('output',str(Path(default)/'JARVIS'))
    def choose_folder(setting):
        path=QFileDialog.getExistingDirectory(ui,'Choose trusted folder')
        if not path:return
        if setting in ('roots','app_roots'):
            desk.save(setting,sorted(set(desk.settings.get(setting,[])+[path])))
            if setting=='app_roots':app_finder.stamp=0
        else:desk.save(setting,path)
        ui.output.setPlainText('Selected '+path)
    def choose_app():
        name,ok=QInputDialog.getItem(ui,'Application','Select local application',tools.APPS,0,False)
        if not ok:return
        path,_=QFileDialog.getOpenFileName(ui,'Choose a trusted executable for '+name)
        if path and ui.approve('Trust this application for local voice commands?',path):
            desk.save(name,path)
            if name=='Reverse agent':desk.save('registration','')
    def browse():
        def run():
            entries=sorted(app_finder.catalog(desk,True),key=lambda app:app.name.lower())
            if not entries:return 'No applications found. Add an app folder.'
            item=ui.pick(entries)
            if not item:return 'No selection made.'
            if not ui.ask('Launch '+item.name+'?',item.target):return 'Cancelled.'
            app_finder.launch(item)
            return 'Requested launch of '+item.name
        ui.begin(run)
    def reset():
        if ui.approve('Forget learned app names?', 'The next launch will search the local inventory again.'):
            tools.Desk(ui.jobs.db).save('app_aliases',{})
            app_finder.stamp=0
    def scan():
        names=tools.registrations(desk.settings.get('project'))
        if not names:raise ValueError('No named integrations found. Select the Claude project folder or locate a standalone agent.')
        name,ok=QInputDialog.getItem(ui,'Claude Code','Which integration should “reverse engineering agent” open?',names,0,False)
        if ok:
            desk.save('registration',name)
            ui.output.setPlainText('Alias saved · '+name)
    def select():
        names=[m['name'] for m in personal.ollama_models()]
        if not names:raise ValueError('No local Ollama models found.')
        name,ok=QInputDialog.getItem(ui,'Local model','Ollama and Claude Code',names,0,False)
        if ok:
            desk.save('model',name)
            ui.output.setPlainText('Using '+name)
    def hook():
        name,ok=QInputDialog.getText(ui,'Local n8n','Spoken workflow name')
        if not ok or not tools.norm(name):return
        path,ok=QInputDialog.getText(ui,'Local n8n','Production webhook path after /webhook/ (empty removes it)')
        if not ok:return
        hooks=desk.settings.get('hooks',{})
        if path:
            if not re.fullmatch('[A-Za-z0-9_-]{1,100}',path):raise ValueError('Use one path segment, no URL or secrets.')
            hooks[tools.norm(name)]=path
        else:hooks.pop(tools.norm(name),None)
        desk.save('hooks',hooks)
        ui.output.setPlainText('Registered workflows · '+', '.join(hooks))
    def show():
        d=tools.Desk(ui.jobs.db)
        ui.begin(lambda:tools.status(d,True)+'\n'+json.dumps({'Search locations':list(map(str,d.roots())),
            'Save to':str(d.folder()),'Workflows':list(d.settings.get('hooks',{}))},indent=2,ensure_ascii=False))
    def save_selected():
        job=ui.selected()
        if job['state']!='Done' or not job['result']:raise ValueError('Select a completed job on the Tasks tab.')
        title,ok=QInputDialog.getText(ui,'Save document','Title')
        if ok:ui.output.setPlainText(desk.write(title,job['result'],ui.output_type.currentText()))
    ui.local_input=QLineEdit()
    ui.local_input.setPlaceholderText('Try “draft a proposal”, “check GitHub” or “upgrade Jarvis to …”')
    ui.output_type=QComboBox()
    ui.output_type.addItems(['docx','pdf','md','txt'])
    def submit():
        req=tools.command(ui.local_input.text())
        if not req:req={'action':'auto_task','text':ui.local_input.text()}
        if req.get('format')!='pdf':req['format']=ui.output_type.currentText()
        dispatch(ui,req)
    ui.local_input.returnPressed.connect(lambda:ui.safe(submit))
    row(tab,ui.local_input,btn('Run',submit))
    row(tab,btn('Setup status',show),btn('Locate app',choose_app),btn('Ollama model',select))
    row(tab,btn('Browse apps',browse),btn('App folder',lambda:choose_folder('app_roots')),btn('Forget aliases',reset))
    row(tab,btn('Claude project',lambda:choose_folder('project')),btn('Detect Claude agents',scan),btn('n8n webhook',hook))
    row(tab,btn('Add folder',lambda:choose_folder('roots')),btn('Save folder',lambda:choose_folder('output')),ui.output_type,btn('Save selected result',save_selected))
    ui.speak=QCheckBox('Read local replies aloud')
    ui.speak.setChecked(desk.settings.get('speak',False))
    ui.speak.toggled.connect(lambda value:desk.save('speak',value))
    row(tab,ui.speak,btn('Learn n8n',lambda:ui.output.setPlainText('\n\n'.join(tools.LESSONS))),btn('Open n8n',lambda:dispatch(ui,{'action':'open_n8n'})))
    tab.addStretch()


def recover(stage):
    import upgrades,project_hub
    if upgrades.LOCK.locked() or not upgrades.checkpoint(project_hub.Notebook()):return
    stage.open_personal(background=not stage.win.isVisible())
    ui=stage.personal
    ui.tabs.setCurrentIndex(5)
    ui.speak_next=False
    ui.recovering=True
    ui.begin(lambda:upgrades.handle('resume_upgrade','',tools.Desk(ui.jobs.db),
        ui.ask,ui.progress.emit,ui.stop))


def dispatch(ui,req):
    def work():
        return tools.run(req,lambda title,text:ui.ask(title,text),ui.jobs.db,ui.pick,ui.progress.emit,ui.stop)
    if not ui.busy:
        ui.speak_next=ui.speak.isChecked() and req.get('action') not in ('read_locally','find_file','list_workflows')
    ui.begin(work)


def install(main,stage):
    from core.action_loader import ActionRecord
    tools.startup()
    discover=main.discover_actions
    def tool(parameters):
        if main.inputlock.held() or not stage.personal_allowed:return 'Device locked or not ready.'
        if parameters.get('action') not in tools.TOOLS:return 'Unsupported action.'
        stage.tool_call.emit(dict(parameters))
        return 'Request sent to JARVIS Personal on the laptop. Results and approvals stay there. Do not repeat it or claim it succeeded.'
    def discover_with_local(*args,**kwargs):
        registry=discover(*args,**kwargs)
        def identity(parameters=None,**kwargs):
            if main.inputlock.held():return "Unlock first."
            stage.identity_request.emit()
            return "Voice settings opened. Use the laptop to confirm enrollment or removal."
        registry._actions['voice_identity']=ActionRecord(name='voice_identity',tier='core',valid=True,
            description="Open voice identity for learn my voice, test my voice, forget my voice or speaker verification. Changes need local confirmation.",
            parameters={"type":"OBJECT","properties":{}},handler=identity)
        original=registry._actions.get('open_app')
        if original and original.valid:
            previous=original.handler
            def open_app(parameters=None,*args,**kwargs):
                name=(parameters or {}).get('app_name','')
                req=tools.command('open '+name) if isinstance(name,str) else None
                if req and req['action'] in ('discover_app','open_claude','open_claude_code','brave_claude','open_agent','open_n8n'):
                    return tool(req)
                return previous(parameters,*args,**kwargs)
            original.handler=open_app
        registry._actions['jarvis_personal']=ActionRecord(name='jarvis_personal',tier='core',valid=True,
            description=('For tasks without a specified agent, including drafting, explaining and programming, use auto_task with the complete original request in text. Never use shell for these. '
            'For explicit requests to develop new JARVIS features or modify JARVIS across files, use upgrade_jarvis once with the entire concrete task in text. All phases run automatically, never ask to continue each phase. Use auto_model for automatic model selection. Use connect_github to sign in, github_status to check GitHub and install_upgrade only on an explicit install request. '
            'For explicit personal desktop requests use this instead of shell or other apps. Use discover_app with the exact spoken app name in text, including unfamiliar apps. Claude Pro is open_claude or brave_claude. Claude Code uses local Ollama. '
            'check_tools rescans installed tools. select_agent selects a Claude integration by exact name. open_agent opens the reverse engineering agent with the full requested task in text. Use learn_n8n for lessons, build_workflow for a manual local Ollama workflow, run_workflow for a named webhook. '
            'For file commands text is a filename. generate_document drafts locally from a topic. save_document saves supplied text exactly. save_last saves the last local tool answer. '
            'For privacy never include passwords or tokens. Pilot opens the review screen only.'),
            parameters={'type':'OBJECT','properties':{'action':{'type':'STRING','enum':tools.TOOLS},
                'text':{'type':'STRING','description':'Task, model, filename, message or document text'},
                'title':{'type':'STRING','description':'Document title or registered workflow name'},
                'format':{'type':'STRING','enum':['docx','pdf','md','txt']}},'required':['action']},handler=tool)
        return registry
    main.discover_actions=discover_with_local


def say(text):
    import sys,threading,subprocess
    def speak():
        try:
            if sys.platform=='win32':
                import pythoncom,win32com.client
                pythoncom.CoInitialize()
                try:win32com.client.Dispatch('SAPI.SpVoice').Speak(text[:600],16)
                finally:pythoncom.CoUninitialize()
            elif sys.platform=='darwin':
                subprocess.run(['say'],input=text[:600],text=True,timeout=65)
        except Exception:pass
    threading.Thread(target=speak,daemon=True).start()
