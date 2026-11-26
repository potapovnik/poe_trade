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

class DictionariesMixin:

    def refresh_dictionaries(self):
        self.status_label.configure(text="Загружаются лиги, предметы и модификаторы…")
        threading.Thread(target=self._dictionary_worker,daemon=True).start()

    def _dictionary_worker(self):
        try:
            data=TradeData(self.session.get()).load_all()
            leagues=league_names(data["leagues"])
            groups=item_groups(data["items"])
            cats=category_options(data["filters"])
            stats=stat_entries(data["stats"])
            self.after(0,self._dictionaries_ready,leagues,groups,cats,stats)
        except Exception as ex:
            self.after(0,self._dictionary_error,str(ex))

    def _dictionaries_ready(self,leagues,groups,cats,stats):
        if leagues:
            self.league_box["values"]=[""]+leagues
            self.league_box._all_values=[""]+leagues
            if self.league.get() not in leagues:
                self.league.set("")
        self.item_groups=groups
        self._refresh_item_name_suggestions(self.item_name.get())
        self.categories=cats
        self.stats_catalog=stats
        self.category_box["values"]=[""]+[f"{label} — {code}" for label,code in cats]
        self.category_box._all_values=list(self.category_box["values"])
        self.category.set("")
        self.selected_category=""
        self._filter_stat_choices()
        self.status_label.configure(
            text=f"Справочники загружены: {len(cats)} категорий, "
                 f"{sum(len(entries) for _,entries in groups)} баз, "
                 f"{len(stats)} модификаторов."
        )

    def _dictionary_error(self,msg):
        self.status_label.configure(text="Не удалось загрузить справочники")
        messagebox.showerror("Справочники",msg)

    def _category_selected(self,_=None):
        value=self.category.get()
        code=""
        if value:
            exact=next((code for label,code in self.categories
                        if value == f"{label} — {code}" or value.casefold() == label.casefold()
                        or value.casefold() == code.casefold()),"")
            code=exact
        self.selected_category=code
        # Base items are narrowed by matching the selected category taxonomy against
        # item group labels and common singular/plural/category fragments.
        if not code:
            bases=[base for _label,entries in self.item_groups for _text,base in entries]
        else:
            tail=code.split(".")[-1].replace("_"," ").casefold()
            candidates=[tail,tail.rstrip("s"),tail+"s"]
            bases=[]
            for group_label,entries in self.item_groups:
                gl=group_label.casefold()
                if any(c and (c in gl or gl in c) for c in candidates):
                    bases.extend(base for _text,base in entries)
            if not bases:
                # Do not invent a category mapping; allow typing a base name if the
                # upstream item and filter taxonomies use different labels.
                bases=[]
        self.type_box["values"]=[""]+list(dict.fromkeys(bases))
        self.type_box._all_values=list(self.type_box["values"])
        self.item_type.set("")

    def _filter_stat_choices(self):
        needle=self.stat_search.get().casefold()
        matches=[f"{txt}  [{cat}]" for txt,sid,cat in self.stats_catalog if needle in txt.casefold() or needle in cat.casefold()]
        self.stat_box["values"]=matches[:500]
        if matches and not self.stat_choice.get(): self.stat_choice.set(matches[0])

    def add_stat(self):
        chosen=self.stat_choice.get()
        if not chosen: return
        found=next(((t,i,c) for t,i,c in self.stats_catalog if chosen.startswith(t+"  [")),None)
        if not found: return
        txt,sid,cat=found
        row=ttk.Frame(self.stat_list); row.pack(fill="x",pady=2)
        group=tk.StringVar(value="and"); low=tk.StringVar(); high=tk.StringVar()
        ttk.Label(row,text=txt,width=58).pack(side="left")
        ttk.Combobox(row,textvariable=group,values=["and","or","not"],state="readonly",width=7).pack(side="left",padx=3)
        ttk.Label(row,text="от").pack(side="left"); ttk.Entry(row,textvariable=low,width=8).pack(side="left",padx=2)
        ttk.Label(row,text="до").pack(side="left"); ttk.Entry(row,textvariable=high,width=8).pack(side="left",padx=2)
        data={"id":sid,"text":txt,"group_var":group,"min_var":low,"max_var":high}
        self.stat_rows.append(data)
        ttk.Button(row,text="Удалить",command=lambda:self._remove_stat(row,data)).pack(side="left",padx=6)
        self.stat_choice.set("")

    def _remove_stat(self,frame,data):
        frame.destroy()
        if data in self.stat_rows: self.stat_rows.remove(data)

    def _known_item_types(self):
        mapping={}
        for _group, entries in getattr(self,"item_groups",[]):
            for label, base in entries:
                if label:
                    mapping[label.casefold()] = base
                if base:
                    mapping[base.casefold()] = base
        return mapping
