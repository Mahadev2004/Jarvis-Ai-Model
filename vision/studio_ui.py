"""Additional user-initiated project actions. Keep provider keys out of the notebook."""
from pathlib import Path
from decimal import Decimal, InvalidOperation
import os
import json
from PyQt6.QtWidgets import QInputDialog,QFileDialog,QDialog,QVBoxLayout,QLabel,QDialogButtonBox
from PyQt6.QtGui import QDesktopServices,QPixmap
from PyQt6.QtCore import Qt,QUrl
import connections as api

ACTIONS=['Assign to worker','Worker queue','Cancel assignment','Queue PDF','Render queue','Render history','Open renders','Usage and costs','Set model pricing',
         'Connector catalogue','Inspect connector','Run connector','Start cloud desktop','View cloud desktop',
         'Cloud Python job','Cloud PDF','Stop cloud desktop','Telegram inbox','Telegram text reply','Telegram voice file',
         'Telegram record reply','Screen to Pilot','Review capture','Use last Pilot plan']


def operate(ui,p,action):
    studio=ui.studio
    cloud=ui.cloud
    editor=ui.editor.toPlainText().strip()
    if action in ('Assign to worker','Worker queue','Cancel assignment'):
        import project_mcp as m
        m.queue(ui.desk)
        if action=='Assign to worker':
            agents=[r['name'][6:] for r in ui.store.query("SELECT name FROM prefs WHERE project=? AND name LIKE 'agent/%'",(p,)) if 'Worker' in str(ui.desk.get(p,r['name']))]
            if not agents:raise ValueError('Connect a local agent with Worker permissions first.')
            row=ui.selected()
            name,ok=QInputDialog.getItem(ui,'Handoff','Worker',agents,0,False)
            if ok and ui.approve('Allow '+name+' to retrieve this task?',row['body']):
                m.assign(ui.desk,row,name)
                ui.state.setText('Waiting for the worker to claim its task.')
            return
        rows=ui.store.query('SELECT a.*,substr(r.body,1,80) AS title FROM assignments a JOIN records r ON r.id=a.ticket WHERE a.project=?',(p,))
        if action=='Worker queue':
            for r in rows:r.pop('lease')
            return ui.start(lambda:rows)
        if not rows:raise ValueError('No assignments.')
        labels=[r['agent']+' · '+r['title']+' · '+r['ticket'][:8] for r in rows]
        name,ok=QInputDialog.getItem(ui,'Cancel handoff','Assignment',labels,0,False)
        if ok:
            r=rows[labels.index(name)]
            ui.store.query('DELETE FROM assignments WHERE project=? AND agent=? AND ticket=?',(p,r['agent'],r['ticket']))
    elif action=='Queue PDF':
        studio.enqueue(p,ui.selected()['body'])
        ui.state.setText('Queued. Choose Render queue to produce the PDF.')
    elif action=='Render queue':
        ui.start(lambda:studio.render(p))
    elif action=='Render history':
        ui.start(lambda:studio.report(p))
    elif action=='Open renders':
        studio.folder.mkdir(exist_ok=True,parents=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(studio.folder)))
    elif action=='Usage and costs':
        ui.start(lambda:studio.costs(p))
    elif action=='Set model pricing':
        names=sorted({r['provider']+'/'+r['model'] for r in studio.costs(p)})
        if not names:raise ValueError('Run a cloud specialist first.')
        name,ok=QInputDialog.getItem(ui,'Pricing','Provider and model',names,0,False)
        if not ok:return
        raw,ok=QInputDialog.getText(ui,'Rates','USD per million tokens, input and output separated by a comma')
        if not ok:return
        try:rates=[Decimal(x.strip()) for x in raw.split(',')]
        except InvalidOperation:raise ValueError('Enter two numbers.')
        if len(rates)!=2 or any(not x.is_finite() or x<0 or x>100000 for x in rates):raise ValueError('Invalid rates.')
        prices=ui.desk.get(p,'rates',{})
        prices[name]=list(map(str,rates))
        ui.desk.put(p,'rates',prices)
        ui.state.setText('Pricing saved for future specialist calls.')
    elif action=='Connector catalogue':
        cursor,ok=QInputDialog.getText(ui,'Composio','Page cursor (leave blank for first page)')
        if ok:ui.start(lambda:api.catalog(cursor=cursor.strip()))
    elif action in ('Inspect connector','Run connector'):
        slug,ok=QInputDialog.getText(ui,'Composio','Tool slug')
        if not ok:return
        slug=slug.strip().upper()
        if action=='Inspect connector':
            return ui.start(lambda:api.catalog(slug))
        data=json.loads(editor or '{}')
        destination=api.env('COMPOSIO_ACCOUNT_ID')
        if ui.approve('Execute '+slug+' on '+destination+'? This may change external data.',
                      json.dumps(data,indent=2,ensure_ascii=False)):
            ui.start(lambda:api.catalog(slug,data))
    elif action=='Start cloud desktop':
        if ui.approve('Launch a billable E2B desktop for five minutes?',
                'Uses E2B_API_KEY. First use downloads the desktop SDK into your profile. The session is temporary.'):
            ui.start(cloud.launch)
    elif action=='View cloud desktop':
        if not cloud.url:raise ValueError('Start a cloud desktop first.')
        if ui.approve('Open the temporary stream in your browser?', 'Keep the stream URL private.'):
            QDesktopServices.openUrl(QUrl(cloud.url))
    elif action=='Cloud PDF':
        from compute import render_cloud
        if not cloud.sandbox:raise ValueError('Start a cloud desktop first.')
        rows=ui.store.query("SELECT * FROM renders WHERE project=? AND state='Queued' ORDER BY rowid LIMIT 20",(p,))
        if not rows:raise ValueError('Queue a PDF first.')
        titles=[r['id'][:8]+' · '+r['body'][:65] for r in rows]
        name,ok=QInputDialog.getItem(ui,'Hosted render','Queued job',titles,0,False)
        if not ok:return
        row=rows[titles.index(name)]
        if ui.approve('Send this project name and record to the E2B desktop to render?',p+'\n'+row['body']):
            ui.start(lambda:render_cloud(studio,cloud,p,row))
    elif action=='Cloud Python job':
        if not editor:raise ValueError('Write Python code in the editor first.')
        if ui.approve('Send and run this code on the hosted desktop?',editor):
            ui.start(lambda:cloud.execute(editor))
    elif action=='Stop cloud desktop':
        if ui.approve('Destroy the temporary desktop?', 'Unsaved files and running jobs will be lost.'):
            ui.start(cloud.stop)
    elif action.startswith('Telegram'):
        who=api.env('JARVIS_TELEGRAM_CHAT')
        if action=='Telegram inbox':
            if ui.approve('Read the latest pending message from '+who+'?',
                    'Uses the configured private bot. Voice notes are sent to the configured AI provider for transcription.'):
                ui.start(api.receive)
        elif action=='Telegram text reply':
            if editor and ui.approve('Send a Telegram message to '+who+'?',editor):
                ui.start(lambda:api.reply(editor))
        elif action=='Telegram voice file':
            file,_=QFileDialog.getOpenFileName(ui,'Voice recording','','Audio (*.ogg *.mp3 *.m4a)')
            if file and ui.approve('Send this recording to '+who+'?',file):
                ui.start(lambda:api.send_audio(Path(file)))
        elif ui.approve('Record and send ten seconds to '+who+'?', 'Recording starts immediately and sends automatically.'):
            ui.start(api.voice_reply)
    elif action=='Screen to Pilot':
        if not editor:raise ValueError('Enter a goal in the editor.')
        from PIL import ImageGrab
        if not ui.approve('Capture the primary display in three seconds?', 'Switch to the target app. You can review the image before sharing.'):return
        def capture():
            import time
            time.sleep(3)
            ui.capture=ImageGrab.grab()
            return 'Captured locally. Select Review capture to inspect it.'
        ui.capture=None
        ui.plan=None
        ui.start(capture)
    elif action=='Review capture':
        img=getattr(ui,'capture',None)
        if img is None or not editor:raise ValueError('Enter a goal and use Screen to Pilot first.')
        from PIL.ImageQt import ImageQt
        box=QDialog(ui)
        box.setWindowTitle('Share this image and goal with your configured AI provider?')
        layout=QVBoxLayout(box)
        label=QLabel()
        label.setPixmap(QPixmap.fromImage(ImageQt(img)).scaled(850,470,Qt.AspectRatioMode.KeepAspectRatio))
        layout.addWidget(label)
        goal=QLabel()
        goal.setTextFormat(Qt.TextFormat.PlainText)
        goal.setText(editor)
        goal.setWordWrap(True)
        layout.addWidget(goal)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Yes|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(box.accept)
        buttons.rejected.connect(box.reject)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setDefault(True)
        layout.addWidget(buttons)
        ui.capture=None
        if box.exec():
            def generate():
                ui.plan=api.plan(img,editor)
                return ui.plan
            ui.start(generate)
    elif action=='Use last Pilot plan':
        if not getattr(ui,'plan',None):raise ValueError('Review a capture and generate a plan first.')
        if ui.approve('Replace the editor text with these draft actions?',ui.plan):
            ui.editor.setPlainText(ui.plan)
            ui.operation.setCurrentText('Pilot routine')
