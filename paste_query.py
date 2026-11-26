
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import keyring
from poe2_trade.api import TradeAPI, TradeAPIError
from poe2_trade.config import SERVICE, USERNAME

class ImportApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PoE2 Trade — импорт поиска с сайта")
        self.geometry("1100x760")
        self.minsize(850,600)
        self.session=tk.StringVar()
        self.league=tk.StringVar(value="Forbidden Rites")
        try:
            saved=keyring.get_password(SERVICE,USERNAME)
            if saved: self.session.set(saved)
        except Exception: pass
        self._build()

    def _build(self):
        top=ttk.Frame(self,padding=10); top.pack(fill="x")
        ttk.Label(top,text="Лига для JSON запроса").grid(row=0,column=0,sticky="w")
        ttk.Entry(top,textvariable=self.league,width=28).grid(row=1,column=0,padx=(0,10))
        ttk.Label(top,text="POESESSID (необязательно)").grid(row=0,column=1,sticky="w")
        self.cookie=ttk.Entry(top,textvariable=self.session,show="*",width=45)
        self.cookie.grid(row=1,column=1,sticky="ew")
        self.reveal=tk.BooleanVar()
        ttk.Checkbutton(top,text="Показать",variable=self.reveal,
                        command=lambda:self.cookie.configure(show="" if self.reveal.get() else "*")).grid(row=1,column=2)
        top.columnconfigure(1,weight=1)

        ttk.Label(self,text="Вставьте ссылку поиска с poe.trade / pathofexile.com или JSON тела POST-запроса:",
                  padding=(10,5)).pack(anchor="w")
        self.payload=tk.Text(self,height=10,wrap="word")
        self.payload.pack(fill="x",padx=10)
        buttons=ttk.Frame(self,padding=10); buttons.pack(fill="x")
        ttk.Button(buttons,text="Загрузить лоты",command=self.run).pack(side="left")
        ttk.Button(buttons,text="Очистить",command=lambda:self.payload.delete("1.0","end")).pack(side="left",padx=6)
        self.status=ttk.Label(buttons,text="Можно вставить URL или JSON"); self.status.pack(side="left",padx=12)

        panes=ttk.Panedwindow(self,orient="horizontal"); panes.pack(fill="both",expand=True,padx=10,pady=8)
        left=ttk.LabelFrame(panes,text="Найденные лоты",padding=5)
        right=ttk.LabelFrame(panes,text="Продавцы",padding=5)
        panes.add(left,weight=3); panes.add(right,weight=1)
        self.items=ttk.Treeview(left,columns=("item","ilvl","price","seller"),show="headings")
        for c,t,w in [("item","Предмет",360),("ilvl","iLvl",60),("price","Цена",130),("seller","Продавец",180)]:
            self.items.heading(c,text=t); self.items.column(c,width=w)
        self.items.pack(fill="both",expand=True)
        self.sellers=ttk.Treeview(right,columns=("name","count"),show="headings")
        self.sellers.heading("name",text="Аккаунт"); self.sellers.heading("count",text="Лоты")
        self.sellers.column("name",width=160); self.sellers.column("count",width=55)
        self.sellers.pack(fill="both",expand=True)

    def run(self):
        pasted=self.payload.get("1.0","end").strip()
        if not pasted:
            messagebox.showwarning("Импорт","Вставьте URL или JSON запроса.")
            return
        self.status.configure(text="Загрузка…")
        threading.Thread(target=self.worker,args=(pasted,),daemon=True).start()

    def worker(self,pasted):
        try:
            api=TradeAPI(self.session.get())
            # Raw JSON request body needs a league; pass it to the API import helper.
            if pasted.lstrip().startswith("{"):
                api._import_league=self.league.get().strip()
            sid,ids,total,league=api.import_search(pasted)
            rows=api.fetch(sid,ids,limit=200)
            self.after(0,self.render,rows,total,league or self.league.get())
        except Exception as exc:
            self.after(0,self.failed,str(exc))

    def failed(self,msg):
        self.status.configure(text="Ошибка")
        messagebox.showerror("Импорт поиска",msg)

    def render(self,rows,total,league):
        self.items.delete(*self.items.get_children()); self.sellers.delete(*self.sellers.get_children())
        counts={}
        for row in rows:
            item=row.get("item") or {}; listing=row.get("listing") or {}; account=listing.get("account") or {}
            seller=account.get("name","?")
            price=listing.get("price") or {}
            price_text=f'{price.get("amount","")} {price.get("currency","")}'.strip() or "—"
            name=item.get("name") or item.get("typeLine") or item.get("baseType") or "?"
            self.items.insert("","end",values=(name,item.get("ilvl",""),price_text,seller))
            counts[seller]=counts.get(seller,0)+1
        for name,count in sorted(counts.items(),key=lambda x:x[1],reverse=True):
            self.sellers.insert("","end",values=(name,count))
        self.status.configure(text=f"Загружено {len(rows)} лотов из {total}. Лига: {league}")

if __name__=="__main__":
    ImportApp().mainloop()
