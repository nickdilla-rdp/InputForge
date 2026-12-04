"""InputForge's native controller workbench."""
import os
import sys
import time
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from . import __version__
from .core import Profile, Binding, BUTTONS, TARGETS, MODES, Engine, State, curve
from .windows import XInput, SendOutput

BG="#0b101b"; SIDE="#0f1624"; PANEL="#131d2d"; FIELD="#19273a"; LINE="#26364c"
FG="#f0f5ff"; MUTED="#92a3bb"; ACCENT="#73e5c0"; BLUE="#6ca9ff"; DIM="#3f5772"
FONT="Segoe UI"

def label(parent,text="",size=10,color=FG,bg=PANEL,bold=False,**kw):
    return tk.Label(parent,text=text,font=(FONT,size,"bold" if bold else "normal"),
                    fg=color,bg=bg,anchor="w",**kw)

def section(parent,bg=PANEL,**kw):
    return tk.Frame(parent,bg=bg,highlightthickness=1,highlightbackground=LINE,**kw)

class ControllerDiagram(tk.Canvas):
    """Original vector rendering; every controller button is selectable."""
    def __init__(self,parent,select):
        super().__init__(parent,bg=PANEL,highlightthickness=0,height=300)
        self.select=select; self.current="A"; self.state=State(); self.connected=False
        self.bind("<Configure>",lambda _:self.draw())
    def update_state(self,state,current=None):
        s=state or State(); current=current or self.current
        if s!=self.state or current!=self.current or (state is not None)!=self.connected:
            self.state=s; self.current=current; self.connected=state is not None; self.draw()
    def draw(self):
        self.delete("all")
        w=max(self.winfo_width(),1); h=max(self.winfo_height(),1); scale=min(w/510,h/320)
        ox=(w-510*scale)/2; oy=(h-320*scale)/2
        def pts(xs): return [v*scale+(ox if i%2==0 else oy) for i,v in enumerate(xs)]
        def oval(x,y,r,fill,outline=LINE,width=1,tags=()):
            return self.create_oval(*pts((x-r,y-r,x+r,y+r)),fill=fill,outline=outline,width=max(1,width*scale),tags=tags)
        def txt(x,y,value,color=FG,size=12,tags=()):
            return self.create_text(*pts((x,y)),text=value,fill=color,font=(FONT,max(8,int(size*scale)),"bold"),tags=tags)
        def poly(coords,fill,outline=LINE,width=1,smooth=False,tags=()):
            return self.create_polygon(*pts(coords),fill=fill,outline=outline,width=max(1,width*scale),smooth=smooth,tags=tags)
        def bind(key,tag):
            self.tag_bind(tag,"<Button-1>",lambda _,k=key:self.select(k))
            self.tag_bind(tag,"<Enter>",lambda _:self.configure(cursor="hand2"))
            self.tag_bind(tag,"<Leave>",lambda _:self.configure(cursor=""))
        pressed=set(self.state.buttons)
        for k,v in zip(("LT","RT"),self.state.triggers):
            if v>.45: pressed.add(k)
        def control(key,x,y,r,legend=None):
            tag="control_"+key.replace(" ","_")
            active=key==self.current; held=key in pressed
            oval(x,y,r,ACCENT if held else "#23445a" if active else FIELD,
                 ACCENT if held or active else DIM,2 if held or active else 1,(tag,))
            if legend is not None: txt(x,y,legend,BG if held else FG,11,(tag,))
            bind(key,tag)
        # Layered body, grips and shoulder plates; original silhouette.
        poly((68,100,102,64,174,68,213,77,298,77,337,68,407,64,443,100,467,177,
              467,245,451,279,426,282,386,247,335,202,315,194,195,194,175,202,
              124,247,84,282,59,279,43,245,43,177),"#0b121e","#0b121e",smooth=True)
        poly((68,90,102,55,174,59,213,68,298,68,337,59,407,55,443,90,465,167,
              462,235,448,268,426,273,386,240,335,194,315,184,195,184,175,194,
              124,240,84,273,62,267,48,235,45,167),"#233247","#4c6380",2,True)
        poly((79,104,113,76,171,80,202,88,308,88,339,80,397,76,431,104,440,156,
              420,191,370,202,330,174,180,174,140,202,90,191,70,156),"#1c293c","#2d4159",1,True)
        for key,x,y in (("LT",142,34),("RT",368,34),("LB",142,63),("RB",368,63)):
            tag="control_"+key; held=key in pressed; active=key==self.current
            poly((x-42,y-12,x+42,y-12,x+46,y,x+40,y+12,x-40,y+12,x-46,y),ACCENT if held else FIELD,ACCENT if held or active else DIM,1,False,(tag,))
            txt(x,y,key,BG if held else FG,10,(tag,));bind(key,tag)
        for key,x,y in (("Y",374,110),("X",350,134),("B",398,134),("A",374,158)):
            control(key,x,y,16,key)
        for key,x,y,tagtext in (("D-pad Up",184,146,"↑"),("D-pad Down",184,182,"↓"),("D-pad Left",166,164,"←"),("D-pad Right",202,164,"→")):
            control(key,x,y,10,tagtext)
        for key,x,y,xy in (("LS",122,115,self.state.left),("RS",300,164,self.state.right)):
            oval(x,y,32,"#101a29","#435b76",2)
            control(key,x+xy[0]*8,y-xy[1]*8,23,key)
        control("Back",228,113,11,"−");control("Start",282,113,11,"+")
        oval(255,86,13,"#101a29",ACCENT if self.connected else DIM,2);txt(255,86,"F",ACCENT,12)
        for k,x in (("Left Up",110),("Left Down",192),("Left Left",274),("Left Right",356)):
            tag="control_"+k.replace(" ","_"); active=k==self.current
            poly((x-37,282,x+37,282,x+37,307,x-37,307),"#23445a" if active else FIELD,ACCENT if active else LINE,1,False,(tag,))
            txt(x,294,k.replace("Left ","L · "),ACCENT if active else MUTED,9,(tag,));bind(k,tag)

class App:
    def __init__(self,root):
        self.root=root; self.input=None; self.engine=None; self.running=False; self.error=""
        self.last_visual=0.; self.current_state=None; self.selected="A"; self.updating=False
        root.title(f"InputForge  •  Controller Studio  |  {__version__}")
        root.geometry("1240x800"); root.minsize(1040,680); root.configure(bg=BG)
        icon=Path(__file__).resolve().parent.parent/"assets"/"inputforge.ico"
        if sys.platform=="win32" and icon.is_file():
            try:root.iconbitmap(str(icon))
            except tk.TclError:pass
        self.path=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"InputForge"/"profile.json"
        self.profile=Profile.default()
        if self.path.exists():
            try: self.profile=Profile.load(self.path)
            except (OSError,ValueError,TypeError,AttributeError) as exc: self.error=f"Profile ignored: {exc}"
        try: self.input=XInput()
        except OSError as exc: self.error=str(exc)
        self.style=ttk.Style(root); self.style.theme_use("clam")
        for name,opts in {
            ".":dict(background=BG,foreground=FG,fieldbackground=FIELD,font=(FONT,10)),
            "TButton":dict(background=FIELD,foreground=FG,padding=(12,9),borderwidth=0,focuscolor=ACCENT),
            "Accent.TButton":dict(background=ACCENT,foreground=BG,padding=(18,11),font=(FONT,10,"bold"),borderwidth=0),
            "TCombobox":dict(fieldbackground=FIELD,foreground=FG,background=FIELD,arrowcolor=MUTED,bordercolor=LINE,padding=6),
            "TEntry":dict(fieldbackground=FIELD,foreground=FG,bordercolor=LINE,padding=7,insertcolor=FG),
            "TCheckbutton":dict(background=PANEL,foreground=FG),
            "Horizontal.TScale":dict(background=PANEL,troughcolor=FIELD,bordercolor=LINE,sliderrelief="flat"),
            "Treeview":dict(background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=27,borderwidth=0,font=(FONT,10)),
            "Treeview.Heading":dict(background=FIELD,foreground=MUTED,font=(FONT,9,"bold"),padding=6),
            "Vertical.TScrollbar":dict(background=FIELD,troughcolor=PANEL,arrowcolor=MUTED),
        }.items(): self.style.configure(name,**opts)
        self.style.map("TButton",background=[("active","#2a4058")])
        self.style.map("Accent.TButton",background=[("active","#a2f8df")])
        self.style.map("TCombobox",fieldbackground=[("readonly",FIELD)],foreground=[("readonly",FG)],selectbackground=[("readonly",FIELD)],selectforeground=[("readonly",FG)])
        root.option_add("*TCombobox*Listbox.background",FIELD); root.option_add("*TCombobox*Listbox.foreground",FG)
        root.option_add("*TCombobox*Listbox.selectBackground",DIM)
        self.style.map("Treeview",background=[("selected","#284257")],foreground=[("selected",ACCENT)])
        self.name=tk.StringVar(); self.status=tk.StringVar(value="MAPPING OFF"); self.device_status=tk.StringVar(value="No controller detected")
        self.note=tk.StringVar(value=self.error or "Ready  ·  F8 / Esc in this window stops mapping.")
        self.device=tk.IntVar(value=0); self.live=tk.StringVar(value="No controller")
        self.binding_count=tk.StringVar(value="0 mapped")
        self.rows={k:(tk.StringVar(),tk.StringVar(value="hold")) for k in BUTTONS}
        self.vars={k:tk.DoubleVar() for k in ("deadzone","exponent","sensitivity","turbo_hz")}
        self.vars.update({k:tk.BooleanVar() for k in ("mouse_enabled","invert_y")})
        shell=tk.Frame(root,bg=BG); shell.pack(fill="both",expand=True)
        sidebar=tk.Frame(shell,bg=SIDE,width=192); sidebar.pack(side="left",fill="y"); sidebar.pack_propagate(False)
        brand=tk.Frame(sidebar,bg=SIDE); brand.pack(fill="x",padx=20,pady=(23,30))
        label(brand,"◆  INPUT",17,ACCENT,SIDE,True).pack(anchor="w")
        label(brand,"FORGE",21,FG,SIDE,True).pack(anchor="w")
        label(brand,"CONTROLLER STUDIO",8,MUTED,SIDE,True).pack(anchor="w",pady=4)
        label(sidebar,"WORKSPACE",9,MUTED,SIDE,True).pack(anchor="w",padx=20,pady=9)
        self.nav={}
        for id_,caption in (("mapping","01   Button mapping"),("sticks","02   Stick lab"),("monitor","03   Live monitor")):
            b=tk.Button(sidebar,text=caption,anchor="w",bg=SIDE,fg=MUTED,activebackground=FIELD,activeforeground=FG,relief="flat",bd=0,font=(FONT,10,"bold"),padx=18,pady=13,command=lambda i=id_:self.show(i))
            b.pack(fill="x",padx=10,pady=2);self.nav[id_]=b
        label(sidebar,"PROFILE",9,MUTED,SIDE,True).pack(anchor="w",padx=20,pady=(26,8))
        for title,action in (("Save profile",self.save),("Import JSON",self.load),("Export JSON",self.export),("Reset defaults",self.defaults)):
            b=tk.Button(sidebar,text=title,anchor="w",bg=SIDE,fg=FG,activebackground=FIELD,activeforeground=ACCENT,relief="flat",bd=0,font=(FONT,10),padx=18,pady=8,command=action)
            b.pack(fill="x",padx=10)
        bottom=tk.Frame(sidebar,bg=SIDE);bottom.pack(side="bottom",fill="x",padx=20,pady=18)
        label(bottom,"OPEN SOURCE",9,ACCENT,SIDE,True).pack(anchor="w")
        label(bottom,f"v{__version__}  •  Preview",9,MUTED,SIDE).pack(anchor="w",pady=4)
        main=tk.Frame(shell,bg=BG);main.pack(side="left",fill="both",expand=True,padx=24,pady=20)
        top=tk.Frame(main,bg=BG);top.pack(fill="x")
        titlebox=tk.Frame(top,bg=BG);titlebox.pack(side="left")
        label(titlebox,"Controller workbench",23,FG,BG,True).pack(anchor="w")
        label(titlebox,"Configure your input. Make it yours.",10,MUTED,BG).pack(anchor="w",pady=4)
        self.run_button=ttk.Button(top,text="▶  Enable mapping",style="Accent.TButton",command=self.toggle);self.run_button.pack(side="right",pady=6)
        status=section(main);status.pack(fill="x",pady=(18,14))
        label(status,"PROFILE",9,MUTED,PANEL,True).pack(side="left",padx=(12,8),pady=10)
        ttk.Entry(status,textvariable=self.name,width=16).pack(side="left")
        label(status,"DEVICE SLOT",9,MUTED,PANEL,True).pack(side="left",padx=(18,6))
        dev=ttk.Combobox(status,textvariable=self.device,values=(0,1,2,3),state="readonly",width=3);dev.pack(side="left");dev.bind("<<ComboboxSelected>>",lambda _:self.stop())
        self.status_label=label(status,size=10,color=MUTED,bold=True,textvariable=self.status);self.status_label.pack(side="right",padx=12)
        label(status,size=9,color=MUTED,textvariable=self.device_status).pack(side="right",padx=12)
        self.pages={};self.content=tk.Frame(main,bg=BG);self.content.pack(fill="both",expand=True)
        self.build_mapping();self.build_sticks();self.build_monitor()
        footer=tk.Frame(main,bg=BG);footer.pack(fill="x",pady=(12,0))
        label(footer,size=9,color=MUTED,bg=BG,textvariable=self.note,wraplength=900).pack(side="left")
        self.populate(); self.show("mapping")
        root.protocol("WM_DELETE_WINDOW",self.close)
        root.bind("<F8>",lambda _:self.stop());root.bind("<Escape>",lambda _:self.stop())
        root.after(8,self.tick)
    def page(self,id_):
        p=tk.Frame(self.content,bg=BG);self.pages[id_]=p;return p
    def show(self,id_):
        for name,page in self.pages.items():
            page.pack_forget()
            self.nav[name].configure(bg=FIELD if name==id_ else SIDE,fg=ACCENT if name==id_ else MUTED)
        self.pages[id_].pack(fill="both",expand=True)
    def build_mapping(self):
        p=self.page("mapping");p.columnconfigure(0,weight=5);p.columnconfigure(1,weight=4);p.rowconfigure(0,weight=1)
        card=section(p);card.grid(row=0,column=0,sticky="nsew",padx=(0,12))
        head=tk.Frame(card,bg=PANEL);head.pack(fill="x",padx=16,pady=(14,0))
        label(head,"Controller layout",15,FG,PANEL,True).pack(side="left")
        label(head,"XINPUT",9,ACCENT,PANEL,True).pack(side="right")
        label(card,"Select a button directly on the controller.",10,MUTED).pack(anchor="w",padx=16,pady=6)
        self.diagram=ControllerDiagram(card,self.select_binding);self.diagram.pack(fill="both",expand=True,padx=10)
        edit=section(card,bg=SIDE);edit.pack(fill="x",padx=12,pady=12)
        self.selected_label=tk.StringVar(value="A");self.edit_target=tk.StringVar();self.edit_mode=tk.StringVar(value="hold")
        label(edit,"SELECTED INPUT",9,MUTED,SIDE,True).pack(anchor="w",padx=12,pady=(12,2))
        label(edit,size=18,bg=SIDE,bold=True,textvariable=self.selected_label,color=ACCENT).pack(anchor="w",padx=12)
        form=tk.Frame(edit,bg=SIDE);form.pack(fill="x",padx=12,pady=(8,12))
        label(form,"Output / combo",9,MUTED,SIDE).grid(row=0,column=0,sticky="w")
        label(form,"Activation",9,MUTED,SIDE).grid(row=0,column=1,sticky="w",padx=8)
        self.target_box=ttk.Combobox(form,textvariable=self.edit_target,values=("",)+TARGETS,width=15)
        self.target_box.grid(row=1,column=0,sticky="ew")
        ttk.Combobox(form,textvariable=self.edit_mode,values=MODES,state="readonly",width=8).grid(row=1,column=1,padx=8)
        ttk.Button(form,text="Clear",command=lambda:self.edit_target.set("")).grid(row=1,column=2)
        form.columnconfigure(0,weight=1)
        self.edit_target.trace_add("write",self.edit_changed);self.edit_mode.trace_add("write",self.edit_changed)
        table=section(p);table.grid(row=0,column=1,sticky="nsew")
        th=tk.Frame(table,bg=PANEL);th.pack(fill="x",padx=16,pady=(14,10))
        label(th,"Assignments",15,FG,PANEL,True).pack(side="left");label(th,size=10,color=ACCENT,bg=PANEL,textvariable=self.binding_count).pack(side="right")
        body=tk.Frame(table,bg=PANEL);body.pack(fill="both",expand=True,padx=12,pady=(0,8))
        self.tree=ttk.Treeview(body,columns=("input","output","mode"),show="headings",selectmode="browse")
        for col,title,w in (("input","INPUT",105),("output","OUTPUT",95),("mode","MODE",65)):
            self.tree.heading(col,text=title);self.tree.column(col,width=w,minwidth=60,stretch=True,anchor="w")
        scroll=ttk.Scrollbar(body,orient="vertical",command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");self.tree.pack(side="left",fill="both",expand=True)
        for key in BUTTONS: self.tree.insert("","end",iid=key,values=(key,"—","hold"))
        self.tree.bind("<<TreeviewSelect>>",lambda _:self.tree_selection())
        label(table,"Tip: type Ctrl+R for a simultaneous chord.",9,MUTED).pack(anchor="w",padx=14,pady=(0,12))
    def tree_selection(self):
        if not self.updating and self.tree.selection():
            key=self.tree.selection()[0]
            if key!=self.selected:self.select_binding(key)
    def select_binding(self,key):
        if key not in self.rows:return
        self.updating=True;self.selected=key;self.selected_label.set(key)
        t,m=self.rows[key];self.edit_target.set(t.get());self.edit_mode.set(m.get())
        self.tree.selection_set(key);self.tree.see(key);self.updating=False
        self.diagram.update_state(self.current_state,key)
    def edit_changed(self,*_):
        if self.updating:return
        t,m=self.rows[self.selected];t.set(self.edit_target.get());m.set(self.edit_mode.get());self.refresh_tree()
    def refresh_tree(self):
        count=0
        for key,(t,m) in self.rows.items():
            v=t.get().strip();count+=bool(v);self.tree.item(key,values=(key,v or "—",m.get() if v else "—"))
        self.binding_count.set(f"{count} mapped")
    def build_sticks(self):
        p=self.page("sticks");p.columnconfigure(0,weight=4);p.columnconfigure(1,weight=5);p.rowconfigure(0,weight=1)
        graph=section(p);graph.grid(row=0,column=0,sticky="nsew",padx=(0,12))
        label(graph,"Response curve",16,FG,PANEL,True).pack(anchor="w",padx=16,pady=(16,4))
        label(graph,"Input travel → output intensity",10,MUTED).pack(anchor="w",padx=16)
        self.graph=tk.Canvas(graph,bg=PANEL,highlightthickness=0,height=280);self.graph.pack(fill="both",expand=True,padx=12,pady=12)
        self.graph.bind("<Configure>",lambda _:self.draw_curve())
        label(graph,"Green: configured   ·   Dashed: linear",9,MUTED).pack(anchor="w",padx=16,pady=(0,16))
        settings=section(p);settings.grid(row=0,column=1,sticky="nsew")
        label(settings,"Stick & mouse tuning",16,FG,PANEL,True).pack(anchor="w",padx=16,pady=(16,8))
        for key,title,lo,hi in (("deadzone","Radial dead zone",0,.95),("exponent","Response exponent",.25,4),("sensitivity","Mouse speed (px/s)",20,3000),("turbo_hz","Turbo frequency (Hz)",1,20)):
            row=tk.Frame(settings,bg=PANEL);row.pack(fill="x",padx=16,pady=12)
            label(row,title,11).pack(side="left")
            value=tk.StringVar(value="0");label(row,size=11,color=ACCENT,textvariable=value,bold=True).pack(side="right")
            var=self.vars[key];var.trace_add("write",lambda *_,v=var,s=value:(s.set(f"{v.get():.2f}"),self.draw_curve()))
            ttk.Scale(settings,from_=lo,to=hi,variable=var).pack(fill="x",padx=20)
        for key,title in (("mouse_enabled","Right stick controls the mouse"),("invert_y","Invert vertical direction")):
            ttk.Checkbutton(settings,text=title,variable=self.vars[key]).pack(anchor="w",padx=16,pady=(14,2))
    def draw_curve(self):
        if not hasattr(self,"graph"):return
        g=self.graph;g.delete("all");w=max(g.winfo_width(),100);h=max(g.winfo_height(),100);left,top,right,bottom=30,20,w-20,h-26
        for i in range(5):
            x=left+(right-left)*i/4;y=bottom-(bottom-top)*i/4
            g.create_line(x,top,x,bottom,fill=LINE);g.create_line(left,y,right,y,fill=LINE)
            g.create_text(x,bottom+12,text=f"{i*25}%",fill=MUTED,font=(FONT,8))
        g.create_line(left,bottom,right,top,fill=DIM,dash=(5,4),width=2)
        dead=self.vars["deadzone"].get();exp=self.vars["exponent"].get()
        if not 0<=dead<1 or exp<=0:return
        xy=[]
        for i in range(101):
            x=i/100;y=curve(x,0,dead,exp)[0]
            xy.extend((left+x*(right-left),bottom-y*(bottom-top)))
        g.create_line(*xy,fill=ACCENT,width=3,smooth=True)
    def build_monitor(self):
        p=self.page("monitor");card=section(p);card.pack(fill="both",expand=True)
        label(card,"Live device telemetry",18,FG,PANEL,True).pack(anchor="w",padx=20,pady=(20,8))
        label(card,"Connect an XInput compatible controller and select its slot.",10,MUTED).pack(anchor="w",padx=20)
        label(card,size=14,color=ACCENT,textvariable=self.live,justify="left").pack(anchor="w",padx=20,pady=24)
        self.monitor_canvas=tk.Canvas(card,bg=PANEL,highlightthickness=0);self.monitor_canvas.pack(fill="both",expand=True,padx=20,pady=16)
        self.monitor_canvas.bind("<Configure>",lambda _:self.draw_monitor())
    def draw_monitor(self):
        c=self.monitor_canvas;c.delete("all");w=c.winfo_width();h=c.winfo_height()
        s=self.current_state or State();r=min(90,max(20,h/2-30),max(20,w/5-15))
        for x,xy,title in ((w*.25,s.left,"LEFT STICK"),(w*.75,s.right,"RIGHT STICK")):
            y=h/2;c.create_oval(x-r,y-r,x+r,y+r,outline=DIM,width=2);c.create_line(x-r,y,x+r,y,fill=LINE);c.create_line(x,y-r,x,y+r,fill=LINE)
            c.create_oval(x+xy[0]*r-5,y-xy[1]*r-5,x+xy[0]*r+5,y-xy[1]*r+5,fill=ACCENT,outline="")
            c.create_text(x,y-r-18,text=title,fill=MUTED,font=(FONT,10,"bold"))
    def populate(self):
        self.name.set(self.profile.name)
        for key,(t,m) in self.rows.items():
            b=self.profile.bindings.get(key,Binding());t.set(b.target);m.set(b.mode)
        for key,v in self.vars.items(): v.set(getattr(self.profile,key))
        self.refresh_tree();self.select_binding(self.selected)
    def collect(self):
        return Profile(name=self.name.get(),bindings={k:Binding(t.get(),m.get()) for k,(t,m) in self.rows.items() if t.get().strip()},**{k:v.get() for k,v in self.vars.items()}).validate()
    def save(self):
        try:self.profile=self.collect();self.profile.save(self.path);self.note.set("Profile saved. Restart mapping to apply changes.")
        except (OSError,ValueError,tk.TclError) as exc:messagebox.showerror("Profile error",str(exc))
    def load(self):
        p=filedialog.askopenfilename(filetypes=[("InputForge profile","*.json")])
        if not p:return
        try:profile=Profile.load(p);self.stop();self.profile=profile;self.populate();self.note.set("Profile imported. Mapping is disabled.")
        except (OSError,ValueError,TypeError,AttributeError) as exc:messagebox.showerror("Import error",str(exc))
    def export(self):
        p=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("InputForge profile","*.json")])
        if not p:return
        try:self.collect().save(p);self.note.set("Profile exported.")
        except (OSError,ValueError,tk.TclError) as exc:messagebox.showerror("Export error",str(exc))
    def defaults(self):
        if messagebox.askyesno("Reset mappings","Replace the current editor settings with default mappings?"):
            self.stop();self.profile=Profile.default();self.populate()
    def toggle(self):
        if self.running:self.stop();return
        try:
            if self.engine is not None:self.engine.reset();self.engine=None
            if self.input is None:raise OSError("Windows XInput is unavailable")
            if self.input.read(self.device.get()) is None:raise OSError("Connect a controller and select its device slot")
            self.profile=self.collect();self.engine=Engine(SendOutput(),self.profile);self.running=True
            self.run_button.configure(text="■  Disable mapping");self.status.set("MAPPING ON");self.status_label.configure(fg=ACCENT)
            self.note.set("Mapping enabled  ·  Stop to apply editor changes.")
        except (OSError,ValueError,tk.TclError) as exc:messagebox.showerror("Cannot enable mapping",str(exc))
    def stop(self):
        self.running=False;self.run_button.configure(text="▶  Enable mapping");self.status.set("MAPPING OFF");self.status_label.configure(fg=MUTED)
        if self.engine:
            try:self.engine.reset()
            except OSError as exc:self.note.set(f"Could not release all outputs: {exc}. Press affected keys manually.");return
            self.engine=None
    def tick(self):
        try:
            state=self.input.read(self.device.get()) if self.input else None
            if state is None and self.running:self.stop();self.note.set("Controller disconnected — mapping stopped.")
            elif state is not None and self.running:self.engine.tick(state)
            now=time.monotonic()
            if now-self.last_visual>=.033:
                self.current_state=state;self.last_visual=now
                self.device_status.set("●  Controller connected" if state else "○  No controller detected")
                self.diagram.update_state(state,self.selected);self.draw_monitor()
                if state:
                    self.live.set("CONNECTED  /  SLOT "+str(self.device.get())+"\n\nButtons    "+(", ".join(sorted(state.buttons)) or "—")+f"\nLeft stick  {state.left[0]:+.2f}  {state.left[1]:+.2f}\nRight stick  {state.right[0]:+.2f}  {state.right[1]:+.2f}\nTriggers  {state.triggers[0]:.2f}  /  {state.triggers[1]:.2f}")
                else:self.live.set("No controller connected")
        except (OSError,tk.TclError) as exc:self.stop();self.note.set(str(exc))
        finally:self.root.after(8,self.tick)
    def close(self):self.stop();self.root.destroy()

def main():
    smoke="--smoke-test" in sys.argv
    root=tk.Tk();errors=[]
    if smoke:root.report_callback_exception=lambda exc,value,tb:errors.append(value)
    app=App(root)
    if smoke:
        root.update_idletasks();root.update();app.select_binding("RT");app.edit_target.set("Mouse1");app.show("sticks");root.update_idletasks()
        assert app.collect().bindings["RT"].target=="Mouse1"
        app.show("monitor");root.update_idletasks();app.close()
        if errors:raise RuntimeError(f"UI callback failed: {errors[0]}") from errors[0]
        return
    root.mainloop()
