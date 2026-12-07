"""Современный русскоязычный интерфейс InputForge на Qt 6."""
import copy
import json
import os
import queue
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, QPoint, QSize, QTranslator, QLibraryInfo, qInstallMessageHandler, QAbstractNativeEventFilter
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap, QRadialGradient, QShortcut, QKeySequence, QPalette
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QStackedWidget, QComboBox, QLineEdit, QSlider, QSpinBox,
    QCheckBox, QScrollArea, QFileDialog, QMessageBox as QtMessageBox, QInputDialog, QDialog, QListWidget, QMenu, QSizePolicy, QSystemTrayIcon, QColorDialog)
from . import __version__, updater, startup, driver_install
from .core import Profile, Binding, Layer, BUTTONS, TARGETS, Engine, State, curve, split_targets, source_buttons, chord_key, physical_pressed, VIRTUAL_BUTTONS, VIRTUAL_TARGETS, merge_states
from .keypicker import KeyPicker, icon, summary, compact_name
from .profiles import Library
from .presets import builtins
from .windows import SendOutput, foreground_exe
from .controllers import Controllers, Device
from .calibration import Calibration
from .padart import PS_POS
from .virtual import VirtualDevice, VirtualEngine, virtual_binding, load_client, DRIVER_URL, DRIVER_INSTALLER, DriverError, check_driver
from .keyboard_input import KeyboardSource
from .native_pad import NativeInputFence, check_native_driver, native_virtual_device
from .sequences import SequenceDialog
from .multi import MultiEngine
from .hiding import Hiding, find_cli, DOCS as HIDHIDE_DOCS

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
QPushButton#category {padding:5px 2px;font-size:11px;background:#20282a;color:#a1b0b1;}
QPushButton#category:checked {border-color:#79e6ce;background:#26413d;color:#f1f7f5;}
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
    def __init__(self,host,initial=(),target_mode=False,allow_single=False):
        super().__init__(host);self.host=host;self.keys=set(initial);self.capturing=False;self.target_mode=target_mode;self.allow_single=allow_single
        self.setWindowTitle("Кнопки виртуального геймпада" if target_mode else "Сочетание кнопок геймпада");self.resize(680,540)
        l=layout(self,18,12);l.addWidget(label("Кнопки виртуального выхода" if target_mode else "Создайте сочетание","heading"));l.addWidget(label("Выберите одну или несколько кнопок виртуального контроллера." if target_mode else ("Выберите кнопку или сочетание активации слоя." if allow_single else "Выберите от двух кнопок или запишите одновременное нажатие на геймпаде."),"muted",True))
        body=QWidget();grid=QGridLayout(body);grid.setContentsMargins(0,0,0,0);grid.setSpacing(8);self.buttons={}
        for idx,(title,keys) in enumerate(PAD_GROUPS):
            box=QFrame();box.setObjectName("group");v=layout(box,7,5);v.addWidget(label(title,"eyebrow"))
            g=QGridLayout();g.setSpacing(4)
            for i,k in enumerate(keys):
                if target_mode and (k not in VIRTUAL_BUTTONS or (host.profile.output_mode=="xbox" and k=="Touchpad")):continue
                b=Chip(host.target_pad_name(k) if target_mode else host.pad_compact(k),lambda checked=False,k=k:self.toggle(k));b.setIcon(host.target_pad_icon(k) if target_mode else host.pad_icon(k));g.addWidget(b,i//2,i%2);self.buttons[k]=b
            for col in range(2):g.setColumnStretch(col,1)
            v.addLayout(g);grid.addWidget(box,idx//2,idx%2)
        for col in range(2):grid.setColumnStretch(col,1)
        l.addWidget(scroll(body),1)
        self.status=label("","accent",True);l.addWidget(self.status)
        r=row();self.capture_btn=button("Записать с геймпада",self.capture);r.addWidget(self.capture_btn);self.capture_btn.setVisible(not target_mode);r.addWidget(button("Сбросить выбор",self.clear));r.addStretch();l.addLayout(r)
        r=row();r.addStretch();r.addWidget(button("Отмена",self.reject));self.ok=button("Назначить",self.accept,"primary");r.addWidget(self.ok);l.addLayout(r)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.refresh()
    def toggle(self,k):
        if self.capturing:self.end_capture()
        self.keys.symmetric_difference_update({k});self.refresh()
    def clear(self):
        self.end_capture();self.keys.clear();self.refresh()
    def refresh(self):
        for key,b in self.buttons.items():b.setChecked(key in self.keys)
        self.status.setText(" + ".join((self.host.target_pad_name(k) if self.target_mode else self.host.pad_name(k)) for k in BUTTONS if k in self.keys) or "Ничего не выбрано")
        self.ok.setEnabled(len(self.keys)>=(1 if self.target_mode or self.allow_single else 2) and not self.capturing)
    def capture(self):
        if self.capturing:self.end_capture();return
        self.host.stop();self.capturing=True;self.peak=set();self.neutral=False;self.capture_btn.setText("Остановить запись");self.timer.start(20);self.refresh();self.status.setText("Отпустите кнопки, затем нажмите сочетание…")
    def poll(self):
        state=self.host.read_state()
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

class NativeInputFilter(QAbstractNativeEventFilter):
    def __init__(self,host):super().__init__();self.host=host
    def nativeEventFilter(self,event_type,message):
        if sys.platform!="win32":return False,0
        import ctypes as c
        from ctypes import wintypes
        msg=wintypes.MSG.from_address(int(message))
        if self.host.wake_message and msg.message==self.host.wake_message:self.host.restore_window();return True,0
        if msg.message==0xff and self.host.keyboard_source:self.host.keyboard_source.handle_raw(msg.lParam)
        if msg.message==0x312 and msg.wParam==0x4946:self.host.stop();return True,0
        return False,0

class App(QMainWindow):
    def __init__(self,smoke=False,start_at_login=False,native_lab=False):
        super().__init__();self.smoke=smoke;self.native_lab=native_lab;self.native_fence=NativeInputFence();self.start_at_login=start_at_login and not native_lab;self.exit_requested=False;self.auto_resume=False;self.auto_retry_at=0.;self.feedback_at=0.;self.feedback_color=None;self.rumble_keys=set();self.multi_profiles={};self.multi_colors={};self.temp=tempfile.TemporaryDirectory() if smoke or native_lab else None
        self.directory=Path(self.temp.name if self.temp else os.environ.get("LOCALAPPDATA",str(Path.home()))) / "InputForge"
        self.load_error="";self.hiding=Hiding(self.directory)
        if self.hiding.path.exists():
            try:self.hiding.restore()
            except (OSError,ValueError,KeyError) as exc:self.load_error="Не удалось восстановить предыдущий сеанс HidHide: "+str(exc)
        try:self.library=Library(self.directory)
        except Exception as exc:
            self.load_error=f"Не удалось прочитать профили: {exc}. Старые файлы не изменены."
            self.library=Library(self.directory/"recovery")
        self.profile=copy.deepcopy(self.library.items[self.library.active]);self.selected="A";self.edit_layer=None;self.syncing=False;self.dirty=False
        self.state=None;self.engine=None;self.running=False;self.events=queue.Queue();self.update_busy=False;self.last_visual=0
        self.virtual_source_ids=None;self.keyboard_source=None;self.hotkey=False;self.last_foreground="";self.last_process_scan=0.
        try:self.keyboard_source=KeyboardSource()
        except OSError:pass
        self.input=Controllers(self.directory);self.family="generic";self.devices=[];self.last_scan=0.;self.selected_device=None
        self.setWindowTitle(f"InputForge · Студия управления — {__version__}"+(" · Лаборатория драйвера" if self.native_lab else ""));self.setWindowIcon(QIcon(str(ASSETS/"inputforge.ico")))
        screen=QApplication.primaryScreen().availableGeometry();self.resize(min(1360,screen.width()-38),min(840,screen.height()-50));self.setMinimumSize(850,610)
        root=QWidget();self.setCentralWidget(root);shell=layout(root,0,0,True)
        side=QFrame();side.setObjectName("sidebar");side.setFixedWidth(175);shell.addWidget(side);s=layout(side,15,9)
        s.addWidget(label("◆  InputForge","heading"));s.addWidget(label("СТУДИЯ УПРАВЛЕНИЯ","eyebrow"));s.addSpacing(24);s.addWidget(label("РАБОЧАЯ ОБЛАСТЬ","eyebrow"))
        self.nav={};self.pages=QStackedWidget()
        for i,t in enumerate(("Раскладка","Стики и мышь","Мои профили","Диагностика","Настройки")):
            b=button(t,lambda checked=False,i=i:self.show_page(i),"nav",True);self.nav[i]=b;s.addWidget(b)
        s.addStretch();s.addWidget(button("Свернуть в трей",self.hide_to_tray,"nav"));s.addWidget(button("↻  Обновления",lambda:self.show_page(4),"nav"));s.addWidget(label("Бесплатно. Без рекламы.","muted",True));s.addWidget(label(f"Версия {__version__}","eyebrow"))
        main=QWidget();shell.addWidget(main,1);m=layout(main,20,13)
        top=row();self.page_title=label("Раскладка","title");top.addWidget(self.page_title,1)
        self.save_btn=button("Сохранить",self.save);top.addWidget(self.save_btn)
        self.run_btn=button("Активировать",self.toggle,"primary");top.addWidget(self.run_btn);m.addLayout(top)
        bar=QFrame();bar.setObjectName("soft");bl=layout(bar,10,10,True);bl.addWidget(label("Профиль","eyebrow"))
        self.profile_combo=Combo();self.profile_combo.setMinimumWidth(115);self.profile_combo.currentIndexChanged.connect(self.switch_profile);bl.addWidget(self.profile_combo,1)
        bl.addWidget(label("Устройство","eyebrow"));self.slot=Combo();self.slot.addItem("Нет контроллеров",None);self.slot.setMinimumWidth(145);self.slot.setMaximumWidth(300);self.slot.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);self.slot.setMinimumContentsLength(14);self.slot.currentIndexChanged.connect(self.slot_changed);bl.addWidget(self.slot,1)
        self.connection=label("Не подключён","muted");bl.addWidget(self.connection);m.addWidget(bar)
        m.addWidget(self.pages,1);self.note=label(self.load_error or "Подключите геймпад или настройте профиль заранее.","muted",True);footer=row(8);footer.addWidget(self.note,1)
        self.driver_help=button("Установить ViGEmBus…",self.show_driver);self.driver_help.hide();footer.addWidget(self.driver_help);m.addLayout(footer)
        self.build_mapping();self.build_sticks();self.build_profiles();self.build_monitor();self.build_settings()
        self.refresh_profiles();self.populate();self.show_page(0);self.refresh_devices()
        self.wake_message=startup.wake_message();self.native_filter=NativeInputFilter(self);QApplication.instance().installNativeEventFilter(self.native_filter)
        self.setup_tray()
        if sys.platform=="win32" and not smoke:
            import ctypes as c
            self.hotkey_user32=c.WinDLL("user32",winmode=0x800);self.hotkey_user32.RegisterHotKey.argtypes=[c.c_void_p,c.c_int,c.c_uint,c.c_uint]
            self.hotkey=bool(self.hotkey_user32.RegisterHotKey(int(self.winId()),0x4946,0x4003,0x77))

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
    def current_layer(self):
        return self.profile.layers[self.edit_layer] if self.edit_layer is not None and self.edit_layer<len(self.profile.layers) else None
    def binding_table(self):
        source=self.current_layer() or self.profile
        return source.bindings if self.profile.output_mode=="keyboard" else source.virtual_bindings
    def binding(self,key):
        layer=self.current_layer()
        if layer and key in self.binding_table():return self.binding_table()[key]
        return self.profile.bindings.get(key,Binding()) if self.profile.output_mode=="keyboard" else virtual_binding(self.profile,key)
    def layer_changed(self,*_):
        if self.syncing:return
        self.edit_layer=self.layer_combo.currentData();self.select(self.selected)
    def refresh_layers(self):
        self.layer_combo.blockSignals(True);self.layer_combo.clear();self.layer_combo.addItem("Основная раскладка",None)
        for i,l in enumerate(self.profile.layers):self.layer_combo.addItem(l.name,i)
        if self.edit_layer is not None and self.edit_layer>=len(self.profile.layers):self.edit_layer=None
        self.layer_combo.setCurrentIndex(0 if self.edit_layer is None else self.edit_layer+1);self.layer_combo.blockSignals(False)
    def manage_layers(self):
        self.stop();dialog=QDialog(self);dialog.setWindowTitle("Слои назначений");dialog.resize(560,420);l=layout(dialog,18,12)
        l.addWidget(label("Слои поверх основной раскладки","heading",True));l.addWidget(label("Слой заменяет только назначенные кнопки; остальные наследуются. Кнопка активации не отправляется в игру.","muted",True))
        layers=copy.deepcopy(self.profile.layers);listing=QListWidget();l.addWidget(listing,1)
        def refresh(i=0):
            listing.clear()
            for item in layers:listing.addItem(f"{item.name} · {self.pad_compact(item.trigger)} · "+("Удержание" if item.mode=="hold" else "Переключение"))
            listing.setCurrentRow(min(max(i,0),len(layers)-1))
        def edit(create=False):
            i=listing.currentRow()
            if create and len(layers)>=8:return
            if not create and i<0:return
            old=Layer("Новый слой","LB") if create else layers[i]
            name_,ok=QInputDialog.getText(dialog,"Название слоя","Название:",text=old.name)
            if not ok or not name_.strip():return
            picker=ChordDialog(self,source_buttons(old.trigger),allow_single=True)
            if not picker.exec():picker.deleteLater();return
            trigger=chord_key(picker.keys);picker.deleteLater()
            choices=["Удержание","Переключение"]
            mode,ok=QInputDialog.getItem(dialog,"Режим слоя","Когда слой активен?",choices,0 if old.mode=="hold" else 1,False)
            if not ok:return
            new=Layer(name_.strip()[:60],trigger,"hold" if mode==choices[0] else "toggle",copy.deepcopy(old.bindings),copy.deepcopy(old.virtual_bindings))
            if any(x.trigger==trigger for j,x in enumerate(layers) if create or j!=i):
                QMessageBox.warning(dialog,"Слой","Эта кнопка или комбинация уже активирует другой слой.");return
            if create:layers.append(new);refresh(len(layers)-1)
            else:layers[i]=new;refresh(i)
        def remove():
            i=listing.currentRow()
            if 0<=i<len(layers):layers.pop(i);refresh(i)
        r=row();r.addWidget(button("＋ Добавить",lambda:edit(True)));r.addWidget(button("Изменить",lambda:edit(False)));r.addWidget(button("Удалить",remove));l.addLayout(r)
        r=row();r.addStretch();r.addWidget(button("Отмена",dialog.reject));r.addWidget(button("Сохранить",dialog.accept,"primary"));l.addLayout(r);refresh()
        if dialog.exec():
            self.profile.layers=layers;self.edit_layer=None;self.refresh_layers();self.select(self.selected);self.changed()
        dialog.deleteLater()
    def target_pad_name(self,key):
        return PS_NAMES.get(key,name(key)) if self.profile.output_mode=="ds4" else name(key)
    def target_pad_icon(self,key):return icon(key,"ps" if self.profile.output_mode=="ds4" else "pad")
    def output_changed(self,*_):
        if self.syncing:return
        self.stop();self.profile.output_mode=self.output_mode.currentData();self.select(self.selected);self.changed()
    def restore_virtual(self):
        self.binding_table().pop(self.selected,None);self.select(self.selected);self.changed()

    def action_name(self,b):
        if b.sequence:return f"Последовательность · {len(b.sequence)} шаг."
        if b.profile_id=="next":return "Следующий профиль"
        if b.profile_id=="previous":return "Предыдущий профиль"
        if b.profile_id:return "Профиль: "+(self.library.items[b.profile_id].name if b.profile_id in self.library.items else "не найден")
        if b.target and all(k.startswith("V:") for k in split_targets(b.target)):
            return " + ".join(self.target_pad_name(k[2:]) for k in split_targets(b.target))
        return output(b.target)+(f" · 2× {output(b.double_target)}" if b.double_target else "")
    def build_mapping(self):
        p=QWidget();l=layout(p,0,12,True);self.pages.addWidget(p)
        w,c=card(14);l.addWidget(w,3);self.pad_heading=label("Ваш контроллер","heading");c.addWidget(self.pad_heading)
        c.addWidget(label("Выберите кнопку на изображении или в группе.","muted",True))
        self.diagram=Controller(self);self.diagram.setMinimumHeight(165);c.addWidget(self.diagram,1)
        self.compact={**{f"{prefix} {d}":a for prefix in ("D-pad","Left","Right") for d,a in zip(("Up","Down","Left","Right"),"↑↓←→")},"Start":"Меню","Back":"Назад","Guide":"Guide","Touchpad":"Тачпад","Misc":"Доп.","Paddle1":"P1","Paddle2":"P2","Paddle3":"P3","Paddle4":"P4"}
        # Восемь компактных вкладок; только четыре кнопки выбранной группы
        # занимают высоту. Полноразмерное изображение получает всё свободное место.
        self.chips={};self.category_buttons=[];self.category_by_key={};self.group_pages=QStackedWidget()
        self.group_pages.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed);self.group_pages.setFixedHeight(46)
        tabs=QGridLayout();tabs.setSpacing(5)
        categories=("Крестовина","Основные","L / R","Share · L3","Левый стик","Правый стик","Системные","Лепестки")
        for idx,(title,keys) in enumerate(PAD_GROUPS):
            t=button(categories[idx],lambda checked=False,idx=idx:self.choose_group(idx),"category",True)
            t.setToolTip(title);t.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed);t.setMinimumHeight(30)
            tabs.addWidget(t,idx//4,idx%4);self.category_buttons.append(t)
            box=QFrame();box.setObjectName("group");g=QGridLayout(box);g.setContentsMargins(6,6,6,6);g.setSpacing(5)
            for i,k in enumerate(keys):
                self.category_by_key[k]=idx
                b=Chip(k,lambda checked=False,k=k:self.select(k));b.setFixedHeight(32);b.setIcon(self.pad_icon(k));g.addWidget(b,0,i);self.chips[k]=b
            for i in range(len(keys),4):g.addWidget(QWidget(),0,i)
            for col in range(4):g.setColumnStretch(col,1)
            self.group_pages.addWidget(box)
        for col in range(4):tabs.setColumnStretch(col,1)
        c.addLayout(tabs);c.addWidget(self.group_pages)
        self.choose_group(1)
        chords=QFrame();chords.setObjectName("group");r=layout(chords,7,7,True);self.chord_combo=Combo();self.chord_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);self.chord_combo.setMinimumContentsLength(10);self.chord_combo.currentIndexChanged.connect(self.choose_chord);r.addWidget(self.chord_combo,1)
        r.addWidget(button("＋ Сочетание",self.add_chord));c.addWidget(chords)
        w,outer=card(12);w.setMinimumWidth(245);w.setMaximumWidth(340);l.addWidget(w,2)
        editor_body=QWidget();editor_body.setObjectName("editorBody");e=layout(editor_body,4,10)
        editor_scroll=scroll(editor_body);editor_scroll.setObjectName("mappingScroll");editor_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);outer.addWidget(editor_scroll)
        e.addWidget(label("ТИП ВЫХОДА","eyebrow"));self.output_mode=Combo()
        for caption,value in (("Клавиатура / мышь","keyboard"),("Виртуальный Xbox 360","xbox"),("Виртуальный DualShock 4","ds4")):self.output_mode.addItem(caption,value)
        self.output_mode.currentIndexChanged.connect(self.output_changed);e.addWidget(self.output_mode)
        layer_row=row(5);self.layer_combo=Combo();self.layer_combo.addItem("Основная раскладка",None);self.layer_combo.currentIndexChanged.connect(self.layer_changed);layer_row.addWidget(self.layer_combo,1);layer_row.addWidget(button("Слои…",self.manage_layers));e.addLayout(layer_row)
        e.addWidget(label("НАЗНАЧЕНИЕ","eyebrow"));source=row(6);self.selected_icon=QLabel();source.addWidget(self.selected_icon);self.selected_title=label("A","heading",True);source.addWidget(self.selected_title,1);e.addLayout(source)
        e.addWidget(label("Действие кнопки","heading",True))
        self.target_value="";self.profile_action="";self.sequence_steps=[];self.double_target=""
        self.target_icons=QHBoxLayout();self.target_icons.setSpacing(4);e.addLayout(self.target_icons)
        self.target_caption=label("Не назначено","accent",True);e.addWidget(self.target_caption)
        self.pick_btn=button("Клавиатура и мышь…",self.pick,"primary");e.addWidget(self.pick_btn);e.addWidget(button("Переключить профиль…",self.pick_profile));e.addWidget(button("Последовательность…",self.pick_sequence));self.double_btn=button("Доп. двойное нажатие…",self.pick_double);e.addWidget(self.double_btn);self.double_caption=label("","muted",True);e.addWidget(self.double_caption);self.clear_double_btn=button("Удалить двойное назначение",self.clear_double);e.addWidget(self.clear_double_btn)
        self.virtual_hint=label("Виртуальный выход требует отдельно установленного ViGEmBus. Аналоговые оси передаются напрямую, пока не переопределены.","muted",True);e.addWidget(self.virtual_hint)
        self.driver_btn=button("О драйвере виртуального выхода…",self.show_driver);e.addWidget(self.driver_btn)
        e.addSpacing(2);e.addWidget(label("Когда срабатывает","eyebrow"))
        self.mode=Combo()
        for k,(t,_) in MODES.items():self.mode.addItem(t,k)
        self.mode.currentIndexChanged.connect(self.edit);e.addWidget(self.mode)
        self.mode_desc=label("","muted",True);e.addWidget(self.mode_desc)
        self.delay=QSpinBox();self.delay.setRange(100,1500);self.delay.setSuffix(" мс");self.delay.setSingleStep(50);self.delay.valueChanged.connect(self.edit);e.addWidget(self.delay)
        self.repeat_interval=QSpinBox();self.repeat_interval.setRange(0,10000);self.repeat_interval.setSingleStep(100);self.repeat_interval.setSuffix(" мс");self.repeat_interval.setSpecialValueText("Частота профиля")
        self.repeat_interval.valueChanged.connect(self.edit);e.addWidget(self.repeat_interval)
        self.repeat_mods=QCheckBox("Удерживать модификаторы между повторами");self.repeat_mods.toggled.connect(self.edit);e.addWidget(self.repeat_mods)
        self.valid=label("","accent",True);self.valid.setVisible(False);e.addWidget(self.valid);e.addStretch()
        self.restore_btn=button("Восстановить прямой ввод",self.restore_virtual);outer.addWidget(self.restore_btn)
        outer.addWidget(button("Очистить назначение",lambda:self.set_target("")))
    def choose_group(self,i):
        self.group_pages.setCurrentIndex(i)
        for n,b in enumerate(self.category_buttons):b.setChecked(i==n)
    def choose_chord(self,i):
        key=self.chord_combo.itemData(i)
        if key and not self.syncing:self.select(key)
    def add_chord(self):
        self.stop();dialog=ChordDialog(self)
        if dialog.exec():self.select(chord_key(dialog.keys))
        dialog.deleteLater()
    def refresh_chords(self):
        self.chord_combo.blockSignals(True);self.chord_combo.clear();self.chord_combo.addItem("Сочетания геймпада",None)
        base=self.profile.bindings if self.profile.output_mode=="keyboard" else self.profile.virtual_bindings
        keys=[k for k in dict.fromkeys([*base,*self.binding_table()]) if "+" in k]
        if "+" in self.selected and self.selected not in keys:keys.append(self.selected)
        for k in keys:self.chord_combo.addItem(self.pad_compact(k)+"  ·  "+self.action_name(self.binding(k)),k)
        self.chord_combo.setCurrentIndex(max(0,self.chord_combo.findData(self.selected)));self.chord_combo.blockSignals(False)
    def pick_target(self,value):
        if self.profile.output_mode!="keyboard":
            dialog=ChordDialog(self,[k[2:] for k in split_targets(value) if k.startswith("V:")],target_mode=True)
            result="+".join("V:"+k for k in VIRTUAL_BUTTONS if k in dialog.keys) if dialog.exec() else None
        else:
            dialog=KeyPicker(self,split_targets(value))
            result="+".join(dialog.keys) if dialog.exec() else None
        dialog.deleteLater();return result
    def pick(self):
        result=self.pick_target(self.target_value)
        if result is not None:self.set_target(result)
    def clear_double(self):
        self.double_target="";self.render_target();self.edit()
    def pick_double(self):
        value=self.pick_target(self.double_target)
        if value is None:return
        self.double_target=value;self.profile_action="";self.sequence_steps=[]
        self.syncing=True;self.mode.setCurrentIndex(self.mode.findData("hold"));self.syncing=False
        self.render_target();self.edit()
    def pick_sequence(self):
        dialog=SequenceDialog(self,self.sequence_steps,self.pick_target)
        if dialog.exec():
            self.target_value="";self.profile_action="";self.double_target="";self.sequence_steps=copy.deepcopy(dialog.steps)
            self.syncing=True
            if self.mode.currentData() not in ("hold","long","double"):self.mode.setCurrentIndex(self.mode.findData("hold"))
            self.syncing=False;self.render_target();self.edit()
        dialog.deleteLater()
    def refresh_driver(self,*_):
        if self.native_lab:
            try:check_native_driver()
            except OSError as exc:
                self.driver_status.setText("InputForge Pad недоступен: "+str(exc))
                return False
            self.driver_status.setText("● InputForge Pad ABI совместим. Распознавание XUSB проверяется отдельно.")
            return True
        try:check_driver()
        except (OSError,AttributeError) as exc:
            self.driver_status.setText(str(exc))
            return False
        self.driver_status.setText("● ViGEmBus доступен. Можно включать виртуальный Xbox 360 или DualShock 4.")
        self.driver_help.hide()
        return True

    def refresh_native_status(self,*_):
        try:check_native_driver()
        except OSError:
            self.native_status.setText("Собственный InputForge Pad недоступен. Подписанный системный драйвер пока не включён в установщик. Основной профиль (клавиатура и мышь) работает без него.")
            return False
        self.native_status.setText("Драйвер найден, ABI совместим. Использование XUSB остаётся лабораторным до проверки на Windows.")
        return True

    def driver_failure(self,exc):
        if self.native_lab:return
        if isinstance(exc,DriverError):
            self.driver_status.setText(str(exc))
            self.driver_help.show()

    def show_driver(self,*_):
        if self.native_lab:return
        dialog=QDialog(self);dialog.setWindowTitle("Виртуальный геймпад · ViGEmBus");dialog.setMinimumWidth(430);l=layout(dialog,20,12)
        l.addWidget(label("Драйвер виртуального Xbox / DualShock","heading",True))
        status=label("","accent",True);l.addWidget(status)
        l.addWidget(label("Для игрового профиля нужен ViGEmBus 1.22.0. Это архивированный сторонний драйвер. Он не включён в InputForge и не загружается автоматически. Скачайте оригинальный установщик с GitHub; если Windows блокирует файл, не восстанавливайте его. Затем можно выбрать проверенный файл, чтобы InputForge запомнил его установку и предложил отдельное удаление. Основной профиль работает без драйвера.","muted",True))
        def refresh(*_):
            self.refresh_driver();status.setText(self.driver_status.text())
        def install_driver(*_):
            filename,_=QFileDialog.getOpenFileName(dialog,"Выберите скачанный оригинальный ViGEmBus 1.22.0",str(Path.home()/"Downloads"),"Установщик ViGEmBus (*.exe)")
            if not filename:return
            if QMessageBox.question(dialog,"Установка системного драйвера","InputForge проверит SHA-256 выбранного файла и запустит оригинальный установщик с подтверждением Windows. Продолжить?")==QMessageBox.StandardButton.Yes:
                if self.running:self.stop()
                try:QMessageBox.information(dialog,"ViGEmBus",driver_install.install(filename))
                except (OSError,ValueError) as exc:QMessageBox.warning(dialog,"Установка драйвера",str(exc))
                refresh()
        l.addWidget(button("Скачать с официального GitHub",lambda:webbrowser.open(DRIVER_INSTALLER),"primary"))
        l.addWidget(button("Установить скачанный файл…",install_driver))
        l.addWidget(button("Открыть страницу оригинального релиза",lambda:webbrowser.open(DRIVER_URL)))
        r=row();r.addWidget(button("Проверить",refresh));r.addWidget(button("Закрыть",dialog.accept));l.addLayout(r)
        refresh();dialog.exec();dialog.deleteLater()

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
        self.target_value="";self.sequence_steps=[];self.double_target="";self.profile_action=value;self.syncing=True
        if self.mode.currentData() not in ("hold","long","double"):self.mode.setCurrentIndex(self.mode.findData("hold"))
        self.syncing=False;self.render_target();self.edit()
    def set_target(self,value):
        Binding(value).validate()
        self.target_value=value;self.profile_action="";self.sequence_steps=[]
        if not value:self.double_target=""
        self.render_target();self.edit()
    def render_target(self):
        keys=split_targets(self.target_value)
        self.double_caption.setText("Двойное: "+self.action_name(Binding(self.double_target)) if self.double_target else "")
        self.double_caption.setVisible(bool(self.double_target));self.clear_double_btn.setVisible(bool(self.double_target))
        self.target_caption.setText(self.action_name(Binding(self.target_value,profile_id=self.profile_action,sequence=self.sequence_steps)))
        while self.target_icons.count():
            item=self.target_icons.takeAt(0);widget=item.widget()
            if widget:widget.hide();widget.deleteLater()
        if self.profile_action:self.target_icons.addWidget(label("↻","heading"))
        if self.sequence_steps:self.target_icons.addWidget(label("▶  "+str(len(self.sequence_steps)),"heading"))
        for k in keys[:4]:
            w=QLabel();w.setPixmap((self.target_pad_icon(k[2:]) if k.startswith("V:") else icon(k)).pixmap(QSize(36,28)));w.setToolTip(self.target_pad_name(k[2:]) if k.startswith("V:") else compact_name(k));self.target_icons.addWidget(w);w.show()
        if len(keys)>4:self.target_icons.addWidget(label(f"+{len(keys)-4}","muted"))
        if not keys and not self.profile_action and not self.sequence_steps:
            direct=self.profile.output_mode!="keyboard" and self.selected not in self.binding_table() and (self.selected in ("LT","RT") or self.selected.startswith(("Left ","Right ")))
            self.target_icons.addWidget(label("Аналоговый вход" if direct else "—","muted"))
            if direct:self.target_caption.setText("Прямая передача оси")
        self.target_icons.addStretch()
    def select(self,k):
        try:
            if chord_key(source_buttons(k))!=k:return
        except ValueError:return
        self.selected=k;self.syncing=True;b=self.binding(k)
        virtual=self.profile.output_mode!="keyboard";self.output_mode.setCurrentIndex(self.output_mode.findData(self.profile.output_mode))
        self.pick_btn.setText("Кнопки виртуального геймпада…" if virtual else "Клавиатура и мышь…")
        self.virtual_hint.setVisible(virtual);self.driver_btn.setVisible(virtual);self.restore_btn.setVisible(virtual or self.current_layer() is not None);self.restore_btn.setText("Восстановить наследование" if self.current_layer() else "Восстановить прямой ввод")

        if k in self.category_by_key:self.choose_group(self.category_by_key[k])
        self.selected_title.setText(self.pad_name(k))
        self.selected_icon.setPixmap(self.pad_icon(k).pixmap(QSize(44,34)) if "+" not in k else QPixmap());self.selected_icon.setVisible("+" not in k)
        self.target_value=b.target;self.profile_action=b.profile_id;self.sequence_steps=copy.deepcopy(b.sequence);self.double_target=b.double_target;self.render_target();self.sync_editor();self.mode.setCurrentIndex(self.mode.findData(b.mode));self.delay.setValue(b.delay_ms);self.repeat_interval.setValue(b.repeat_interval_ms);self.repeat_mods.setChecked(b.hold_modifiers);self.syncing=False
        self.sync_editor();self.refresh_chips()
    def sync_editor(self):
        # Для смены профиля доступны только одноразовые действия.
        mode=self.mode.currentData() or "hold"
        self.mode.blockSignals(True);self.mode.clear()
        for k,(t,_) in MODES.items():
            if (not self.double_target or k=="hold") and (not (self.profile_action or self.sequence_steps) or k in ("hold","long","double")):self.mode.addItem("Нажатие" if (self.profile_action or self.sequence_steps) and k=="hold" else t,k)
        self.mode.setCurrentIndex(max(0,self.mode.findData(mode)));self.mode.blockSignals(False)
        mode=self.mode.currentData();self.mode_desc.setText("Запускает одно действие за нажатие." if (self.profile_action or self.sequence_steps) and mode=="hold" else MODES[mode][1]);self.delay.setVisible(mode in ("double","long") or bool(self.double_target));self.repeat_interval.setVisible(mode=="turbo");self.repeat_mods.setVisible(mode=="turbo" and self.profile.output_mode=="keyboard")
    def edit(self,*_):
        if self.syncing:return
        self.sync_editor();b=Binding(self.target_value,self.mode.currentData(),self.delay.value(),self.profile_action,copy.deepcopy(self.sequence_steps),self.double_target,self.repeat_interval.value() if self.mode.currentData()=="turbo" else 0,self.repeat_mods.isChecked() if self.mode.currentData()=="turbo" and self.profile.output_mode=="keyboard" else False)
        try:b.validate()
        except ValueError as exc:self.valid.setText(str(exc));self.valid.setVisible(True);return
        previous=self.binding(self.selected)
        if self.profile.output_mode!="keyboard":
            if any(k not in VIRTUAL_TARGETS for k in split_targets(b.target)+split_targets(b.double_target)+tuple(k for step in b.sequence for k in split_targets(step["target"]))):
                self.valid.setText("Выберите кнопки виртуального геймпада.");self.valid.setVisible(True);return
            self.binding_table()[self.selected]=b
        elif self.current_layer() or b.target or b.profile_id or b.sequence or b.double_target:self.binding_table()[self.selected]=b
        else:self.binding_table().pop(self.selected,None)
        # Назначение направления правого стика отключает конкурирующий вывод мыши.
        if (b.target or b.profile_id or b.sequence or b.double_target) and self.current_layer() is None and self.profile.output_mode=="keyboard" and any(k.startswith("Right ") for k in source_buttons(self.selected)) and self.profile.mouse_enabled:
            self.profile.mouse_enabled=False
            if hasattr(self,"mouse"):
                self.syncing=True;self.mouse.setChecked(False);self.syncing=False
        self.refresh_chips()
        if b!=previous:self.changed()
        if (b.target or b.profile_id or b.sequence or b.double_target) and self.current_layer() is None and self.profile.output_mode=="keyboard" and any(k.startswith("Right ") for k in source_buttons(self.selected)):
            self.note.setText("Направление правого стика назначено. Управление курсором можно включить в «Стики и мышь».")
    def refresh_chips(self):
        for k,b in self.chips.items():
            binding=self.binding(k);t=self.action_name(binding);short=t if len(t)<9 else t[:7]+"…"
            direct=self.profile.output_mode!="keyboard" and k not in self.binding_table() and (k in ("LT","RT") or k.startswith(("Left ","Right ")))
            b.caption(f"{self.pad_compact(k)} · {short if binding.target or binding.profile_id or binding.sequence or binding.double_target else ('Ось' if direct else '—')}");b.setChecked(k in source_buttons(self.selected))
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
        for key,t,low,high,scale in (("deadzone","Мёртвая зона",0,95,100),("exponent","Кривая отклика",25,400,100),("sensitivity","Скорость курсора",20,3000,1),("turbo_hz","Частота повтора",1,20,1),("scroll_speed","Скорость прокрутки курками",2,30,1)):
            rr=row();rr.addWidget(label(t),1);v=label("","accent");rr.addWidget(v);c.addLayout(rr)
            slider=QSlider(Qt.Orientation.Horizontal);slider.setRange(low,high);slider.valueChanged.connect(lambda n,k=key,sc=scale:self.slider_changed(k,n/sc));c.addWidget(slider);self.sliders[key]=(slider,scale);self.values[key]=v
        self.curve_info=label("","muted",True);c.addWidget(self.curve_info)
        self.mouse=QCheckBox("Правый стик управляет мышью");self.invert=QCheckBox("Инвертировать вертикальную ось")
        self.mouse.toggled.connect(lambda v:self.flag("mouse_enabled",v));self.invert.toggled.connect(lambda v:self.flag("invert_y",v));c.addWidget(self.mouse);c.addWidget(self.invert)
        self.smooth_scroll=QCheckBox("Плавная прокрутка курками L2 / R2");self.smooth_scroll.toggled.connect(lambda v:self.flag("smooth_scroll",v));c.addWidget(self.smooth_scroll);c.addStretch()
        c.addWidget(button("Восстановить настройки стиков",self.reset_sticks))
        w,c=card();l.addWidget(w,1);c.addWidget(label("Проверка в реальном времени","heading",True));c.addWidget(label("Круг — мёртвая зона. Двигайте правый стик.","muted",True));self.stick=StickPlot(self);c.addWidget(self.stick,1)
        c.addWidget(label("Датчики · при поддержке SDL2","heading"));self.gyro=QCheckBox("Гироскоп управляет мышью");self.touch=QCheckBox("Тачпад управляет мышью")
        for key,box in (("gyro_mouse",self.gyro),("touch_mouse",self.touch)):
            box.toggled.connect(lambda v,k=key:self.flag(k,v));c.addWidget(box)
        for key,t,low,high in (("gyro_gain","Чувствительность гироскопа",50,2000),("touch_gain","Чувствительность тачпада",100,3000)):
            rr=row();rr.addWidget(label(t),1);v=label("","accent");rr.addWidget(v);c.addLayout(rr)
            slider=QSlider(Qt.Orientation.Horizontal);slider.setRange(low,high);slider.valueChanged.connect(lambda n,k=key:self.slider_changed(k,n));c.addWidget(slider);self.sliders[key]=(slider,1);self.values[key]=v
        self.sensor_info=label("Гироскоп: — · Тачпад: —","muted",True);c.addWidget(self.sensor_info)
    def slider_changed(self,k,value):
        self.values[k].setText(f"{value:.0%}" if k=="deadzone" else f"{value:.2f}" if k=="exponent" else str(int(value)))
        if not self.syncing:
            setattr(self.profile,k,value)
            if k=="exponent":self.profile.right_curve=[];self.curve_info.setText("Стандартная кривая отклика")
            self.changed()
        self.stick.update()
    def flag(self,k,v):
        if not self.syncing:setattr(self.profile,k,v);self.changed()
    def reset_sticks(self):
        d=Profile.default()
        for k in list(self.sliders)+["mouse_enabled","invert_y","gyro_mouse","touch_mouse","smooth_scroll"]:setattr(self.profile,k,getattr(d,k))
        self.profile.left_gain=d.left_gain;self.profile.right_curve=[];self.populate();self.changed()
    def build_profiles(self):
        p=QWidget();l=layout(p,0,12,True);self.pages.addWidget(p)
        w,c=card();l.addWidget(w,1);c.addWidget(label("Библиотека профилей","heading"));c.addWidget(label("Отдельная раскладка для каждой игры или задачи.","muted",True))
        self.profile_list=QListWidget();self.profile_list.currentRowChanged.connect(self.list_selected);c.addWidget(self.profile_list,1)
        c.addWidget(button("＋  Новый профиль",self.new_profile,"primary"))
        w,c=card();l.addWidget(w,1);c.addWidget(label("Управление профилем","heading"));c.addWidget(label("Профили хранятся на этом компьютере.","muted",True))
        for text,act in (("Переименовать",self.rename),("Создать копию",self.duplicate),("Привязка к игре / процессу…",self.configure_process),("Импорт из файла",self.import_profile),("Экспорт в файл",self.export),("Восстановить раскладку",self.defaults),("Удалить профиль",self.delete_profile)):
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
        old=self.library.active;ids=list(self.library.items)
        target=ids[(ids.index(old)+(1 if action=="next" else -1))%len(ids)] if action in ("next","previous") else action
        if target not in self.library.items:
            self.engine.wait_neutral=True;self.note.setText("Профиль назначения удалён или не импортирован.");return
        if target==old:self.engine.wait_neutral=True;return
        if not self.save():self.stop();return
        previous=self.engine;old_profile=copy.deepcopy(self.profile);new_profile=copy.deepcopy(self.library.items[target])
        same=previous.profile.output_mode==new_profile.output_mode
        closed=False
        try:
            previous.reset();self.stop_rumble()
            if isinstance(previous,VirtualEngine) and not same:
                previous.close();closed=True;self.virtual_source_ids=None
            self.engine=self.make_engine(new_profile,wait_neutral=True,output_device=previous.output if same else None)
        except (OSError,ValueError) as exc:
            # Отказ виртуального драйвера не должен лишать пользователя прежнего режима.
            try:
                self.engine=self.make_engine(old_profile,wait_neutral=True,output_device=None if closed else previous.output)
                self.note.setText("Не удалось переключить профиль. Прежний режим сохранён: "+str(exc));self.driver_failure(exc)
            except (OSError,ValueError):self.stop();self.note.setText(str(exc))
            return
        self.library.active=target;self.profile=new_profile;self.selected="A"
        self.refresh_profiles();self.populate()
        if not self.save():self.stop();return
        self.slot.setEnabled(self.profile.output_mode=="keyboard");self.feedback_color=None
        if new_profile.output_mode!="keyboard":self.driver_help.hide()
        self.note.setText("Активный профиль: "+self.profile.name+" · раскладка работает.")
    def populate(self):
        self.edit_layer=None;self.refresh_layers();self.select(self.selected);self.syncing=True
        for k,(slider,scale) in self.sliders.items():
            n=getattr(self.profile,k);slider.setValue(round(n*scale));self.slider_changed(k,n)
        self.curve_info.setText("Импортированная кривая отклика · "+str(len(self.profile.right_curve))+" точки" if self.profile.right_curve else "Стандартная кривая отклика")
        self.smooth_scroll.setChecked(self.profile.smooth_scroll);self.mouse.setChecked(self.profile.mouse_enabled);self.invert.setChecked(self.profile.invert_y);self.gyro.setChecked(self.profile.gyro_mouse);self.touch.setChecked(self.profile.touch_mouse);self.rumble_strength.setValue(round(self.profile.rumble_scale*100));self.syncing=False
    def save(self,*_):
        try:
            # Незаконченный текст не должен незаметно теряться.
            Binding(self.target_value,self.mode.currentData(),self.delay.value(),self.profile_action,copy.deepcopy(self.sequence_steps),self.double_target,self.repeat_interval.value() if self.mode.currentData()=="turbo" else 0,self.repeat_mods.isChecked() if self.mode.currentData()=="turbo" and self.profile.output_mode=="keyboard" else False).validate()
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
            self.stop();n=self.profile.name;self.profile=builtins().get(self.library.active,Profile.default());self.profile.name=n;self.populate();self.changed()
    def build_monitor(self):
        p=QWidget();l=layout(p);self.pages.addWidget(p);w,c=card();l.addWidget(w)
        c.addWidget(label("Проверка устройства","heading"));self.device_info=label("Подключите геймпад по USB или Bluetooth.","accent",True);c.addWidget(self.device_info)
        self.live=label("Контроллер не подключён","muted",True);c.addWidget(self.live)
        self.raw_live=label("","muted",True);c.addWidget(self.raw_live)
        buttons=row();self.scan_btn=button("Обновить список",self.refresh_devices);buttons.addWidget(self.scan_btn)
        self.calibrate_btn=button("Настроить кнопки и оси…",self.calibrate);self.calibrate_btn.setVisible(False);buttons.addWidget(self.calibrate_btn);self.keyboard_config_btn=button("Назначить клавиатуру и мышь…",self.configure_keyboard);self.keyboard_config_btn.setVisible(False);buttons.addWidget(self.keyboard_config_btn);self.multi_config_btn=button("Профили контроллеров…",self.configure_multi);self.multi_config_btn.setVisible(False);buttons.addWidget(self.multi_config_btn);buttons.addStretch();c.addLayout(buttons)
        feedback=row();self.rumble_btn=button("Проверить вибрацию",self.test_rumble);feedback.addWidget(self.rumble_btn)
        feedback.addWidget(button("Цвет подсветки…",self.choose_led));self.rumble_strength=QSlider(Qt.Orientation.Horizontal);self.rumble_strength.setRange(0,100)
        self.rumble_strength.valueChanged.connect(lambda v:self.flag("rumble_scale",v/100));feedback.addWidget(label("Сила", "muted"));feedback.addWidget(self.rumble_strength,1);c.addLayout(feedback)
        self.feedback_info=label("Вибрация и подсветка зависят от модели контроллера.","muted",True);c.addWidget(self.feedback_info)
        plots=row();self.monitors=[]
        for side,t in (("left","Левый стик"),("right","Правый стик")):
            box=QWidget();v=layout(box);v.addWidget(label(t,"eyebrow"));plot=StickPlot(self,side);self.monitors.append(plot);v.addWidget(plot,1);plots.addWidget(box,1)
        c.addLayout(plots,1)
    def feedback_targets(self):
        key=self.slot.currentData()
        if key in ("combined","multi"):return [d.id for d in self.input.devices if self.virtual_source_ids is None or d.id in self.virtual_source_ids]
        return [key] if key and key!="keyboard" else []
    def send_feedback(self,rumble=None,led=None):
        ok=False
        for key in self.feedback_targets():
            if self.input.feedback(key,rumble=rumble,led=led):
                ok=True
                if rumble is not None:self.rumble_keys.add(key)
        return ok
    def stop_rumble(self):
        for key in self.rumble_keys:self.input.feedback(key,rumble=(0,0,0))
        self.rumble_keys.clear()
    def test_rumble(self):
        strength=round(32767*self.profile.rumble_scale)
        ok=self.send_feedback(rumble=(strength,strength,500))
        self.feedback_info.setText("Вибрация: команда отправлена." if ok else "Вибрация недоступна для этого подключения.")
        QTimer.singleShot(550,self.stop_rumble)
    def choose_led(self):
        current=QColor(*self.profile.led_color) if self.profile.led_color else QColor(121,230,206)
        color=QColorDialog.getColor(current,self,"Цвет подсветки контроллера")
        if not color.isValid():return
        self.profile.led_color=[color.red(),color.green(),color.blue()];self.changed()
        self.feedback_info.setText("Цвет отправлен контроллеру." if self.send_feedback(led=tuple(self.profile.led_color)) else "Цвет сохранён. Устройство может не поддерживать подсветку.")
    def game_feedback(self,now):
        if now-self.feedback_at<.25:return
        if isinstance(self.engine,MultiEngine):
            self.feedback_at=now
            for device,rumble,color in self.engine.feedback():
                if rumble[:2]!=(0,0) or device in self.rumble_keys:
                    if self.input.feedback(device,rumble=rumble):self.rumble_keys.add(device)
                if color and self.multi_colors.get(device)!=color:self.input.feedback(device,led=color);self.multi_colors[device]=color
            return
        if not isinstance(self.engine,VirtualEngine):return
        self.feedback_at=now
        large,small,color=getattr(self.engine.output,"feedback_state",(0,0,None))
        scale=self.engine.profile.rumble_scale
        if large or small or self.rumble_keys:self.send_feedback(rumble=(round(large*scale),round(small*scale),400))
        desired=tuple(self.engine.profile.led_color) if self.engine.profile.led_color else color
        if desired and desired!=self.feedback_color:self.send_feedback(led=desired);self.feedback_color=desired
    def build_settings(self):
        p=QWidget();l=layout(p);self.pages.addWidget(p);w,c=card();l.addWidget(scroll(w))
        c.addWidget(label("Обновления InputForge","heading"));c.addWidget(label(f"Установленная версия: {__version__}. Обновления загружаются из официального GitHub, профили сохраняются.","muted",True))
        self.update_btn=button("Проверить обновления",self.check_update,"primary");self.update_btn.setEnabled(not self.native_lab);c.addWidget(self.update_btn)
        c.addSpacing(10);c.addWidget(label("Автопереключение","heading"))
        self.auto_profiles=QCheckBox("Автоматически включать привязанный профиль при смене активной игры")
        try:self.auto_profiles.setChecked(bool(json.loads((self.directory/"settings.json").read_text(encoding="utf-8")).get("auto_profiles",False)))
        except (OSError,ValueError,AttributeError):pass
        self.auto_profiles.toggled.connect(self.save_settings);c.addWidget(self.auto_profiles)
        c.addSpacing(10);c.addWidget(label("Запуск и системный трей","heading"))
        self.launch_at_login=QCheckBox("Запускать InputForge вместе с Windows")
        self.launch_at_login.setChecked(startup.enabled() if not self.smoke and not self.native_lab else False)
        self.launch_at_login.setEnabled(sys.platform=="win32" and not self.native_lab);self.launch_at_login.toggled.connect(self.change_startup);c.addWidget(self.launch_at_login)
        self.activate_at_login=QCheckBox("При автозапуске активировать последнюю раскладку")
        self.close_to_tray=QCheckBox("При закрытии сворачивать в системный трей")
        settings={}
        try:settings=json.loads((self.directory/"settings.json").read_text(encoding="utf-8"))
        except (OSError,ValueError):pass
        self.multi_profiles=settings.get("multi_profiles",{}) if isinstance(settings.get("multi_profiles",{}),dict) else {}
        self.activate_at_login.setChecked(bool(settings.get("activate_at_login",True)));self.close_to_tray.setChecked(bool(settings.get("close_to_tray",True)))
        self.activate_at_login.toggled.connect(self.save_settings);self.close_to_tray.toggled.connect(self.save_settings)
        self.activate_at_login.setEnabled(self.launch_at_login.isChecked());c.addWidget(self.activate_at_login);c.addWidget(self.close_to_tray)
        c.addWidget(label("Автозапуск ждёт подключения контроллера. Кнопка «Выход» в трее полностью останавливает программу.","muted",True))
        c.addSpacing(10);c.addWidget(label("Виртуальный геймпад · InputForge Pad" if self.native_lab else "Виртуальный геймпад · ViGEmBus","heading"))
        if self.native_lab:c.addWidget(label("Лабораторный режим. Только Xbox/XUSB и один исходный SDL2-геймпад или клавиатура. Профили временные. Новые устройства после активации игнорируются до перезапуска. Драйвер не устанавливается автоматически.","muted",True))
        self.driver_status=label("Нажмите «Проверить драйвер», чтобы проверить доступность виртуального выхода.","muted",True);c.addWidget(self.driver_status)
        drow=row();drow.addWidget(button("Проверить драйвер",self.refresh_driver))
        if not self.native_lab:drow.addWidget(button("Установка драйвера…",self.show_driver))
        c.addLayout(drow)
        if not self.native_lab:
            c.addSpacing(10);c.addWidget(label("InputForge Pad · собственный драйвер","heading"))
            self.native_status=label("Разработка: драйвер пока не входит в этот установщик. Обычный режим работает без него.","muted",True);c.addWidget(self.native_status)
            c.addWidget(button("Проверить InputForge Pad",self.refresh_native_status))
        if not self.native_lab:
            c.addSpacing(10);c.addWidget(label("Исходный контроллер · экспериментально","heading"))
            self.hiding_info=label("","muted",True);c.addWidget(self.hiding_info);self.refresh_hiding()
            hrow=row();hrow.addWidget(button("Скрыть физический геймпад…",self.configure_hiding));hrow.addWidget(button("Восстановить устройства",self.restore_hiding));c.addLayout(hrow)
            c.addWidget(button("Официальная документация HidHide",lambda:webbrowser.open(HIDHIDE_DOCS)))
        c.addWidget(label("Привязки задаются в «Мои профили». Работает только после активации раскладки, не запускает игры.","muted",True));c.addSpacing(8);c.addWidget(label("О программе","heading"));c.addWidget(label("Русский язык · Windows 10/11 · бесплатный открытый код. Поддержка SDL2 (включая PlayStation, Xbox и совместимые HID-геймпады), резерв WinMM/XInput. Вывод клавиатуры и мыши.","muted",True))
        c.addWidget(button("Открыть релизы в браузере",lambda:webbrowser.open(f"https://github.com/{updater.REPO}/releases")));c.addWidget(button("Открыть страницу проекта",lambda:webbrowser.open(f"https://github.com/{updater.REPO}")));c.addWidget(button("Лицензии и исходный код Qt",lambda:webbrowser.open(f"https://github.com/{updater.REPO}/blob/main/licenses/NOTICE.md")));c.addStretch()
    def refresh_hiding(self):
        if not hasattr(self,"hiding_info"):return
        if self.hiding.path.exists():self.hiding_info.setText("Сеанс скрытия активен. Восстановите устройство после использования; при выходе InputForge попробует вернуть только свои изменения.")
        elif find_cli():self.hiding_info.setText("HidHide обнаружен. Выберите физический игровой HID-контроллер. Не выбирайте виртуальный выход.")
        else:self.hiding_info.setText("Необязательный драйвер HidHide не обнаружен. Без него программы могут видеть и физический, и виртуальный контроллер.")
    def configure_hiding(self):
        if self.native_lab:return
        if not getattr(sys,"frozen",False):QMessageBox.information(self,"HidHide","Скрытие доступно только из собранного EXE, чтобы не разрешать доступ всем Python-приложениям.");return
        if self.hiding.path.exists():QMessageBox.information(self,"HidHide","Сначала восстановите текущий сеанс скрытия.");return
        if not find_cli():
            if QMessageBox.question(self,"HidHide","Для скрытия нужен отдельно установленный HidHide. Открыть официальную документацию?")==QMessageBox.StandardButton.Yes:webbrowser.open(HIDHIDE_DOCS)
            return
        self.stop()
        try:devices=self.hiding.devices()
        except (OSError,ValueError,TypeError) as exc:QMessageBox.warning(self,"HidHide",str(exc));return
        if not devices:QMessageBox.information(self,"HidHide","Игровые HID-устройства не найдены.");return
        dialog=QDialog(self);dialog.setWindowTitle("Скрытие исходного устройства");dialog.resize(680,335);l=layout(dialog,20,12)
        l.addWidget(label("Выберите физический контроллер","heading"));l.addWidget(label("Выбранный контроллер станет недоступен другим приложениям. InputForge сохранит доступ. Не скрывайте виртуальный Xbox / DS4. После изменения переподключите геймпад; ограничения конкретных игр остаются в силе.","muted",True))
        choice=Combo();choice.addItem("Выберите устройство",None)
        for path,title in devices.items():choice.addItem(title+" · "+path,path)
        l.addWidget(choice);selected=label("","accent",True);l.addWidget(selected)
        r=row();r.addStretch();r.addWidget(button("Отмена",dialog.reject));ok=button("Скрыть",dialog.accept,"primary");ok.setEnabled(False);r.addWidget(ok);l.addLayout(r)
        def select(*_):selected.setText(choice.currentData() or "");ok.setEnabled(bool(choice.currentData()))
        choice.currentIndexChanged.connect(select);l.addStretch()
        if dialog.exec() and choice.currentData():
            try:self.hiding.activate(choice.currentData());self.note.setText("Скрытие включено. Переподключите физический контроллер.")
            except (OSError,ValueError,TypeError) as exc:QMessageBox.warning(self,"HidHide",str(exc))
        dialog.deleteLater();self.refresh_hiding()
    def restore_hiding(self,*_):
        try:
            if self.hiding.restore():self.note.setText("Исходное устройство восстановлено. При необходимости переподключите его.")
        except (OSError,ValueError,KeyError) as exc:QMessageBox.warning(self,"HidHide",str(exc)+"\nОткройте оригинальный конфигуратор HidHide для ручного восстановления.")
        self.refresh_hiding()
    def physical_devices(self):
        return [d for d in self.input.devices if self.virtual_source_ids is None or d.id in self.virtual_source_ids]
    def multi_sources(self):
        # Идентификатор модели + порядковый номер среди одинаковых моделей.
        counts={};result=[]
        for d in self.physical_devices():
            key=d.backend+":"+d.guid;counts[key]=counts.get(key,0)+1
            result.append((d,key+":"+str(counts[key])))
        return result
    def configure_multi(self):
        self.stop();dialog=QDialog(self);dialog.setWindowTitle("Независимые профили контроллеров");dialog.resize(660,390);l=layout(dialog,20,12)
        l.addWidget(label("Профиль для каждого контроллера","heading"));l.addWidget(label("Каждый вход работает независимо. Виртуальный выход создаёт отдельный виртуальный геймпад. Одинаковые физические модели различаются порядком подключения.","muted",True))
        fields={}
        for d,key in self.multi_sources():
            l.addWidget(label(d.caption,"accent",True));combo=Combo();combo.addItem("Не использовать",None)
            for pid,p in self.library.items.items():combo.addItem(p.name,pid)
            combo.setCurrentIndex(max(0,combo.findData(self.multi_profiles.get(key,self.library.active))));l.addWidget(combo);fields[key]=combo
        l.addStretch();r=row();r.addStretch();r.addWidget(button("Отмена",dialog.reject));r.addWidget(button("Сохранить",dialog.accept,"primary"));l.addLayout(r)
        if dialog.exec():
            self.multi_profiles.update({k:c.currentData() for k,c in fields.items()});self.save_settings();self.note.setText("Профили устройств сохранены.")
        dialog.deleteLater()
    def make_multi(self):
        if self.native_lab:raise OSError("В лаборатории InputForge Pad доступен только один исходный контроллер.")
        assignments={d.id:pid for d,key in self.multi_sources() if (pid:=self.multi_profiles.get(key,self.library.active)) in self.library.items}
        if not assignments:raise OSError("Назначьте хотя бы один профиль в «Диагностике».")
        self.virtual_source_ids=set(d.id for d in self.physical_devices())
        try:return MultiEngine(assignments,self.library.items,SendOutput())
        except BaseException:self.virtual_source_ids=None;raise
    def configure_keyboard(self):
        self.stop();dialog=QDialog(self);dialog.setWindowTitle("Клавиатура и мышь → геймпад");dialog.setMinimumWidth(510);l=layout(dialog,18,12)
        l.addWidget(label("Кнопки клавиатуры и мыши","heading"));l.addWidget(label("Выберите действие физического ввода. Исходные события Windows не подавляются.","muted",True))
        mapping=dict(self.profile.keyboard_input)
        selection=Combo()
        for k in BUTTONS:selection.addItem(self.pad_name(k),k)
        l.addWidget(selection)
        current=label("","accent",True);l.addWidget(current)
        def refresh(*_):current.setText(output(mapping.get(selection.currentData(),"")))
        def pick():
            picker=KeyPicker(dialog,split_targets(mapping.get(selection.currentData(),"")))
            if picker.exec():
                if any(k.startswith("Wheel") for k in picker.keys):QMessageBox.warning(dialog,"Недоступный вход","Колесо пока доступно только как выход.")
                else:mapping[selection.currentData()]="+".join(picker.keys);refresh()
            picker.deleteLater()
        def clear():mapping.pop(selection.currentData(),None);refresh()
        selection.currentIndexChanged.connect(refresh);refresh()
        r=row();r.addWidget(button("Выбрать клавиши…",pick,"primary"));r.addWidget(button("Очистить",clear));l.addLayout(r)
        mouse=QCheckBox("Движение мыши управляет правым стиком");mouse.setChecked(self.profile.mouse_to_stick);l.addWidget(mouse)
        l.addWidget(label("Чувствительность: количество отсчётов мыши для полного отклонения","muted",True))
        scale=QSpinBox();scale.setRange(1,1000);scale.setValue(round(self.profile.mouse_scale));l.addWidget(scale)
        r=row();r.addStretch();r.addWidget(button("Отмена",dialog.reject));r.addWidget(button("Сохранить",dialog.accept,"primary"));l.addLayout(r)
        if dialog.exec():
            self.profile.keyboard_input=mapping;self.profile.mouse_to_stick=mouse.isChecked();self.profile.mouse_scale=scale.value();self.changed();self.save()
        dialog.deleteLater()
    def configure_process(self):
        t,ok=QInputDialog.getText(self,"Привязка к приложению","Имена EXE через точку с запятой (например, game.exe):",text="; ".join(self.profile.process_names))
        if not ok:return
        names=list(dict.fromkeys(n.strip().casefold() for n in t.split(";") if n.strip()))
        if any(n in [x.casefold() for x in p.process_names] for k,p in self.library.items.items() if k!=self.library.active for n in names):
            QMessageBox.warning(self,"Привязка","Один процесс уже привязан к другому профилю.");return
        old=self.profile.process_names;self.profile.process_names=names
        try:self.profile.validate()
        except ValueError as exc:self.profile.process_names=old;QMessageBox.warning(self,"Привязка",str(exc));return
        self.changed();self.save()
    def change_startup(self,value):
        try:startup.set_enabled(value);self.activate_at_login.setEnabled(value);self.save_settings()
        except (OSError,ValueError) as exc:
            self.launch_at_login.blockSignals(True);self.launch_at_login.setChecked(startup.enabled());self.launch_at_login.blockSignals(False)
            QMessageBox.warning(self,"Автозапуск",str(exc))
    def save_settings(self,*_):
        try:
            self.directory.mkdir(parents=True,exist_ok=True);f=self.directory/"settings.json";tmp=f.with_suffix(".tmp")
            tmp.write_text(json.dumps({"auto_profiles":self.auto_profiles.isChecked(),"activate_at_login":self.activate_at_login.isChecked(),"close_to_tray":self.close_to_tray.isChecked(),"multi_profiles":self.multi_profiles}),encoding="utf-8");tmp.replace(f)
        except OSError as exc:self.note.setText(str(exc))
    def auto_switch(self,now):
        self.last_process_scan=now
        if not self.auto_profiles.isChecked():self.last_foreground="";return
        exe=foreground_exe()
        if not exe or exe==self.last_foreground:return
        self.last_foreground=exe
        target=next((k for k,p in self.library.items.items() if exe in [n.casefold() for n in p.process_names]),None)
        if target and target!=self.library.active:self.perform_profile_action(target)
    def setup_tray(self):
        self.tray=None
        if self.smoke or not QSystemTrayIcon.isSystemTrayAvailable():return
        self.tray=QSystemTrayIcon(self.windowIcon(),self);menu=QMenu(self)
        menu.addAction("Открыть InputForge",self.restore_window);menu.addAction("Активировать / остановить",self.toggle);menu.addAction("Восстановить исходный контроллер",self.restore_hiding);menu.addSeparator();menu.addAction("Выход",self.quit_app)
        self.tray.setContextMenu(menu);self.tray.setToolTip("InputForge");self.tray.activated.connect(lambda reason:self.restore_window() if reason==QSystemTrayIcon.ActivationReason.DoubleClick else None);self.tray.show();QApplication.instance().setQuitOnLastWindowClosed(False)
    def restore_window(self):
        self.showNormal();self.raise_();self.activateWindow()
    def quit_app(self):
        self.exit_requested=True;self.close()
    def hide_to_tray(self):
        if self.tray:self.hide()
        else:self.showMinimized()
    def selected_input(self,key):
        if key=="keyboard" and self.keyboard_source:return Device("keyboard","Клавиатура и мышь","generic","Windows","keyboard",True)
        if key=="combined":return Device("combined","Все контроллеры","generic","Объединение","combined",True)
        if key=="multi":return Device("multi","Отдельные профили","generic","Несколько устройств","multi",True)
        return self.input.get(key)
    def read_state(self):
        key=self.slot.currentData()
        if key=="keyboard":
            active_profile=self.engine.profile if self.running and self.engine else self.profile
            return self.keyboard_source.read(active_profile) if self.keyboard_source else None
        if self.native_lab and self.native_fence.ids is not None and not self.native_fence.allows(key):return None
        if key in ("combined","multi"):
            return merge_states(self.input.read(d.id) for d in self.input.devices if self.virtual_source_ids is None or d.id in self.virtual_source_ids)
        return self.input.read(key)
    def refresh_devices(self,*_):
        self.last_scan=time.monotonic()
        try:devices=self.input.scan(self.native_fence.ids) if self.native_lab and self.native_fence.ids is not None else self.input.scan()
        except (OSError,ValueError) as exc:self.note.setText("Не удалось обнаружить устройства: "+str(exc));return
        if self.virtual_source_ids is not None:devices=[d for d in devices if d.id in self.virtual_source_ids]
        count=len(devices);old_choice=self.slot.currentData()
        if not self.native_lab and (count>=2 or (count and old_choice=="combined")):devices=devices+[self.selected_input("combined")]
        if not self.native_lab and (count>=2 or (count and old_choice=="multi")):devices=devices+[self.selected_input("multi")]
        if self.keyboard_source:devices=devices+[self.selected_input("keyboard")]
        if devices==self.devices:return
        old=self.slot.currentData();self.devices=devices
        self.slot.blockSignals(True);self.slot.clear()
        if not any(d.id!="keyboard" for d in devices):self.slot.addItem("Нет контроллеров",None)
        for d in devices:self.slot.addItem(d.caption,d.id)
        index=self.slot.findData(old)
        self.slot.setCurrentIndex(index if old is not None and index>=0 else 0)
        self.slot.blockSignals(False)
        if self.slot.currentData()!=old or self.selected_device!=self.selected_input(self.slot.currentData()):self.slot_changed()
    def slot_changed(self,*_):
        self.stop(keep_resume=self.auto_resume);self.selected_device=self.selected_input(self.slot.currentData());self.family=self.selected_device.family if self.selected_device else "generic"
        self.state=None
        d=self.selected_device
        self.connection.setText("● Подключён" if d else "○ Не подключён")
        self.connection.setStyleSheet(f"color:{ACCENT if d else MUTED}")
        self.pad_heading.setText("Контроллер · PlayStation" if self.family=="ps" else "Ваш контроллер")
        self.device_info.setText(f"{d.name} · {d.backend} · "+("Стандартная раскладка" if d.mapped else "Настраиваемая раскладка") if d else "Подключите геймпад по USB или Bluetooth.")
        self.calibrate_btn.setVisible(bool(d and not d.mapped));self.keyboard_config_btn.setVisible(bool(d and d.id=="keyboard"));self.multi_config_btn.setVisible(bool(d and d.id=="multi"))
        self.raw_live.setText("")
        self.select(self.selected)
        self.diagram.update()
        if d and d.id=="keyboard":self.note.setText("Клавиатура и мышь как вход: выберите виртуальный выход. Настройте клавиши в «Диагностике».")
        elif d and d.id=="multi":self.note.setText("Независимый режим: назначьте каждому геймпаду профиль в «Диагностике».")
        elif d and d.id=="combined":self.note.setText("Все физические геймпады объединены в одну раскладку. Для отдельных настроек выберите устройство.")
        elif d:self.note.setText("Контроллер обнаружен. Проверьте кнопки в разделе «Диагностика»." if d.mapped else "Контроллер обнаружен. Если кнопки или оси перепутаны, настройте их в «Диагностике».")
    def calibrate(self,*_):
        d=self.selected_device
        if not d or d.mapped:return
        self.stop();dialog=Calibration(self,d,Combo)
        if dialog.exec():
            try:self.input.layouts.save(d,dialog.layout_value());self.note.setText("Соответствие кнопок и осей сохранено.")
            except (OSError,ValueError) as exc:QMessageBox.warning(self,"Настройка устройства",str(exc))
        dialog.deleteLater()
    def make_engine(self,profile,wait_neutral=False,output_device=None):
        is_keyboard=self.slot.currentData()=="keyboard"
        if profile.output_mode=="keyboard":
            if is_keyboard:raise OSError("Для клавиатуры и мыши как входа выберите виртуальный геймпад, чтобы избежать обратной связи.")
            return Engine(output_device or SendOutput(),copy.deepcopy(profile),wait_neutral=wait_neutral)
        if self.native_lab:
            if profile.output_mode!="xbox":raise OSError("В лаборатории InputForge Pad пока поддерживается только виртуальный Xbox.")
            self.native_fence.begin(self.input.devices,self.slot.currentData())
        # Запоминаем физические ID до подключения собственного виртуального выхода.
        self.virtual_source_ids=set(d.id for d in self.devices)
        device=None
        try:
            device=output_device or (native_virtual_device(profile.output_mode) if self.native_lab else VirtualDevice(profile.output_mode))
            if is_keyboard and profile.mouse_to_stick:self.keyboard_source.start(int(self.winId()))
            elif self.keyboard_source:self.keyboard_source.stop()
            return VirtualEngine(device,copy.deepcopy(profile),wait_neutral=wait_neutral)
        except BaseException:
            self.virtual_source_ids=None
            if self.keyboard_source:self.keyboard_source.stop()
            if device is not None:device.close()
            raise
    def toggle(self,*_):
        if self.running:self.stop();return
        self.auto_resume=False
        self.activate(silent=False)
    def activate(self,silent=False):
        if self.running:return True
        if not silent and not self.save():return False
        try:
            if self.engine:
                if isinstance(self.engine,(VirtualEngine,MultiEngine)):self.engine.close()
                else:self.engine.reset()
                self.engine=None
            state=self.read_state()
            if state is None:raise OSError("Подключите контроллер и выберите его в списке.")
            if self.slot.currentData()!="multi" and self.profile.output_mode=="keyboard" and self.selected_device and not self.selected_device.mapped and self.profile.mouse_enabled and max(abs(v) for v in state.right)>.75:
                raise OSError("Правый стик сильно отклонён. Отпустите его или проверьте соответствие осей в «Диагностике».")
            self.engine=self.make_multi() if self.slot.currentData()=="multi" else self.make_engine(self.profile,wait_neutral=True);self.running=True;self.run_btn.setText("Остановить");self.slot.setEnabled(self.profile.output_mode=="keyboard" and not isinstance(self.engine,MultiEngine))
            self.feedback_color=None
            if self.profile.output_mode!="keyboard":self.driver_help.hide()
            if self.profile.led_color and not isinstance(self.engine,MultiEngine):self.send_feedback(led=tuple(self.profile.led_color))
            self.note.setText("Раскладка активна. "+("Ctrl+Alt+F8 — остановка из любого окна." if self.hotkey else "F8 или Esc в окне программы останавливают ввод."))
            return True
        except Exception as exc:
            self.note.setText(str(exc));self.driver_failure(exc)
            if not silent:
                if isinstance(exc,DriverError):self.show_driver()
                else:QMessageBox.information(self,"Не удалось активировать",str(exc))
            return False
    def stop(self,*_,keep_resume=False):
        if not keep_resume:self.auto_resume=False
        self.stop_rumble();self.feedback_color=None;self.multi_colors.clear()
        self.running=False;self.run_btn.setText("Активировать");self.slot.setEnabled(True);self.virtual_source_ids=None
        if self.keyboard_source:self.keyboard_source.stop()
        if self.engine:
            try:
                if isinstance(self.engine,(VirtualEngine,MultiEngine)):self.engine.close()
                else:self.engine.reset()
            except OSError as exc:
                if isinstance(self.engine,(VirtualEngine,MultiEngine)):self.engine=None
                self.note.setText(str(exc));return
            self.engine=None;self.note.setText("Раскладка остановлена.")
    def tick(self):
        try:
            now=time.monotonic()
            if now-self.last_scan>=.75:self.refresh_devices()
            else:self.input.pump()
            state=self.read_state()
            if state is None and self.running:self.stop(keep_resume=self.auto_resume);self.note.setText("Контроллер отключился. Раскладка остановлена.")
            elif self.auto_resume and not self.running and state is not None and self.slot.currentData()!="keyboard" and now>=self.auto_retry_at:
                self.auto_retry_at=now+5
                self.activate(silent=True)
            elif self.running and isinstance(self.engine,MultiEngine):
                if not self.engine.tick(self.input.read,now):self.stop();self.note.setText("Все активные контроллеры отключены.")
                else:
                    self.game_feedback(now)
                    if self.engine.errors:self.note.setText(str(self.engine.errors.pop(0)[1]))
            elif self.running:
                action=self.engine.tick(state)
                self.game_feedback(now)
                runtime=self.engine.engine if isinstance(self.engine,VirtualEngine) else self.engine
                index=runtime.active_layer
                self.run_btn.setText("Остановить" if index is None else "Остановить · слой "+str(index+1))
                if action:self.perform_profile_action(action)
                elif now-self.last_process_scan>=.5:self.auto_switch(now)
            if now-self.last_visual<.035:return
            self.last_visual=now
            if state!=self.state:
                self.state=state;self.connection.setText("● Подключён" if state else "○ Не подключён")
                self.connection.setStyleSheet(f"color:{ACCENT if state else MUTED}")
                self.diagram.update();self.stick.update()
                self.sensor_info.setText("Гироскоп: "+(" / ".join(f"{v:.2f}" for v in state.gyro) if state and state.gyro else "—")+" · Тачпад: "+(" / ".join(f"{v:.2f}" for v in state.touch) if state and state.touch else "—"))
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
                        updater.start_apply(path,sha,update,installed);self.quit_app()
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
        if not self.exit_requested and not self.smoke and self.tray and self.close_to_tray.isChecked():
            event.ignore();self.hide_to_tray();return
        if self.dirty and not self.smoke:
            choice=QMessageBox.question(self,"Сохранить изменения?","Сохранить текущий профиль перед закрытием?",QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel)
            if choice==QMessageBox.StandardButton.Cancel or (choice==QMessageBox.StandardButton.Save and not self.save()):self.exit_requested=False;event.ignore();return
        self.stop()
        if self.hiding.path.exists():
            try:self.hiding.restore()
            except (OSError,ValueError,KeyError) as exc:
                if not self.smoke:QMessageBox.warning(self,"HidHide",str(exc)+"\nНастройки можно восстановить в HidHide. Журнал сохранён.")
        self.timer.stop();self.event_timer.stop();self.input.close()
        QApplication.instance().removeNativeEventFilter(self.native_filter)
        if self.hotkey:self.hotkey_user32.UnregisterHotKey.argtypes=[__import__("ctypes").c_void_p,__import__("ctypes").c_int];self.hotkey_user32.UnregisterHotKey(int(self.winId()),0x4946)
        if self.tray:self.tray.hide()
        event.accept()
        if self.tray:QApplication.instance().quit()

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
    if "--uninstall-driver" in sys.argv:
        try:
            message=driver_install.uninstall()
            QMessageBox.information(None,"ViGEmBus",message)
        except (OSError,ValueError) as exc:
            QMessageBox.warning(None,"ViGEmBus",str(exc));raise SystemExit(1)
        return
    if diagnostics:logfile.write("QApplication создано\n")
    import gc
    import shiboken6
    smoke="--smoke-test" in sys.argv
    primary,instance=(True,None) if smoke else startup.single_instance()
    if not primary:
        if "--startup" not in sys.argv:startup.wake_existing()
        return
    win=App(smoke,start_at_login="--startup" in sys.argv,native_lab="--native-driver-lab" in sys.argv and not smoke)
    if win.start_at_login and not smoke:
        if win.tray:win.hide_to_tray()
        else:win.show()
        win.auto_resume=win.activate_at_login.isChecked()
    else:win.show()
    if diagnostics:logfile.write("Окно открыто\n")
    errors=[]
    if smoke:
        def exercise():
            try:
                assert win.input.sdl is not None,win.input.error
                if sys.platform=="win32":
                    lib=load_client();assert lib is not None
                    client=lib.vigem_alloc();assert client;lib.vigem_free(client)
                    assert win.slot.findData("keyboard")>=0
                    win.keyboard_source.start(int(win.winId()));win.keyboard_source.stop()
                from .presets import MAIN_ID,GAME_ID
                assert win.library.active==MAIN_ID and win.library.items[GAME_ID].output_mode=="xbox"
                assert win.library.items[MAIN_ID].bindings["Y"].double_target=="Shift+Alt"
                assert not win.profile.invert_y
                from unittest.mock import patch
                with patch(__name__+".check_driver",side_effect=DriverError(0xE0000001)):
                    assert not win.refresh_driver()
                    win.driver_failure(DriverError(0xE0000001))
                    assert not win.driver_help.isHidden()
                    assert "не обнаружен" in win.driver_status.text()
                with patch(__name__+".check_driver"):
                    assert win.refresh_driver() and win.driver_help.isHidden()
                with patch(__name__+".check_native_driver",side_effect=OSError("mock unavailable")):
                    assert not win.refresh_native_status()
                    assert "не включён" in win.native_status.text()
                with patch(__name__+".check_native_driver"):
                    assert win.refresh_native_status()
                    assert "ABI совместим" in win.native_status.text()
                assert win.library.items[GAME_ID].virtual_bindings["Touchpad"].profile_id==MAIN_ID
                assert win.close_to_tray.isChecked()
                if sys.platform=="win32":
                    try:startup.set_enabled(True);assert startup.enabled()
                    finally:startup.set_enabled(False)
                class TrayStub:
                    def hide(self):pass
                win.tray=TrayStub();win.smoke=False
                win.close();assert not win.isVisible()
                win.show();win.smoke=True;win.tray=None
                assert len(win.category_buttons)==8
                win.select("A");original=win.binding("A").target
                win.output_mode.setCurrentIndex(win.output_mode.findData("xbox"))
                win.set_target("V:B");assert win.binding("A").target=="V:B"
                win.restore_virtual();assert win.binding("A").target=="V:A"
                target_dialog=ChordDialog(win,["A"],target_mode=True);target_dialog.show();app.processEvents();assert target_dialog.ok.isEnabled()
                target_dialog.close();shiboken6.delete(target_dialog)
                win.output_mode.setCurrentIndex(win.output_mode.findData("keyboard"));assert win.binding("A").target==original
                seq=SequenceDialog(win,[{"target":"R","hold_ms":100,"pause_ms":200}],lambda _:None);seq.show();app.processEvents();assert seq.ok.isEnabled()
                seq.close();shiboken6.delete(seq)
                win.profile.layers=[Layer("Тест","LS","hold")]
                win.refresh_layers();win.layer_combo.setCurrentIndex(1);win.select("A");win.set_target("F24")
                assert win.profile.layers[0].bindings["A"].target=="F24" and win.profile.bindings["A"].target==original
                win.layer_combo.setCurrentIndex(0);win.profile.layers.clear();win.refresh_layers()
                assert len(win.category_buttons)==8
                win.select("Right Up");assert win.group_pages.currentIndex()==5
                win.select("RT");win.set_target("Mouse1");assert win.binding("RT").target=="Mouse1"
                for page in range(1,5):
                    win.show_page(page);app.processEvents()
                    if "--screenshot" in sys.argv and page in (2,4):
                        filename="InputForge-profiles.png" if page==2 else "InputForge-settings.png"
                        assert win.grab().save(str(Path(sys.argv[sys.argv.index("--screenshot")+1]).with_name(filename)))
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
                    extra=attach(0,6,14,1);assert extra>=0
                    try:
                        win.refresh_devices();assert win.slot.findData("multi")>=0
                        assert len(win.multi_sources())>=2
                        win.slot.setCurrentIndex(win.slot.findData("multi"));assert win.multi_config_btn
                    finally:detach(extra);win.refresh_devices()
                    assert win.slot.findData(key)>=0
                    win.slot.setCurrentIndex(win.slot.findData(key));assert win.selected_device.id==key
                    d,joy,pad=sdl.opened[key];assert press(joy,1,1)==0;sdl.pump()
                    raw=win.input.raw(key);assert 1 in raw.buttons
                    # Имитируем название китайского контроллера для проверки оформления.
                    ps=replace(d,name="Wireless Controller (тест)",family="ps")
                    sdl.opened[key]=(ps,joy,pad);win.refresh_devices();win.slot.setCurrentIndex(win.slot.findData(key))
                    win.slot_changed();assert win.family=="ps";assert "A" in win.input.read(key).buttons
                    # The native lab must use the existing Xbox profile, with no
                    # ViGEm fallback, and preserve its source fence after STOP.
                    win.native_lab=True
                    class NativeStub:
                        kind="xbox"
                        feedback_state=(32768,65535,None)
                        def send(self,state):self.last=state
                        def close(self):self.closed=True
                    lab_pad=NativeStub()
                    try:
                        with patch(__name__+".native_virtual_device",return_value=lab_pad) as factory:
                            e=win.make_engine(copy.deepcopy(win.library.items[GAME_ID]))
                            factory.assert_called_once_with("xbox")
                            e.tick(State(frozenset(("A",)),right=(0,1)),0)
                            assert lab_pad.last.buttons==frozenset(("A",)) and lab_pad.last.right==(0,1)
                            win.engine=e;win.feedback_at=0
                            with patch.object(win,"send_feedback") as feedback:
                                win.game_feedback(1)
                                feedback.assert_called_once_with(rumble=(32768,65535,400))
                            win.stop()
                            assert lab_pad.closed and win.native_fence.ids==frozenset((key,))
                    finally:
                        win.native_lab=False;win.native_fence=NativeInputFence()
                        win.stop()
                    win.tick();win.select("A");app.processEvents()
                    if "--screenshot" in sys.argv:
                        assert win.grab().save(str(Path(sys.argv[sys.argv.index("--screenshot")+1]).with_name("InputForge-playstation-small.png")))
                        old_size=win.size();win.resize(1360,840);app.processEvents()
                        assert win.diagram.height()>=250,win.diagram.height()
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
    startup.release_instance(instance)
    if errors:raise RuntimeError(errors[0])
    if code:raise SystemExit(code)
