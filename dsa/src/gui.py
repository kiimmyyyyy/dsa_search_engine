"""Tkinter front end in a Google-like style. All search logic lives in SearchEngine.

Two screens
    home     : big multicolour logo, centred search box, [Search] [I'm Feeling Lucky]
    results  : slim top bar (logo + search box), "About N results (x seconds)",
               "Showing results for ..." / "Did you mean ..." banner,
               green path line, blue title, snippet with bold matches, page numbers

Search box
    type            suggestions drop down OVER the page (they never push results around)
    Up / Down       move through suggestions and put the highlighted one in the box
    Enter           search           Esc  close suggestions
    click a title   opens the full document with the matches highlighted
"""
import os
import tkinter as tk

from .tokenizer import scan

FONT = "Arial"
BG = "#ffffff"
BORDER = "#dfe1e5"
BLUE_TITLE = "#1a0dab"
GREEN_PATH = "#188038"
SNIPPET = "#4d5156"
MUTED = "#70757a"
LINK = "#1a73e8"
RED = "#c5221f"
HIT_BG = "#fff3c4"
LOGO = [("D", "#4285f4"), ("o", "#ea4335"), ("c", "#fbbc05"), ("s", "#4285f4"),
        ("e", "#34a853"), ("a", "#ea4335"), ("r", "#4285f4"), ("c", "#fbbc05"), ("h", "#34a853")]
PAGE_SIZE = 10
NAV_KEYS = {"Return", "Escape", "Up", "Down", "Left", "Right", "Tab", "Shift_L", "Shift_R",
            "Control_L", "Control_R", "Alt_L", "Alt_R", "Home", "End", "Caps_Lock"}


class SearchApp:
    def __init__(self, root, engine):
        self.root, self.engine = root, engine
        self.query = tk.StringVar()
        self.mode = tk.StringVar(value="or")
        self.resp = None
        self.page_no = 0
        self.pager = None
        self.sug_items, self.sug_sel, self.typed = [], -1, ""

        root.title("Docsearch")
        root.geometry("980x720")
        root.minsize(640, 460)
        root.configure(bg=BG)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)

        self._build_home()
        self._build_results_page()

        # one shared dropdown, placed over whichever search box is on screen
        self.sug_box = tk.Listbox(root, height=5, bd=0, relief="flat", highlightthickness=1,
                                  highlightbackground=BORDER, activestyle="none",
                                  selectbackground="#eceff1", selectforeground="black",
                                  font=(FONT, 13), exportselection=False, cursor="hand2")
        self.sug_box.bind("<ButtonRelease-1>", self._pick_suggestion)
        root.bind("<Button-1>", self._click_anywhere, add="+")
        self.show_home()

    # ================================================================ widgets
    def _logo(self, parent, size, command=None):
        row = tk.Frame(parent, bg=BG)
        for ch, color in LOGO:
            lbl = tk.Label(row, text=ch, fg=color, bg=BG, font=(FONT, size, "bold"), padx=0, pady=0)
            lbl.pack(side="left")
            if command:
                lbl.configure(cursor="hand2")
                lbl.bind("<Button-1>", lambda e: command())
        return row

    def _searchbox(self, parent, width, size):
        box = tk.Frame(parent, bg=BG, bd=0, highlightthickness=1,
                       highlightbackground=BORDER, highlightcolor="#bdc1c6")
        entry = tk.Entry(box, textvariable=self.query, bd=0, relief="flat", bg=BG, width=width,
                         font=(FONT, size), insertbackground="black", highlightthickness=0)
        entry.pack(side="left", fill="x", expand=True, padx=(18, 6), pady=9)
        clear = tk.Label(box, text="\u00d7", fg=MUTED, bg=BG, cursor="hand2", font=(FONT, size + 5))
        clear.pack(side="right", padx=(0, 14))
        clear.bind("<Button-1>", lambda e: self.clear_query())
        entry.bind("<KeyRelease>", self.on_key)
        entry.bind("<Return>", lambda e: self.do_search())
        entry.bind("<Down>", lambda e: self._move(1))
        entry.bind("<Up>", lambda e: self._move(-1))
        entry.bind("<Escape>", lambda e: self._escape())
        return box, entry

    def _button(self, parent, text, command):
        return tk.Button(parent, text=text, command=command, bg="#f8f9fa", fg="#3c4043",
                         activebackground="#f1f3f4", activeforeground="#202124", relief="flat", bd=0,
                         highlightthickness=1, highlightbackground="#f8f9fa", padx=16, pady=8,
                         font=(FONT, 11), cursor="hand2")

    def _build_home(self):
        self.home = tk.Frame(self.root, bg=BG)
        inner = tk.Frame(self.home, bg=BG)
        inner.place(relx=0.5, rely=0.36, anchor="center")
        self._logo(inner, 64).pack()
        self.home_box, self.home_entry = self._searchbox(inner, 44, 15)
        self.home_box.pack(pady=(30, 24), fill="x")
        row = tk.Frame(inner, bg=BG)
        row.pack()
        self._button(row, "Docsearch", self.do_search).pack(side="left", padx=5)
        self._button(row, "I'm Feeling Lucky", self.lucky).pack(side="left", padx=5)
        self.home_status = tk.Label(
            inner, bg=BG, fg=MUTED, font=(FONT, 10), pady=26,
            text=f"{self.engine.num_docs} documents \u00b7 {self.engine.vocab_size} unique words "
                 f"\u00b7 indexed in {self.engine.build_ms:.0f} ms")
        self.home_status.pack()

    def _build_results_page(self):
        self.page = tk.Frame(self.root, bg=BG)
        self.page.columnconfigure(0, weight=1)
        self.page.rowconfigure(4, weight=1)

        top = tk.Frame(self.page, bg=BG)
        top.grid(row=0, column=0, sticky="ew", padx=24, pady=(10, 0))
        self._logo(top, 24, command=self.go_home).pack(side="left", padx=(0, 28))
        self.top_box, self.top_entry = self._searchbox(top, 46, 13)
        self.top_box.pack(side="left", pady=8)
        tk.Frame(self.page, bg=BORDER, height=1).grid(row=1, column=0, sticky="ew", pady=(8, 0))

        info = tk.Frame(self.page, bg=BG)
        info.grid(row=2, column=0, sticky="ew", padx=40, pady=(10, 0))
        self.info = tk.Label(info, text="", bg=BG, fg=MUTED, font=(FONT, 10), anchor="w")
        self.info.pack(side="left")
        for text, value in (("All words", "and"), ("Any word", "or")):
            tk.Radiobutton(info, text=text, variable=self.mode, value=value, bg=BG, fg=MUTED,
                           activebackground=BG, selectcolor=BG, font=(FONT, 10), bd=0,
                           highlightthickness=0, command=self.do_search).pack(side="right", padx=4)
        tk.Label(info, text="Match:", bg=BG, fg=MUTED, font=(FONT, 10)).pack(side="right")

        self.banner = tk.Frame(self.page, bg=BG)
        self.banner.grid(row=3, column=0, sticky="ew", padx=40)

        frame = tk.Frame(self.page, bg=BG)
        frame.grid(row=4, column=0, sticky="nsew", padx=(28, 0), pady=(6, 0))
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.results = tk.Text(frame, wrap="word", bg=BG, bd=0, relief="flat", highlightthickness=0,
                               padx=12, pady=6, state="disabled", cursor="arrow", font=(FONT, 12))
        scroll = tk.Scrollbar(frame, command=self.results.yview)
        self.results.configure(yscrollcommand=scroll.set)
        self.results.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        t = self.results.tag_configure
        t("path", foreground=GREEN_PATH, font=(FONT, 10), spacing1=14)
        t("title", foreground=BLUE_TITLE, font=(FONT, 17), spacing1=2)
        t("snip", foreground=SNIPPET, font=(FONT, 12), lmargin1=0, spacing3=4)
        t("hit", foreground="#202124", font=(FONT, 12, "bold"))
        t("msg", foreground=SNIPPET, font=(FONT, 12), spacing3=6)
        t("msgbig", foreground="#202124", font=(FONT, 13), spacing1=10, spacing3=8)

    # ================================================================ screens
    def show_home(self):
        self.page.grid_remove()
        self.home.grid(row=0, column=0, sticky="nsew")
        self.active_box, self.active_entry = self.home_box, self.home_entry
        self.home_entry.focus_set()

    def show_results_page(self):
        self.home.grid_remove()
        self.page.grid(row=0, column=0, sticky="nsew")
        self.active_box, self.active_entry = self.top_box, self.top_entry

    def go_home(self):
        self.query.set("")
        self._hide_suggestions()
        self.show_home()

    def clear_query(self):
        self.query.set("")
        self._hide_suggestions()
        self.active_entry.focus_set()

    # ============================================================ suggestions
    def on_key(self, event):
        if event.keysym in NAV_KEYS:
            return
        self.typed = self.query.get()
        self._show_suggestions(self.engine.suggest(self.typed, top_k=5))

    def _show_suggestions(self, items):
        self.sug_items, self.sug_sel = list(items), -1
        self.sug_box.delete(0, "end")
        if not self.sug_items:
            self.sug_box.place_forget()
            return
        for it in self.sug_items:
            self.sug_box.insert("end", "  " + it)
        self.sug_box.configure(height=len(self.sug_items))
        self.sug_box.place(in_=self.active_box, relx=0, rely=1.0, relwidth=1.0, anchor="nw")
        self.sug_box.lift()

    def _hide_suggestions(self):
        self.sug_items, self.sug_sel = [], -1
        self.sug_box.place_forget()

    def _move(self, step):
        n = len(self.sug_items)
        if not n:
            if step > 0:                                    # Down re-opens the list
                self.typed = self.query.get()
                self._show_suggestions(self.engine.suggest(self.typed, top_k=5))
            return "break"
        sel = self.sug_sel + step
        if sel >= n:
            sel = -1
        elif sel < -1:
            sel = n - 1
        self.sug_sel = sel
        self.sug_box.selection_clear(0, "end")
        if sel >= 0:
            self.sug_box.selection_set(sel)
            self.query.set(self.sug_items[sel])
        else:
            self.query.set(self.typed)
        self.active_entry.icursor("end")
        return "break"

    def _escape(self):
        if self.sug_sel >= 0:
            self.query.set(self.typed)
        self._hide_suggestions()

    def _pick_suggestion(self, event):
        i = self.sug_box.nearest(event.y)
        if 0 <= i < len(self.sug_items):
            self.query.set(self.sug_items[i])
            self.do_search()

    def _click_anywhere(self, event):
        if event.widget not in (self.sug_box, self.home_entry, self.top_entry):
            self._hide_suggestions()

    # ================================================================== search
    def do_search(self, autocorrect=True):
        q = self.query.get().strip()
        if not q:
            return
        self._hide_suggestions()
        self.resp = self.engine.search(q, k=1000, mode=self.mode.get(), autocorrect=autocorrect)
        self.page_no = 0
        if self.resp.showing_for:                       # the box shows what was actually searched
            self.query.set(self.resp.showing_for)
        self.show_results_page()
        self.render()

    def lucky(self):
        q = self.query.get().strip()
        if not q:
            return
        resp = self.engine.search(q, k=1, mode=self.mode.get())
        if resp.results:
            self.open_document(resp.results[0].doc_id, resp.results[0].matched)
        else:
            self.do_search()

    def search_instead(self, text):
        self.query.set(text)
        self.do_search(autocorrect=False)

    # ================================================================= render
    def render(self):
        resp = self.resp
        if resp is None:
            return
        n = resp.total
        count = "1 result" if n == 1 else f"About {n:,} results" if n > PAGE_SIZE else f"{n} results"
        self.info.configure(text=f"{count} ({resp.took_ms / 1000:.2f} seconds)")
        self._render_banner(resp)
        self._render_results()

    def _link(self, parent, text, command, **style):
        lbl = tk.Label(parent, text=text, fg=LINK, bg=BG, cursor="hand2", **style)
        lbl.bind("<Button-1>", lambda e: command())
        return lbl

    def _render_banner(self, resp):
        for child in self.banner.winfo_children():
            child.destroy()
        if resp.showing_for:
            row = tk.Frame(self.banner, bg=BG)
            row.pack(anchor="w", pady=(6, 0))
            tk.Label(row, text="Showing results for ", bg=BG, fg="#202124", font=(FONT, 14)).pack(side="left")
            tk.Label(row, text=resp.showing_for, bg=BG, fg="#202124", font=(FONT, 14, "bold italic")).pack(side="left")
            row2 = tk.Frame(self.banner, bg=BG)
            row2.pack(anchor="w")
            tk.Label(row2, text="Search instead for ", bg=BG, fg=MUTED, font=(FONT, 11)).pack(side="left")
            self._link(row2, resp.original, lambda: self.search_instead(resp.original),
                       font=(FONT, 11)).pack(side="left")
        elif resp.suggestion:
            row = tk.Frame(self.banner, bg=BG)
            row.pack(anchor="w", pady=(6, 0))
            tk.Label(row, text="Did you mean: ", bg=BG, fg=RED, font=(FONT, 14, "italic")).pack(side="left")
            self._link(row, resp.suggestion, self.apply_suggestion,
                       font=(FONT, 14, "bold italic")).pack(side="left")

    def apply_suggestion(self):
        if self.resp and self.resp.suggestion:
            self.query.set(self.resp.suggestion)
            self.do_search()

    def _set_text(self, writer):
        r = self.results
        r.configure(state="normal")
        r.delete("1.0", "end")
        for tag in r.tag_names():
            if tag.startswith("doc"):
                r.tag_delete(tag)
        if self.pager is not None:
            self.pager.destroy()
            self.pager = None
        writer()
        r.configure(state="disabled")
        r.yview_moveto(0)

    def _insert_highlighted(self, text, terms):
        wanted, last = set(terms), 0
        for tok, s, e in scan(text):
            if tok in wanted:
                self.results.insert("end", text[last:s], "snip")
                self.results.insert("end", text[s:e], ("snip", "hit"))
                last = e
        self.results.insert("end", text[last:], "snip")

    def _render_results(self):
        resp, folder = self.resp, self._folder_name()
        if resp is None:
            return

        def write():
            if not resp.results:
                self._write_no_results()
                return
            start = self.page_no * PAGE_SIZE
            for r in resp.results[start:start + PAGE_SIZE]:
                tag = f"doc{r.doc_id}"
                self.results.insert("end", f"{folder} \u203a {r.name}\n", "path")
                self.results.insert("end", f"{r.title}\n", ("title", tag))
                self.results.tag_bind(tag, "<Button-1>",
                                      lambda e, d=r.doc_id, m=resp.terms: self.open_document(d, m))
                self.results.tag_bind(tag, "<Enter>", lambda e, t=tag: self._hover(t, True))
                self.results.tag_bind(tag, "<Leave>", lambda e, t=tag: self._hover(t, False))
                self._insert_highlighted(r.snippet, r.matched)
                self.results.insert("end", "\n")
            if len(resp.results) > PAGE_SIZE:
                self._add_pager(len(resp.results))
        self._set_text(write)

    def _folder_name(self):
        path = self.engine.index.docs[0].path if self.engine.index.docs else ""
        return os.path.basename(os.path.dirname(path)) or "docs"

    def _hover(self, tag, on):
        self.results.tag_configure(tag, underline=on)
        self.results.configure(cursor="hand2" if on else "arrow")

    def _write_no_results(self):
        q = self.resp.query if self.resp else ""
        self.results.insert("end", f"Your search - {q} - did not match any documents.\n", "msgbig")
        self.results.insert("end", "Suggestions:\n", "msg")
        tips = ["Make sure all words are spelled correctly.", "Try different keywords.", "Try fewer keywords."]
        if self.mode.get() == "and":
            tips.append("Match \u201cany word\u201d instead of \u201call words\u201d.")
        for tip in tips:
            self.results.insert("end", f"   \u2022 {tip}\n", "msg")

    # ------------------------------------------------------------- pagination
    def _add_pager(self, total):
        pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
        self.pager = tk.Frame(self.results, bg=BG)
        if self.page_no > 0:
            self._link(self.pager, "\u2039 Previous", lambda: self.go_page(self.page_no - 1),
                       font=(FONT, 12)).pack(side="left", padx=8)
        for p in range(pages):
            if p == self.page_no:
                tk.Label(self.pager, text=str(p + 1), bg=BG, fg="#202124",
                         font=(FONT, 12, "bold")).pack(side="left", padx=8)
            else:
                self._link(self.pager, str(p + 1), lambda p=p: self.go_page(p),
                           font=(FONT, 12)).pack(side="left", padx=8)
        if self.page_no < pages - 1:
            self._link(self.pager, "Next \u203a", lambda: self.go_page(self.page_no + 1),
                       font=(FONT, 12)).pack(side="left", padx=8)
        self.results.insert("end", "\n")
        self.results.window_create("end", window=self.pager)
        self.results.insert("end", "\n\n")

    def go_page(self, n):
        self.page_no = n
        self._render_results()

    # ------------------------------------------------------------ full document
    def open_document(self, doc_id, terms):
        doc = self.engine.index.docs[doc_id]
        win = tk.Toplevel(self.root)
        win.title(doc.title)
        win.geometry("760x600")
        win.configure(bg=BG)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(1, weight=1)
        tk.Label(win, text=doc.title, bg=BG, fg="#202124", font=(FONT, 18, "bold"),
                 anchor="w", padx=18, pady=10).grid(row=0, column=0, columnspan=2, sticky="ew")
        txt = tk.Text(win, wrap="word", bg=BG, bd=0, relief="flat", highlightthickness=0,
                      padx=18, pady=4, font=(FONT, 12), spacing2=3)
        sb = tk.Scrollbar(win, command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        txt.grid(row=1, column=0, sticky="nsew")
        sb.grid(row=1, column=1, sticky="ns")
        txt.tag_configure("hit", background=HIT_BG, font=(FONT, 12, "bold"))
        wanted, last = set(terms), 0
        for tok, s, e in scan(doc.text):
            if tok in wanted:
                txt.insert("end", doc.text[last:s])
                txt.insert("end", doc.text[s:e], "hit")
                last = e
        txt.insert("end", doc.text[last:])
        txt.configure(state="disabled")
        first = txt.tag_nextrange("hit", "1.0")
        if first:
            txt.see(first[0])


def run(engine):
    root = tk.Tk()
    SearchApp(root, engine)
    root.mainloop()
