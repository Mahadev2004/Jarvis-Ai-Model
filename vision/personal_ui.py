"""F10 personal assistant controls, sharing the Projects database and Live window."""
import os
import json
import threading
import time
import re
import ssl
from pathlib import Path
from PyQt6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QTabWidget,QWidget,
    QPlainTextEdit,QComboBox,QFileDialog,QInputDialog,QLineEdit,QListWidget,QMessageBox,QCheckBox)
from PyQt6.QtCore import Qt,pyqtSignal
from PyQt6.QtGui import QPixmap
import personal
import personal_link
import personal_pilot
import personal_accounts as accounts
import project_hub


class Center(QDialog):
    finished_job=pyqtSignal(str)
    progress=pyqtSignal(str)
    question=pyqtSignal(object)
    mark=pyqtSignal(int,int)
    relay_update=pyqtSignal(str)

    def __init__(self,stage):
        super().__init__(stage)
        self.stage=stage
        self.busy=False
        self.saved_review=None
        self.recovering=False
        self.stop=threading.Event()
        self.jobs=personal.Jobs(project_hub.Notebook())
        self.peer=personal_link.Link(stage.incoming.emit,lambda:stage.personal_allowed)
        self.setWindowTitle('JARVIS   /   Personal')
        self.setStyleSheet(stage.styleSheet()+"""
        QDialog{background:#13162d;color:#ebeeff}
        QTabWidget::pane{border:1px solid #424565;border-radius:12px}
        QTabBar::tab{background:#262947;color:#c5ceef;padding:10px}
        QTabBar::tab:selected{background:#584594;color:white}
        QListWidget,QComboBox,QLineEdit,QPlainTextEdit{background:#141631;color:#efeeff;
          padding:7px;border:1px solid #414369;border-radius:9px}
        QPushButton{background:#30345b;color:#f1efff;padding:8px;border-radius:9px}
        QPushButton:hover{background:#574a91}
        QLabel,QCheckBox{color:#c4ceec}
        """)
        self.resize(830,640)
        root=QVBoxLayout(self)
        def row(layout,*items):
            line=QHBoxLayout()
            for item in items:line.addWidget(item)
            layout.addLayout(line)
        def btn(name,fn):
            b=QPushButton(name)
            b.setAutoDefault(False)
            b.clicked.connect(lambda:self.safe(fn))
            return b
        def combo(values):
            c=QComboBox()
            c.addItems(values)
            return c
        self.project=combo(sorted({'Personal',*self.jobs.db.projects(),*[r['project'] for r in self.jobs.q('SELECT project FROM personal_jobs UNION SELECT project FROM personal_events')]}))
        self.project.setEditable(True)
        self.project.lineEdit().setMaxLength(64)
        row(root,QLabel('Project'),self.project,btn('Refresh',self.reload),btn('Stop',self.cancel))
        self.tabs=QTabWidget()
        root.addWidget(self.tabs,3)
        def page(title):
            w=QWidget()
            self.tabs.addTab(w,title)
            return QVBoxLayout(w)
        jobs=page('Tasks')
        self.tasks=QListWidget()
        self.editor=QPlainTextEdit()
        self.editor.setMaximumHeight(92)
        self.editor.setPlaceholderText('Enter a request. Local only keeps it on this computer.')
        self.engine=combo(personal.ROUTES)
        self.urgent=QCheckBox('Priority')
        jobs.addWidget(self.tasks)
        jobs.addWidget(self.editor)
        row(jobs,self.engine,self.urgent,btn('Queue',self.enqueue),btn('Run / retry selected',self.run),btn('Cancel job',self.cancel_job))
        pilot=page('Pilot')
        self.goal=QPlainTextEdit()
        self.goal.setPlaceholderText('What should Pilot accomplish on the primary screen?')
        self.vision=QLineEdit()
        self.vision.setPlaceholderText('Enter auto for local vision, a model name, or leave blank for Gemini.')
        from pilot_cursor import Cursor
        self.cursor_overlay=Cursor()
        self.mark.connect(self.cursor_overlay.mark)
        self.continuous=QCheckBox("Continuous · up to 120 decisions / 30 minutes · review clicks and typing")
        pilot.addWidget(self.continuous)
        pilot.addWidget(QLabel("Default 12 decisions / 3 minutes · Esc to stop. Local vision keeps frames on this PC."))
        pilot.addWidget(self.goal)
        pilot.addWidget(self.vision)
        row(pilot,btn('Start Pilot',self.pilot),btn('Stop Pilot',self.cancel))
        rules=page('Automations')
        self.rules=QListWidget()
        self.kind=combo(['Folder','Git commit','Claude finished','Daily','Battery','GPU','Memory','Connection','Gmail','Calendar','GitHub','CI failure','Outlook'])
        self.action=combo(['Notify','Create task','Local summary'])
        rules.addWidget(self.rules)
        row(rules,self.kind,self.action,btn('Add rule',self.add_rule),btn('Remove',self.remove_rule))
        acct=page('Accounts')
        self.provider=combo(accounts.ACCOUNTS)
        self.resource=combo(['Gmail','Calendar','Drive','Sheets','GitHub','CI failure','Outlook','Outlook calendar','OneDrive'])
        row(acct,self.provider,btn('Connect',self.connect_account),btn('Check',self.status),btn('Disconnect',self.disconnect_account))
        row(acct,self.resource,btn('Read',self.read))
        acct.addWidget(QLabel('Slack and Notion use Composio. Enter a tool slug and review its JSON arguments below.'))
        self.slug=QLineEdit()
        self.slug.setPlaceholderText('Example · NOTION_SEARCH_NOTION_PAGE')
        self.arguments=QPlainTextEdit('{}')
        row(acct,self.slug,btn('Inspect tool',lambda:self.connector(False)),btn('Review request',lambda:self.connector(True)))
        acct.addWidget(self.arguments)
        devices=page('Devices')
        devices.addWidget(QLabel('Offer a local Ollama model for one hour on a trusted private network.'))
        row(devices,btn('Resources',self.resources),btn('Offer compute',self.host),btn('Pair',self.pair),btn('Disconnect all',self.unpair))
        devices.addStretch()
        import tool_center
        tool_center.setup(self,page,row,btn)
        import ultron_tools as extra
        extras=page("Activity")
        self.relay_stop=threading.Event()
        self.relay_thread=None
        self.relay_label=QLabel("Telegram off · no message content is logged to disk")
        self.relay_label.setWordWrap(True)
        self.relay_label.setTextFormat(Qt.TextFormat.PlainText)
        self.relay_update.connect(self.relay_label.setText)
        extras.addWidget(self.relay_label)
        row(extras,btn("Inbox",lambda:self.telegram(False)),btn("Local replies",lambda:self.telegram(True)),btn("Stop relay",self.stop_relay))
        row(extras,btn("App usage",lambda:self.begin(extra.usage)),btn("Agent history",lambda:self.output.setPlainText(extra.report(self.jobs,self.name()))))
        row(extras,btn("Gmail draft",lambda:self.draft("Email")),btn("Calendar draft",lambda:self.draft("Calendar")))
        extras.addWidget(QLabel("Drafts use the text from Tasks. Review in your browser before sending or saving."))
        self.output=QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText('Responses and checkpoints appear here.')
        root.addWidget(self.output,2)
        self.note=QLabel('Ready')
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        root.addWidget(self.note)
        self.tasks.currentRowChanged.connect(self.describe)
        self.project.currentTextChanged.connect(lambda:self.safe(self.reload))
        self.finished_job.connect(self.complete)
        self.progress.connect(self.note.setText)
        self.question.connect(self.review)
        self.reload()

    def safe(self,fn):
        try:fn()
        except ValueError as exc:self.note.setText(str(exc)[:180])
        except Exception:self.note.setText('Action unavailable. Check settings and permissions.')

    def name(self):
        return self.project.currentText().strip() or 'Personal'

    def reload(self):
        p=self.name()
        self.tasks.clear()
        self.rows=self.jobs.rows(p)
        for r in self.rows:
            self.tasks.addItem(('★ ' if r['priority'] else '')+r['state']+' · '+r['route']+' · '+r['body'][:68].replace('\n',' '))
        self.events=self.jobs.q('SELECT * FROM personal_events WHERE project=?',(p,))
        self.rules.clear()
        for e in self.events:self.rules.addItem(e['kind']+' · '+e['value']+' → '+e['action'])

    def describe(self,i):
        if i<0:return
        r=self.rows[i]
        self.output.setPlainText(r['body']+'\n\n'+r['result'])
        if r['route'] in personal.ROUTES:self.engine.setCurrentText(r['route'])

    def selected(self):
        i=self.tasks.currentRow()
        if i<0:raise ValueError('Select a task first.')
        return self.rows[i]

    def enqueue(self):
        key=self.jobs.add(self.name(),self.editor.toPlainText(),self.engine.currentText(),priority=int(self.urgent.isChecked()))
        self.editor.clear()
        self.reload()
        self.tasks.setCurrentRow(next(i for i,r in enumerate(self.rows) if r['id']==key))

    def cancel_job(self):
        self.jobs.cancel(self.selected()['id'])
        self.reload()
        self.note.setText('Pending work cancelled. A request already sent may still finish at the provider.')

    def suspend(self):
        if not self.stop.is_set():
            self.stop.suspended=True
            self.stop.set()
        if self.busy:self.stage.recovery.start(2500)

    def cancel(self):
        self.stop.suspended=False
        self.stop.set()
        self.note.setText('Stop requested. Sent requests cannot be recalled.')

    def approve(self,title,text):
        box=QMessageBox(self)
        box.setWindowTitle('Review')
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(title)
        box.setInformativeText(text[:500])
        box.setDetailedText(text)
        box.setStandardButtons(QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        return box.exec()==QMessageBox.StandardButton.Yes

    def begin(self,fn):
        if self.busy:raise ValueError('Wait for the current job.')
        self.stop.suspended=False
        self.stop.clear()
        self.busy=True
        self.note.setText('Working…')
        def work():
            try:
                result=fn()
                if not isinstance(result,str):result=json.dumps(result,indent=2,ensure_ascii=False)
            except ValueError as exc:
                result=str(exc)[:240] if type(exc)==ValueError else 'Invalid response. Check the provider configuration.'
            except Exception as exc:
                result=type(exc).__name__+' · Could not finish. Check the model, account, connection and permissions.'
            self.finished_job.emit(result[:60000])
        threading.Thread(target=work,daemon=True).start()

    def complete(self,text):
        self.saved_review=None
        self.recovering=False
        self.busy=False
        self.safe(self.reload)
        self.output.setPlainText(text)
        self.note.setText('Ready')
        if getattr(self,'speak_next',False):
            self.speak_next=False
            import tool_center
            tool_center.say(text)
        if not self.isVisible():self.stage.phone_notice('F10 · Personal job finished')

    def ask(self,title,text,image=None):
        ready=threading.Event()
        details={'title':title,'text':text,'image':image,'ready':ready,'approved':False}
        self.question.emit(details)
        while not ready.wait(.1):
            if self.stop.is_set():return False
        return details['approved'] and not self.stop.is_set()

    def pick(self,options):
        item={'options':options,'ready':threading.Event()}
        self.question.emit(item)
        while not item['ready'].wait(.1):
            if self.stop.is_set():return None
        return item.get('choice')

    def show_saved_review(self):
        item=self.saved_review
        if not item or not self.stage.win.isVisible() or not self.stage.ready_personal():return
        self.saved_review=None
        if self.stop.is_set():return
        self.stage.open_personal()
        self.review(item)

    def review(self,item):
        if (self.recovering
                and not self.stage.win.isVisible() and not self.stop.is_set()):
            self.saved_review=item
            self.stage.phone_notice('Upgrade ready for review. Open JARVIS to inspect the changes.')
            return
        try:
            if self.stop.is_set() or not self.stage.personal_allowed:return
            if 'options' in item:
                labels=[str(i+1)+' · '+app.name+' · '+app.kind+' · '+app.target for i,app in enumerate(item['options'])]
                choice,ok=QInputDialog.getItem(self,'Installed apps','Select the app to open',labels,0,False)
                if ok:item['choice']=item['options'][labels.index(choice)]
                return
            if item['image'] is None:
                item['approved']=self.approve(item['title'],item['text'])
                return
            from PIL.ImageQt import ImageQt
            from PyQt6.QtWidgets import QDialogButtonBox
            d=QDialog(self)
            layout=QVBoxLayout(d)
            d.setWindowTitle(item['title'])
            preview=QLabel()
            preview.setPixmap(QPixmap.fromImage(ImageQt(item['image'])).scaled(760,410,Qt.AspectRatioMode.KeepAspectRatio))
            layout.addWidget(preview)
            label=QLabel()
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setText(item['text'])
            label.setWordWrap(True)
            layout.addWidget(label)
            buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Yes|QDialogButtonBox.StandardButton.Cancel)
            buttons.accepted.connect(d.accept)
            buttons.rejected.connect(d.reject)
            buttons.button(QDialogButtonBox.StandardButton.Cancel).setDefault(True)
            layout.addWidget(buttons)
            item['approved']=bool(d.exec())
        finally:item['ready'].set()

    def run(self):
        row=self.selected()
        requested=self.engine.currentText()
        if row['route']=='Pilot':
            self.goal.setPlainText(row['body'])
            self.tabs.setCurrentIndex(1)
            self.note.setText('Review the target and restart from the current screen. Past actions will not replay.')
            return
        if row['state'] not in ('Queued','Interrupted','Failed'):raise ValueError('Choose queued, interrupted or failed work.')
        def work():
            engine,model,stats=personal.route(row['body'],requested)
            label=engine+' '+model
            if engine in ("OmniRoute","NVIDIA"):label+=" · may send to a paid external provider"
            if engine=='Paired computer':
                if not self.peer.remote:return 'Pair a computer under Devices first.'
                label+=' '+self.peer.remote[0]
            if not self.ask('Run with '+label+'?',row['body']+'\n\n'+str(stats)):return 'Cancelled before dispatch.'
            return self.jobs.run(row['id'],engine,model,self.peer)
        self.begin(work)

    def draft(self,kind):
        import ultron_tools,webbrowser
        body=self.editor.toPlainText().strip()
        if not body or len(body)>1500:raise ValueError("Enter 1–1500 characters under Tasks.")
        title,ok=QInputDialog.getText(self,kind,"Title")
        if ok and self.approve("Open this draft in Google? The text will be in browser history.",title+"\n"+body):
            if not webbrowser.open(ultron_tools.draft(kind,title[:150],body)):raise ValueError("Check your browser.")

    def stop_relay(self):
        self.relay_stop.set()
        self.relay_label.setText("Stopping · waiting for any current request")

    def telegram(self,automatic):
        import ultron_tools
        if self.relay_thread and self.relay_thread.is_alive():raise ValueError("Stop the current relay and wait for it to finish.")
        detail="Read text and short voice notes from your configured Telegram private owner chat while JARVIS runs, including while this window is hidden. This consumes pending bot updates."
        if automatic:detail+=" Send automatic text replies to that private chat using local Ollama. No desktop tools."
        if not self.approve("Start Telegram relay?",detail):return
        self.relay_stop.clear()
        self.relay_label.setText("Polling Telegram · "+("local replies" if automatic else "inbox only"))
        def run():
            ultron_tools.relay(self.relay_stop,self.relay_update.emit,automatic)
            if self.relay_stop.is_set():self.relay_update.emit("Relay stopped")
        self.relay_thread=threading.Thread(target=run,daemon=True)
        self.relay_thread.start()

    def pilot(self):
        goal=self.goal.toPlainText().strip()
        model=self.vision.text().strip()
        if self.busy or not goal:raise ValueError('Enter a goal and wait for other jobs to finish.')
        continuous=self.continuous.isChecked()
        if model.lower()=="auto":
            models=personal.ollama_models()
            personal.inspect_models(models)
            model=personal.select_model([m for m in models if "vision" in personal.CAPABILITIES.get((m["name"],m.get("digest")),())],personal.resources())
            if not model:raise ValueError("No available local vision model. Choose one explicitly.")
        target='local Ollama '+model if model else 'Google Gemini' 
        if not self.approve('Allow repeated primary-screen captures for '+target+'?',
            'Switch to the target app within 3 seconds. Keep sensitive material off screen. Scrolling and pointer moves are automatic. Review clicks and typing. Hold Escape on Windows, move to a corner or say Stop Pilot.\n'+goal):return
        key=self.jobs.add(self.name(),goal,'Pilot',model)
        self.jobs.start(key,'Pilot',model)
        def confirm(action,reason,image):
            if action[0]=='click':
                from PIL import ImageDraw
                image=image.copy()
                x,y=action[1:]
                ImageDraw.Draw(image).ellipse((x-16,y-16,x+16,y+16),outline='red',width=4)
            return self.ask('Approve this action? Refocus the target immediately after Yes.',str(action)+'\n'+reason,image)
        def checkpoint(action):
            if self.stop.is_set() or not self.stage.personal_allowed:raise ValueError('Stopped')
            import ultron_tools
            ultron_tools.trace(self.jobs,key,action)
            self.progress.emit("Pilot · "+action)
            if not self.jobs.q("UPDATE personal_jobs SET result=?,updated=? WHERE id=? AND state='Running'",
                               ('Last attempted step · '+action,int(time.time()),key)):raise ValueError('Cancelled')
        def work():
            try:
                result=personal_pilot.loop(goal,model,self.stop,confirm,checkpoint,seconds=1800 if continuous else 180,continuous=continuous,point=self.mark.emit)
                self.jobs.finish(key,result)
                return result
            except Exception as exc:
                result=str(exc)[:300] if type(exc)==ValueError else 'Paused. Check display, model and input permissions.'
                self.jobs.finish(key,result,'Interrupted')
                return result
        self.begin(work)

    def add_rule(self):
        kind=self.kind.currentText()
        value=''
        if kind in ('Folder','Git commit'):
            value=QFileDialog.getExistingDirectory(self,'Choose trusted folder')
            if not value:return
        if kind in ('Battery','GPU','Memory'):
            value,ok=QInputDialog.getInt(self,kind,'Threshold in '+('GB available' if kind=='Memory' else 'percent'),{'Battery':20,'GPU':90,'Memory':3}[kind],1,100)
            if not ok:return
        if kind in ('CI failure','Gmail','Daily'):
            value,ok=QInputDialog.getText(self,kind,{'CI failure':'owner/repository','Gmail':'Optional Gmail filter','Daily':'Local time HH:MM'}[kind])
            if not ok:return
            if kind=='Daily' and not re.fullmatch('([01][0-9]|2[0-3]):[0-5][0-9]',value):raise ValueError('Use 24-hour HH:MM.')
        if not self.approve('Enable '+kind+' polling?',self.action.currentText()+' · '+str(value)+'\nEvent labels may appear in notifications and local job history. Connection checks contact Google.'):return
        self.jobs.watch(self.name(),kind,str(value),self.action.currentText())
        self.reload()

    def remove_rule(self):
        i=self.rules.currentRow()
        if i>=0:self.jobs.q('DELETE FROM personal_events WHERE id=?',(self.events[i]['id'],))
        self.reload()

    def connect_account(self):
        name=self.provider.currentText()
        if name=='Google':value=QFileDialog.getOpenFileName(self,'Desktop OAuth client','','JSON (*.json)')[0]
        else:
            value,ok=QInputDialog.getText(self,name,'Composio auth config ID' if name in ('Slack','Notion') else 'Public OAuth application client ID')
            if not ok:return
        if value:self.begin(lambda:accounts.connect(name,value,self.progress.emit,self.stop))

    def status(self):
        name=self.provider.currentText()
        self.begin(lambda:name+(' · saved locally' if accounts.saved(name) else ' · no saved grant'))

    def disconnect_account(self):
        name=self.provider.currentText()
        if self.approve('Remove local '+name+' connection?', 'Provider-side revocation is separate.'):
            self.begin(lambda:accounts.disconnect(name))

    def read(self):
        kind=self.resource.currentText()
        value=''
        if kind in ('CI failure','Sheets'):
            value,ok=QInputDialog.getText(self,kind,'owner/repository' if kind=='CI failure' else 'Spreadsheet ID')
            if not ok:return
        self.begin(lambda:accounts.read(kind,value))

    def connector(self,execute):
        import connections
        name=self.provider.currentText()
        slug=self.slug.text().strip().upper()
        if name not in ('Slack','Notion') or not slug.startswith(name.upper()+'_'):raise ValueError('Choose the matching Slack or Notion tool.')
        data=json.loads(self.arguments.toPlainText()) if execute else None
        if execute and not self.approve('Send this '+name+' request? It may change external data.',slug+'\n'+json.dumps(data)):return
        self.begin(lambda:connections.catalog(slug,data,account=accounts.saved(name)['account']))

    def resources(self):
        def info():
            stats=personal.resources()
            try:stats['Ollama']=[m['name'] for m in personal.ollama_models()]
            except Exception:stats['Ollama']='Unavailable'
            return stats
        self.begin(info)

    def host(self):
        address,ok=QInputDialog.getText(self,'Private computer','This computer’s private IPv4 address')
        if not ok:return
        models=[m['name'] for m in personal.ollama_models()]
        model,ok=QInputDialog.getItem(self,'Local model','Share this model',models,0,False)
        if not ok:return
        if self.approve('Allow text inference for one hour?', 'Only share the invitation with your other computer. Anyone with it on the network can use this model until disconnected.'):
            invitation=self.peer.host(address,model)
            QInputDialog.getMultiLineText(self,'Private invitation','Copy securely to your other computer, then clear the clipboard.',invitation)

    def pair(self):
        raw,ok=QInputDialog.getMultiLineText(self,'Pair','Paste the private invitation from your computer.')
        if ok:self.note.setText('Configured '+self.peer.pair(raw)+'. Select Paired computer in Tasks.')

    def unpair(self):
        self.peer.stop()
        self.note.setText('Device sessions closed.')
