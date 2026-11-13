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

class LayoutMixin:

    def _style(self):
        s = ttk.Style(self)
        try: s.theme_use("clam")
        except tk.TclError: pass
        # Dark glass-inspired palette. Tk/ttk widgets remain opaque; the JPEG
        # wallpaper is visible around the panels and through layout gaps.
        bg = "#171c24"
        panel = "#202833"
        field = "#293441"
        fg = "#e7edf5"
        muted = "#aeb9c7"
        accent = "#d5a45e"
        self.configure(bg="#11151b")
        s.configure(".", font=("Segoe UI", 9))
        s.configure("TFrame", background=bg)
        s.configure("TLabel", background=bg, foreground=fg)
        s.configure("TLabelframe", background=panel, bordercolor="#536171", relief="solid")
        s.configure("TLabelframe.Label", background=panel, foreground="#e0b36b",
                    font=("Segoe UI", 9, "bold"))
        s.configure("TEntry", fieldbackground=field, foreground=fg,
                    insertcolor="white", bordercolor="#555d66", lightcolor="#555d66",
                    darkcolor="#111315")
        s.configure("TCombobox", fieldbackground=field, background=field,
                    foreground="#ffffff", arrowcolor=fg, insertcolor="#ffffff",
                    selectbackground=field, selectforeground="#ffffff",
                    bordercolor="#555d66", lightcolor="#555d66", darkcolor="#111315")
        # Keep typed/selected values white on the same dark field background
        # in editable, readonly, focused and disabled states.
        s.map("TCombobox",
              fieldbackground=[("readonly", field), ("focus", field), ("!disabled", field)],
              foreground=[("readonly", "#ffffff"), ("!disabled", "#ffffff"),
                          ("disabled", "#ffffff")],
              selectbackground=[("!disabled", field)],
              selectforeground=[("!disabled", "#ffffff")])
        # Flat, compact buttons with distinct normal / focus / hover / pressed states.
        s.configure("TButton", background="#303b49", foreground=fg,
                    bordercolor="#59616a", padding=(11, 6), relief="flat",
                    focusthickness=2, focuscolor=accent)
        s.map("TButton",
              background=[("disabled", "#292d32"), ("pressed", accent),
                          ("active", "#4a535d"), ("focus", "#414951")],
              foreground=[("disabled", "#777777"), ("!disabled", fg)],
              bordercolor=[("focus", accent), ("active", "#7b858f")],
              relief=[("pressed", "sunken"), ("!pressed", "flat")])
        s.configure("Action.TButton", background="#303b49", foreground="#ffffff",
                    padding=(13, 7), bordercolor="#59616a", relief="flat",
                    focusthickness=2, focuscolor=accent)
        s.map("Action.TButton",
              background=[("disabled", "#292d32"), ("pressed", accent),
                          ("active", "#4a535d"), ("focus", "#414951")],
              foreground=[("disabled", "#777777"), ("!disabled", "#ffffff")],
              bordercolor=[("focus", accent), ("active", "#7b858f")])
        s.configure("TCheckbutton", background=bg, foreground=fg)
        s.configure("Treeview", rowheight=27, background="#1b232d",
                    fieldbackground="#1b232d", foreground=fg,
                    bordercolor="#536171")
        s.map("Treeview", background=[("selected", "#76552d")],
              foreground=[("selected", "#ffffff")])
        s.configure("Treeview.Heading", background="#2a3542", foreground="#e3b36b",
                    font=("Segoe UI", 9, "bold"), relief="flat")
        s.map("Treeview.Heading", background=[("active", "#414951")])
        s.configure("TScrollbar", background="#303b49", troughcolor="#171d25",
                    bordercolor="#1b1e22", arrowcolor=fg)

    def _build(self):
        top = ttk.Frame(self, padding=(8, 3)); top.pack(fill="x")
        ttk.Label(top, text="Лига").grid(row=0,column=0,sticky="w")
        self.league = tk.StringVar(value="Forbidden Rites")
        self.league_box = ttk.Combobox(top,textvariable=self.league,width=28,state="normal")
        self.league_box.grid(row=1,column=0,padx=(0,12),sticky="ew")
        self._enable_autocomplete(self.league_box, self.league, lambda: self.league_box["values"])
        ttk.Label(top,text="POESESSID (необязательно)").grid(row=0,column=1,sticky="w")
        self.session = tk.StringVar()
        self.session_entry = ttk.Entry(top,textvariable=self.session,show="*",width=42)
        self.session_entry.grid(row=1,column=1,padx=5,sticky="ew")
        self.reveal = tk.BooleanVar()
        ttk.Checkbutton(top,text="Показать",variable=self.reveal,command=lambda:self.session_entry.configure(show="" if self.reveal.get() else "*")).grid(row=1,column=2)
        # Tk's default paste binding can be inconsistent on some Windows layouts.
        # Handle Ctrl+V explicitly and also support Shift+Insert / virtual Paste.
        for sequence in ("<Control-v>", "<Control-V>", "<Control-Key-v>", "<Control-Key-V>", "<Shift-Insert>", "<<Paste>>"):
            self.session_entry.bind(sequence, self._paste_session_hotkey)
        ttk.Button(top,text="Сохранить",command=self.save_session).grid(row=1,column=3,padx=3)
        ttk.Button(top,text="Обновить справочники",command=self.refresh_dictionaries).grid(row=1,column=4,padx=5)
        top.columnconfigure(1,weight=1)

        item = ttk.LabelFrame(self,text="Предмет",padding=6); item.pack(fill="x",padx=8,pady=2)
        self.item_name=tk.StringVar(); self.category=tk.StringVar(); self.item_type=tk.StringVar(); self.rarity=tk.StringVar(value=""); self.selected_category=""
        ttk.Label(item,text="Название предмета (уникальный или обычный)").grid(row=0,column=0,sticky="w",padx=4)
        self.item_name_box=ttk.Combobox(item,textvariable=self.item_name,state="normal",width=35)
        self.item_name_box.grid(row=1,column=0,sticky="ew",padx=4)
        self.item_name_box.bind("<KeyRelease>",self._item_name_keyrelease,add="+")
        self.item_name_box.bind("<FocusOut>",lambda _e:self._save_item_name_value(),add="+")
        self.item_name_box.bind("<Return>",lambda _e:self._save_item_name_value(),add="+")
        self._refresh_item_name_suggestions("")
        ttk.Label(item,text="Категория").grid(row=0,column=2,sticky="w",padx=4)
        self.category_box=ttk.Combobox(item,textvariable=self.category,state="normal",width=35)
        self.category_box.grid(row=1,column=2,sticky="ew",padx=4)
        self.category_box.bind("<<ComboboxSelected>>",self._category_selected)
        self.category_box.bind("<FocusOut>",self._category_selected,add="+")
        self._enable_autocomplete(self.category_box,self.category,lambda:self.category_box["values"])
        ttk.Label(item,text="База / тип предмета").grid(row=0,column=3,sticky="w",padx=4)
        self.type_box=ttk.Combobox(item,textvariable=self.item_type,state="normal",width=35)
        self.type_box.grid(row=1,column=3,sticky="ew",padx=4)
        self._enable_autocomplete(self.type_box,self.item_type,lambda:self.type_box["values"])
        ttk.Label(item,text="Редкость").grid(row=0,column=4,sticky="w",padx=4)
        self.rarity_box=ttk.Combobox(item,textvariable=self.rarity,state="normal",values=["","normal","magic","rare","unique","uniquefoil","nonunique"],width=15)
        self.rarity_box.grid(row=1,column=4,sticky="ew",padx=4)
        self._enable_autocomplete(self.rarity_box,self.rarity,lambda:self.rarity_box["values"])
        for c in range(5): item.columnconfigure(c,weight=1)

        filters=ttk.LabelFrame(self,text="Дополнительные фильтры",padding=6); filters.pack(fill="x",padx=8,pady=2)
        self.status=tk.StringVar(value="any"); self.purchase_mode=tk.StringVar(value="securable"); self.sort=tk.StringVar(value="asc")
        self.ilvl_min=tk.StringVar(); self.ilvl_max=tk.StringVar()
        self.price_min=tk.StringVar(); self.price_max=tk.StringVar(); self.price_currency=tk.StringVar(value="exalted")
        self.quality_min=tk.StringVar(); self.quality_max=tk.StringVar()
        self._combo(filters,"Продавец",self.status,["any","online","onlineleague"],0,0)
        self._combo(filters,"Способ выкупа",self.purchase_mode,["securable","available","any"],0,7)
        self._combo(filters,"Сортировка",self.sort,["asc","desc"],0,1)
        self._field(filters,"iLvl от",self.ilvl_min,0,2); self._field(filters,"iLvl до",self.ilvl_max,0,3)
        self._field(filters,"Цена от",self.price_min,0,4); self._field(filters,"Цена до",self.price_max,0,5)
        self._combo(filters,"Валюта цены",self.price_currency,["exalted","divine","chaos","regal","annul"],0,6)
        self._field(filters,"Качество от",self.quality_min,2,0); self._field(filters,"Качество до",self.quality_max,2,1)

        mods=ttk.LabelFrame(self,text="Модификаторы (логические группы AND / OR / NOT)",padding=5)
        mods.pack(fill="x",expand=False,padx=8,pady=2)
        searchbar=ttk.Frame(mods); searchbar.pack(fill="x")
        self.stat_search=tk.StringVar()
        ttk.Label(searchbar,text="Найти модификатор").pack(side="left")
        e=ttk.Entry(searchbar,textvariable=self.stat_search,width=48); e.pack(side="left",padx=6)
        e.bind("<KeyRelease>",lambda _ : self._filter_stat_choices())
        self.stat_choice=tk.StringVar()
        self.stat_box=ttk.Combobox(searchbar,textvariable=self.stat_choice,width=75,state="readonly")
        self.stat_box.pack(side="left",padx=6,fill="x",expand=True)
        ttk.Button(searchbar,text="Добавить",command=self.add_stat).pack(side="left")
        self.stat_list=ttk.Frame(mods); self.stat_list.pack(fill="x",pady=(8,0))
        self.stat_hint=ttk.Label(mods,text="Справочники загружаются с сайта. Выберите категорию, найдите модификатор и добавьте его в нужную группу.")
        self.stat_hint.pack(anchor="w",pady=4)

        # Shared action row: search centered over the results table, scanner controls to its right.
        actions = ttk.Frame(self, padding=(8, 3))
        actions.pack(fill="x")
        actions.columnconfigure(0, weight=1)
        actions.columnconfigure(1, weight=0)

        left_actions = ttk.Frame(actions)
        left_actions.grid(row=0, column=0, sticky="ew")
        left_actions.columnconfigure(0, weight=1)
        search_center = ttk.Frame(left_actions)
        search_center.grid(row=0, column=0)
        self.search_btn=ttk.Button(search_center,text="Найти предметы",style="Action.TButton",command=self.search)
        self.search_btn.pack()
        self.status_label=ttk.Label(left_actions,text="Загрузка справочников…")
        self.status_label.grid(row=1,column=0,pady=(5,0))

        self.scan_name = tk.StringVar()
        self.scan_price = tk.StringVar(value="10")
        self.scan_currency = tk.StringVar(value="chaos")
        self.scan_x = tk.StringVar(value="413")
        self.scan_y = tk.StringVar(value="296")
        self.scan_step_x = tk.StringVar(value="71")
        self.scan_step_y = tk.StringVar(value="71")
        self.scan_running = False
        self.scan_thread = None
        self.auto_mode = tk.BooleanVar(value=False)

        # Scanner controls are aligned horizontally with the main search button.
        self._build_scan_panel(actions)

        panes=ttk.Panedwindow(self,orient="horizontal"); panes.pack(fill="both",expand=True,padx=8,pady=(0,5))
        left=ttk.LabelFrame(panes,text="Найденные лоты",padding=5,labelanchor="n")
        right=ttk.LabelFrame(panes,text="Продавцы",padding=5,labelanchor="n")
        preset_panel=ttk.LabelFrame(panes,text="Пресеты поиска",padding=8,labelanchor="n")
        # Narrow the first (found listings) table by about 15%; give that space
        # to the seller table while keeping the presets panel unchanged.
        panes.add(left,weight=17); panes.add(right,weight=19); panes.add(preset_panel,weight=8)
        self._build_presets_panel(preset_panel)
        # Results table with vertical and horizontal scrollbars.
        result_wrap=ttk.Frame(left); result_wrap.pack(fill="both",expand=True)
        self.results=ttk.Treeview(result_wrap,columns=("item","ilvl","price","seller"),show="headings")
        for c,t,w in [("item","Предмет",350),("ilvl","iLvl",55),("price","Цена",130),("seller","Продавец",190)]:
            self.results.heading(c,text=t); self.results.column(c,width=w,stretch=False)
        result_v=ttk.Scrollbar(result_wrap,orient="vertical",command=self.results.yview)
        result_h=ttk.Scrollbar(result_wrap,orient="horizontal",command=self.results.xview)
        self.results.configure(yscrollcommand=result_v.set,xscrollcommand=result_h.set)
        self.results.grid(row=0,column=0,sticky="nsew")
        result_v.grid(row=0,column=1,sticky="ns")
        result_h.grid(row=1,column=0,sticky="ew")
        result_wrap.rowconfigure(0,weight=1); result_wrap.columnconfigure(0,weight=1)
        # Treeview does not draw column gridlines itself, so add solid divider
        # strips at the column boundaries.
        self.result_dividers = []
        for xpos in (350, 405, 535):
            divider = tk.Frame(result_wrap, bg="#68727c", width=1, bd=0)
            divider.place(x=xpos, y=0, relheight=1)
            self.result_dividers.append(divider)

        # Seller list: one dedicated Travel to Hideout button per seller.
        seller_wrap=ttk.Frame(right); seller_wrap.pack(fill="both",expand=True)
        self.seller_canvas=tk.Canvas(seller_wrap,highlightthickness=0)
        seller_v=ttk.Scrollbar(seller_wrap,orient="vertical",command=self.seller_canvas.yview)
        self.seller_canvas.configure(yscrollcommand=seller_v.set)
        self.seller_canvas.pack(side="left",fill="both",expand=True)
        seller_v.pack(side="right",fill="y")
        self.seller_rows=ttk.Frame(self.seller_canvas)
        self.seller_window=self.seller_canvas.create_window((0,0),window=self.seller_rows,anchor="nw")
        self.seller_rows.bind("<Configure>",lambda _ : self.seller_canvas.configure(scrollregion=self.seller_canvas.bbox("all")))
        self.seller_canvas.bind("<Configure>",lambda e:self.seller_canvas.itemconfigure(self.seller_window,width=e.width))
        self.seller_tokens={}

    def _build_scan_panel(self, parent):
        scan = ttk.LabelFrame(parent, text="Сканирование вкладки игры (12 × 12)", padding=(6, 4))
        scan.grid(row=0, column=1, rowspan=2, sticky="nw", padx=(12, 0), pady=1)
        fields = [
            ("Название содержит", self.scan_name, 22),
            ("Макс. цена", self.scan_price, 7),
            ("Валюта", self.scan_currency, 9),
        ]
        for col, (label, var, width) in enumerate(fields):
            cell = ttk.Frame(scan)
            cell.grid(row=0, column=col, padx=2, sticky="ew")
            ttk.Label(cell, text=label).pack(anchor="w")
            ttk.Entry(cell, textvariable=var, width=width).pack(anchor="w", fill="x")
        self.scan_progress = ttk.Label(scan, text="Автоматический обход выключен",
                                       wraplength=240, justify="left")
        self.scan_progress.grid(row=1, column=0, columnspan=2, sticky="w", padx=2, pady=(4, 0))
        ttk.Checkbutton(scan, text="Автоматически", variable=self.auto_mode).grid(
            row=1, column=2, sticky="e", padx=4, pady=(4, 0)
        )
        ttk.Label(scan, text="F10 — аварийная остановка").grid(
            row=2, column=0, columnspan=3, sticky="w", padx=2, pady=(3, 0)
        )

    def _build_presets_panel(self,parent):
        # Top row: create button on the left, preset name entry on the right.
        top_row = ttk.Frame(parent)
        top_row.pack(fill="x", pady=(0, 8))
        self.preset_name = tk.StringVar()
        ttk.Button(top_row, text="Создать", style="Action.TButton",
                   command=self.save_preset).pack(side="left")
        ttk.Entry(top_row, textvariable=self.preset_name).pack(
            side="left", fill="x", expand=True, padx=(8, 0)
        )

        ttk.Label(parent,text="Сохранённые пресеты").pack(anchor="w",pady=(0,5))
        wrap=ttk.Frame(parent)
        wrap.pack(fill="both",expand=True)
        self.preset_list=tk.Listbox(
            wrap,background="#1b232d",foreground="#dedede",
            selectbackground="#795b35",selectforeground="#ffffff",
            highlightthickness=1,highlightbackground="#454b52",
            relief="flat",font=("Segoe UI",9),activestyle="none"
        )
        scroll=ttk.Scrollbar(wrap,orient="vertical",command=self.preset_list.yview)
        self.preset_list.configure(yscrollcommand=scroll.set)
        self.preset_list.pack(side="left",fill="both",expand=True)
        scroll.pack(side="right",fill="y")
        self.preset_list.bind("<Double-Button-1>",lambda _e:self.apply_selected_preset())

        # Bottom row: choose on the left, delete on the right.
        bottom_row = ttk.Frame(parent)
        bottom_row.pack(fill="x",pady=(8,0))
        ttk.Button(bottom_row,text="Выбрать",style="Action.TButton",
                   command=self.apply_selected_preset).pack(
                       side="left",fill="x",expand=True,padx=(0,4)
                   )
        ttk.Button(bottom_row,text="Удалить",
                   command=self.delete_selected_preset).pack(
                       side="left",fill="x",expand=True,padx=(4,0)
                   )
        self._refresh_preset_list()

    def _field(self,parent,label,var,row,col):
        f=ttk.Frame(parent); f.grid(row=row,column=col,sticky="ew",padx=4,pady=2)
        ttk.Label(f,text=label).pack(anchor="w"); ttk.Entry(f,textvariable=var).pack(fill="x")

    def _combo(self,parent,label,var,values,row,col):
        f=ttk.Frame(parent); f.grid(row=row,column=col,sticky="ew",padx=4,pady=2)
        ttk.Label(f,text=label).pack(anchor="w")
        combo=ttk.Combobox(f,textvariable=var,values=values,state="normal")
        combo.pack(fill="x")
        self._enable_autocomplete(combo,var,lambda:combo["values"])
