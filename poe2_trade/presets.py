import json
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import time
import re
import pyautogui
import pydirectinput
import pyperclip
import keyring
from pathlib import Path

from .data_api import TradeData, DataAPIError
from .dictionary import league_names, item_groups, category_options, stat_entries
from .api import TradeAPI, TradeAPIError
from .query_builder import build_query
from .config import SERVICE, USERNAME
from .common import find_hideout_token

class PresetsMixin:

    def _load_presets(self):
        try:
            data=json.loads(self.presets_path.read_text(encoding="utf-8"))
            if isinstance(data,dict):
                self.presets={str(k):v for k,v in data.items() if isinstance(v,dict)}
        except (OSError,ValueError,TypeError):
            self.presets={}

    def _write_presets(self):
        self.presets_path.parent.mkdir(parents=True,exist_ok=True)
        self.presets_path.write_text(
            json.dumps(self.presets,ensure_ascii=False,indent=2),encoding="utf-8"
        )

    def _refresh_preset_list(self,select_name=None):
        if not hasattr(self,"preset_list"):
            return
        self.preset_list.delete(0,"end")
        names=list(self.presets)
        for name in names:
            self.preset_list.insert("end",name)
        if select_name in names:
            index=names.index(select_name)
            self.preset_list.selection_set(index)
            self.preset_list.activate(index)

    def save_preset(self):
        name=self.preset_name.get().strip()
        if not name:
            messagebox.showwarning("Пресет","Название не может быть пустым.")
            return
        if name in self.presets and not messagebox.askyesno(
            "Перезаписать пресет",f"Пресет «{name}» уже существует. Перезаписать его?"
        ):
            return
        self._save_item_name_value()
        state=self._state()
        state["league"]=self.league.get().strip()
        self.presets[name]=state
        try:
            self._write_presets()
        except OSError as ex:
            messagebox.showerror("Пресеты",f"Не удалось сохранить файл пресетов: {ex}")
            return
        self._refresh_preset_list(name)
        self.preset_name.set("")
        self.status_label.configure(text=f"Пресет «{name}» сохранён.")

    def apply_selected_preset(self):
        selection=self.preset_list.curselection()
        if not selection:
            messagebox.showinfo("Пресеты","Сначала выберите пресет в списке.")
            return
        name=self.preset_list.get(selection[0])
        state=self.presets.get(name,{})
        self.league.set(state.get("league","Forbidden Rites"))
        self.item_name.set(state.get("item_name",""))
        self.item_type.set(state.get("item_type",""))
        self.rarity.set(state.get("rarity",""))
        self.status.set(state.get("status","any"))
        self.purchase_mode.set(state.get("purchase_mode","securable"))
        self.sort.set(state.get("sort","asc"))
        self.ilvl_min.set(state.get("ilvl_min",""))
        self.ilvl_max.set(state.get("ilvl_max",""))
        self.quality_min.set(state.get("quality_min",""))
        self.quality_max.set(state.get("quality_max",""))
        self.price_min.set(state.get("price_min",""))
        self.price_max.set(state.get("price_max",""))
        self.price_currency.set(state.get("price_currency","exalted"))
        category_code=state.get("category","")
        category_label=next((f"{label} — {code}" for label,code in self.categories
                             if code==category_code),"")
        self.category.set(category_label)
        self.selected_category=category_code
        self._category_selected()
        self.item_type.set(state.get("item_type",""))
        for child in self.stat_list.winfo_children():
            child.destroy()
        self.stat_rows=[]
        for stat in state.get("stats",[]):
            sid=stat.get("id")
            found=next((entry for entry in self.stats_catalog if entry[1]==sid),None)
            if not found:
                continue
            txt,stat_id,cat=found
            row=ttk.Frame(self.stat_list); row.pack(fill="x",pady=2)
            group=tk.StringVar(value=stat.get("group","and"))
            low=tk.StringVar(value=stat.get("min",""))
            high=tk.StringVar(value=stat.get("max",""))
            ttk.Label(row,text=txt,width=58).pack(side="left")
            ttk.Combobox(row,textvariable=group,values=["and","or","not"],
                         state="readonly",width=7).pack(side="left",padx=3)
            ttk.Label(row,text="от").pack(side="left")
            ttk.Entry(row,textvariable=low,width=8).pack(side="left",padx=2)
            ttk.Label(row,text="до").pack(side="left")
            ttk.Entry(row,textvariable=high,width=8).pack(side="left",padx=2)
            data={"id":stat_id,"text":txt,"group_var":group,"min_var":low,"max_var":high}
            self.stat_rows.append(data)
            ttk.Button(row,text="Удалить",command=lambda r=row,d=data:self._remove_stat(r,d)).pack(side="left",padx=6)
        self._refresh_item_name_suggestions(self.item_name.get())
        # Keep the stash scanner target synchronized with the selected search preset.
        self.scan_name.set(self.item_name.get().strip())
        self.status_label.configure(text=f"Пресет «{name}» применён. Нажмите «Найти предметы».")

    def delete_selected_preset(self):
        selection=self.preset_list.curselection()
        if not selection:
            messagebox.showinfo("Пресеты","Сначала выберите пресет в списке.")
            return
        name=self.preset_list.get(selection[0])
        if not messagebox.askyesno("Удалить пресет",f"Удалить пресет «{name}»?"):
            return
        self.presets.pop(name,None)
        try:
            self._write_presets()
        except OSError as ex:
            messagebox.showerror("Пресеты",f"Не удалось обновить файл пресетов: {ex}")
            return
        self._refresh_preset_list()
        self.status_label.configure(text=f"Пресет «{name}» удалён.")
