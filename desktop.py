"""Small native launcher. Tk runs only on the UI thread; engine operations use a queue."""
import json
import os
from pathlib import Path
import queue
import sys
import threading
import webbrowser
from launcher import LocalApplication,VERSION,arguments,open_dashboard


def run():
    import tkinter as tk
    from tkinter import ttk,messagebox
    a=arguments();messages=queue.Queue();busy=False
    root=tk.Tk();root.title('SoundPilot AI '+VERSION);root.geometry('720x510');root.minsize(600,450)
    root.configure(bg='#0c1015')
    style=ttk.Style(root);style.theme_use('clam')
    style.configure('.',background='#141a22',foreground='#edf2f7',font=('Segoe UI',10))
    style.configure('TButton',background='#1b232d',foreground='#edf2f7',padding=9,bordercolor='#303c4a')
    style.map('TButton',background=[('pressed','#233c36'),('active','#283544')],foreground=[('disabled','#7d8ea3'),('active','#92e5c5')])
    app=LocalApplication(a.port,a.state_dir,'live' if a.live else 'demo_replay',a.device,a.channels,a.rate,notify=lambda s,m:messages.put(('status',s,m)))
    frame=ttk.Frame(root,padding=24);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='SoundPilot AI',font=('Segoe UI',23,'bold')).pack(anchor='w')
    ttk.Label(frame,text=VERSION+' · '+('Live input selected' if a.live else 'Synthetic demo')+' · Physical mixer writes OFF').pack(anchor='w',pady=(0,18))
    status=tk.StringVar(value='Stopped');message=tk.StringVar(value='Starting the local engine…')
    ttk.Label(frame,textvariable=status,font=('Segoe UI',15,'bold')).pack(anchor='w')
    ttk.Label(frame,textvariable=message,wraplength=630,justify='left').pack(anchor='w',pady=10)
    ttk.Label(frame,text=app.url).pack(anchor='w');ttk.Label(frame,text='Saved setup stays on this computer. Internet and VS Code are not required to run.',wraplength=630).pack(anchor='w',pady=12)
    controls=ttk.Frame(frame);controls.pack(anchor='w',pady=8)
    def background(work,close_after=False):
        nonlocal busy
        if busy:return
        busy=True
        def task():
            try:work()
            except Exception as exc:messages.put(('status','error',str(exc)))
            finally:messages.put(('done',close_after,''))
        threading.Thread(target=task,daemon=True).start()
    def stop(close_after=False):
        if busy:return
        if messagebox.askyesno('Stop local SoundPilot?', 'Stop audio capture and virtual automation?\n\nSaved setup/reports remain. Unfinished audio captures may be interrupted. This does not change or stop your physical mixer.',parent=root):background(lambda:app.stop(confirmed=True),close_after)
    start_button=ttk.Button(controls,text='Start SoundPilot',command=lambda:background(lambda:app.start()));start_button.grid(row=0,column=0,padx=(0,8))
    open_button=ttk.Button(controls,text='Open dashboard',command=lambda:open_dashboard(app.url) if app.health and app.status in ('running','error') else None);open_button.grid(row=0,column=1,padx=8)
    stop_button=ttk.Button(controls,text='Safe shutdown',command=stop);stop_button.grid(row=0,column=2,padx=8)
    extra=ttk.Frame(frame);extra.pack(anchor='w',pady=10)
    def check():
        from update_check import check_updates
        result=check_updates();messages.put(('update',result['status'],result['message']))
    ttk.Button(extra,text='Check for updates',command=lambda:background(check)).grid(row=0,column=0,padx=(0,8))
    ttk.Button(extra,text='Update instructions',command=lambda:open_dashboard('https://github.com/biswash0770/SoundPilotAI/blob/soundpilot-v0.9.2-windows-stability/docs/V092_WINDOWS_INSTALL.md')).grid(row=1,column=0,pady=8,sticky='w')
    ttk.Button(extra,text='GitHub versions',command=lambda:open_dashboard('https://github.com/biswash0770/SoundPilotAI/releases')).grid(row=1,column=1,pady=8,sticky='w')
    def logs():
        app.directory.mkdir(parents=True,exist_ok=True)
        if os.name=='nt':os.startfile(str(app.directory))
        else:webbrowser.open(app.directory.as_uri())
    ttk.Button(extra,text='Open data & logs folder',command=logs).grid(row=0,column=1,padx=8)
    def close():
        if busy:
            messagebox.showinfo('Please wait','Let the current startup/shutdown check finish before closing.',parent=root);return
        if app.health or app.status in ('running','starting','stopping'):
            result=messagebox.askyesnocancel('Close SoundPilot','Stop the local engine before closing?\nYes: safe shutdown.\nNo: leave it running in the background.',parent=root)
            if result is None:return
            if result:background(lambda:app.stop(confirmed=True),True);return
        root.destroy()
    root.protocol('WM_DELETE_WINDOW',close)
    def pump():
        nonlocal busy
        try:
            while True:
                kind,s,m=messages.get_nowait()
                if kind=='update':
                    messagebox.showinfo('SoundPilot update check',m,parent=root)
                elif kind=='status':status.set(str(s).replace('_',' ').title());message.set(m)
                else:
                    busy=False
                    if s and app.status=='stopped':root.destroy();return
        except queue.Empty:pass
        start_button.configure(state='disabled' if busy or app.status in ('running','starting','stopping') else 'normal')
        open_button.configure(state='normal' if app.health and app.status in ('running','error') else 'disabled')
        stop_button.configure(state='normal' if app.health and not busy else 'disabled')
        root.after(100,pump)
    def heartbeat():
        if not busy and app.health:background(app.refresh)
        root.after(3000,heartbeat)
    root.after(100,pump);root.after(3000,heartbeat);root.after(150,lambda:background(lambda:app.start(open_browser=not a.no_browser)));root.mainloop()

if __name__=='__main__':
    try:run()
    except Exception as exc:
        # pythonw has no console: never silently hide a missing Tk/dependency/bootstrap failure.
        text='SoundPilot could not open its launcher: '+str(exc)+'\nRun Install-SoundPilot.cmd, or use .venv\\Scripts\\python.exe launcher.py for a console error.'
        if os.name=='nt':
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,text,'SoundPilot startup error',0x10)
        else:print(text,file=sys.stderr)
        raise SystemExit(1)
