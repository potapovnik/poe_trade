import tkinter as tk

from tools.license_issuer_gui import paste_from_clipboard


class FakeRoot:
    def __init__(self, value):
        self.value = value
        self.belled = False

    def clipboard_get(self):
        if isinstance(self.value, Exception):
            raise self.value
        return self.value

    def bell(self):
        self.belled = True


class FakeEntry:
    def __init__(self, value, cursor, selection=None):
        self.value = value
        self.cursor = cursor
        self.selection = selection

    def index(self, position):
        if position == "sel.first" and self.selection:
            return self.selection[0]
        if position == "sel.last" and self.selection:
            return self.selection[1]
        if position == tk.INSERT:
            return self.cursor
        raise tk.TclError("no selection")

    def delete(self, start, end):
        self.value = self.value[:start] + self.value[end:]

    def insert(self, position, text):
        self.value = self.value[:position] + text + self.value[position:]


def test_paste_replaces_selected_text_and_trims_whitespace():
    root = FakeRoot(" \n001122AABBCCDDEEFF001122 \n")
    entry = FakeEntry("old ID", 0, selection=(0, 6))

    assert paste_from_clipboard(root, entry) == "break"
    assert entry.value == "001122AABBCCDDEEFF001122"


def test_paste_inserts_at_cursor_when_no_text_is_selected():
    root = FakeRoot("XYZ")
    entry = FakeEntry("AB", 1)

    paste_from_clipboard(root, entry)

    assert entry.value == "AXYZB"


def test_paste_with_empty_clipboard_bells_without_changing_text():
    root = FakeRoot(tk.TclError("clipboard empty"))
    entry = FakeEntry("AB", 1)

    assert paste_from_clipboard(root, entry) == "break"
    assert root.belled
    assert entry.value == "AB"
