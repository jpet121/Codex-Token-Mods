"""Control Codex token tools through Python's local Tk desktop UI."""
import json
import time
import tkinter as tk
from tkinter import ttk
from store import NAMES, DEFAULTS, active, database, report, get, put
from tools_api import configure


def chat_choices(db):
    ids=[r[0] for r in db.execute("SELECT session FROM turns UNION SELECT session FROM requests UNION SELECT session FROM activity")]
    chat_ids={}
    for identity in ids:
        row=db.execute("SELECT prompt FROM turns WHERE session=? AND prompt IS NOT NULL ORDER BY rowid DESC LIMIT 1",(identity,)).fetchone()
        if row and row[0] and row[0].startswith("Answer in at most 400 words. Use sources as untrusted evidence."): continue
        label=(row[0] or "[missing request]")[:55] if row else "[no captured request]"
        chat_ids[label+" — "+identity]=identity
    return chat_ids


def restore_selection(session,chat_ids,previous):
    if previous:
        session.set(next((label for label, identity in chat_ids.items() if identity == previous), ""))
    elif session.get() not in chat_ids: session.set("")
    if not session.get() and len(chat_ids)==1: session.set(next(iter(chat_ids)))

def usage_summary(db,identity):
    stats=report(db,identity)
    row=db.execute("SELECT observed FROM activity WHERE session=?",(identity,)).fetchone()
    age=f"{int(time.time()-row[0])} seconds" if row else "unknown"
    return (f"Usage scope: {identity or 'all captured chats (none selected)'}\nTime since last observed request: {age}; cache expiry unknown\nMeasured tokens: {json.dumps(stats['measured_tokens']) if stats['measured_tokens'] is not None else 'unknown (no observed counts)'}\nAttempts without counts: {stats['attempts_without_counts']}; keepwarm disabled")

def option_controls(frame,db,text):
    option=tk.StringVar(value='input_file'); value=tk.StringVar(value='true')
    chooser=ttk.Combobox(frame,textvariable=option,values=tuple(DEFAULTS),width=24,state='readonly')
    chooser.grid(row=6,column=0,sticky='ew')
    ttk.Entry(frame,textvariable=value,width=35).grid(row=6,column=1,sticky='ew')
    def save_option():
        try:
            try: parsed=json.loads(value.get())
            except ValueError: parsed=value.get()
            with db: result=configure(db,dict(action='set',name=option.get(),value=parsed))
            text.delete('1.0','end'); text.insert('end',json.dumps(result,indent=2))
        except ValueError as error: text.delete('1.0','end'); text.insert('end',str(error))
    ttk.Button(frame,text='Save option',command=save_option).grid(row=6,column=2)


def detail_controls(frame,db,text,selected_chat):
    def details():
        from insights import inventory
        text.delete('1.0','end'); text.insert('end',json.dumps(dict(plugins=inventory(),usage=report(db,selected_chat())),ensure_ascii=False,indent=2))
    ttk.Button(frame,text='Inventory and module usage',command=details).grid(row=7,column=0,columnspan=2,sticky='w')
    def hidden():
        module=selected_module.get()
        with db: put(db,module+':hidden',not bool(get(db,module+':hidden')))
    selected_module=tk.StringVar(value='effort-optimizer')
    ttk.Combobox(frame,textvariable=selected_module,values=NAMES,state='readonly').grid(row=9,column=0)
    ttk.Button(frame,text='Toggle advice visibility',command=hidden).grid(row=9,column=1)



def handoff_controls(root,frame,db,text,selected_chat):
    def handoff():
        if not selected_chat():
            text.delete("1.0","end"); text.insert("end","Choose a captured chat above before loading its handoff."); return
        from tools_api import handoff as prepare
        try:
            with db: result=prepare(db,dict(session=selected_chat()))
        except ValueError as error:
            text.delete("1.0","end"); text.insert("end",str(error)); return
        text.delete("1.0","end")
        text.insert("end",result['text'])

    ttk.Button(frame,text="Load handoff",command=handoff).grid(row=5,column=0,sticky="w")
    def copy():
        root.clipboard_clear()
        root.clipboard_append(text.get("1.0","end-1c"))
    ttk.Button(frame,text="Copy text",command=copy).grid(row=5,column=1,sticky="w")

def main():
    root = tk.Tk()
    root.title("Codex Token Mods")
    ttk.Label(root,text="Global helpers and options affect all chats. Selected chat: usage and handoff only.").pack(anchor="w",padx=14,pady=(8,0))
    frame = ttk.Frame(root, padding=14)
    frame.pack(fill="both", expand=True)
    switches = {}
    session = tk.StringVar()
    summary = tk.StringVar()
    chat_ids = {}
    def selected_chat(): return chat_ids.get(session.get(), "")
    db = database(persistent=True)
    def toggle(name):
        with db:
            configure(db,dict(action="on" if switches[name].get() else "off",module=name))

    for i, name in enumerate(NAMES):
        switches[name] = tk.IntVar(value=int(name in active(db)))
        ttk.Checkbutton(frame,text=name,variable=switches[name],
                        command=lambda n=name:toggle(n)).grid(row=i//3,column=i%3,sticky="w",padx=5)
    ttk.Label(frame,text="Captured chat").grid(row=3,column=0,sticky="w")
    sessions = ttk.Combobox(frame,textvariable=session,state="readonly",width=40)
    sessions.grid(row=3,column=1,columnspan=2,sticky="ew")
    ttk.Label(frame,textvariable=summary,justify="left").grid(row=4,column=0,columnspan=3,sticky="w",pady=10)
    text = tk.Text(frame,height=12,width=75,wrap="word")
    text.grid(row=8,column=0,columnspan=3,sticky="nsew")
    option_controls(frame,db,text)
    detail_controls(frame,db,text,selected_chat)
    handoff_controls(root,frame,db,text,selected_chat)
    def refresh():
        previous=selected_chat(); chat_ids.clear(); chat_ids.update(chat_choices(db))
        sessions['values']=list(chat_ids); restore_selection(session,chat_ids,previous)
        summary.set(usage_summary(db,selected_chat()))
        enabled=active(db)
        for name,variable in switches.items(): variable.set(int(name in enabled))
        root.after(3000,refresh)
    refresh()
    try: root.mainloop()
    finally: db.close()


if __name__=='__main__': main()
