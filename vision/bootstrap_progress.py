"""First installation happens before the desktop Qt environment exists."""
from queue import SimpleQueue
from threading import Thread

events = SimpleQueue()


def step(message):
    events.put(message)


def install(setup):
    try:
        import tkinter as tk
        from tkinter import ttk
        from vision import windows_icon
        windows_icon.identify()
        window = tk.Tk()
        try:
            window.iconbitmap(str(windows_icon.ICON))
        except tk.TclError:
            pass
    except Exception:
        # Some minimal Python distributions omit Tcl/Tk.
        return setup()
    window.title("JARVIS  /  Desktop setup")
    window.configure(bg="#101425", padx=28, pady=24)
    window.protocol("WM_DELETE_WINDOW", window.iconify)
    tk.Label(window, text="Preparing JARVIS", font=("Segoe UI", 18, "bold"),
             bg="#101425", fg="#eff3ff").pack(anchor="w")
    label = tk.Label(window, text="Checking Python…", font=("Segoe UI", 11),
                     bg="#101425", fg="#b9c9ef", wraplength=400, justify="left")
    label.pack(anchor="w", pady=12)
    bar = ttk.Progressbar(window, length=400, mode="indeterminate")
    bar.pack()
    bar.start()
    errors = []

    def work():
        try:
            setup()
        except BaseException as exc:
            errors.append(exc)

    thread = Thread(target=work)
    thread.start()

    def poll():
        while not events.empty():
            label.configure(text=events.get())
        if thread.is_alive():
            window.after(100,poll)
        elif errors:
            bar.stop()
            label.configure(text=label.cget("text") + "\nSetup stopped. Check your connection and disk space, then run Start-JARVIS.cmd again.", fg="#ffc680")
            window.protocol("WM_DELETE_WINDOW", window.destroy)
            ttk.Button(window,text="Close",command=window.destroy).pack(pady=10)
            window.deiconify()
        else:
            window.destroy()
    window.after(100,poll)
    window.mainloop()
    thread.join()
    if errors:
        raise errors[0]
