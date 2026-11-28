#!/usr/bin/env python3
"""Small graphical interface for issuing device-bound licenses."""
import tkinter as tk
from tkinter import messagebox, ttk

if __package__:
    from .issue_license import DEFAULT_PRIVATE_KEY, generate_license
else:
    from issue_license import DEFAULT_PRIVATE_KEY, generate_license


def paste_from_clipboard(root, entry):
    try:
        text = root.clipboard_get()
    except tk.TclError:
        root.bell()
        return "break"
    try:
        start = entry.index("sel.first")
        end = entry.index("sel.last")
    except tk.TclError:
        start = entry.index(tk.INSERT)
        end = start
    entry.delete(start, end)
    entry.insert(start, text.strip())
    return "break"


def main():
    root = tk.Tk()
    root.title("Выдача лицензии PoE Trade")
    root.resizable(False, False)

    frame = ttk.Frame(root, padding=18)
    frame.grid(sticky="nsew")
    frame.columnconfigure(0, weight=1)

    ttk.Label(frame, text="ID устройства").grid(row=0, column=0, sticky="w")
    device_id = tk.StringVar()
    id_entry = ttk.Entry(frame, textvariable=device_id, width=42)
    id_entry.grid(row=1, column=0, sticky="ew", pady=(5, 12))

    result = tk.StringVar()

    def generate():
        try:
            blob = generate_license(device_id.get(), DEFAULT_PRIVATE_KEY, days=365)
        except (OSError, TypeError, ValueError) as exc:
            result.set("")
            messagebox.showerror("Не удалось создать ключ", str(exc), parent=root)
            return
        result.set(blob)
        copy_button.state(["!disabled"])

    def copy():
        blob = result.get()
        if not blob:
            return
        root.clipboard_clear()
        root.clipboard_append(blob)
        root.update()
        messagebox.showinfo("Ключ скопирован", "Лицензионный ключ скопирован в буфер обмена.", parent=root)

    ttk.Button(frame, text="Сгенерировать", command=generate).grid(
        row=2, column=0, sticky="ew", pady=(0, 12)
    )
    ttk.Label(frame, text="Лицензионный ключ").grid(row=3, column=0, sticky="w")
    result_entry = ttk.Entry(frame, textvariable=result, width=64, state="readonly")
    result_entry.grid(row=4, column=0, sticky="ew", pady=(5, 8))
    copy_button = ttk.Button(frame, text="Копировать", command=copy, state="disabled")
    copy_button.grid(row=5, column=0, sticky="ew")

    def paste(_event=None):
        return paste_from_clipboard(root, id_entry)

    def show_context_menu(event):
        id_entry.focus_set()
        context_menu.tk_popup(event.x_root, event.y_root)
        return "break"

    context_menu = tk.Menu(root, tearoff=False)
    context_menu.add_command(label="Вставить", command=paste)
    id_entry.bind("<Control-v>", paste)
    id_entry.bind("<Control-V>", paste)
    id_entry.bind("<Shift-Insert>", paste)
    id_entry.bind("<Button-3>", show_context_menu)

    ttk.Label(frame, text="Новый ключ действителен 365 дней.").grid(
        row=6, column=0, sticky="w", pady=(10, 0)
    )
    id_entry.focus_set()
    root.bind("<Return>", lambda _event: generate())
    root.mainloop()


if __name__ == "__main__":
    main()
