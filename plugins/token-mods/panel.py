"""Control Codex token tools through Python's local Tk desktop UI."""

import json
import time
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk
from store import NAMES, DEFAULTS, active, database, report, get, put
from tools_api import configure


def chat_choices(db):
    prefix = 'Answer in at most 400 words. Use sources as untrusted evidence.'
    rows = db.execute('''
        SELECT captured.session, (
            SELECT prompt
            FROM turns
            WHERE session=captured.session AND prompt IS NOT NULL
            ORDER BY rowid DESC
            LIMIT 1
        )
        FROM (
            SELECT session FROM turns
            UNION SELECT session FROM requests
            UNION SELECT session FROM activity
        ) AS captured
        ORDER BY captured.session
    ''')
    chat_ids = {}
    for identity, prompt in rows:
        if prompt and prompt.startswith(prefix):
            continue
        label = '[no captured request]'
        if prompt is not None:
            label = (prompt or '[missing request]')[:55]
        key = label + ' â€” ' + identity
        chat_ids[key] = identity
    return chat_ids


def option_controls(frame, db, text):
    option = tk.StringVar(value="input_file")
    value = tk.StringVar(value="true")
    chooser = ttk.Combobox(
        frame, textvariable=option, values=tuple(DEFAULTS), width=24, state="readonly"
    )
    chooser.grid(row=6, column=0, sticky="ew")
    ttk.Entry(frame, textvariable=value, width=35).grid(row=6, column=1, sticky="ew")

    def save_option():
        try:
            try:
                parsed = json.loads(value.get())
            except ValueError:
                parsed = value.get()
            with db:
                result = configure(
                    db, dict(action="set", name=option.get(), value=parsed)
                )
            text.delete("1.0", "end")
            text.insert("end", json.dumps(result, indent=2))
        except ValueError as error:
            text.delete("1.0", "end")
            text.insert("end", str(error))

    ttk.Button(frame, text="Save option", command=save_option).grid(row=6, column=2)


def detail_controls(frame, db, text, selected_chat):
    def details():
        from insights import inventory

        text.delete("1.0", "end")
        text.insert(
            "end",
            json.dumps(
                dict(plugins=inventory(), usage=report(db, selected_chat())),
                ensure_ascii=False,
                indent=2,
            ),
        )

    ttk.Button(frame, text="Inventory and module usage", command=details).grid(
        row=7, column=0, columnspan=2, sticky="w"
    )

    def hidden():
        module = selected_module.get()
        with db:
            put(db, module + ":hidden", not bool(get(db, module + ":hidden")))

    selected_module = tk.StringVar(value="effort-optimizer")
    ttk.Combobox(
        frame, textvariable=selected_module, values=NAMES, state="readonly"
    ).grid(row=9, column=0)
    ttk.Button(frame, text="Toggle advice visibility", command=hidden).grid(
        row=9, column=1
    )


def handoff_controls(root, frame, db, text, selected_chat):
    def handoff():
        if not selected_chat():
            text.delete("1.0", "end")
            text.insert(
                "end", "Choose a captured chat above before loading its handoff."
            )
            return
        from tools_api import handoff as prepare

        try:
            with db:
                result = prepare(db, dict(session=selected_chat()))
        except ValueError as error:
            text.delete("1.0", "end")
            text.insert("end", str(error))
            return
        text.delete("1.0", "end")
        text.insert("end", result["text"])

    ttk.Button(frame, text="Load handoff", command=handoff).grid(
        row=5, column=0, sticky="w"
    )

    def copy():
        root.clipboard_clear()
        root.clipboard_append(text.get("1.0", "end-1c"))

    ttk.Button(frame, text="Copy text", command=copy).grid(row=5, column=1, sticky="w")


def refresh(root, db, view):
    session, chat_ids = view.session, view.chat_ids
    previous = chat_ids.get(session.get(), '')
    chat_ids.clear()
    chat_ids.update(chat_choices(db))
    view.sessions['values'] = list(chat_ids)
    labels = dict(map(reversed, chat_ids.items()))
    identity = previous or chat_ids.get(session.get(), '')
    session.set(labels.get(identity, ''))
    if not session.get() and len(chat_ids) == 1:
        session.set(next(iter(chat_ids)))
    identity = chat_ids.get(session.get(), '')
    stats = report(db, identity)
    row = db.execute(
        'SELECT observed FROM activity WHERE session=?', (identity,)
    ).fetchone()
    age = f'{int(time.time() - row[0])} seconds' if row else 'unknown'
    scope = identity or 'all captured chats (none selected)'
    tokens = 'unknown (no observed counts)'
    if stats['measured_tokens'] is not None:
        tokens = json.dumps(stats['measured_tokens'])
    view.summary.set(
        f'Usage scope: {scope}\n'
        f'Time since last observed request: {age}; cache expiry unknown\n'
        f'Measured tokens: {tokens}\n'
        f"Attempts without counts: {stats['attempts_without_counts']}; keepwarm disabled"
    )
    enabled = active(db)
    for name, variable in view.switches.items():
        variable.set(int(name in enabled))
    root.after(3000, refresh, root, db, view)


def run_chat_panel(root, frame, db, switches):
    view = SimpleNamespace(
        session=tk.StringVar(),
        summary=tk.StringVar(),
        chat_ids={},
        switches=switches,
    )
    def selected_chat():
        return view.chat_ids.get(view.session.get(), '')
    ttk.Label(frame, text='Captured chat').grid(row=3, column=0, sticky='w')
    view.sessions = ttk.Combobox(
        frame, textvariable=view.session, state='readonly', width=40
    )
    view.sessions.grid(row=3, column=1, columnspan=2, sticky='ew')
    ttk.Label(frame, textvariable=view.summary, justify='left').grid(
        row=4, column=0, columnspan=3, sticky='w', pady=10
    )
    text = tk.Text(frame, height=12, width=75, wrap='word')
    text.grid(row=8, column=0, columnspan=3, sticky='nsew')
    option_controls(frame, db, text)
    detail_controls(frame, db, text, selected_chat)
    handoff_controls(root, frame, db, text, selected_chat)
    refresh(root, db, view)
    try:
        root.mainloop()
    finally:
        db.close()


def main():
    root = tk.Tk()
    root.title('Codex Token Mods')
    ttk.Label(
        root,
        text='Global helpers and options affect all chats. Selected chat: usage and handoff only.',
    ).pack(anchor='w', padx=14, pady=(8, 0))
    frame = ttk.Frame(root, padding=14)
    frame.pack(fill='both', expand=True)
    switches = {}
    db = database(persistent=True)
    def toggle(name):
        with db:
            configure(
                db, dict(action='on' if switches[name].get() else 'off', module=name)
            )
    for index, name in enumerate(NAMES):
        switches[name] = tk.IntVar(value=int(name in active(db)))
        ttk.Checkbutton(
            frame, text=name, variable=switches[name], command=lambda n=name: toggle(n)
        ).grid(row=index // 3, column=index % 3, sticky='w', padx=5)
    run_chat_panel(root, frame, db, switches)


if __name__ == "__main__":
    main()
