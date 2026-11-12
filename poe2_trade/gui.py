import json
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import keyring
from pathlib import Path

from .data_api import TradeData, DataAPIError
from .dictionary import league_names, item_groups, category_options, stat_entries
from .api import TradeAPI, TradeAPIError
from .query_builder import build_query
from .config import SERVICE, USERNAME



def find_hideout_token(value):
    """Find hideout_token anywhere in a listing/fetch record."""
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "hideout_token" and isinstance(child, str) and child.strip():
                return child.strip()
        for child in value.values():
            found = find_hideout_token(child)
            if found:
                return found
    elif isinstance(value, list):
        for child in value:
            found = find_hideout_token(child)
            if found:
                return found
    return ""

class TradeApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PoE2 Trade Search")
        self.geometry("1900x950")
        self.minsize(1550, 800)
        self.configure(bg="#f3f4f6")
        self.categories = []
        self.item_groups = []
        self.stats_catalog = []
        self.stat_rows = []
        self.item_name_history = []
        self.item_name_history_path = Path.home() / ".poe2_trade_client" / "item_name_history.json"
        self.presets_path = Path.home() / ".poe2_trade_client" / "presets.json"
        self.presets = {}
        self._load_item_name_history()
        self._load_presets()
        self._style()
        self._build()
        self._restore_session()
        self.after(300, self.refresh_dictionaries)

    def _style(self):
        s = ttk.Style(self)
        try: s.theme_use("clam")
        except tk.TclError: pass
        bg = "#17191c"
        panel = "#22262b"
        field = "#30353b"
        fg = "#dedede"
        muted = "#aeb4bb"
        accent = "#c58a3a"
        self.configure(bg=bg)
        s.configure(".", font=("Segoe UI", 9))
        s.configure("TFrame", background=bg)
        s.configure("TLabel", background=bg, foreground=fg)
        s.configure("TLabelframe", background=panel, bordercolor="#454b52", relief="solid")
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
        s.configure("TButton", background="#353b42", foreground=fg,
                    bordercolor="#59616a", padding=(11, 6), relief="flat",
                    focusthickness=2, focuscolor=accent)
        s.map("TButton",
              background=[("disabled", "#292d32"), ("pressed", accent),
                          ("active", "#4a535d"), ("focus", "#414951")],
              foreground=[("disabled", "#777777"), ("!disabled", fg)],
              bordercolor=[("focus", accent), ("active", "#7b858f")],
              relief=[("pressed", "sunken"), ("!pressed", "flat")])
        s.configure("Action.TButton", background="#353b42", foreground="#ffffff",
                    padding=(13, 7), bordercolor="#59616a", relief="flat",
                    focusthickness=2, focuscolor=accent)
        s.map("Action.TButton",
              background=[("disabled", "#292d32"), ("pressed", accent),
                          ("active", "#4a535d"), ("focus", "#414951")],
              foreground=[("disabled", "#777777"), ("!disabled", "#ffffff")],
              bordercolor=[("focus", accent), ("active", "#7b858f")])
        s.configure("TCheckbutton", background=bg, foreground=fg)
        s.configure("Treeview", rowheight=27, background="#202429",
                    fieldbackground="#202429", foreground=fg,
                    bordercolor="#454b52")
        s.map("Treeview", background=[("selected", "#76552d")],
              foreground=[("selected", "#ffffff")])
        s.configure("Treeview.Heading", background="#30363d", foreground="#e3b36b",
                    font=("Segoe UI", 9, "bold"), relief="flat")
        s.map("Treeview.Heading", background=[("active", "#414951")])
        s.configure("TScrollbar", background="#343a41", troughcolor="#1b1e22",
                    bordercolor="#1b1e22", arrowcolor=fg)
    def _build(self):
        top = ttk.Frame(self, padding=10); top.pack(fill="x")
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
        ttk.Button(top,text="Вставить",command=self.paste_session).grid(row=1,column=3,padx=3)
        ttk.Button(top,text="Сохранить",command=self.save_session).grid(row=1,column=4,padx=3)
        ttk.Button(top,text="Обновить справочники",command=self.refresh_dictionaries).grid(row=1,column=5,padx=5)
        top.columnconfigure(1,weight=1)

        item = ttk.LabelFrame(self,text="Предмет",padding=9); item.pack(fill="x",padx=10,pady=4)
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

        filters=ttk.LabelFrame(self,text="Дополнительные фильтры",padding=9); filters.pack(fill="x",padx=10,pady=4)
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

        mods=ttk.LabelFrame(self,text="Модификаторы (логические группы AND / OR / NOT)",padding=8)
        mods.pack(fill="both",expand=False,padx=10,pady=4)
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

        actions=ttk.Frame(self,padding=10); actions.pack(fill="x")
        self.search_btn=ttk.Button(actions,text="Найти предметы",style="Action.TButton",command=self.search)
        self.search_btn.pack(side="left")
        self.status_label=ttk.Label(actions,text="Загрузка справочников…")
        self.status_label.pack(side="left",padx=12)

        panes=ttk.Panedwindow(self,orient="horizontal"); panes.pack(fill="both",expand=True,padx=10,pady=(0,10))
        left=ttk.LabelFrame(panes,text="Найденные лоты",padding=5)
        right=ttk.LabelFrame(panes,text="Продавцы",padding=5)
        preset_panel=ttk.LabelFrame(panes,text="Пресеты поиска",padding=8)
        panes.add(left,weight=6); panes.add(right,weight=3); panes.add(preset_panel,weight=2)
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
            wrap,background="#202429",foreground="#dedede",
            selectbackground="#76552d",selectforeground="#ffffff",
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

    def _field(self,parent,label,var,row,col):
        f=ttk.Frame(parent); f.grid(row=row,column=col,sticky="ew",padx=4,pady=2)
        ttk.Label(f,text=label).pack(anchor="w"); ttk.Entry(f,textvariable=var).pack(fill="x")
    def _combo(self,parent,label,var,values,row,col):
        f=ttk.Frame(parent); f.grid(row=row,column=col,sticky="ew",padx=4,pady=2)
        ttk.Label(f,text=label).pack(anchor="w")
        combo=ttk.Combobox(f,textvariable=var,values=values,state="normal")
        combo.pack(fill="x")
        self._enable_autocomplete(combo,var,lambda:combo["values"])

    def _enable_autocomplete(self,combo,var,values_getter):
        """Filter a dropdown as the user types; keep the original list on empty input."""
        combo._all_values=list(values_getter() or [])
        def refresh_values(*_):
            typed=var.get()
            if not typed:
                matches=combo._all_values
            else:
                needle=typed.casefold()
                matches=[v for v in combo._all_values if needle in str(v).casefold()]
            combo.configure(values=matches[:250])
            if matches and typed and combo.focus_get() is combo:
                try: combo.tk.call("ttk::combobox::Post", combo)
                except tk.TclError: pass
        def on_key(_event):
            self.after_idle(refresh_values)
        combo.bind("<KeyRelease>",on_key,add="+")
        combo.bind("<FocusIn>",lambda _e: combo.configure(values=combo._all_values),add="+")
        combo.bind("<<ComboboxSelected>>",lambda _e: combo.configure(values=combo._all_values),add="+")

    def _load_item_name_history(self):
        try:
            data=json.loads(self.item_name_history_path.read_text(encoding="utf-8"))
            if isinstance(data,list):
                self.item_name_history=list(dict.fromkeys(
                    str(x).strip() for x in data if isinstance(x,str) and x.strip()
                ))
        except (OSError,ValueError,TypeError):
            self.item_name_history=[]

    def _save_item_name_value(self):
        value=self.item_name.get().strip()
        if not value:
            return
        self.item_name_history=[x for x in self.item_name_history if x.casefold()!=value.casefold()]
        self.item_name_history.insert(0,value)
        self.item_name_history=self.item_name_history[:500]
        try:
            self.item_name_history_path.parent.mkdir(parents=True,exist_ok=True)
            self.item_name_history_path.write_text(
                json.dumps(self.item_name_history,ensure_ascii=False,indent=2),
                encoding="utf-8"
            )
        except OSError:
            pass
        self._refresh_item_name_suggestions(value)

    def _item_name_candidates(self):
        values=list(self.item_name_history)
        for _group,entries in getattr(self,"item_groups",[]):
            for label,base in entries:
                if label: values.append(label)
                if base: values.append(base)
        # Keep the most recently used names first, then official dictionary names.
        return list(dict.fromkeys(x for x in values if x))

    def _refresh_item_name_suggestions(self,typed):
        if not hasattr(self,"item_name_box"):
            return
        candidates=self._item_name_candidates()
        needle=(typed or "").strip().casefold()
        matches=[x for x in candidates if not needle or x.casefold().startswith(needle)]
        self.item_name_box.configure(values=matches[:100])
        self.item_name_box._all_values=candidates

    def _item_name_keyrelease(self,event=None):
        # Avoid opening a stale dropdown on navigation/editing keys.
        if event and event.keysym in ("Up","Down","Left","Right","Escape","Return","Tab","Shift_L","Shift_R"):
            return
        self.after_idle(lambda:self._refresh_item_name_suggestions(self.item_name.get()))

    def _restore_session(self):
        try:
            v=keyring.get_password(SERVICE,USERNAME)
            if v: self.session.set(v)
        except Exception: pass
    def paste_session(self):
        try:
            value=self.clipboard_get()
            self.session.set(value.strip())
        except tk.TclError:
            messagebox.showwarning("Вставка","Буфер обмена пуст или содержит неподдерживаемый текст.")

    def save_session(self):
        try:
            if not self.session.get().strip(): return
            keyring.set_password(SERVICE,USERNAME,self.session.get().strip())
            messagebox.showinfo("Сохранение","Секрет сохранён в Windows Credential Manager.")
        except Exception as ex: messagebox.showerror("Ошибка",str(ex))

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

    def _state(self):
        stats=[{"id":x["id"],"text":x.get("text",""),"group":x["group_var"].get(),"min":x["min_var"].get(),"max":x["max_var"].get()} for x in self.stat_rows]
        return {
            "item_name":self.item_name.get().strip(),"item_type":self.item_type.get().strip(),
            "known_item_types":self._known_item_types(),
            "category":getattr(self,"selected_category",""),"rarity":self.rarity.get(),
            "status":self.status.get(),"purchase_mode":self.purchase_mode.get(),"sort":self.sort.get(),
            "ilvl_min":self.ilvl_min.get(),"ilvl_max":self.ilvl_max.get(),
            "quality_min":self.quality_min.get(),"quality_max":self.quality_max.get(),
            "price_min":self.price_min.get(),"price_max":self.price_max.get(),
            "price_currency":self.price_currency.get(),"stats":stats
        }
    def price_max(self): return self.price_max_var.get() if hasattr(self,"price_max_var") else self.price_max_entry.get() if hasattr(self,"price_max_entry") else self.price_max_value.get() if hasattr(self,"price_max_value") else self._price_max_text()
    def _price_max_text(self): return self.price_max_var2.get() if hasattr(self,"price_max_var2") else self.price_max_entry_var.get() if hasattr(self,"price_max_entry_var") else self._price_max_fallback.get() if hasattr(self,"_price_max_fallback") else ""

    def search(self):
        try:
            state=self._state()
            self._save_item_name_value()
            payload=build_query(state)
            if not self.league.get().strip(): raise ValueError("Выберите лигу из списка.")
        except Exception as ex:
            messagebox.showerror("Проверьте фильтры",str(ex)); return
        self.search_btn.configure(state="disabled"); self.status_label.configure(text="Поиск…")
        league=self.league.get().strip()
        session_id=self.session.get().strip()
        threading.Thread(target=self._search_worker,args=(payload,league,session_id,state),daemon=True).start()
    def _search_worker(self,payload,league,session_id,state):
        try:
            api=TradeAPI(session_id)
            sid,ids,total=api.search(league,payload)
            rows=api.fetch(sid,ids,limit=None)
            rows=self._filter_rows_by_price(rows,state)
            warning=getattr(api,"last_fetch_warning","")
            self.after(0,self._render,rows,total,sid,warning)
        except Exception as ex: self.after(0,self._failed,str(ex))
    @staticmethod
    def _filter_rows_by_price(rows,state):
        currency=(state.get("price_currency") or "").strip().casefold()
        low=state.get("price_min")
        high=state.get("price_max")
        try: low_value=float(low) if low not in ("",None) else None
        except (TypeError,ValueError): low_value=None
        try: high_value=float(high) if high not in ("",None) else None
        except (TypeError,ValueError): high_value=None

        filtered=[]
        for row in rows:
            listing=row.get("listing") or {}
            price=listing.get("price") or {}
            row_currency=str(price.get("currency") or "").strip().casefold()
            # The selected currency is strict: offers in other currencies are excluded.
            if currency and row_currency != currency:
                continue
            try:
                amount=float(price.get("amount"))
            except (TypeError,ValueError):
                continue
            if low_value is not None and amount < low_value:
                continue
            # Inclusive upper bound: a listing exactly at the entered price remains.
            if high_value is not None and amount > high_value:
                continue
            filtered.append(row)
        return filtered

    def _failed(self,msg):
        self.search_btn.configure(state="normal"); self.status_label.configure(text="Ошибка")
        messagebox.showerror("Поиск",msg)
    def _render(self,rows,total,sid,warning=""):
        self.results.delete(*self.results.get_children())
        for child in self.seller_rows.winfo_children():
            child.destroy()
        self.seller_tokens={}

        # Header for seller summary: Name | Count | Minimum price | Travel.
        header=ttk.Frame(self.seller_rows,padding=(4,5))
        header.pack(fill="x",expand=True)
        header.grid_columnconfigure(0,weight=4,minsize=105)
        header.grid_columnconfigure(2,weight=1,minsize=92)
        header.grid_columnconfigure(4,weight=2,minsize=105)
        header.grid_columnconfigure(6,weight=0,minsize=145)
        for col,label in ((0,"Имя"),(2,"Количество"),(4,"Мин. цена")):
            ttk.Label(header,text=label,font=("Segoe UI",9,"bold")).grid(
                row=0,column=col,sticky="w",padx=4
            )
        for col in (1,3,5):
            tk.Frame(header,bg="#68727c",width=1).grid(
                row=0,column=col,sticky="ns",padx=2
            )

        counts={}
        for r in rows:
            item=r.get("item") or {}; listing=r.get("listing") or {}; account=listing.get("account") or {}
            seller=account.get("name","?")
            price=listing.get("price") or {}
            p=f'{price.get("amount","")} {price.get("currency","")}'.strip() or "—"
            name=item.get("name") or item.get("typeLine") or item.get("baseType") or "?"
            self.results.insert("","end",values=(name,item.get("ilvl",""),p,seller))

            entry=counts.setdefault(seller,{"count":0,"token":"","prices":{}})
            entry["count"]+=1
            if not entry["token"]:
                entry["token"]=find_hideout_token(r)

            # Compare amounts only within the same currency. If a seller has
            # listings in several currencies, show the minimum for each currency
            # rather than making an invalid cross-currency comparison.
            currency=str(price.get("currency") or "").strip()
            try:
                amount=float(price.get("amount"))
                if currency and amount >= 0:
                    current=entry["prices"].get(currency)
                    if current is None or amount < current:
                        entry["prices"][currency]=amount
            except (TypeError,ValueError):
                pass

        for seller,entry in sorted(counts.items(),key=lambda z:z[1]["count"],reverse=True):
            row=ttk.Frame(self.seller_rows,padding=(4,4))
            row.pack(fill="x",expand=True)
            row.grid_columnconfigure(0,weight=4,minsize=105)
            row.grid_columnconfigure(2,weight=1,minsize=92)
            row.grid_columnconfigure(4,weight=2,minsize=105)
            row.grid_columnconfigure(6,weight=0,minsize=145)

            name_label=ttk.Label(row,text=seller)
            name_label.grid(row=0,column=0,sticky="w",padx=4)
            tk.Frame(row,bg="#68727c",width=1).grid(row=0,column=1,sticky="ns",padx=2)
            count_label=ttk.Label(row,text=str(entry["count"]))
            count_label.grid(row=0,column=2,sticky="w",padx=4)
            tk.Frame(row,bg="#68727c",width=1).grid(row=0,column=3,sticky="ns",padx=2)

            prices=entry["prices"]
            if not prices:
                min_price="—"
            elif len(prices)==1:
                currency,amount=next(iter(prices.items()))
                min_price=f"{amount:g} {currency}"
            else:
                min_price=" / ".join(
                    f"{amount:g} {currency}"
                    for currency,amount in sorted(prices.items())
                )
            price_label=ttk.Label(row,text=min_price)
            price_label.grid(row=0,column=4,sticky="w",padx=4)
            tk.Frame(row,bg="#68727c",width=1).grid(row=0,column=5,sticky="ns",padx=2)

            token=entry["token"]
            btn=ttk.Button(row,text="Travel to Hideout",style="TButton",
                           command=lambda s=seller,t=token:self.travel_to_seller(s,t))
            btn.grid(row=0,column=6,sticky="e",padx=2)
            if not token:
                btn.configure(state="disabled",text="Token unavailable")
            self.seller_tokens[seller]=token

        self.seller_canvas.configure(scrollregion=self.seller_canvas.bbox("all"))
        self.search_btn.configure(state="normal")
        status_text=f"Подходит по валюте и цене: {len(rows)} лотов (в поиске API: {total}). Продавцов: {len(counts)}."
        if warning:
            status_text += " " + warning
        self.status_label.configure(text=status_text)

    def travel_to_seller(self,seller,token):
        if not token:
            messagebox.showwarning(
                "Travel to Hideout",
                "В полученном Fetch-ответе для этого продавца не найден hideout_token. "
                "POESESSID не создаёт этот токен. Обновите поиск; если токен не приходит, "
                "нужно проверить фактическую структуру ответа API."
            )
            return
        session_id=self.session.get().strip()
        if not session_id:
            messagebox.showwarning(
                "Нужен POESESSID",
                "Вставьте свой POESESSID в верхнее поле и повторите нажатие Travel to Hideout."
            )
            self.session_entry.focus_set()
            return
        threading.Thread(target=self._travel_worker,args=(seller,token,session_id),daemon=True).start()

    def _travel_worker(self,seller,token,session_id):
        try:
            api=TradeAPI(session_id)
            result=api.travel_to_hideout(token)
            self.after(0,self._travel_done,seller,result)
        except Exception as ex:
            self.after(0,self._travel_failed,str(ex))

    def _travel_done(self,seller,result):
        self.status_label.configure(text=f"Запрос перехода отправлен: {seller}. Переключение на Path of Exile 2…")
        self._focus_path_of_exile(seller)

    def _focus_path_of_exile(self, seller):
        """Try to bring the already-running Path of Exile 2 window to the foreground."""
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            title = "Path of Exile 2"
            hwnd = user32.FindWindowW(None, title)
            if hwnd:
                SW_RESTORE = 9
                user32.ShowWindow(hwnd, SW_RESTORE)
                user32.SetForegroundWindow(hwnd)
                return True
        except Exception:
            pass
        # The API request may still have succeeded even if Windows did not
        # allow the game window to become foreground.
        self.status_label.configure(
            text=f"Запрос перехода отправлен: {seller}. "
                 "Окно Path of Exile 2 не найдено или Windows не разрешила переключение."
        )
        return False

    def _travel_failed(self,msg):
        messagebox.showerror("Travel to Hideout",msg)

