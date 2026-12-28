"""Project panels share the local notebook and have no remote service dependencies."""
import os
import math
import json
from PyQt6.QtCore import Qt, QProcess, QTimer
from PyQt6.QtGui import QColor, QPen, QBrush
from PyQt6.QtWidgets import (QSlider,QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QLineEdit,
    QInputDialog,QFormLayout,QPlainTextEdit,QListWidget,QComboBox,QGraphicsScene,
    QGraphicsView,QGraphicsItem,QLabel,QDialogButtonBox,QFileDialog,QMessageBox)
from native_workspace import ROLES


def panel(ui,title):
    d=QDialog(ui)
    d.setWindowTitle(title)
    d.resize(760,520)
    d.setSizeGripEnabled(True)
    d.layout_box=QVBoxLayout(d)
    d.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    key='panel/'+title
    pos=ui.desk.get(ui.name(),key)
    p=ui.name()
    if pos:
        d.setGeometry(*pos)
        if not any(screen.availableGeometry().intersects(d.frameGeometry()) for screen in ui.screen().virtualSiblings()):
            d.move(ui.pos())
    d.finished.connect(lambda _:ui.guard(lambda:ui.desk.put(p,key,list(d.geometry().getRect()))))
    return d


def modules(ui):
    p=ui.name()
    desk=ui.desk
    d=panel(ui,'Business · '+p)
    choose=QComboBox()
    choose.addItems(desk.modules(p))
    view=QListWidget()
    metrics=QPlainTextEdit()
    metrics.setReadOnly(True)
    metrics.setMaximumHeight(140)
    def reload():
        cards=desk.cards(p,choose.currentText())
        view.clear()
        view.keys=list(cards)
        for c in cards.values():
            view.addItem('  ·  '.join(c.values()))
        metrics.setPlainText(json.dumps(desk.metrics(p),ensure_ascii=False,indent=2))
    def custom():
        name,ok=QInputDialog.getText(d,'New module','Module name')
        if not ok:return
        fields,ok=QInputDialog.getText(d,'Fields','Comma-separated column names')
        if ok:
            desk.module(p,name.strip(),[f.strip() for f in fields.split(',')])
            choose.addItem(name.strip())
            choose.setCurrentText(name.strip())
    def edit(existing):
        name=choose.currentText()
        if existing and view.currentRow()<0:return
        key=view.keys[view.currentRow()] if existing else None
        card=desk.cards(p,name).get(key,{})
        form=QDialog(d)
        form.setWindowTitle(name)
        layout=QFormLayout(form)
        fields={}
        for f in desk.modules(p)[name]:
            fields[f]=QLineEdit(card.get(f,''))
            fields[f].setMaxLength(512)
            layout.addRow(f,fields[f])
        btn=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        btn.accepted.connect(form.accept)
        btn.rejected.connect(form.reject)
        layout.addRow(btn)
        if form.exec():
            desk.save(p,name,{f:w.text() for f,w in fields.items()},key)
            reload()
    def checked(fn):
        try:fn()
        except (ValueError,OSError) as exc:QMessageBox.warning(d,'Check entry',str(exc))
    bar=QHBoxLayout()
    bar.addWidget(choose)
    for label,fn in [('Add record',lambda:edit(False)),('Edit',lambda:edit(True)),('New module',custom)]:
        b=QPushButton(label)
        b.clicked.connect(lambda _,fn=fn:checked(fn))
        bar.addWidget(b)
    choose.currentTextChanged.connect(reload)
    d.layout_box.addLayout(bar)
    d.layout_box.addWidget(view)
    d.layout_box.addWidget(metrics)
    reload()
    d.show()


def graph(ui,team=False):
    p=ui.name()
    desk=ui.desk
    d=panel(ui,('Team' if team else 'Knowledge')+' · '+p)
    scene=QGraphicsScene(d)
    view=QGraphicsView(scene)
    view.setBackgroundBrush(QColor('#121229'))
    d.layout_box.addWidget(QLabel('Drag cards to arrange. Hover for details. Layout saves on close.'))
    d.layout_box.addWidget(view)
    key='team' if team else 'canvas'
    saved=desk.get(p,key,{})
    if team:
        history=desk.history(p)
        rows=[('Desk',p,'Project')] + [(role,role+' · '+next((r['state'] for r in history if r['role']==role),'Idle'),desc) for role,desc in ROLES.items()]
        pairs=[('Desk',role) for role in ROLES]
    else:
        rows=[(r['id'],r['body'].splitlines()[0][:22],r['body']) for r in desk.nodes(p)[-200:]]
        pairs=desk.graph(p)['links']
    items={}
    for i,(k,label,body) in enumerate(rows):
        box=scene.addRect(0,0,188,42,QPen(QColor('#8678de')),QBrush(QColor('#302d54')))
        box.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable)
        txt=scene.addSimpleText(label[:23])
        txt.setBrush(QColor('#eff5ff'))
        txt.setParentItem(box)
        txt.setPos(6,10)
        txt.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        box.setToolTip('<pre>'+__import__('html').escape(body[:600])+'</pre>')
        box.setPos(*saved.get(k,[215*(i%3),92*(i//3)]))
        items[k]=box
    lines=[]
    for a,b in pairs:
        if a in items and b in items:
            line=scene.addLine(0,0,0,0,QPen(QColor('#75cee5'),2))
            line.setZValue(-1)
            lines.append((line,items[a],items[b]))
    def redraw():
        for line,a,b in lines:
            line.setLine(a.x()+94*a.scale(),a.y()+21*a.scale(),b.x()+94*b.scale(),b.y()+21*b.scale())
    if team:
        toggle=QPushButton('3D orbit')
        toggle.setCheckable(True)
        angle=QSlider(Qt.Orientation.Horizontal)
        angle.setRange(-180,180)
        angle.setEnabled(False)
        flat={}
        def rotate():
            for i,card in enumerate(items.values()):
                if not i:
                    card.setPos(210,155)
                    continue
                theta=2*math.pi*(i-1)/len(ROLES)+math.radians(angle.value())
                z=math.sin(theta)
                factor=1/(1.25-.32*z)
                card.setScale(factor)
                card.setPos(305+factor*(320*math.cos(theta)-94),176+factor*(162*z-21))
                card.setZValue(z+1)
            redraw()
        def switch(on):
            angle.setEnabled(on)
            for k,card in items.items():
                card.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable,not on)
                if on:
                    flat[k]=card.pos()
                else:
                    card.setScale(1)
                    card.setZValue(0)
                    card.setPos(flat[k])
            if on:rotate()
            redraw()
        toggle.toggled.connect(switch)
        angle.valueChanged.connect(rotate)
        d.layout_box.addWidget(toggle)
        d.layout_box.addWidget(angle)
    timer=QTimer(d)
    timer.timeout.connect(redraw)
    timer.start(50)
    redraw()
    def save(_):
        timer.stop()
        if team and toggle.isChecked():switch(False)
        ui.guard(lambda:desk.put(p,key,{k:[a.x(),a.y()] for k,a in items.items()}))
    d.finished.connect(save)
    d.show()


def terminal(ui):
    path=QFileDialog.getExistingDirectory(ui,'Trusted working folder')
    if not path:return
    d=panel(ui,'Command console')
    out=QPlainTextEdit()
    out.setReadOnly(True)
    out.setMaximumBlockCount(3000)
    cmd=QLineEdit()
    cmd.setPlaceholderText('Type a command and press Enter. Runs as your user.')
    proc=QProcess(d)
    proc.setWorkingDirectory(path)
    proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
    def read():
        out.insertPlainText(bytes(proc.readAllStandardOutput()).decode(errors='replace'))
        out.verticalScrollBar().setValue(out.verticalScrollBar().maximum())
    proc.readyReadStandardOutput.connect(read)
    def submit():
        if proc.state()!=QProcess.ProcessState.Running:return
        text=cmd.text()
        if text and ui.approve('Run in local shell as your user?',text):
            proc.write((text+'\n').encode())
            cmd.clear()
    cmd.returnPressed.connect(submit)
    proc.finished.connect(lambda *_:cmd.setEnabled(False))
    d.layout_box.addWidget(QLabel(path))
    d.layout_box.addWidget(out)
    d.layout_box.addWidget(cmd)
    d.finished.connect(lambda _:proc.kill())
    if os.name=='nt':proc.start('cmd.exe',['/D','/Q'])
    else:proc.start('/bin/sh',[])
    d.show()
