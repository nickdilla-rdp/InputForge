"""Современный русскоязычный интерфейс InputForge на Qt 6."""
import copy
import os
import queue
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, QPoint, QSize, QTranslator, QLibraryInfo, qInstallMessageHandler
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap, QRadialGradient, QShortcut, QKeySequence, QPalette
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QStackedWidget, QComboBox, QLineEdit, QSlider, QSpinBox,
    QCheckBox, QScrollArea, QFileDialog, QMessageBox as QtMessageBox, QInputDialog, QDialog, QListWidget, QMenu, QSizePolicy)
from . import __version__, updater
from .core import Profile, Binding, BUTTONS, TARGETS, Engine, State, curve, split_targets, source_buttons, chord_key, physical_pressed
from .keypicker import KeyPicker, icon, summary, compact_name
from .profiles import Library
from .windows import SendOutput
from .controllers import Controllers
from .calibration import Calibration
from .padart import PS_POS

ASSETS = Path(__file__).resolve().parent.parent / "assets"
BG="#101415"; PANEL="#191f21"; MUTED="#a1b0b1"; FG="#f1f7f5"; ACCENT="#79e6ce"; LINE="#344043"
NAMES={"D-pad Up":"Крестовина ↑","D-pad Down":"Крестовина ↓","D-pad Left":"Крестовина ←","D-pad Right":"Крестовина →",
       "Left Up":"Левый стик ↑","Left Down":"Левый стик ↓","Left Left":"Левый стик ←","Left Right":"Левый стик →",
       "LS":"Нажатие левого стика","RS":"Нажатие правого стика","Back":"Назад","Start":"Меню","Guide":"Центральная кнопка","Touchpad":"Нажатие тачпада"}
NAMES.update({f"Right {d}":f"Правый стик {a}" for d,a in zip(("Up","Down","Left","Right"),"↑↓←→")})
NAMES.update({"Misc":"Дополнительная кнопка",**{f"Paddle{i}":f"Лепесток {i}" for i in range(1,5)}})
PS_NAMES={"A":"Крест ×","B":"Круг ○","X":"Квадрат □","Y":"Треугольник △","LB":"L1","RB":"R1","LT":"L2","RT":"R2","LS":"L3","RS":"R3","Back":"Share","Start":"Options","Guide":"PS","Touchpad":"Тачпад"}
PS_COMPACT={"A":"×","B":"○","X":"□","Y":"△","LB":"L1","RB":"R1","LT":"L2","RT":"R2","LS":"L3","RS":"R3","Back":"Share","Start":"Options","Guide":"PS","Touchpad":"Тачпад"}
PAD_GROUPS=(
    ("Крестовина",("D-pad Up","D-pad Down","D-pad Left","D-pad Right")),
    ("Основные кнопки",("Y","X","B","A")),
    ("Плечи и триггеры",("LB","RB","LT","RT")),
    ("Меню и нажатия стиков",("Back","Start","LS","RS")),
    ("Левый стик",("Left Up","Left Down","Left Left","Left Right")),
    ("Правый стик",("Right Up","Right Down","Right Left","Right Right")),
    ("Системные кнопки",("Guide","Touchpad","Misc")),
    ("Дополнительные лепестки",("Paddle1","Paddle2","Paddle3","Paddle4")),
)
OUT={"Mouse1":"ЛКМ","Mouse2":"ПКМ","Mouse3":"СКМ","Space":"Пробел"}
MODES={"hold":("Удержание","Действует, пока нажата кнопка."),
       "toggle":("Переключение","Нажмите снова, чтобы выключить."),
       "turbo":("Повтор (турбо)","Повторяет действие при удержании."),
       "long":("Долгое нажатие","Включается после заданной задержки."),
       "double":("Двойное нажатие","Действует при втором быстром нажатии.")}
CSS="""
QWidget {color:#f1f7f5; font-family:'Segoe UI'; font-size:13px;}
QMainWindow, QDialog, QMessageBox, QInputDialog {background:#101415;}
QFrame#sidebar {background:#161b1d; border-right:1px solid #293336;}
QFrame#card {background:#191f21; border:1px solid #2c3639; border-radius:16px;}
QFrame#group {background:#202729;border:1px solid #303d3e;border-radius:10px;}
QScrollArea#mappingScroll,QScrollArea#mappingScroll > QWidget,QWidget#mappingBody,QWidget#editorBody {background:#191f21;}
QFrame#soft {background:#20282a; border-radius:12px;}
QLabel#title {font-size:26px; font-weight:700;}
QLabel#heading {font-size:19px;font-weight:600;}
QLabel#muted {color:#a1b0b1;}
QLabel#accent {color:#79e6ce; font-weight:600;}
QLabel#eyebrow {color:#a1b0b1; font-size:11px;font-weight:600;}
QPushButton {border:1px solid #344043;background:#252e30;border-radius:9px;padding:9px 13px; font-weight:600; text-align:center;}
QPushButton:hover {background:#344344;border-color:#5c837e;}
QPushButton:pressed {background:#1b2526;}
QPushButton:disabled {color:#778484;background:#23292a;border-color:#2c3435;}
QPushButton#primary {background:#79e6ce;color:#112b28;border-color:#79e6ce;}
QPushButton#primary:hover {background:#a1f5e3;}
QPushButton#nav {text-align:left;background:transparent;border:1px solid transparent;color:#a1b0b1;padding:12px 13px;}
QPushButton#nav:hover {color:#fff;background:#263032;}
QPushButton#nav:checked {background:#293e3b;color:#a3f5df;border-color:#41625b;}
QPushButton#chip {padding:5px 8px;font-size:12px;text-align:left;}
QPushButton#chip:checked {border-color:#79e6ce;color:#79e6ce;background:#26413d;}
QLineEdit,QComboBox,QSpinBox {background:#252e30;border:1px solid #3c494b;border-radius:8px;padding:8px;min-height:20px;selection-background-color:#41665f;}
QLineEdit:focus,QComboBox:focus,QSpinBox:focus {border-color:#79e6ce;}
QComboBox::drop-down {border:0;width:24px;}
QListWidget {background:#20282a;border:1px solid #344043;border-radius:8px;selection-background-color:#34554f;color:#f1f7f5;padding:5px;outline:0;}
QMenu {background:#20282a;border:1px solid #526562;padding:3px;color:#f1f7f5;}
QMenu::item {padding:8px 22px 8px 12px;background:#20282a;}
QMenu::item:selected {background:#34554f;}
QMenu::indicator {width:12px;}
QToolButton#keycap {background:#252e30;border:1px solid #344043;border-radius:6px;padding:3px;color:#f1f7f5;font-size:11px;}
QToolButton#keycap:hover {background:#344344;border-color:#5c837e;}
QToolButton#keycap:checked {background:#26413d;border:1px solid #79e6ce;color:#79e6ce;}
QScrollArea,QScrollArea > QWidget > QWidget {background:#101415;}
QScrollArea#selectionscroll,QScrollArea#selectionscroll > QWidget,QWidget#selectionstrip {background:#20282a;}
QLabel {background:transparent;}

QListWidget::item {padding:12px;border-radius:7px;}
QSlider::groove:horizontal {height:5px;background:#354144;border-radius:2px;}
QSlider::handle:horizontal {background:#79e6ce;border:2px solid #191f21;width:17px;margin:-7px 0;border-radius:9px;}
QSlider::sub-page:horizontal {background:#79e6ce;border-radius:2px;}
QCheckBox {spacing:10px;padding:6px;}
QCheckBox::indicator {height:18px;width:18px;background:#252e30;border:1px solid #607170;border-radius:5px;}
QCheckBox::indicator:checked {background:#79e6ce;border-color:#79e6ce;}
QScrollArea {border:0;} QScrollBar:vertical {width:8px;background:#181f20;}
QScrollBar::handle:vertical {background:#475755;border-radius:4px;min-height:25px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QToolTip {background:#2b3838;color:#f1f7f5;border:1px solid #536663;padding:6px;}
"""
def name(key):return NAMES.get(key,key)
def output(value):return summary(split_targets(value))
def label(text="", role="", wrap=False):
    w=QLabel(text);w.setObjectName(role);w.setWordWrap(wrap);return w
def button(text, action, role="", checkable=False):
    b=QPushButton(text);b.setObjectName(role);b.setCheckable(checkable);b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(action);return b
def layout(widget,margin=0,spacing=12,horizontal=False):
    l=QHBoxLayout(widget) if horizontal else QVBoxLayout(widget);l.setContentsMargins(margin,margin,margin,margin);l.setSpacing(spacing);return l
def card(margin=18):
    w=QFrame();w.setObjectName("card");return w,layout(w,margin)
def row(spacing=10):
    l=QHBoxLayout();l.setSpacing(spacing);return l
def scroll(widget):
    area=QScrollArea();area.setWidgetResizable(True);area.setWidget(widget);return area

class QMessageBox:
    StandardButton=QtMessageBox.StandardButton
    @staticmethod
    def show(parent,title,message,kind,buttons):
        box=QtMessageBox(kind,title,message,buttons,parent)
        translations={"Ok":"ОК","Yes":"Да","No":"Нет","Save":"Сохранить","Discard":"Не сохранять","Cancel":"Отмена","Close":"Закрыть"}
        for k,text in translations.items():
            b=box.button(getattr(QtMessageBox.StandardButton,k))
            if b:b.setText(text)
        if buttons&QtMessageBox.StandardButton.Cancel:box.setDefaultButton(QtMessageBox.StandardButton.Cancel)
        result=QtMessageBox.StandardButton(box.exec());box.deleteLater();return result
    @staticmethod
    def question(parent,title,message,buttons=None):
        return QMessageBox.show(parent,title,message,QtMessageBox.Icon.Question,buttons or (QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No))
    @staticmethod
    def warning(parent,title,message):return QMessageBox.show(parent,title,message,QtMessageBox.Icon.Warning,QMessageBox.StandardButton.Ok)
    @staticmethod
    def information(parent,title,message):return QMessageBox.show(parent,title,message,QtMessageBox.Icon.Information,QMessageBox.StandardButton.Ok)
    @staticmethod
    def critical(parent,title,message):return QMessageBox.show(parent,title,message,QtMessageBox.Icon.Critical,QMessageBox.StandardButton.Ok)

def theme(app):
    palette=QPalette()
    for role,color in (("Window",BG),("WindowText",FG),("Base","#20282a"),("AlternateBase",PANEL),
                       ("Text",FG),("Button","#252e30"),("ButtonText",FG),("Highlight","#34554f"),
                       ("HighlightedText",FG),("ToolTipBase","#2b3838"),("ToolTipText",FG)):
        palette.setColor(getattr(QPalette.ColorRole,role),QColor(color))
    app.setStyle("Fusion");app.setPalette(palette);app.setStyleSheet(CSS)
    translator=QTranslator(app)
    if translator.load("qtbase_ru",QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):app.installTranslator(translator)

class Combo(QComboBox):
    """Видимый индикатор выпадающего списка на всех DPI."""
    def showPopup(self):
        # Не используем прозрачный контейнер QComboBox: на Windows он оставлял чёрное поле.
        menu=QMenu(self);menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground,False);menu.setMinimumWidth(self.width())
        actions={}
        for i in range(self.count()):
            item=menu.addAction(self.itemText(i));item.setCheckable(True);item.setChecked(i==self.currentIndex());actions[item]=(i,self.itemData(i))
        if self.currentIndex()>=0:menu.setActiveAction(next(a for a,(i,_) in actions.items() if i==self.currentIndex()))
        chosen=menu.exec(self.mapToGlobal(QPoint(0,self.height()+2)))
        if chosen in actions:
            index,data=actions[chosen];target=self.findData(data) if data is not None else index
            if 0<=target<self.count():self.setCurrentIndex(target)
        menu.deleteLater()
    def paintEvent(self,event):
        super().paintEvent(event)
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(MUTED),1.5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
        x=self.width()-14;y=self.height()/2
        p.drawLine(QPointF(x-4,y-2),QPointF(x,y+2));p.drawLine(QPointF(x,y+2),QPointF(x+4,y-2));p.end()

class Chip(QPushButton):
    def __init__(self, text, action):
        super().__init__(text);self.full_text=text;self.setObjectName("chip");self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor);self.clicked.connect(action)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed);self.setFixedHeight(27);self.setMinimumWidth(42);self.setIconSize(QSize(23,17))
    def caption(self,text):
        self.full_text=text;self.fit()
    def fit(self):
        # На узкой кнопке пиктограмма уже идентифицирует вход, поэтому
        # оставляем место именно для назначенного действия, а не для дубля.
        text=self.full_text
        available=max(0,self.width()-38)
        if " · " in text and self.fontMetrics().horizontalAdvance(text)>available:
            _,text=text.split(" · ",1)
        self.setText(self.fontMetrics().elidedText(text,Qt.TextElideMode.ElideRight,available) if available>=10 else "")

    def resizeEvent(self,e):
        super().resizeEvent(e);self.fit()

class ResponsiveGroup(QFrame):
    """Перестраиваем только по фактической ширине конкретной карточки."""
    def __init__(self):
        super().__init__();self.setObjectName("group");self.grid=None;self.widgets=[];self.wide=None
    def setup_grid(self,grid,widgets):
        self.grid=grid;self.widgets=widgets
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.grid is None:return
        wide=event.size().width()>=346
        if wide==self.wide:return
        self.wide=wide;cols=4 if wide else 2
        for w in self.widgets:self.grid.removeWidget(w)
        for i,w in enumerate(self.widgets):self.grid.addWidget(w,i//cols,i%cols)
        for i in range(4):self.grid.setColumnStretch(i,1 if i<cols else 0)
        self.updateGeometry()

class ChordDialog(QDialog):
    def __init__(self,host,initial=()):
        super().__init__(host);self.host=host;self.keys=set(initial);self.capturing=False;self.was_running=False
        self.setWindowTitle("Сочетание кнопок геймпада");self.resize(680,540)
        l=layout(self,18,12);l.addWidget(label("Создайте сочетание","heading"));l.addWidget(label("Выберите от двух кнопок или запишите одновременное нажатие на геймпаде.","muted",True))
        body=QWidget();grid=QGridLayout(body);grid.setContentsMargins(0,0,0,0);grid.setSpacing(8);self.buttons={}
        for idx,(title,keys) in enumerate(PAD_GROUPS):
            box=QFrame();box.setObjectName("group");v=layout(box,7,5);v.addWidget(label(title,"eyebrow"))
            g=QGridLayout();g.setSpacing(4)
            for i,k in enumerate(keys):
                b=Chip(host.pad_compact(k),lambda checked=False,k=k:self.toggle(k));b.setIcon(host.pad_icon(k));g.addWidget(b,i//2,i%2);self.buttons[k]=b
            for col in range(2):g.setColumnStretch(col,1)
            v.addLayout(g);grid.addWidget(box,idx//2,idx%2)
        for col in range(2):grid.setColumnStretch(col,1)
        l.addWidget(scroll(body),1)
        self.status=label("","accent",True);l.addWidget(self.status)
        r=row();self.capture_btn=button("Записать с геймпада",self.capture);r.addWidget(self.capture_btn);r.addWidget(button("Сбросить выбор",self.clear));r.addStretch();l.addLayout(r)
        r=row();r.addStretch();r.addWidget(button("Отмена",self.reject));self.ok=button("Назначить",self.accept,"primary");r.addWidget(self.ok);l.addLayout(r)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.refresh()
    def toggle(self,k):
        if self.capturing:self.end_capture()
        self.keys.symmetric_difference_update({k});self.refresh()
    def clear(self):
        self.end_capture();self.keys.clear();self.refresh()
    def refresh(self):
        for key,b in self.buttons.items():b.setChecked(key in self.keys)
        self.status.setText(" + ".join(self.host.pad_name(k) for k in BUTTONS if k in self.keys) or "Ничего не выбрано")
        self.ok.setEnabled(len(self.keys)>=2 and not self.capturing)
    def capture(self):
        if self.capturing:self.end_capture();return
        self.host.stop();self.capturing=True;self.peak=set();self.neutral=False;self.capture_btn.setText("Остановить запись");self.timer.start(20);self.refresh();self.status.setText("Отпустите кнопки, затем нажмите сочетание…")
    def poll(self):
        state=self.host.input.read(self.host.slot.currentData())
        if state is None:self.status.setText("Подключите геймпад для записи.");return
        keys=physical_pressed(state,self.host.profile.deadzone)&set(BUTTONS)
        if not self.neutral:
            if not keys:self.neutral=True
            return
        if len(keys)>len(self.peak):
            self.peak=set(keys);self.keys=set(keys);self.refresh()
        if self.peak and not keys:self.end_capture()
    def end_capture(self):
        self.timer.stop();self.capturing=False;self.capture_btn.setText("Записать с геймпада");self.refresh()
    def done(self,result):
        self.timer.stop();super().done(result)

class Controller(QWidget):
    """Фоторендер и сглаженные интерактивные точки, без пересекающихся выносок."""
    POS={"LT":(.22,.035),"LB":(.22,.095),"RT":(.78,.035),"RB":(.78,.095),"LS":(.231,.309),
         "Start":(.445,.32),"Back":(.555,.32),"Y":(.785,.22),"X":(.725,.32),"B":(.847,.32),"A":(.785,.42),
         "RS":(.642,.53),"D-pad Up":(.365,.465),"D-pad Left":(.321,.536),"D-pad Right":(.41,.536),"D-pad Down":(.365,.605)}
    def __init__(self,host):
        super().__init__();self.host=host;self.pix=QPixmap(str(ASSETS/"controller.webp"));self.ps_pix=QPixmap(str(ASSETS/"controller-ps.webp"));self.setMinimumHeight(175)
        self.setMouseTracking(True);self.hovered=None;self.points={}
    def paintEvent(self,_):
        p=QPainter(self);p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
        w,h=self.width(),self.height()
        glow=QRadialGradient(w/2,h*.48,max(w,h)*.58);glow.setColorAt(0,QColor("#24413e"));glow.setColorAt(1,QColor("#191f21"))
        p.fillRect(self.rect(),glow)
        iw=min(w-24,(h-16)*1.5);ih=iw/1.5;left=(w-iw)/2;top=(h-ih)/2
        pic=self.ps_pix if self.host.family=="ps" else self.pix
        p.drawPixmap(QRectF(left,top,iw,ih),pic,QRectF(pic.rect()))
        held=physical_pressed(self.host.state or State(),self.host.profile.deadzone)
        for k,v in zip(("LT","RT"),(self.host.state or State()).triggers):
            if v>.45:held.add(k)
        self.points={}
        for key,(x,y) in (PS_POS if self.host.family=="ps" else self.POS).items():
            pt=QPointF(left+iw*x,top+ih*y);self.points[key]=pt
            active=key in source_buttons(self.host.selected);hover=key==self.hovered;down=key in held
            if key in ("LS","RS"):
                prefix="Left " if key=="LS" else "Right "
                active=active or any(k.startswith(prefix) for k in source_buttons(self.host.selected));down=down or any(k.startswith(prefix) for k in held)
            radius=max(5.5,min(11,iw*.019))
            if active or hover or down:
                p.setPen(QPen(QColor(ACCENT),2.0));p.setBrush(QColor(121,230,206,45 if not down else 105))
                p.drawEllipse(pt,radius+3,radius+3)
            else:
                p.setPen(QPen(QColor(255,255,255,125),1));p.setBrush(QColor(10,20,21,155));p.drawEllipse(pt,3,3)
        p.end()
    def target(self,position):
        if not self.points:return None
        ds=[((v-position).manhattanLength(),k) for k,v in self.points.items()]
        d,k=min(ds);return k if d<max(12,min(24,self.width()*.03)) else None
    def mouseMoveEvent(self,e):
        k=self.target(e.position());self.setCursor(Qt.CursorShape.PointingHandCursor if k else Qt.CursorShape.ArrowCursor)
        if k!=self.hovered:
            self.hovered=k;self.setToolTip(f"{self.host.pad_name(k)} → {self.host.action_name(self.host.binding(k))}" if k else "");self.update()
    def leaveEvent(self,e):self.hovered=None;self.update()
    def mousePressEvent(self,e):
        k=self.target(e.position())
        if k:self.host.select(k)

class StickPlot(QWidget):
    def __init__(self,host,side="right"):
        super().__init__();self.host=host;self.side=side;self.setMinimumSize(140,150)
    def paintEvent(self,_):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);w,h=self.width(),self.height()
        c=QPointF(w/2,h/2);r=min(w,h)*.43
        p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(QColor(LINE),1))
        for f in (.25,.5,.75,1):p.drawEllipse(c,r*f,r*f)
        p.drawLine(QPointF(c.x()-r,c.y()),QPointF(c.x()+r,c.y()));p.drawLine(QPointF(c.x(),c.y()-r),QPointF(c.x(),c.y()+r))
        p.setPen(QPen(QColor(ACCENT),1.7));p.setBrush(QColor(121,230,206,24));d=self.host.profile.deadzone*r;p.drawEllipse(c,d,d)
        x,y=getattr(self.host.state or State(),self.side);p.setBrush(QColor(ACCENT));p.drawEllipse(QPointF(c.x()+x*r,c.y()-y*r),6,6);p.end()

class App(QMainWindow):
    def __init__(self,smoke=False):
        super().__init__();self.smoke=smoke;self.temp=tempfile.TemporaryDirectory() if smoke else None
        self.directory=Path(self.temp.name if smoke else os.environ.get("LOCALAPPDATA",str(Path.home()))) / "InputForge"
        self.load_error=""
        try:self.library=Library(self.directory)
        except Exception as exc:
            self.load_error=f"Не удалось прочитать профили: {exc}. Старые файлы не изменены."
            self.library=Library(self.directory/"recovery")
        self.profile=copy.deepcopy(self.library.items[self.library.active]);self.selected="A";self.syncing=False;self.dirty=False
        self.state=None;self.engine=None;self.running=False;self.events=queue.Queue();self.update_busy=False;self.last_visual=0
        self.input=Controllers(self.directory);self.family="generic";self.devices=[];self.last_scan=0.;self.selected_device=None
        self.setWindowTitle(f"InputForge · Студия управления — {__version__}");self.setWindowIcon(QIcon(str(ASSETS/"inputforge.ico")))
        screen=QApplication.primaryScreen().availableGeometry();self.resize(min(1360,screen.width()-38),min(840,screen.height()-50));self.setMinimumSize(850,610)
        root=QWidget();self.setCentralWidget(root);shell=layout(root,0,0,True)
        side=QFrame();side.setObjectName("sidebar");side.setFixedWidth(175);shell.addWidget(side);s=layout(side,15,9)
        s.addWidget(label("◆  InputForge","heading"));s.addWidget(label("СТУДИЯ УПРАВЛЕНИЯ","eyebrow"));s.addSpacing(24);s.addWidget(label("РАБОЧАЯ ОБЛАСТЬ","eyebrow"))
        self.nav={};self.pages=QStackedWidget()
        for i,t in enumerate(("Раскладка","Стики и мышь","Мои профили","Диагностика","Настройки")):
            b=button(t,lambda checked=False,i=i:self.show_page(i),"nav",True);self.nav[i]=b;s.addWidget(b)
        s.addStretch();s.addWidget(button("↻  Обновления",lambda:self.show_page(4),"nav"));s.addWidget(label("Бесплатно. Без рекламы.","muted",True));s.addWidget(label(f"Версия {__version__}","eyebrow"))
        main=QWidget();shell.addWidget(main,1);m=layout(main,20,13)
        top=row();self.page_title=label("Раскладка","title");top.addWidget(self.page_title,1)
        self.save_btn=button("Сохранить",self.save);top.addWidget(self.save_btn)
        self.run_btn=button("Активировать",self.toggle,"primary");top.addWidget(self.run_btn);m.addLayout(top)
        bar=QFrame();bar.setObjectName("soft");bl=layout(bar,10,10,True);bl.addWidget(label("Профиль","eyebrow"))
        self.profile_combo=Combo();self.profile_combo.setMinimumWidth(115);self.profile_combo.currentIndexChanged.connect(self.switch_profile);bl.addWidget(self.profile_combo,1)
        bl.addWidget(label("Устройство","eyebrow"));self.slot=Combo();self.slot.addItem("Нет контроллеров",None);self.slot.setMinimumWidth(145);self.slot.setMaximumWidth(300);self.slot.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);self.slot.setMinimumContentsLength(14);self.slot.currentIndexChanged.connect(self.slot_changed);bl.addWidget(self.slot,1)
        self.connection=label("Не подключён","muted");bl.addWidget(self.connection);m.addWidget(bar)
        m.addWidget(self.pages,1);self.note=label(self.load_error or "Подключите геймпад или настройте профиль заранее.","muted",True);m.addWidget(self.note)
        self.build_mapping();self.build_sticks();self.build_profiles();self.build_monitor();self.build_settings()
        self.refresh_profiles();self.populate();self.show_page(0);self.refresh_devices()
        for key in ("F8","Esc"):
            short=QShortcut(QKeySequence(key),self);short.activated.connect(self.stop)
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(8)
        self.event_timer=QTimer(self);self.event_timer.timeout.connect(self.poll_events);self.event_timer.start(90)
    def show_page(self,i):
        self.pages.setCurrentIndex(i);self.page_title.setText(("Раскладка","Стики и мышь","Мои профили","Диагностика","Настройки")[i])
        for k,b in self.nav.items():b.setChecked(k==i)
    def pad_name(self,key):
        if "+" in key:return " + ".join(self.pad_name(k) for k in source_buttons(key))
        return PS_NAMES.get(key,name(key)) if self.family=="ps" else name(key)
    def pad_compact(self,key):
        if "+" in key:return " + ".join(self.pad_compact(k) for k in source_buttons(key))
        return PS_COMPACT.get(key,self.compact.get(key,key)) if self.family=="ps" else self.compact.get(key,key)
    def pad_icon(self,key):return icon(key,"ps" if self.family=="ps" else "pad")
    def binding(self,key):return self.profile.bindings.get(key,Binding())
    def action_name(self,b):
        if b.profile_id=="next":return "Следующий профиль"
        if b.profile_id=="previous":return "Предыдущий профиль"
        if b.profile_id:return "Профиль: "+(self.library.items[b.profile_id].name if b.profile_id in self.library.items else "не найден")
        return output(b.target)
    def build_mapping(self):
        p=QWidget();l=layout(p,0,12,True);self.pages.addWidget(p)
        w,c=card(14);l.addWidget(w,3);self.pad_heading=label("Ваш контроллер","heading");c.addWidget(self.pad_heading)
        c.addWidget(label("Выберите кнопку на изображении или в группе.","muted",True))
        self.diagram=Controller(self);self.diagram.setMinimumHeight(155);self.diagram.setMaximumHeight(290);c.addWidget(self.diagram,2)
        self.compact={**{f"{prefix} {d}":a for prefix in ("D-pad","Left","Right") for d,a in zip(("Up","Down","Left","Right"),"↑↓←→")},"Start":"Меню","Back":"Назад","Guide":"Guide","Touchpad":"Тачпад","Misc":"Доп.","Paddle1":"P1","Paddle2":"P2","Paddle3":"P3","Paddle4":"P4"}
        self.chips={};body=QWidget();body.setObjectName("mappingBody");grid=QGridLayout(body);grid.setContentsMargins(0,0,0,0);grid.setSpacing(7)
        for idx,(title,keys) in enumerate(PAD_GROUPS):
            box=ResponsiveGroup();v=layout(box,6,4);v.addWidget(label(title,"eyebrow"));g=QGridLayout();g.setSpacing(4);widgets=[]
            for i,k in enumerate(keys):
                b=Chip(k,lambda checked=False,k=k:self.select(k));b.setIcon(self.pad_icon(k));g.addWidget(b,i//2,i%2);self.chips[k]=b;widgets.append(b)
            for i in range(len(keys),4):
                blank=QWidget();blank.setFixedHeight(27);blank.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed);g.addWidget(blank,i//2,i%2);widgets.append(blank)
            for col in range(2):g.setColumnStretch(col,1)
            v.addLayout(g);grid.addWidget(box,idx//2,idx%2);box.setup_grid(g,widgets)
        for col in range(2):grid.setColumnStretch(col,1)
        mapping_scroll=scroll(body);mapping_scroll.setObjectName("mappingScroll");mapping_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);mapping_scroll.setMinimumHeight(150);c.addWidget(mapping_scroll,3)
        chords=QFrame();chords.setObjectName("group");r=layout(chords,7,7,True);self.chord_combo=Combo();self.chord_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);self.chord_combo.setMinimumContentsLength(10);self.chord_combo.currentIndexChanged.connect(self.choose_chord);r.addWidget(self.chord_combo,1)
        r.addWidget(button("＋ Сочетание",self.add_chord));c.addWidget(chords)
        w,outer=card(12);w.setMinimumWidth(245);w.setMaximumWidth(340);l.addWidget(w,2)
        editor_body=QWidget();editor_body.setObjectName("editorBody");e=layout(editor_body,4,10)
        editor_scroll=scroll(editor_body);editor_scroll.setObjectName("mappingScroll");editor_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);outer.addWidget(editor_scroll)
        e.addWidget(label("НАЗНАЧЕНИЕ","eyebrow"));source=row(6);self.selected_icon=QLabel();source.addWidget(self.selected_icon);self.selected_title=label("A","heading",True);source.addWidget(self.selected_title,1);e.addLayout(source)
        e.addWidget(label("Действие кнопки","heading",True))
        self.target_value="";self.profile_action=""
        self.target_icons=QHBoxLayout();self.target_icons.setSpacing(4);e.addLayout(self.target_icons)
        self.target_caption=label("Не назначено","accent",True);e.addWidget(self.target_caption)
        e.addWidget(button("Клавиатура и мышь…",self.pick,"primary"));e.addWidget(button("Переключить профиль…",self.pick_profile))
        e.addSpacing(2);e.addWidget(label("Когда срабатывает","eyebrow"))
        self.mode=Combo()
        for k,(t,_) in MODES.items():self.mode.addItem(t,k)
        self.mode.currentIndexChanged.connect(self.edit);e.addWidget(self.mode)
        self.mode_desc=label("","muted",True);e.addWidget(self.mode_desc)
        self.delay=QSpinBox();self.delay.setRange(100,1500);self.delay.setSuffix(" мс");self.delay.setSingleStep(50);self.delay.valueChanged.connect(self.edit);e.addWidget(self.delay)
        self.valid=label("","accent",True);self.valid.setVisible(False);e.addWidget(self.valid);e.addStretch()
        outer.addWidget(button("Очистить назначение",lambda:self.set_target("")))
    def choose_chord(self,i):
        key=self.chord_combo.itemData(i)
        if key and not self.syncing:self.select(key)
    def add_chord(self):
        self.stop();dialog=ChordDialog(self)
        if dialog.exec():self.select(chord_key(dialog.keys))
        dialog.deleteLater()
    def refresh_chords(self):
        self.chord_combo.blockSignals(True);self.chord_combo.clear();self.chord_combo.addItem("Сочетания геймпада",None)
        keys=[k for k in self.profile.bindings if "+" in k]
        if "+" in self.selected and self.selected not in keys:keys.append(self.selected)
        for k in keys:self.chord_combo.addItem(self.pad_compact(k)+"  ·  "+self.action_name(self.binding(k)),k)
        self.chord_combo.setCurrentIndex(max(0,self.chord_combo.findData(self.selected)));self.chord_combo.blockSignals(False)
    def pick(self):
        dialog=KeyPicker(self,split_targets(self.target_value))
        if dialog.exec():self.set_target("+".join(dialog.keys))
        dialog.deleteLater()
    def pick_profile(self):
        dialog=QDialog(self);dialog.setWindowTitle("Переключение профиля");dialog.setMinimumWidth(380);l=layout(dialog,18,12)
        l.addWidget(label("Какой профиль включить?","heading"));l.addWidget(label("Раскладка продолжит работать после переключения.","muted",True))
        choice=Combo();choice.addItem("Следующий профиль","next");choice.addItem("Предыдущий профиль","previous")
        for key,p in self.library.items.items():choice.addItem(p.name,key)
        choice.setCurrentIndex(max(0,choice.findData(self.profile_action)));l.addWidget(choice)
        r=row();r.addStretch();r.addWidget(button("Отмена",dialog.reject));r.addWidget(button("Назначить",dialog.accept,"primary"));l.addLayout(r)
        if dialog.exec():self.set_profile_action(choice.currentData())
        dialog.deleteLater()
    def set_profile_action(self,value):
        self.target_value="";self.profile_action=value;self.syncing=True
        if self.mode.currentData() not in ("hold","long","double"):self.mode.setCurrentIndex(self.mode.findData("hold"))
        self.syncing=False;self.render_target();self.edit()
    def set_target(self,value):
        Binding(value).validate()
        self.target_value=value;self.profile_action="";self.render_target();self.edit()
    def render_target(self):
        keys=split_targets(self.target_value)
        self.target_caption.setText(self.action_name(Binding(self.target_value,profile_id=self.profile_action)))
        while self.target_icons.count():
            item=self.target_icons.takeAt(0);widget=item.widget()
            if widget:widget.hide();widget.deleteLater()
        if self.profile_action:self.target_icons.addWidget(label("↻","heading"))
        for k in keys[:4]:
            w=QLabel();w.setPixmap(icon(k).pixmap(QSize(36,28)));w.setToolTip(compact_name(k));self.target_icons.addWidget(w);w.show()
        if len(keys)>4:self.target_icons.addWidget(label(f"+{len(keys)-4}","muted"))
        if not keys and not self.profile_action:self.target_icons.addWidget(label("—","muted"))
        self.target_icons.addStretch()
    def select(self,k):
        try:
            if chord_key(source_buttons(k))!=k:return
        except ValueError:return
        self.selected=k;self.syncing=True;b=self.binding(k);self.selected_title.setText(self.pad_name(k))
        self.selected_icon.setPixmap(self.pad_icon(k).pixmap(QSize(44,34)) if "+" not in k else QPixmap());self.selected_icon.setVisible("+" not in k)
        self.target_value=b.target;self.profile_action=b.profile_id;self.render_target();self.sync_editor();self.mode.setCurrentIndex(self.mode.findData(b.mode));self.delay.setValue(b.delay_ms);self.syncing=False
        self.sync_editor();self.refresh_chips()
    def sync_editor(self):
        # Для смены профиля доступны только одноразовые действия.
        mode=self.mode.currentData() or "hold"
        self.mode.blockSignals(True);self.mode.clear()
        for k,(t,_) in MODES.items():
            if not self.profile_action or k in ("hold","long","double"):self.mode.addItem("Нажатие" if self.profile_action and k=="hold" else t,k)
        self.mode.setCurrentIndex(max(0,self.mode.findData(mode)));self.mode.blockSignals(False)
        mode=self.mode.currentData();self.mode_desc.setText("Переключает один раз за нажатие." if self.profile_action and mode=="hold" else MODES[mode][1]);self.delay.setVisible(mode in ("double","long"))
    def edit(self,*_):
        if self.syncing:return
        self.sync_editor();b=Binding(self.target_value,self.mode.currentData(),self.delay.value(),self.profile_action)
        try:b.validate()
        except ValueError as exc:self.valid.setText(str(exc));self.valid.setVisible(True);return
        previous=self.binding(self.selected)
        if b.target or b.profile_id:self.profile.bindings[self.selected]=b
        else:self.profile.bindings.pop(self.selected,None)
        # Назначение направления правого стика отключает конкурирующий вывод мыши.
        if (b.target or b.profile_id) and any(k.startswith("Right ") for k in source_buttons(self.selected)) and self.profile.mouse_enabled:
            self.profile.mouse_enabled=False
            if hasattr(self,"mouse"):
                self.syncing=True;self.mouse.setChecked(False);self.syncing=False
        self.refresh_chips()
        if b!=previous:self.changed()
        if (b.target or b.profile_id) and any(k.startswith("Right ") for k in source_buttons(self.selected)):
            self.note.setText("Направление правого стика назначено. Управление курсором можно включить в «Стики и мышь».")
    def refresh_chips(self):
        for k,b in self.chips.items():
            binding=self.binding(k);t=self.action_name(binding);short=t if len(t)<9 else t[:7]+"…"
            b.caption(f"{self.pad_compact(k)} · {short if binding.target or binding.profile_id else '—'}");b.setChecked(k in source_buttons(self.selected))
            b.setToolTip(f"{self.pad_name(k)} → {t}");b.setAccessibleName(f"{self.pad_name(k)}: {t}");b.setIcon(self.pad_icon(k))
        self.refresh_chords();self.diagram.update()
        self.valid.setVisible(False)
    def changed(self):
        self.dirty=True
        if self.running:self.note.setText("Изменения не применены к активной раскладке. Остановите и активируйте снова.")
        else:self.note.setText("Изменения не сохранены. Нажмите «Сохранить».")
    def build_sticks(self):
        p=QWidget();l=layout(p,0,12,True);self.pages.addWidget(p)
        w,c=card();l.addWidget(w,1);c.addWidget(label("Управление стиками","heading"));c.addWidget(label("Настройте чувствительность и устраните случайные движения.","muted",True))
        self.sliders={};self.values={}
        for key,t,low,high,scale in (("deadzone","Мёртвая зона",0,95,100),("exponent","Кривая отклика",25,400,100),("sensitivity","Скорость курсора",20,3000,1),("turbo_hz","Частота повтора",1,20,1)):
            rr=row();rr.addWidget(label(t),1);v=label("","accent");rr.addWidget(v);c.addLayout(rr)
            slider=QSlider(Qt.Orientation.Horizontal);slider.setRange(low,high);slider.valueChanged.connect(lambda n,k=key,sc=scale:self.slider_changed(k,n/sc));c.addWidget(slider);self.sliders[key]=(slider,scale);self.values[key]=v
        self.mouse=QCheckBox("Правый стик управляет мышью");self.invert=QCheckBox("Инвертировать вертикальную ось")
        self.mouse.toggled.connect(lambda v:self.flag("mouse_enabled",v));self.invert.toggled.connect(lambda v:self.flag("invert_y",v));c.addWidget(self.mouse);c.addWidget(self.invert);c.addStretch()
        c.addWidget(button("Восстановить настройки стиков",self.reset_sticks))
        w,c=card();l.addWidget(w,1);c.addWidget(label("Проверка в реальном времени","heading",True));c.addWidget(label("Круг — мёртвая зона. Двигайте правый стик.","muted",True));self.stick=StickPlot(self);c.addWidget(self.stick,1)
    def slider_changed(self,k,value):
        self.values[k].setText(f"{value:.0%}" if k=="deadzone" else f"{value:.2f}" if k=="exponent" else str(int(value)))
        if not self.syncing:setattr(self.profile,k,value);self.changed()
        self.stick.update()
    def flag(self,k,v):
        if not self.syncing:setattr(self.profile,k,v);self.changed()
    def reset_sticks(self):
        d=Profile.default()
        for k in list(self.sliders)+["mouse_enabled","invert_y"]:setattr(self.profile,k,getattr(d,k))
        self.populate();self.changed()
    def build_profiles(self):
        p=QWidget();l=layout(p,0,12,True);self.pages.addWidget(p)
        w,c=card();l.addWidget(w,1);c.addWidget(label("Библиотека профилей","heading"));c.addWidget(label("Отдельная раскладка для каждой игры или задачи.","muted",True))
        self.profile_list=QListWidget();self.profile_list.currentRowChanged.connect(self.list_selected);c.addWidget(self.profile_list,1)
        c.addWidget(button("＋  Новый профиль",self.new_profile,"primary"))
        w,c=card();l.addWidget(w,1);c.addWidget(label("Управление профилем","heading"));c.addWidget(label("Профили хранятся на этом компьютере.","muted",True))
        for text,act in (("Переименовать",self.rename),("Создать копию",self.duplicate),("Импорт из файла",self.import_profile),("Экспорт в файл",self.export),("Восстановить раскладку",self.defaults),("Удалить профиль",self.delete_profile)):
            c.addWidget(button(text,act))
        c.addStretch()
    def refresh_profiles(self):
        self.syncing=True;self.profile_combo.clear();self.profile_list.clear()
        for k,p in self.library.items.items():
            self.profile_combo.addItem(p.name,k);self.profile_list.addItem(p.name)
        i=self.profile_combo.findData(self.library.active);self.profile_combo.setCurrentIndex(i);self.profile_list.setCurrentRow(i);self.syncing=False
    def list_selected(self,i):
        if not self.syncing and i>=0:self.profile_combo.setCurrentIndex(i)
    def switch_profile(self,i):
        if self.syncing or i<0:return
        key=self.profile_combo.itemData(i)
        if key==self.library.active:return
        if not self.save():self.refresh_profiles();return
        self.stop();self.library.active=key;self.profile=copy.deepcopy(self.library.items[key]);self.refresh_profiles();self.populate();self.save()
    def perform_profile_action(self,action):
        # Старый Engine уже отпустил клавиши. Новый не срабатывает до
        # отпускания всех физических кнопок, исключая циклическую смену.
        old=self.library.active;ids=list(self.library.items)
        target=ids[(ids.index(old)+(1 if action=="next" else -1))%len(ids)] if action in ("next","previous") else action
        output_device=self.engine.output
        if target not in self.library.items:
            self.engine=Engine(output_device,copy.deepcopy(self.engine.profile),wait_neutral=True)
            self.note.setText("Профиль назначения удалён или не импортирован.");return
        if target==old:
            self.engine=Engine(output_device,copy.deepcopy(self.engine.profile),wait_neutral=True)
            return
        if not self.save():self.stop();return
        self.library.active=target;self.profile=copy.deepcopy(self.library.items[target]);self.selected="A"
        self.refresh_profiles();self.populate()
        if not self.save():self.stop();return
        self.engine=Engine(output_device,copy.deepcopy(self.profile),wait_neutral=True)
        self.note.setText("Активный профиль: "+self.profile.name+" · раскладка работает.")
    def populate(self):
        self.select(self.selected);self.syncing=True
        for k,(slider,scale) in self.sliders.items():
            n=getattr(self.profile,k);slider.setValue(round(n*scale));self.slider_changed(k,n)
        self.mouse.setChecked(self.profile.mouse_enabled);self.invert.setChecked(self.profile.invert_y);self.syncing=False
    def save(self,*_):
        try:
            # Незаконченный текст не должен незаметно теряться.
            Binding(self.target_value,self.mode.currentData(),self.delay.value(),self.profile_action).validate()
            self.profile.validate();self.library.items[self.library.active]=copy.deepcopy(self.profile);self.library.flush();self.dirty=False;self.note.setText("Профиль сохранён.");return True
        except Exception as exc:QMessageBox.warning(self,"Не удалось сохранить",str(exc));return False
    def new_profile(self,*_):
        text,ok=QInputDialog.getText(self,"Новый профиль","Название профиля:")
        if ok and text.strip():self.add_profile(Profile(name=text.strip()))
    def add_profile(self,profile):
        if not self.save():return
        try:self.stop();self.library.add(profile);self.profile=copy.deepcopy(profile);self.refresh_profiles();self.populate();self.note.setText("Профиль готов.")
        except Exception as exc:QMessageBox.warning(self,"Ошибка профиля",str(exc))
    def rename(self,*_):
        t,ok=QInputDialog.getText(self,"Переименовать профиль","Название:",text=self.profile.name)
        if ok and t.strip():
            self.profile.name=t.strip()[:100];self.save();self.refresh_profiles()
    def duplicate(self,*_):
        p=copy.deepcopy(self.profile);p.name=(p.name[:90]+" — копия");self.add_profile(p)
    def delete_profile(self,*_):
        if len(self.library.items)<2:QMessageBox.information(self,"Профили","Нельзя удалить последний профиль.");return
        if QMessageBox.question(self,"Удалить профиль?",f"Удалить «{self.profile.name}»?")!=QMessageBox.StandardButton.Yes:return
        try:self.stop();self.library.remove(self.library.active);self.profile=copy.deepcopy(self.library.items[self.library.active]);self.refresh_profiles();self.populate()
        except Exception as exc:QMessageBox.warning(self,"Ошибка",str(exc))
    def import_profile(self,*_):
        path,_=QFileDialog.getOpenFileName(self,"Импорт профиля","","Профили InputForge (*.json)")
        if path:
            try:self.add_profile(Profile.load(path))
            except Exception as exc:QMessageBox.warning(self,"Ошибка импорта",str(exc))
    def export(self,*_):
        path,_=QFileDialog.getSaveFileName(self,"Экспорт профиля",self.profile.name+".json","Профили InputForge (*.json)")
        if path:
            try:self.profile.save(path);self.note.setText("Профиль экспортирован.")
            except Exception as exc:QMessageBox.warning(self,"Ошибка экспорта",str(exc))
    def defaults(self,*_):
        if QMessageBox.question(self,"Восстановить раскладку?","Настройки активного профиля будут заменены исходными.")==QMessageBox.StandardButton.Yes:
            self.stop();n=self.profile.name;self.profile=Profile.default();self.profile.name=n;self.populate();self.changed()
    def build_monitor(self):
        p=QWidget();l=layout(p);self.pages.addWidget(p);w,c=card();l.addWidget(w)
        c.addWidget(label("Проверка устройства","heading"));self.device_info=label("Подключите геймпад по USB или Bluetooth.","accent",True);c.addWidget(self.device_info)
        self.live=label("Контроллер не подключён","muted",True);c.addWidget(self.live)
        self.raw_live=label("","muted",True);c.addWidget(self.raw_live)
        buttons=row();self.scan_btn=button("Обновить список",self.refresh_devices);buttons.addWidget(self.scan_btn)
        self.calibrate_btn=button("Настроить кнопки и оси…",self.calibrate);self.calibrate_btn.setVisible(False);buttons.addWidget(self.calibrate_btn);buttons.addStretch();c.addLayout(buttons)
        plots=row();self.monitors=[]
        for side,t in (("left","Левый стик"),("right","Правый стик")):
            box=QWidget();v=layout(box);v.addWidget(label(t,"eyebrow"));plot=StickPlot(self,side);self.monitors.append(plot);v.addWidget(plot,1);plots.addWidget(box,1)
        c.addLayout(plots,1)
    def build_settings(self):
        p=QWidget();l=layout(p);self.pages.addWidget(p);w,c=card();l.addWidget(w)
        c.addWidget(label("Обновления InputForge","heading"));c.addWidget(label(f"Установленная версия: {__version__}. Обновления загружаются из официального GitHub, профили сохраняются.","muted",True))
        self.update_btn=button("Проверить обновления",self.check_update,"primary");c.addWidget(self.update_btn)
        c.addSpacing(16);c.addWidget(label("О программе","heading"));c.addWidget(label("Русский язык · Windows 10/11 · бесплатный открытый код. Поддержка SDL2 (включая PlayStation, Xbox и совместимые HID-геймпады), резерв WinMM/XInput. Вывод клавиатуры и мыши.","muted",True))
        c.addWidget(button("Открыть релизы в браузере",lambda:webbrowser.open(f"https://github.com/{updater.REPO}/releases")));c.addWidget(button("Открыть страницу проекта",lambda:webbrowser.open(f"https://github.com/{updater.REPO}")));c.addWidget(button("Лицензии и исходный код Qt",lambda:webbrowser.open(f"https://github.com/{updater.REPO}/blob/main/licenses/NOTICE.md")));c.addStretch()
    def refresh_devices(self,*_):
        self.last_scan=time.monotonic()
        try:devices=self.input.scan()
        except (OSError,ValueError) as exc:self.note.setText("Не удалось обнаружить устройства: "+str(exc));return
        if devices==self.devices:return
        old=self.slot.currentData();self.devices=devices
        self.slot.blockSignals(True);self.slot.clear()
        if devices:
            for d in devices:self.slot.addItem(d.caption,d.id)
            index=self.slot.findData(old);self.slot.setCurrentIndex(index if index>=0 else 0)
        else:self.slot.addItem("Нет контроллеров",None)
        self.slot.blockSignals(False)
        if self.slot.currentData()!=old or self.selected_device!=self.input.get(self.slot.currentData()):self.slot_changed()
    def slot_changed(self,*_):
        self.stop();self.selected_device=self.input.get(self.slot.currentData());self.family=self.selected_device.family if self.selected_device else "generic"
        self.state=None
        d=self.selected_device
        self.connection.setText("● Подключён" if d else "○ Не подключён")
        self.connection.setStyleSheet(f"color:{ACCENT if d else MUTED}")
        self.pad_heading.setText("Контроллер · PlayStation" if self.family=="ps" else "Ваш контроллер")
        self.device_info.setText(f"{d.name} · {d.backend} · "+("Стандартная раскладка" if d.mapped else "Настраиваемая раскладка") if d else "Подключите геймпад по USB или Bluetooth.")
        self.calibrate_btn.setVisible(bool(d and not d.mapped))
        self.raw_live.setText("")
        self.select(self.selected)
        self.diagram.update()
        if d:self.note.setText("Контроллер обнаружен. Проверьте кнопки в разделе «Диагностика»." if d.mapped else "Контроллер обнаружен. Если кнопки или оси перепутаны, настройте их в «Диагностике».")
    def calibrate(self,*_):
        d=self.selected_device
        if not d or d.mapped:return
        self.stop();dialog=Calibration(self,d,Combo)
        if dialog.exec():
            try:self.input.layouts.save(d,dialog.layout_value());self.note.setText("Соответствие кнопок и осей сохранено.")
            except (OSError,ValueError) as exc:QMessageBox.warning(self,"Настройка устройства",str(exc))
        dialog.deleteLater()
    def toggle(self,*_):
        if self.running:self.stop();return
        if not self.save():return
        try:
            if self.engine:self.engine.reset();self.engine=None
            state=self.input.read(self.slot.currentData())
            if state is None:raise OSError("Подключите контроллер и выберите его в списке.")
            if self.selected_device and not self.selected_device.mapped and self.profile.mouse_enabled and max(abs(v) for v in state.right)>.75:
                raise OSError("Правый стик сильно отклонён. Отпустите его или проверьте соответствие осей в «Диагностике».")
            self.engine=Engine(SendOutput(),copy.deepcopy(self.profile));self.running=True;self.run_btn.setText("Остановить")
            self.note.setText("Раскладка активна. F8 или Esc в окне программы останавливают ввод.")
        except Exception as exc:QMessageBox.information(self,"Не удалось активировать",str(exc))
    def stop(self,*_):
        self.running=False;self.run_btn.setText("Активировать")
        if self.engine:
            try:self.engine.reset()
            except OSError as exc:self.note.setText(str(exc));return
            self.engine=None;self.note.setText("Раскладка остановлена.")
    def tick(self):
        try:
            now=time.monotonic()
            if now-self.last_scan>=.75:self.refresh_devices()
            else:self.input.pump()
            state=self.input.read(self.slot.currentData())
            if state is None and self.running:self.stop();self.note.setText("Контроллер отключился. Раскладка остановлена.")
            elif self.running:
                action=self.engine.tick(state)
                if action:self.perform_profile_action(action)
            if now-self.last_visual<.035:return
            self.last_visual=now
            if state!=self.state:
                self.state=state;self.connection.setText("● Подключён" if state else "○ Не подключён")
                self.connection.setStyleSheet(f"color:{ACCENT if state else MUTED}")
                self.diagram.update();self.stick.update()
                for p in self.monitors:p.update()
                self.live.setText(("Нажатые кнопки: "+(", ".join(self.pad_name(k) for k in sorted(physical_pressed(state,self.profile.deadzone))) or "—")+f"   ·   Триггеры: {state.triggers[0]:.2f} / {state.triggers[1]:.2f}") if state else "Контроллер не подключён. Подключите устройство и выберите его в списке.")
            if self.pages.currentIndex()==3 and self.selected_device:
                d=self.selected_device
                raw=self.input.raw(d.id)
                if raw:
                    keys=", ".join(str(i+1) for i in sorted(raw.buttons)) or "—"
                    axes="  ".join(f"{i+1}: {x:+.2f}" for i,x in enumerate(raw.axes))
                    self.raw_live.setText(f"Физические кнопки: {keys}  ·  Оси: {axes}  ·  POV: {', '.join(map(str,raw.hats)) or '—'}")
                else:self.raw_live.setText("")
        except (OSError,ValueError) as exc:self.stop();self.note.setText(str(exc))
    def check_update(self,*_):
        if self.update_busy:return
        self.update_busy=True;self.update_btn.setEnabled(False);self.update_btn.setText("Проверяем…")
        installed=updater.installed_at(sys.executable)
        def work():
            try:self.events.put(("checked",updater.check(__version__,installed),installed))
            except Exception as exc:self.events.put(("error",updater.explain_error(exc)))
        threading.Thread(target=work,daemon=True).start()
    def poll_events(self):
        try:
            while True:
                item=self.events.get_nowait()
                if item[0]=="checked":
                    self.update_busy=False;self.update_btn.setEnabled(True);self.update_btn.setText("Проверить обновления")
                    update,installed=item[1:]
                    if update is None:QMessageBox.information(self,"Обновления","У вас последняя версия.")
                    elif QMessageBox.question(self,"Доступно обновление",f"Версия {update.tag}, {update.size/1024/1024:.1f} МБ. Скачать и установить? Профили сохранятся.")==QMessageBox.StandardButton.Yes:
                        if updater.can_apply():self.begin_download(update,installed)
                        else:webbrowser.open(f"https://github.com/{updater.REPO}/releases/tag/{update.tag}")
                elif item[0]=="progress":self.update_btn.setText(f"Загрузка… {item[1]}%")
                elif item[0]=="downloaded":
                    path,sha,update,installed=item[1:]
                    try:
                        if not self.save():raise OSError("Сначала сохраните профиль.")
                        self.stop()
                        if self.engine:raise OSError("Не удалось остановить ввод.")
                        updater.start_apply(path,sha,update,installed);self.close()
                    except Exception as exc:self.events.put(("error",updater.explain_error(exc)))
                elif item[0]=="error":
                    self.update_busy=False;self.update_btn.setEnabled(True);self.update_btn.setText("Проверить обновления");QMessageBox.warning(self,"Обновление не выполнено",item[1]);self.note.setText("Можно открыть официальный релиз в браузере.")
        except queue.Empty:pass
    def begin_download(self,update,installed):
        self.update_busy=True;self.update_btn.setEnabled(False);self.update_btn.setText("Загрузка…")
        def work():
            try:
                path,sha=updater.download(update,lambda p:self.events.put(("progress",p)));self.events.put(("downloaded",path,sha,update,installed))
            except Exception as exc:self.events.put(("error",updater.explain_error(exc)))
        threading.Thread(target=work,daemon=True).start()
    def closeEvent(self,event):
        if self.dirty and not self.smoke:
            choice=QMessageBox.question(self,"Сохранить изменения?","Сохранить текущий профиль перед закрытием?",QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel)
            if choice==QMessageBox.StandardButton.Cancel or (choice==QMessageBox.StandardButton.Save and not self.save()):event.ignore();return
        self.stop();self.timer.stop();self.event_timer.stop();self.input.close();event.accept()

def main():
    if "--network-test" in sys.argv:
        path=Path(sys.argv[sys.argv.index("--network-test")+1])
        try:path.write_text(updater.network_test(),encoding="utf-8")
        except Exception as exc:
            path.write_text(repr(exc),encoding="utf-8");raise SystemExit(1)
        return
    # При проверке упакованного EXE сохраняем сообщения Qt даже без консоли.
    diagnostics=os.environ.get("INPUTFORGE_SMOKE_LOG") if "--smoke-test" in sys.argv else None
    if diagnostics:
        import faulthandler
        logfile=open(diagnostics,"w",encoding="utf-8",buffering=1)
        faulthandler.enable(file=logfile,all_threads=True)
        def qt_message(kind,context,message):
            logfile.write(str(message)+"\n")
        qInstallMessageHandler(qt_message)
        logfile.write("Начало проверки Qt\n")
    if getattr(sys,"frozen",False):
        plugins=Path(sys._MEIPASS)/"PySide6"/"plugins"
        if plugins.is_dir():
            os.environ["QT_PLUGIN_PATH"]=str(plugins)
            os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"]=str(plugins/"platforms")
    if "--apply-update" in sys.argv:
        try:updater.apply_worker(sys.argv[sys.argv.index("--apply-update")+1])
        except Exception as exc:
            a=QApplication(sys.argv);theme(a);QMessageBox.critical(None,"Ошибка обновления",str(exc));raise SystemExit(1)
        return
    app=QApplication(sys.argv);theme(app)
    if diagnostics:logfile.write("QApplication создано\n")
    import gc
    import shiboken6
    smoke="--smoke-test" in sys.argv;win=App(smoke);win.show()
    if diagnostics:logfile.write("Окно открыто\n")
    errors=[]
    if smoke:
        def exercise():
            try:
                assert win.input.sdl is not None,win.input.error
                win.select("RT");win.set_target("Mouse1");assert win.binding("RT").target=="Mouse1"
                for page in range(1,5):win.show_page(page);app.processEvents()
                win.show_page(0);win.select("A");app.processEvents()
                picker=KeyPicker(win,("Ctrl","R"));picker.show();app.processEvents()
                for key in ("Win","VolumeUp","Mouse4","F24"):picker.toggle(key)
                assert "Win" in picker.keys and "Mouse4" in picker.keys
                picker.search.setText("громкость");app.processEvents();assert "VolumeUp" in picker.buttons
                picker.search.clear();picker.change("Медиа и система");app.processEvents()
                if "--screenshot" in sys.argv:
                    picker.keys=["Win","R"];picker.change("Клавиатура");picker.refresh();app.sendPostedEvents();app.processEvents()
                    assert picker.grab().save(str(Path(sys.argv[sys.argv.index("--screenshot")+1]).with_name("InputForge-keypicker.png")))
                picker.close();shiboken6.delete(picker);app.processEvents()
                win.set_target("Win+R");assert win.binding("A").target=="Win+R";win.set_target("Space");win.save()
                if "--screenshot" in sys.argv:
                    assert win.grab().save(sys.argv[sys.argv.index("--screenshot")+1])
                assert not win.diagram.pix.isNull() and not win.diagram.ps_pix.isNull(),"Изображение контроллера не загрузилось"
                # Проверяем полный путь SDL2 -> список -> физические нажатия -> UI
                # без внешнего оборудования. Снимок PS показывает тестовую схему.
                import ctypes as c
                from dataclasses import replace
                sdl=win.input.sdl
                attach=sdl.lib.SDL_JoystickAttachVirtual;attach.argtypes=[c.c_int]*4;attach.restype=c.c_int
                detach=sdl.lib.SDL_JoystickDetachVirtual;detach.argtypes=[c.c_int];detach.restype=c.c_int
                press=sdl.lib.SDL_JoystickSetVirtualButton;press.argtypes=[c.c_void_p,c.c_int,c.c_uint8];press.restype=c.c_int
                index=attach(0,6,14,1);assert index>=0
                try:
                    key=f"sdl:{sdl.JoystickGetDeviceInstanceID(index)}"
                    win.refresh_devices();assert win.slot.findData(key)>=0
                    win.slot.setCurrentIndex(win.slot.findData(key));assert win.selected_device.id==key
                    d,joy,pad=sdl.opened[key];assert press(joy,1,1)==0;sdl.pump()
                    raw=win.input.raw(key);assert 1 in raw.buttons
                    # Имитируем название китайского контроллера для проверки оформления.
                    ps=replace(d,name="Wireless Controller (тест)",family="ps")
                    sdl.opened[key]=(ps,joy,pad);win.refresh_devices();win.slot.setCurrentIndex(win.slot.findData(key))
                    win.slot_changed();assert win.family=="ps";assert "A" in win.input.read(key).buttons
                    win.tick();win.select("A");app.processEvents()
                    if "--screenshot" in sys.argv:
                        assert win.grab().save(str(Path(sys.argv[sys.argv.index("--screenshot")+1]).with_name("InputForge-playstation-small.png")))
                        old_size=win.size();win.resize(1360,840);app.processEvents()
                        assert win.grab().save(str(Path(sys.argv[sys.argv.index("--screenshot")+1]).with_name("InputForge-playstation.png")))
                        win.resize(old_size);app.processEvents()
                    dialog=Calibration(win,ps,Combo);dialog.show();app.processEvents();assert dialog.layout_value().buttons["A"]==1
                    dialog.close();shiboken6.delete(dialog);app.processEvents()
                    # Запись сочетания физическими кнопками тестового геймпада.
                    press(joy,1,0);sdl.pump()
                    chord=ChordDialog(win);chord.show();app.processEvents();chord.capture();chord.poll()
                    press(joy,1,1);press(joy,4,1);sdl.pump();chord.poll()
                    press(joy,1,0);press(joy,4,0);sdl.pump();chord.poll()
                    assert chord.keys=={"A","LB"} and chord.ok.isEnabled()
                    if "--screenshot" in sys.argv:
                        app.processEvents();assert chord.grab().save(str(Path(sys.argv[sys.argv.index("--screenshot")+1]).with_name("InputForge-chord.png")))
                    combo=chord_key(chord.keys);chord.close();shiboken6.delete(chord);app.processEvents()
                    origin=win.library.active;win.add_profile(Profile(name="Второй профиль"));other=win.library.active
                    win.profile_combo.setCurrentIndex(win.profile_combo.findData(origin))
                    win.select(combo);win.set_profile_action(other);assert win.binding(combo).profile_id==other
                    win.save()
                    if "--screenshot" in sys.argv:
                        app.processEvents();assert win.grab().save(str(Path(sys.argv[sys.argv.index("--screenshot")+1]).with_name("InputForge-profile-action.png")))
                    class TestOutput:
                        def key(self,k,d):pass
                        def move(self,x,y):pass
                    win.engine=Engine(TestOutput(),copy.deepcopy(win.profile));win.running=True
                    request=win.engine.tick(State(frozenset(("A","LB"))),0)
                    assert request==other;win.perform_profile_action(request)
                    assert win.library.active==other and win.running and win.engine.wait_neutral
                    win.stop();win.profile_combo.setCurrentIndex(win.profile_combo.findData(origin))
                    win.select("Right Up");win.set_target("Up");assert not win.profile.mouse_enabled
                    win.set_target("");win.select("A")
                finally:
                    detach(index);win.refresh_devices();app.processEvents()
                assert win.slot.findData(key)<0
                win.select("A");app.processEvents()
                def close_popup():
                    popup=QApplication.activePopupWidget() or next((w for w in QApplication.topLevelWidgets() if isinstance(w,QMenu) and w.isVisible()),None)
                    if popup:
                        if "--screenshot" in sys.argv:popup.grab().save(str(Path(sys.argv[sys.argv.index("--screenshot")+1]).with_name("InputForge-menu.png")))
                        popup.close()
                QTimer.singleShot(130,close_popup);win.mode.showPopup()
                def close_message():
                    box=QApplication.activeModalWidget()
                    if box:box.reject()
                QTimer.singleShot(120,close_message)
                QMessageBox.question(win,"Сохранить изменения?","Сохранить профиль?",QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel)
                if diagnostics:logfile.write("Проверка завершена\n")
            except Exception as exc:
                import traceback
                errors.append(traceback.format_exc())
            finally:
                win.close();app.quit()
        QTimer.singleShot(50,exercise)
    code=app.exec()
    # Уничтожаем виджеты и их Python-замыкания до финализации интерпретатора.
    win.timer.stop();win.event_timer.stop()
    shiboken6.delete(win);del win;gc.collect()
    if diagnostics:
        qInstallMessageHandler(None)
        logfile.write("Виджеты уничтожены\n")
    app.processEvents()
    shiboken6.delete(app);del app;gc.collect()
    if diagnostics:
        logfile.write("Qt завершено\n");faulthandler.disable();logfile.close()
    if errors:raise RuntimeError(errors[0])
    if code:raise SystemExit(code)
