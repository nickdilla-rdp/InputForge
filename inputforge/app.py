"""Native desktop UI for InputForge."""
import os
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from .core import Profile, Binding, BUTTONS, TARGETS, MODES, Engine
from .windows import XInput, SendOutput

BG="#11151e"; PANEL="#1b2331"; FG="#e9eef7"; MUTED="#9bacc1"; ACCENT="#78e0b7"
class App:
    def __init__(self, root):
        self.root=root
        root.title("InputForge • 0.1.0")
        root.geometry("980x760"); root.minsize(760,650); root.configure(bg=BG)
        self.path=Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "InputForge" / "profile.json"
        self.profile=Profile.default()
        self.input=None; self.engine=None; self.running=False
        self.error=""
        if self.path.exists():
            try: self.profile=Profile.load(self.path)
            except (OSError, ValueError, TypeError, AttributeError) as exc: self.error=f"Profile ignored: {exc}"
        try: self.input=XInput()
        except OSError as exc: self.error=str(exc)
        self.style=ttk.Style(root); self.style.theme_use("clam")
        self.style.configure(".",background=BG,foreground=FG,fieldbackground=PANEL, font=("Segoe UI",10))
        self.style.configure("TButton",background=PANEL,padding=8)
        self.style.map("TButton",background=[("active","#32516a")])
        self.style.configure("TCombobox",fieldbackground=PANEL,foreground=FG,background=PANEL,arrowcolor=FG)
        self.style.map("TCombobox",fieldbackground=[("readonly",PANEL)],foreground=[("readonly",FG)])
        self.style.configure("TCheckbutton",background=BG)
        self.style.configure("TNotebook",background=BG,borderwidth=0)
        self.style.configure("TNotebook.Tab",background=PANEL,padding=(16,9))
        self.style.map("TNotebook.Tab",background=[("selected","#314659")])
        self.style.configure("TEntry",fieldbackground=PANEL,foreground=FG)
        head=ttk.Frame(root,padding=(24,18)); head.pack(fill="x")
        tk.Label(head,text="INPUTFORGE",bg=BG,fg=ACCENT,font=("Segoe UI",22,"bold")).pack(side="left")
        tk.Label(head,text="  /  Controller studio",bg=BG,fg=MUTED,font=("Segoe UI",11)).pack(side="left")
        self.run_button=ttk.Button(head,text="▶  Enable mapping",command=self.toggle); self.run_button.pack(side="right")
        bar=ttk.Frame(root,padding=(24,0,24,12)); bar.pack(fill="x")
        self.name=tk.StringVar()
        ttk.Label(bar,text="Profile").pack(side="left")
        ttk.Entry(bar,textvariable=self.name,width=20).pack(side="left",padx=8)
        for title,call in (("Save",self.save),("Import",self.load),("Export",self.export),("Defaults",self.defaults)):
            ttk.Button(bar,text=title,command=call).pack(side="left",padx=3)
        self.status=tk.StringVar(value="Mapping disabled")
        ttk.Label(root,textvariable=self.status,padding=(24,0,24,8),foreground=ACCENT).pack(fill="x")
        tabs=ttk.Notebook(root); tabs.pack(fill="both",expand=True,padx=24,pady=(0,12))
        editor=ttk.Frame(tabs,padding=16); sticks=ttk.Frame(tabs,padding=20); monitor=ttk.Frame(tabs,padding=20)
        tabs.add(editor,text="Mappings"); tabs.add(sticks,text="Stick & mouse"); tabs.add(monitor,text="Input monitor")
        ttk.Label(editor,text="Map each source to a key, mouse button or combination (e.g. Ctrl+R).").pack(anchor="w",pady=(0,12))
        columns=ttk.Frame(editor); columns.pack(fill="both",expand=True)
        self.rows={}
        for col,group in enumerate((BUTTONS[:10],BUTTONS[10:])):
            frame=ttk.Frame(columns); frame.grid(row=0,column=col,sticky="nsew",padx=8)
            columns.columnconfigure(col,weight=1)
            for j,title in enumerate(("Controller","Output","Mode")): ttk.Label(frame,text=title,foreground=MUTED).grid(row=0,column=j,sticky="w",pady=5)
            for i,key in enumerate(group,1):
                target=tk.StringVar(); mode=tk.StringVar()
                ttk.Label(frame,text=key).grid(row=i,column=0,sticky="w",pady=5)
                ttk.Combobox(frame,textvariable=target,values=("",)+TARGETS,width=13).grid(row=i,column=1,padx=5,sticky="ew")
                ttk.Combobox(frame,textvariable=mode,values=MODES,state="readonly",width=8).grid(row=i,column=2,sticky="ew")
                self.rows[key]=(target,mode)
            frame.columnconfigure(1,weight=1)
        self.vars={}
        for i,(key,label,lo,hi) in enumerate((("deadzone","Stick dead zone",0,.95),("exponent","Response curve",.25,4),("sensitivity","Mouse speed (px/s)",20,3000),("turbo_hz","Turbo frequency (Hz)",1,20))):
            v=tk.DoubleVar(); self.vars[key]=v
            ttk.Label(sticks,text=label).grid(row=i,column=0,sticky="w",pady=18)
            ttk.Scale(sticks,from_=lo,to=hi,variable=v).grid(row=i,column=1,sticky="ew",padx=12)
            num=ttk.Label(sticks,width=8); num.grid(row=i,column=2)
            v.trace_add("write",lambda *_args,v=v,num=num:num.configure(text=f"{v.get():.2f}"))
        sticks.columnconfigure(1,weight=1)
        for i,(key,label) in enumerate((("mouse_enabled","Right stick controls mouse"),("invert_y","Invert vertical mouse movement")),4):
            self.vars[key]=tk.BooleanVar()
            ttk.Checkbutton(sticks,text=label,variable=self.vars[key]).grid(row=i,column=0,columnspan=3,sticky="w",pady=10)
        self.device=tk.IntVar(value=0)
        ttk.Label(monitor,text="XInput device slot (0–3)").pack(anchor="w")
        select=ttk.Combobox(monitor,textvariable=self.device,values=(0,1,2,3),state="readonly",width=12)
        select.pack(anchor="w",pady=8); select.bind("<<ComboboxSelected>>",lambda _:self.stop())
        self.live=tk.StringVar(value="Waiting for controller…")
        ttk.Label(monitor,textvariable=self.live,justify="left",font=("Consolas",13),padding=12).pack(anchor="w")
        self.note=tk.StringVar(value=self.error or "F8 / Esc in this window stops mapping. Disconnecting releases outputs.")
        ttk.Label(root,textvariable=self.note,foreground=MUTED,padding=(24,0,24,12),wraplength=900).pack(fill="x")
        self.populate()
        root.protocol("WM_DELETE_WINDOW",self.close)
        root.bind("<F8>",lambda _:self.stop()); root.bind("<Escape>",lambda _:self.stop())
        root.after(8,self.tick)
    def populate(self):
        self.name.set(self.profile.name)
        for key,(target,mode) in self.rows.items():
            b=self.profile.bindings.get(key,Binding()); target.set(b.target); mode.set(b.mode)
        for key,v in self.vars.items(): v.set(getattr(self.profile,key))
    def collect(self):
        return Profile(name=self.name.get(),bindings={k:Binding(t.get(),m.get()) for k,(t,m) in self.rows.items() if t.get().strip()},
                       **{k:v.get() for k,v in self.vars.items()}).validate()
    def save(self):
        try: self.profile=self.collect(); self.profile.save(self.path); self.note.set("Profile saved. Restart mapping to apply changes.")
        except (OSError,ValueError,tk.TclError) as exc: messagebox.showerror("Profile error",str(exc))
    def load(self):
        p=filedialog.askopenfilename(filetypes=[("InputForge profile","*.json")])
        if not p: return
        try:
            profile=Profile.load(p); self.stop(); self.profile=profile; self.populate(); self.note.set("Profile imported. Mapping is disabled.")
        except (OSError,ValueError,TypeError,AttributeError) as exc: messagebox.showerror("Import error",str(exc))
    def export(self):
        p=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("InputForge profile","*.json")])
        if not p: return
        try: self.collect().save(p); self.note.set("Profile exported.")
        except (OSError,ValueError,tk.TclError) as exc: messagebox.showerror("Export error",str(exc))
    def defaults(self):
        self.stop(); self.profile=Profile.default(); self.populate()
    def toggle(self):
        if self.running: self.stop(); return
        try:
            if self.engine is not None:
                self.engine.reset(); self.engine=None
            if self.input is None: raise OSError("Windows XInput is unavailable")
            if self.input.read(self.device.get()) is None: raise OSError("Connect a controller and select its device slot")
            self.profile=self.collect(); self.engine=Engine(SendOutput(),self.profile)
            self.running=True; self.run_button.configure(text="■  Disable mapping")
            self.status.set("Mapping enabled"); self.note.set("Settings are applied at enable time. Stop to change active profile.")
        except (OSError, ValueError,tk.TclError) as exc: messagebox.showerror("Cannot enable mapping",str(exc))
    def stop(self):
        self.running=False; self.run_button.configure(text="▶  Enable mapping"); self.status.set("Mapping disabled")
        if self.engine:
            try: self.engine.reset()
            except OSError as exc: self.note.set(f"Could not release all outputs: {exc}. Press affected keys manually."); return
            self.engine=None
    def tick(self):
        try:
            state=self.input.read(self.device.get()) if self.input else None
            if state is None:
                self.live.set("No controller / selected slot disconnected.")
                if self.running: self.stop(); self.note.set("Controller disconnected — mapping stopped.")
            else:
                self.live.set("Connected\n\nButtons: "+(", ".join(sorted(state.buttons)) or "—")+
                              f"\nLeft stick:  {state.left[0]:+.2f}  {state.left[1]:+.2f}\nRight stick: {state.right[0]:+.2f}  {state.right[1]:+.2f}\nTriggers:    {state.triggers[0]:.2f}   {state.triggers[1]:.2f}")
                if self.running: self.engine.tick(state)
        except (OSError,tk.TclError) as exc:
            self.stop(); self.note.set(str(exc))
        finally: self.root.after(8,self.tick)
    def close(self):
        self.stop(); self.root.destroy()
def main():
    root=tk.Tk(); App(root); root.mainloop()
