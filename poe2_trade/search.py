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

class SearchMixin:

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

    def _filter_rows_by_price(self,rows,state):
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

        # One shared grid keeps every vertical separator perfectly aligned.
        for col, weight, minimum in ((0,4,135),(1,0,1),(2,1,82),(3,0,1),(4,2,105),(5,0,1),(6,0,145)):
            self.seller_rows.grid_columnconfigure(col,weight=weight,minsize=minimum)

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
            currency=str(price.get("currency") or "").strip()
            try:
                amount=float(price.get("amount"))
                if currency and amount >= 0:
                    current=entry["prices"].get(currency)
                    if current is None or amount < current: entry["prices"][currency]=amount
            except (TypeError,ValueError): pass

        for col,label in ((0,"Имя"),(2,"Количество"),(4,"Мин. цена")):
            ttk.Label(self.seller_rows,text=label,font=("Segoe UI",9,"bold")).grid(
                row=0,column=col,sticky="w",padx=4,pady=5)

        for row_index,(seller,entry) in enumerate(sorted(counts.items(),key=lambda z:z[1]["count"],reverse=True),start=1):
            ttk.Label(self.seller_rows,text=seller,anchor="w",justify="left",wraplength=190).grid(
                row=row_index,column=0,sticky="nsew",padx=4,pady=4)
            ttk.Label(self.seller_rows,text=str(entry["count"])).grid(
                row=row_index,column=2,sticky="w",padx=4,pady=4)
            prices=entry["prices"]
            if not prices: min_price="—"
            elif len(prices)==1:
                currency,amount=next(iter(prices.items())); min_price=f"{amount:g} {currency}"
            else:
                min_price=" / ".join(f"{amount:g} {currency}" for currency,amount in sorted(prices.items()))
            ttk.Label(self.seller_rows,text=min_price).grid(
                row=row_index,column=4,sticky="w",padx=4,pady=4)
            token=entry["token"]
            btn=ttk.Button(self.seller_rows,text="Travel to Hideout",style="TButton",
                command=lambda s=seller,t=token:self.travel_to_seller(s,t))
            btn.grid(row=row_index,column=6,sticky="ew",padx=2,pady=3)
            if not token:
                btn.configure(text="Travel to Hideout", state="normal")
            self.seller_tokens[seller]=token

        # Separator columns span the complete table, not individual row frames.
        total_rows=max(1,len(counts)+1)
        for col in (1,3,5):
            tk.Frame(self.seller_rows,bg="#68727c",width=1,bd=0).grid(
                row=0,column=col,rowspan=total_rows,sticky="ns")

        self.seller_canvas.configure(scrollregion=self.seller_canvas.bbox("all"))
        self.search_btn.configure(state="normal")
        sellers_with_token = sum(1 for entry in counts.values() if entry["token"])
        status_text=f"Подходит по валюте и цене: {len(rows)} лотов (в поиске API: {total}). Продавцов: {len(counts)}. Токенов: {sellers_with_token}/{len(counts)}."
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
        # Scanner parameters are required only when the optional automation is enabled.
        if self.auto_mode.get():
            try:
                if not self.scan_name.get().strip():
                    raise ValueError("Укажите название предмета для автоматического сканирования.")
                float(self.scan_price.get().replace(",", "."))
                if not self.scan_currency.get().strip():
                    raise ValueError("Укажите валюту для автоматического сканирования.")
            except ValueError as exc:
                messagebox.showwarning("Параметры сканирования", str(exc))
                return
        self.scan_cancel_event.clear()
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
        if not self.auto_mode.get():
            self._scan_ui("Переход в хайдаут выполнен. Автоматический обход выключен.")
            return
        if not self.scan_running and not self.scan_cancel_event.is_set():
            self.scan_running = True
            cfg = {
                "name": self.scan_name.get().strip(),
                "max_price": float(self.scan_price.get().replace(",", ".")),
                "currency": self.scan_currency.get().strip().casefold(),
                "x": int(self.scan_x.get()), "y": int(self.scan_y.get()),
                "step_x": int(self.scan_step_x.get()), "step_y": int(self.scan_step_y.get()),
            }
            self.scan_thread = threading.Thread(
                target=self._stash_scan_worker, args=(cfg, False), daemon=True
            )
            self.scan_thread.start()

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
