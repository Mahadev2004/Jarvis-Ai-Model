"""Apply the Vision palette to Qt pages, including dynamically populated Live panels."""
import re
from PyQt6.QtCore import QObject, QEvent, Qt, QSettings
from PyQt6.QtWidgets import QApplication, QWidget, QDialog, QFileDialog, QMenu
from PyQt6.QtGui import QColor,QPainter,QPen,QFont
from PyQt6.QtCore import QRectF
from glass import TINTS

PANELS = {"SetupOverlay","_HudOverlay","SettingsSheet","ResultPanel","HoloPanel","CommandFrame","PanelText","AudioDeviceOverlay", "CustomizeOverlay", "MemoryOverlay", "ProvidersOverlay",
          "PluginSettingsOverlay", "RemoteKeyOverlay", "PluginManagerOverlay",
          "AppearanceOverlay", "ConfirmBanner", "ClipboardPanel", "ContentPanel",
          "Connection", "LockScreen"}


def palette(tint, opacity):
    light, mid, cool = TINTS.get(tint,TINTS["Iris"])
    base = QColor(mid).darker(330).name()
    deep = QColor(cool).darker(460).name()
    edge = QColor(light).darker(225).name()
    colors = dict(BG=deep, PANEL=base, PANEL2=base, BORDER=edge, BORDER_B=edge,
                  BORDER_A=edge, PRI=light, PRI_DIM="#a5adc8", PRI_GHO=QColor(mid).darker(210).name(),
                  TEXT="#f0f3ff", TEXT_DIM="#abb6d2", TEXT_MED="#d2d7ee", WHITE="#ffffff",
                  DARK=deep, BAR_BG=base, GREEN="#77e4c1", RED="#ff91a6", ACC="#ffc680")
    css = """
    QWidget[visionPage="true"] {
      background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 BASE,stop:0.55 #14172e,stop:1 DEEP);
      border:1px solid EDGE; border-radius:17px; color:#f0f3ff;
    }
    QLabel,QCheckBox,QRadioButton,QGroupBox {color:#e1e6fc;background:transparent;}
    QPushButton,QToolButton {background:rgba(130,145,212,ALPHA);border:1px solid EDGE;
        border-radius:9px;color:#f2f4ff;padding:4px 8px;}
    QPushButton:hover,QToolButton:hover,QTabBar::tab:selected,QMenu::item:selected {background:ACTIVE;color:white;}
    QLineEdit,QPlainTextEdit,QTextEdit,QComboBox,QAbstractItemView,QSpinBox,QDoubleSpinBox {
      background:rgba(8,12,32,205);border:1px solid EDGE; border-radius:8px;
      selection-background-color:ACTIVE;color:#f0f3ff;padding:3px;}
    QComboBox QAbstractItemView {background:DEEP;}
    QLineEdit:focus,QTextEdit:focus,QPushButton:focus,QComboBox:focus {border:1px solid LIGHT;}
    QTabBar::tab {color:#dae0f4;background:BASE;padding:7px 10px;border-radius:7px;}
    QTabWidget::pane {border:1px solid EDGE;border-radius:10px;}
    QScrollArea,QScrollArea > QWidget > QWidget {background:transparent;border:none;}
    QScrollBar:vertical {background:transparent;width:7px;}
    QScrollBar::handle:vertical {background:EDGE;border-radius:3px;min-height:22px;}
    QProgressBar::chunk,QSlider::sub-page:horizontal {background:LIGHT;border-radius:3px;}
    QPushButton:disabled,QLabel:disabled {color:#959fb9;}
    QMenu,QToolTip,QMessageBox,QInputDialog,QFileDialog {background:DEEP;color:#f0f3ff;border:1px solid EDGE;}
    QMenu::item {padding:7px 16px;border-radius:6px;}
    QMenu::separator {height:1px;background:EDGE;margin:4px;}
    QHeaderView::section,QTableCornerButton::section {background:BASE;color:LIGHT;border:0;padding:5px;}
    QGroupBox {border:1px solid EDGE;border-radius:10px;margin-top:12px;padding-top:8px;}
    QGroupBox::title {subcontrol-origin:margin;padding:0 6px;color:LIGHT;}
    QProgressBar {background:DEEP;border:1px solid EDGE;border-radius:6px;color:white;text-align:center;}
    QCheckBox::indicator:checked,QRadioButton::indicator:checked {background:LIGHT;border:2px solid BASE;border-radius:6px;}
    QScrollBar:horizontal {background:transparent;height:8px;}
    QScrollBar::handle:horizontal {background:EDGE;border-radius:3px;min-width:26px;}
    QAbstractItemView::item:selected {background:ACTIVE;color:white;}
    QTextBrowser {background:DEEP;border:1px solid EDGE;color:#eef1ff;border-radius:10px;padding:8px;}
    QDialogButtonBox {background:transparent;}
    QLineEdit:disabled,QPlainTextEdit:disabled {color:#9299b8;}
    """
    for key,value in dict(BASE=base, DEEP=deep, EDGE=edge, LIGHT=light,
                          ACTIVE=colors["PRI_GHO"], ALPHA=str(max(30,opacity//3))).items():
        css = css.replace(key,value)
    return colors,css


class Pages(QObject):
    def __init__(self,app):
        super().__init__(app)
        self.busy = False
        self.refresh()
        app.installEventFilter(self)

    def refresh(self):
        prefs = QSettings("JarvisAbhay","Vision")
        self.tint = prefs.value("glassTint","Iris")
        if self.tint not in TINTS:self.tint="Iris"
        colors,self.css = palette(self.tint,prefs.value("glassOpacity",164,type=int))
        self.colors=colors
        self.mapping = {}
        try:
            from gui.theme import C
            if not hasattr(self,"original"):
                self.original={k:getattr(C,k) for k in colors if isinstance(getattr(C,k,None),str)}
            for k,v in self.original.items():
                self.mapping[v.lower()]=colors[k]
                self.mapping[getattr(C,k).lower()]=colors[k]
                setattr(C,k,colors[k])
        except (ImportError, AttributeError):
            pass
        for color in ("#0b1015","#07090f","#101829","#13162d","#121328","#070a16","#0c1220","#080c1d"):
            self.mapping[color]=colors["BG"]
        for color in ("#253453","#1e2542","#262947","#30345b","#141631","#10171d","#171a35"):
            self.mapping[color]=colors["PANEL"]
        self.mapping.update({"#00d4ff":colors["PRI"],"#8ffcff":colors["TEXT"],"#b69bff":colors["PRI"],"#c0acff":colors["PRI"],
                             "#584594":colors["PRI_GHO"],"#493774":colors["PRI_GHO"]})
        for w in QApplication.allWidgets():
            if w.isVisible() and w.property("visionPage"):
                self.apply(w)

    def adapt(self,w):
        current = w.styleSheet()
        if not current:
            return
        if getattr(w,"_vision_output",None) != current:
            w._vision_source = current
        source = w._vision_source
        css = re.sub(r"#[0-9a-fA-F]{6}\b", lambda m:self.mapping.get(m[0].lower(),m[0]),source)
        css = re.sub(r"border-radius:\s*0px", "border-radius:8px",css)
        if css != current:
            w._vision_output = css
            w.setStyleSheet(css)

    def apply(self,w):
        self.busy = True
        try:
            if not hasattr(w, "_vision_base"):
                w._vision_base = w.styleSheet()
                w.setProperty("visionPage", True)
                w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
            base = w._vision_base
            if type(w).__name__ in PANELS and type(w).__name__ not in ("Connection","SettingsSheet"):
                base = ""
            base=re.sub(r"#[0-9a-fA-F]{6}\b",lambda m:self.mapping.get(m[0].lower(),m[0]),base)
            w.setStyleSheet(base + self.css)
            w.setProperty("visionTint",self.tint)
            for child in w.findChildren(QWidget):
                if not child.property("visionPage"):
                    self.adapt(child)
        finally:
            self.busy = False

    def eventFilter(self,w,event):
        if event.type()==QEvent.Type.Paint:
            name=type(w).__name__
            if name=="FrameDecor":return True
            if name=="HoloPanel" and hasattr(w,"_header_widgets"):
                from glass import surface
                p=QPainter(w)
                if not p.isActive():return False
                try:
                    p.setRenderHint(QPainter.RenderHint.Antialiasing)
                    surface(p,QRectF(w.rect()).adjusted(1,1,-1,-1),self.tint,220,15)
                    if w._title:
                        end=min([b.x()-8 for b in w._header_widgets if b.isVisible()]+[w.width()-12])
                        p.setPen(QPen(QColor(self.colors["PRI"])))
                        p.setFont(QFont("Segoe UI",10,QFont.Weight.DemiBold))
                        label=w._title+("   ·   "+w._code if w._code else "")
                        p.drawText(14,21,p.fontMetrics().elidedText(label,Qt.TextElideMode.ElideRight,max(0,end-14)))
                finally:p.end()
                return True
            return False
        if self.busy or event.type() not in (QEvent.Type.Show,QEvent.Type.StyleChange):
            return False
        if not isinstance(w,QWidget):
            return False
        if isinstance(w,(QDialog,QMenu)) or type(w).__name__ in PANELS:
            if event.type() == QEvent.Type.Show:
                self.apply(w)
        elif w.styleSheet():
            parent = w.parentWidget()
            while parent is not None:
                if parent.property("visionPage"):
                    self.busy = True
                    try:
                        self.adapt(w)
                    finally:
                        self.busy = False
                    break
                parent = parent.parentWidget()
        return False


def install():
    app = QApplication.instance()
    if not hasattr(app,"vision_pages"):
        app.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs,True)
        app.vision_pages = Pages(app)
    return app.vision_pages
