"""Русскоязычная рабочая область InputForge."""
import os
import queue
import sys
import threading
import time
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk
from . import __version__, updater
from .core import Profile, Binding, BUTTONS, TARGETS, MODES, Engine, State, curve
from .windows import XInput, SendOutput

BG="#101417"; PANEL="#1b2024"; CARD="#232a2e"; FIELD="#2b3338"; LINE="#39464c"
FG="#eef3f2"; MUTED="#99a5a6"; ACCENT="#81e9d1"; GOLD="#e5ca83"; BLUE="#679fbd"
FONT="Segoe UI"
ASSETS=Path(__file__).resolve().parent.parent/"assets"
DISPLAY_NAMES={"D-pad Up":"Крест. ↑","D-pad Down":"Крест. ↓","D-pad Left":"Крест. ←","D-pad Right":"Крест. →",
               "Left Up":"Стик ↑","Left Down":"Стик ↓","Left Left":"Стик ←","Left Right":"Стик →",
               "Back":"Назад","Start":"Меню","LS":"Левый стик","RS":"Правый стик"}
OUTPUT_NAMES={"Mouse1":"ЛКМ","Mouse2":"ПКМ","Mouse3":"СКМ","Space":"Пробел","Enter":"Enter"}
MODE_NAMES={"hold":"Удержание","toggle":"Переключение","turbo":"Турбо"}
def display_key(v):return " + ".join(OUTPUT_NAMES.get(x.strip(),x.strip()) for x in v.split("+")) if v.strip() else "—"
def label(parent,text="",size=10,color=FG,bg=PANEL,bold=False,**kw):
    return tk.Label(parent,text=text,font=(FONT,size,"bold" if bold else "normal"),anchor="w",fg=color,bg=bg,**kw)
def panel(parent,bg=PANEL):
    return tk.Frame(parent,bg=bg,highlightthickness=1,highlightbackground=LINE)
def flat(parent,text,command,bg=FIELD,fg=FG,**kw):
    b=tk.Button(parent,text=text,command=command,bg=bg,fg=fg,activebackground="#46585a",activeforeground=FG,
                font=(FONT,10,"bold"),relief="flat",bd=0,highlightthickness=0,padx=10,pady=7,cursor="hand2",**kw)
    return b
def field(parent,var,width=12):
    return tk.Entry(parent,textvariable=var,width=width,bg=FIELD,fg=FG,insertbackground=ACCENT,relief="flat",
                    bd=7,highlightthickness=0,font=(FONT,11))

class ControllerCanvas(tk.Canvas):
    """Фоторендер с привязанными интерактивными точками управления."""
    LEFT=[("LT",.21,.05),("LB",.23,.10),("LS",.23,.30),("D-pad Up",.367,.47),
          ("D-pad Left",.326,.535),("D-pad Right",.41,.535),("D-pad Down",.367,.61),("Start",.445,.32)]
    RIGHT=[("RT",.78,.05),("RB",.77,.10),("Y",.785,.22),("X",.724,.32),("B",.848,.32),
           ("A",.785,.42),("RS",.64,.52),("Back",.555,.32)]
    def __init__(self,parent,select,mapping):
        super().__init__(parent,highlightthickness=0,bg=BG,width=1,height=1)
        self.select=select;self.mapping=mapping;self.state=None;self.selected="A";self.photo=None;self.photo_size=None
        self.original=Image.open(ASSETS/"controller.webp").convert("RGBA")
        self.bind("<Configure>",lambda _:self.draw())
        self.bind("<Button-1>",self.clicked);self.bind("<Motion>",self.hover)
    def key_at(self,x,y):
        for item in reversed(self.find_overlapping(x-3,y-3,x+3,y+3)):
            for tag in self.gettags(item):
                if tag.startswith("input:"):return tag[6:]
        return None
    def clicked(self,event):
        k=self.key_at(event.x,event.y)
        if k:self.select(k)
    def hover(self,event):
        self.configure(cursor="hand2" if self.key_at(event.x,event.y) else "")
    def show_state(self,state,selected):
        if state!=self.state or selected!=self.selected:
            self.state=state;self.selected=selected;self.draw()
    def draw(self):
        w,h=self.winfo_width(),self.winfo_height()
        if w<100 or h<100:return
        self.delete("all")
        # Умеренный градиент, световое пятно и сетка — собственный стиль.
        for i in range(30):
            y=i*h/30;color=(16+int(9*i/30),20+int(8*i/30),23+int(7*i/30))
            self.create_rectangle(0,y,w,y+h/30+1,fill="#%02x%02x%02x"%color,outline="")
        for n in range(1,5):
            r=n*min(w,h)*.13
            self.create_oval(w/2-r,h*.46-r,w/2+r,h*.46+r,outline="#293637",width=1)
        self.create_text(17,18,text="XINPUT  /  РАСКЛАДКА",anchor="w",fill=MUTED,font=(FONT,9,"bold"))
        self.create_text(w-17,18,text="● ПОДКЛЮЧЁН" if self.state else "○ НЕТ УСТРОЙСТВА",anchor="e",fill=ACCENT if self.state else MUTED,font=(FONT,9,"bold"))
        margin=max(78,min(104,w*.14));iw=int(min(w-2*margin,h*1.40));ih=int(iw*2/3)
        if iw<50:return
        x0=(w-iw)/2;y0=max(50,(h-ih)/2-7)
        if self.photo_size!=(iw,ih):
            self.photo=ImageTk.PhotoImage(self.original.resize((iw,ih),Image.Resampling.LANCZOS));self.photo_size=(iw,ih)
        self.create_image(w/2,y0+ih/2,image=self.photo)
        s=self.state or State();held=set(s.buttons)
        for key,v in zip(("LT","RT"),s.triggers):
            if v>.45:held.add(key)
        for side,items in (("left",self.LEFT),("right",self.RIGHT)):
            for idx,(key,ux,uy) in enumerate(items):
                endx=x0+ux*iw;endy=y0+uy*ih
                # Выноски упорядочены независимо от координат, чтобы подписи оставались читаемыми.
                start_y=52;end_y=h-61
                y=start_y+idx*(end_y-start_y)/(len(items)-1);active=key==self.selected;down=key in held
                color=ACCENT if active or down else "#768d8a";tag="input:"+key
                edge=margin-6 if side=="left" else w-margin+6
                bend=x0-10 if side=="left" else x0+iw+10
                self.create_line(edge,y,bend,y,endx,endy,fill=color,width=2 if active or down else 1,tags=(tag,))
                self.create_oval(endx-5,endy-5,endx+5,endy+5,fill=ACCENT if down else BG,outline=color,width=2,tags=(tag,))
                x=9 if side=="left" else w-margin+14
                width=margin-17; fill="#314440" if active else "#222c2f"
                self.create_rectangle(x,y-13,x+width,y+13,fill=fill,outline=color if active else "#354447",tags=(tag,))
                k=DISPLAY_NAMES.get(key,key)
                self.create_text(x+5,y-5,text=k,anchor="w",fill=FG,font=(FONT,8,"bold"),tags=(tag,))
                output=display_key(self.mapping(key))
                if len(output)>14:output=output[:12]+"…"
                self.create_text(x+5,y+6,text=output,anchor="w",fill=GOLD if output!="—" else MUTED,font=(FONT,8),tags=(tag,))
        # Цифровые направления левого стика также остаются доступны.
        keys=("Left Up","Left Down","Left Left","Left Right");bw=min(74,(w-30)/4)
        left=w/2-2*bw; y=h-22
        for i,key in enumerate(keys):
            x=left+i*bw;tag="input:"+key;selected=key==self.selected
            self.create_rectangle(x+2,y-13,x+bw-2,y+12,fill="#314440" if selected else "#222c2f",
                                  outline=ACCENT if selected else LINE,tags=(tag,))
            self.create_text(x+bw/2,y,text=DISPLAY_NAMES[key],fill=ACCENT if selected else MUTED,font=(FONT,8,"bold"),tags=(tag,))

class App:
    def __init__(self,root,smoke=False):
        self.root=root;self.smoke=smoke; self.input=None;self.engine=None;self.running=False;self.error=""
        self.current_state=None;self.last_visual=0.;self.selected="A";self.updating=False
        self.update_busy=False;self.available_update=None;self.events=queue.Queue();self.closed=False
        root.title(f"InputForge | Студия управления · {__version__}")
        sw,sh=root.winfo_screenwidth(),root.winfo_screenheight()
        width,height=min(1320,max(940,sw-40)),min(820,max(620,sh-90))
        root.geometry(f"{width}x{height}+{max(10,(sw-width)//2)}+{max(10,(sh-height)//2-12)}")
        root.minsize(940,620);root.configure(bg=BG)
        try:root.iconbitmap(str(ASSETS/"inputforge.ico"))
        except tk.TclError:pass
        self.path=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"InputForge"/"profile.json"
        self.profile=Profile.default()
        if self.path.exists() and not smoke:
            try:self.profile=Profile.load(self.path)
            except (OSError,ValueError,TypeError,AttributeError):self.error="Не удалось загрузить профиль."
        if self.profile.name=="Default":self.profile.name="Основной"
        try:self.input=XInput()
        except OSError:self.error="Подключите совместимый XInput-контроллер."
        self.name=tk.StringVar();self.status=tk.StringVar(value="Не активно");self.device_status=tk.StringVar(value="Контроллер не подключён")
        self.note=tk.StringVar(value=self.error or "Готово  ·  F8 / Esc останавливает назначение в этом окне.")
        self.device=tk.IntVar(value=0);self.live=tk.StringVar(value="Нет данных")
        self.binding_count=tk.StringVar()
        self.rows={k:(tk.StringVar(),tk.StringVar(value="hold")) for k in BUTTONS}
        self.vars={k:tk.DoubleVar() for k in ("deadzone","exponent","sensitivity","turbo_hz")}
        self.vars.update({k:tk.BooleanVar() for k in ("mouse_enabled","invert_y")})
        self.top=tk.Frame(root,bg=BG);self.top.pack(fill="x",padx=18,pady=(14,9))
        brand=tk.Frame(self.top,bg=BG);brand.pack(side="left")
        label(brand,"◆",24,ACCENT,BG,True).pack(side="left",padx=(0,8))
        label(brand,"INPUTFORGE",17,FG,BG,True).pack(side="left")
        self.nav={}
        nav=tk.Frame(self.top,bg=BG);nav.pack(side="left",padx=16)
        for key,text in (("mapping","Раскладка"),("profiles","Профили"),("monitor","Диагностика")):
            b=flat(nav,text,lambda k=key:self.show(k),bg=BG,fg=MUTED);b.pack(side="left",padx=2);self.nav[key]=b
        self.update_btn=flat(self.top,"↻  Обновления",self.check_update,bg=PANEL,fg=ACCENT);self.update_btn.pack(side="right")
        self.run_button=flat(self.top,"▶  Активировать",self.toggle,bg=ACCENT,fg=BG);self.run_button.pack(side="right",padx=10)
        strip=panel(root);strip.pack(fill="x",padx=18,pady=(0,9))
        label(strip,"ПРОФИЛЬ",9,MUTED,bold=True).pack(side="left",padx=(14,9),pady=10)
        field(strip,self.name,16).pack(side="left",pady=7)
        label(strip,"КОНТРОЛЛЕР",9,MUTED,bold=True).pack(side="left",padx=(14,9))
        self.slot_btn=flat(strip,"Слот 1 ▾",self.choose_slot,bg=FIELD);self.slot_btn.pack(side="left",pady=7)
        self.status_label=label(strip,textvariable=self.status,color=MUTED,bold=True,bg=PANEL);self.status_label.pack(side="right",padx=10)
        label(strip,textvariable=self.device_status,color=MUTED,bg=PANEL).pack(side="right",padx=12)
        self.body=tk.Frame(root,bg=BG);self.body.pack(fill="both",expand=True,padx=18)
        self.pages={};self.build_mapping();self.build_profiles();self.build_monitor()
        footer=tk.Frame(root,bg=BG);footer.pack(fill="x",padx=24,pady=10)
        label(footer,textvariable=self.note,size=9,color=MUTED,bg=BG,wraplength=980).pack(side="left")
        label(footer,f"v{__version__}  ·  Открытый код",9,MUTED,BG).pack(side="right")
        self.populate();self.show("mapping")
        root.protocol("WM_DELETE_WINDOW",self.close)
        root.bind("<F8>",lambda _:self.stop());root.bind("<Escape>",lambda _:self.stop())
        root.after(8,self.tick);root.after(100,self.poll_events)
    def choose_slot(self):
        menu=tk.Menu(self.root,tearoff=0,bg=CARD,fg=FG,activebackground=FIELD,activeforeground=ACCENT,relief="flat",bd=0)
        for i in range(4):menu.add_command(label=f"Слот {i+1}",command=lambda i=i:self.change_slot(i))
        menu.tk_popup(self.slot_btn.winfo_rootx(),self.slot_btn.winfo_rooty()+self.slot_btn.winfo_height())
    def change_slot(self,i):
        self.stop();self.device.set(i);self.slot_btn.configure(text=f"Слот {i+1} ▾")
    def page(self,id_):
        p=tk.Frame(self.body,bg=BG);self.pages[id_]=p;return p
    def show(self,id_):
        for k,p in self.pages.items():
            p.pack_forget();self.nav[k].configure(fg=ACCENT if k==id_ else MUTED,bg=FIELD if k==id_ else BG)
        self.pages[id_].pack(fill="both",expand=True)
    def build_mapping(self):
        p=self.page("mapping");p.columnconfigure(0,minsize=208);p.columnconfigure(1,weight=1);p.columnconfigure(2,minsize=212);p.rowconfigure(0,weight=1)
        left=panel(p);left.grid(row=0,column=0,sticky="nsew",padx=(0,10));left.configure(width=208);left.pack_propagate(False)
        label(left,"Настройка стиков",15,FG,bold=True).pack(anchor="w",padx=12,pady=(12,3))
        label(left,"Мёртвая зона и отклик",9,MUTED).pack(anchor="w",padx=12)
        self.radial=tk.Canvas(left,bg=PANEL,highlightthickness=0,width=1,height=104);self.radial.pack(fill="x",padx=10,pady=(5,4))
        self.radial.bind("<Configure>",lambda _:self.draw_radial())
        self.slider(left,"Мёртвая зона","deadzone",0,.95,.01)
        self.slider(left,"Кривая отклика","exponent",.25,4,.05)
        self.slider(left,"Скорость курсора","sensitivity",20,3000,10)
        self.slider(left,"Частота турбо, Гц","turbo_hz",1,20,1)
        self.toggle_control(left,"Правый стик → мышь","mouse_enabled")
        self.toggle_control(left,"Инверсия оси Y","invert_y")
        flat(left,"Сбросить настройки",self.reset_sticks,bg=FIELD,fg=MUTED).pack(side="bottom",fill="x",padx=10,pady=12)
        center=panel(p,bg=BG);center.grid(row=0,column=1,sticky="nsew",padx=(0,10))
        self.diagram=ControllerCanvas(center,self.select_binding,lambda k:self.rows[k][0].get());self.diagram.pack(fill="both",expand=True)
        right=panel(p);right.grid(row=0,column=2,sticky="nsew");right.configure(width=212);right.pack_propagate(False)
        label(right,"Назначение",15,FG,bold=True).pack(anchor="w",padx=12,pady=(12,3))
        label(right,"Выбери кнопку на геймпаде",9,MUTED).pack(anchor="w",padx=12)
        self.selected_label=tk.StringVar(value="A");self.edit_target=tk.StringVar();self.edit_mode=tk.StringVar(value="hold")
        selected=tk.Frame(right,bg=CARD);selected.pack(fill="x",padx=10,pady=10)
        label(selected,"ВХОД",9,MUTED,CARD,True).pack(anchor="w",padx=10,pady=(10,2))
        label(selected,textvariable=self.selected_label,size=22,color=ACCENT,bg=CARD,bold=True).pack(anchor="w",padx=10,pady=(0,10))
        label(right,"КЛАВИША / КОМБИНАЦИЯ",8,MUTED,bold=True).pack(anchor="w",padx=12,pady=(0,5))
        edit=tk.Frame(right,bg=PANEL);edit.pack(fill="x",padx=10)
        self.target_field=field(edit,self.edit_target,11);self.target_field.pack(side="left",fill="x",expand=True)
        self.pick_btn=flat(edit,"▾",self.choose_target,bg=FIELD);self.pick_btn.configure(padx=8);self.pick_btn.pack(side="left",padx=(4,0),fill="y")
        label(right,"Пример: Ctrl+R",9,MUTED).pack(anchor="w",padx=12,pady=(4,9))
        label(right,"РЕЖИМ СРАБАТЫВАНИЯ",8,MUTED,bold=True).pack(anchor="w",padx=12,pady=(0,5))
        self.mode_btns={}
        for mode in MODES:
            b=flat(right,MODE_NAMES[mode],lambda m=mode:self.edit_mode.set(m),bg=FIELD);b.pack(fill="x",padx=10,pady=3);self.mode_btns[mode]=b
        flat(right,"Очистить назначение",lambda:self.edit_target.set(""),bg=PANEL,fg=MUTED).pack(fill="x",padx=10,pady=(7,4))
        self.edit_target.trace_add("write",self.edit_changed);self.edit_mode.trace_add("write",self.edit_changed)
        label(right,textvariable=self.binding_count,color=ACCENT,size=10,bold=True).pack(side="bottom",anchor="w",padx=12,pady=(0,18))
    def slider(self,parent,title,key,low,high,step):
        row=tk.Frame(parent,bg=PANEL);row.pack(fill="x",padx=10,pady=(5,0))
        label(row,title,9).pack(side="left")
        value=tk.StringVar(value="");label(row,textvariable=value,size=9,color=ACCENT,bold=True).pack(side="right")
        var=self.vars[key]
        var.trace_add("write",lambda *_,v=var,s=value,step=step:(s.set(f"{v.get():.2f}" if step<1 else str(round(v.get()))),self.draw_radial()))
        tk.Scale(parent,variable=var,from_=low,to=high,resolution=step,orient="horizontal",showvalue=False,
                 bg=PANEL,fg=ACCENT,troughcolor=FIELD,activebackground=ACCENT,highlightthickness=0,bd=0,
                 sliderrelief="flat",sliderlength=14,width=9).pack(fill="x",padx=10)
    def toggle_control(self,parent,text,key):
        b=flat(parent,text,lambda:self.vars[key].set(not self.vars[key].get()),bg=CARD,fg=MUTED);b.pack(fill="x",padx=10,pady=3)
        def sync(*_):b.configure(text=("●  " if self.vars[key].get() else "○  ")+text,fg=ACCENT if self.vars[key].get() else MUTED)
        self.vars[key].trace_add("write",sync);sync()
    def reset_sticks(self):
        default=Profile.default()
        for key,var in self.vars.items():var.set(getattr(default,key))
    def draw_radial(self):
        if not hasattr(self,"radial"):return
        c=self.radial;c.delete("all");w=c.winfo_width();h=c.winfo_height()
        if w<20 or h<20:return
        x=w/2;y=h/2;r=min(w,h)*.42
        for i in range(1,5):
            rr=r*i/4;c.create_oval(x-rr,y-rr,x+rr,y+rr,outline=LINE)
        c.create_line(x-r,y,x+r,y,fill=LINE);c.create_line(x,y-r,x,y+r,fill=LINE)
        d=self.vars["deadzone"].get()*r
        c.create_oval(x-d,y-d,x+d,y+d,outline=GOLD,width=2)
        c.create_oval(x-r,y-r,x+r,y+r,outline=ACCENT,width=2)
        s=self.current_state or State();dx,dy=s.right
        c.create_oval(x+dx*r-4,y-dy*r-4,x+dx*r+4,y-dy*r+4,fill=ACCENT,outline="")
        # Миниатюрный график кривой отклика.
        gx,gy=w-38,h-13; gw,gh=30,31
        if self.vars["exponent"].get()>=.25 and self.vars["deadzone"].get()<1:
            c.create_line(gx,gy,gx+gw,gy-gh,fill=LINE,dash=(2,2))
            xy=[]
            for i in range(21):
                xval=i/20;yval=curve(xval,0,self.vars["deadzone"].get(),self.vars["exponent"].get())[0]
                xy.extend((gx+xval*gw,gy-yval*gh))
            c.create_line(*xy,fill=GOLD,width=2)
    def choose_target(self):
        menu=tk.Menu(self.root,tearoff=0,bg=CARD,fg=FG,activebackground=FIELD,activeforeground=ACCENT)
        groups=[("Мышь",("Mouse1","Mouse2","Mouse3")),("Буквы",tuple(chr(x) for x in range(65,91))),
                ("Цифры",tuple(str(x) for x in range(10))),("F1–F12",tuple(f"F{x}" for x in range(1,13)))]
        used=set(x for _,items in groups for x in items)
        groups.append(("Другие клавиши",tuple(x for x in TARGETS if x not in used)))
        for title,items in groups:
            child=tk.Menu(menu,tearoff=0,bg=CARD,fg=FG,activebackground=FIELD,activeforeground=ACCENT)
            for v in items:child.add_command(label=OUTPUT_NAMES.get(v,v),command=lambda v=v:self.edit_target.set(v))
            menu.add_cascade(label=title,menu=child)
        menu.tk_popup(self.pick_btn.winfo_rootx(),self.pick_btn.winfo_rooty()+self.pick_btn.winfo_height())
    def select_binding(self,key):
        if key not in self.rows:return
        self.updating=True;self.selected=key;self.selected_label.set(DISPLAY_NAMES.get(key,key))
        t,m=self.rows[key];self.edit_target.set(t.get());self.edit_mode.set(m.get());self.updating=False
        self.sync_modes();self.diagram.show_state(self.current_state,key);self.diagram.draw()
    def sync_modes(self):
        for mode,b in self.mode_btns.items():b.configure(bg="#324744" if self.edit_mode.get()==mode else FIELD,fg=ACCENT if self.edit_mode.get()==mode else MUTED)
    def edit_changed(self,*_):
        if self.updating:return
        t,m=self.rows[self.selected];t.set(self.edit_target.get());m.set(self.edit_mode.get());self.sync_modes();self.refresh()
    def refresh(self):
        count=sum(bool(t.get().strip()) for t,m in self.rows.values());self.binding_count.set(f"{count} настроенных кнопок")
        self.diagram.draw()
    def build_profiles(self):
        p=self.page("profiles");card=panel(p);card.pack(fill="both",expand=True)
        label(card,"Профили управления",24,FG,bold=True).pack(anchor="w",padx=22,pady=(22,8))
        label(card,"Сохраняй свои назначения и переноси их между компьютерами.",11,MUTED).pack(anchor="w",padx=22)
        box=tk.Frame(card,bg=CARD);box.pack(fill="x",padx=22,pady=24)
        label(box,"Текущий профиль",13,FG,CARD,True).pack(side="left",padx=12,pady=18)
        field(box,self.name,24).pack(side="left")
        flat(box,"Сохранить",self.save,bg=ACCENT,fg=BG).pack(side="right",padx=12)
        for text,desc,action in (("Импорт профиля","Загрузить настройки из JSON-файла.",self.load),
                                 ("Экспорт профиля","Сохранить отдельную копию настроек.",self.export),
                                 ("Восстановить по умолчанию","Вернуть исходную раскладку.",self.defaults)):
            row=tk.Frame(card,bg=CARD);row.pack(fill="x",padx=22,pady=5)
            descbox=tk.Frame(row,bg=CARD);descbox.pack(side="left",padx=10,pady=12)
            label(descbox,text,12,FG,CARD,True).pack(anchor="w");label(descbox,desc,10,MUTED,CARD).pack(anchor="w")
            flat(row,text,action,bg=FIELD).pack(side="right",padx=10)
    def build_monitor(self):
        p=self.page("monitor");card=panel(p);card.pack(fill="both",expand=True)
        label(card,"Диагностика контроллера",24,FG,bold=True).pack(anchor="w",padx=22,pady=(22,6))
        label(card,"Данные XInput в реальном времени",11,MUTED).pack(anchor="w",padx=22)
        label(card,textvariable=self.live,size=13,color=ACCENT,justify="left").pack(anchor="w",padx=22,pady=18)
        self.monitor_canvas=tk.Canvas(card,bg=PANEL,highlightthickness=0);self.monitor_canvas.pack(fill="both",expand=True,padx=20,pady=10)
        self.monitor_canvas.bind("<Configure>",lambda _:self.draw_monitor())
    def draw_monitor(self):
        c=self.monitor_canvas;c.delete("all");w=c.winfo_width();h=c.winfo_height()
        if min(w,h)<30:return
        s=self.current_state or State();r=min(100,max(20,h/2-30),max(20,w/5-15))
        for x,xy,title in ((w*.25,s.left,"ЛЕВЫЙ СТИК"),(w*.75,s.right,"ПРАВЫЙ СТИК")):
            y=h/2;c.create_oval(x-r,y-r,x+r,y+r,outline=BLUE,width=2);c.create_line(x-r,y,x+r,y,fill=LINE);c.create_line(x,y-r,x,y+r,fill=LINE)
            c.create_oval(x+xy[0]*r-5,y-xy[1]*r-5,x+xy[0]*r+5,y-xy[1]*r+5,fill=ACCENT,outline="")
            c.create_text(x,y-r-18,text=title,fill=MUTED,font=(FONT,10,"bold"))
    def populate(self):
        self.name.set(self.profile.name)
        for key,(t,m) in self.rows.items():
            b=self.profile.bindings.get(key,Binding());t.set(b.target);m.set(b.mode)
        for key,v in self.vars.items():v.set(getattr(self.profile,key))
        self.refresh();self.select_binding(self.selected)
    def collect(self):
        return Profile(name=self.name.get(),bindings={k:Binding(t.get(),m.get()) for k,(t,m) in self.rows.items() if t.get().strip()},**{k:v.get() for k,v in self.vars.items()}).validate()
    def save(self):
        try:self.profile=self.collect();self.profile.save(self.path);self.note.set("Профиль сохранён. Перезапустите назначения для применения изменений.")
        except (OSError,ValueError,tk.TclError) as exc:messagebox.showerror("Ошибка профиля",str(exc))
    def load(self):
        p=filedialog.askopenfilename(filetypes=[("Профиль InputForge","*.json")])
        if not p:return
        try:profile=Profile.load(p);self.stop();self.profile=profile;self.populate();self.note.set("Профиль импортирован.")
        except (OSError,ValueError,TypeError,AttributeError) as exc:messagebox.showerror("Ошибка импорта",str(exc))
    def export(self):
        p=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("Профиль InputForge","*.json")])
        if not p:return
        try:self.collect().save(p);self.note.set("Профиль экспортирован.")
        except (OSError,ValueError,tk.TclError) as exc:messagebox.showerror("Ошибка экспорта",str(exc))
    def defaults(self):
        if messagebox.askyesno("Сброс","Восстановить исходную раскладку?"):
            self.stop();self.profile=Profile.default();self.populate()
    def toggle(self):
        if self.running:self.stop();return
        try:
            if self.engine is not None:self.engine.reset();self.engine=None
            if self.input is None or self.input.read(self.device.get()) is None:raise OSError("Подключите контроллер и выберите его слот.")
            self.profile=self.collect();self.engine=Engine(SendOutput(),self.profile);self.running=True
            self.run_button.configure(text="■  Остановить");self.status.set("Активно");self.status_label.configure(fg=ACCENT)
            self.note.set("Назначения включены. Остановите их перед изменением активной раскладки.")
        except (OSError,ValueError,tk.TclError) as exc:messagebox.showerror("Не удалось активировать",str(exc))
    def stop(self):
        self.running=False;self.run_button.configure(text="▶  Активировать");self.status.set("Не активно");self.status_label.configure(fg=MUTED)
        if self.engine:
            try:self.engine.reset()
            except OSError as exc:self.note.set(f"Не удалось отпустить все клавиши: {exc}");return
            self.engine=None
    def tick(self):
        if self.closed:return
        try:
            state=self.input.read(self.device.get()) if self.input else None
            if state is None and self.running:self.stop();self.note.set("Контроллер отключён — назначения остановлены.")
            elif state is not None and self.running:self.engine.tick(state)
            now=time.monotonic()
            if now-self.last_visual>=.033:
                changed=state!=self.current_state;self.current_state=state;self.last_visual=now
                self.device_status.set("●  Контроллер подключён" if state else "○  Контроллер не подключён")
                self.diagram.show_state(state,self.selected)
                if changed:self.draw_radial();self.draw_monitor()
                if state:self.live.set("ПОДКЛЮЧЁН  /  СЛОТ "+str(self.device.get()+1)+"\n\nКнопки: "+(", ".join(DISPLAY_NAMES.get(k,k) for k in sorted(state.buttons)) or "—")+f"\nЛевый стик: {state.left[0]:+.2f}  {state.left[1]:+.2f}\nПравый стик: {state.right[0]:+.2f}  {state.right[1]:+.2f}\nТриггеры: {state.triggers[0]:.2f}  /  {state.triggers[1]:.2f}")
                else:self.live.set("Контроллер не подключён")
        except (OSError,tk.TclError) as exc:self.stop();self.note.set(str(exc))
        finally:
            if not self.closed:self.root.after(8,self.tick)
    def check_update(self):
        if self.update_busy:return
        self.update_busy=True;self.update_btn.configure(text="Проверяем…",state="disabled")
        self.note.set("Проверка официальных обновлений GitHub…")
        installed=updater.installed_at(sys.executable)
        def check():
            try:self.events.put(("checked",updater.check(__version__,installed),installed))
            except Exception as exc:self.events.put(("error",str(exc)))
        threading.Thread(target=check,daemon=True).start()
    def poll_events(self):
        if self.closed:return
        try:
            while True:
                item=self.events.get_nowait()
                if item[0]=="checked":
                    self.update_busy=False;self.update_btn.configure(text="↻  Обновления",state="normal")
                    update,installed=item[1:]
                    if update is None:self.note.set("Установлена последняя версия.");messagebox.showinfo("Обновления","У вас последняя доступная версия.")
                    elif messagebox.askyesno("Доступно обновление",f"Новая версия: {update.tag}\nРазмер: {update.size/1024/1024:.1f} МБ.\n\nСкачивание из официального репозитория и проверка SHA-256.\nПриложение перезапустится, профили сохранятся.\n\nСкачать и установить?"):
                        if not updater.can_apply():webbrowser.open(f"https://github.com/{updater.REPO}/releases/tag/{update.tag}")
                        else:self.begin_download(update,installed)
                elif item[0]=="progress":self.note.set(f"Загрузка обновления: {item[1]}%")
                elif item[0]=="downloaded":
                    path,sha,update,installed=item[1:]
                    try:
                        self.profile=self.collect();self.profile.save(self.path);self.stop()
                        if self.engine:raise OSError("Не удалось безопасно остановить назначения.")
                        updater.start_apply(path,sha,update,installed);self.close()
                        return
                    except Exception as exc:self.events.put(("error",str(exc)))
                elif item[0]=="error":
                    self.update_busy=False;self.update_btn.configure(text="↻  Обновления",state="normal")
                    self.note.set("Обновление не выполнено.");messagebox.showerror("Обновление",f"Обновление не удалось. Текущая версия сохранена.\n{item[1]}")
        except queue.Empty:pass
        if not self.closed:self.root.after(100,self.poll_events)
    def begin_download(self,update,installed):
        self.update_busy=True;self.update_btn.configure(text="Загрузка…",state="disabled")
        def download():
            try:path,sha=updater.download(update,lambda p:self.events.put(("progress",p)));self.events.put(("downloaded",path,sha,update,installed))
            except Exception as exc:self.events.put(("error",str(exc)))
        threading.Thread(target=download,daemon=True).start()
    def close(self):
        self.stop();self.closed=True;self.root.destroy()

def dark_titlebar(root):
    if sys.platform!="win32":return
    try:
        import ctypes as c
        root.update_idletasks();user=c.WinDLL("user32");user.GetParent.argtypes=[c.c_void_p];user.GetParent.restype=c.c_void_p
        hwnd=user.GetParent(root.winfo_id());value=c.c_int(1)
        c.WinDLL("dwmapi").DwmSetWindowAttribute(c.c_void_p(hwnd),20,c.byref(value),c.sizeof(value))
    except Exception:pass

def main():
    if "--apply-update" in sys.argv:
        try:updater.apply_worker(sys.argv[sys.argv.index("--apply-update")+1])
        except Exception as exc:
            root=tk.Tk();root.withdraw();messagebox.showerror("Ошибка обновления",str(exc));root.destroy();raise SystemExit(1)
        return
    smoke="--smoke-test" in sys.argv;root=tk.Tk();errors=[]
    if smoke:root.report_callback_exception=lambda exc,value,tb:errors.append(value)
    app=App(root,smoke);dark_titlebar(root)
    if smoke:
        root.update_idletasks();root.update();app.select_binding("RT");app.edit_target.set("Mouse1")
        app.show("profiles");root.update_idletasks();assert app.collect().bindings["RT"].target=="Mouse1"
        app.show("monitor");root.update_idletasks();app.show("mapping");root.update_idletasks()
        if "--screenshot" in sys.argv:
            from PIL import ImageGrab
            root.update();x,y=root.winfo_rootx(),root.winfo_rooty()
            try:
                if sys.platform=="win32":
                    import ctypes as c
                    user=c.WinDLL("user32");user.GetParent.argtypes=[c.c_void_p];user.GetParent.restype=c.c_void_p
                    ImageGrab.grab(window=user.GetParent(root.winfo_id())).save(sys.argv[sys.argv.index("--screenshot")+1])
                else:ImageGrab.grab(bbox=(x,y,x+root.winfo_width(),y+root.winfo_height())).save(sys.argv[sys.argv.index("--screenshot")+1])
            except OSError:pass
        app.close()
        if errors:raise RuntimeError(f"Ошибка интерфейса: {errors[0]}") from errors[0]
        return
    root.mainloop()
