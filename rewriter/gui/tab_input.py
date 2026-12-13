"""1. 入力タブ：ファイル・フォルダ・zip の追加、対象のチェック、局の手動振り分け"""
from __future__ import annotations

import tkinter as tk
from collections import defaultdict
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import rewriter as rc

from .common import OFF, ON, PART, TYPE_LABEL, make_tree, refill, uniq

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:          # なくても動く（ドラッグ＆ドロップだけ使えない）
    TkinterDnD = None


class InputTab:
    def __init__(self, app):
        self.app = app
        self.frame = tab = ttk.Frame(app.nb, padding=6)
        app.nb.add(tab, text='1. 入力')
        btns = ttk.Frame(tab)
        btns.pack(fill='x')
        ttk.Button(btns, text='ファイル・zipを追加…', command=self.add_files).pack(side='left')
        ttk.Button(btns, text='フォルダを追加…', command=self.add_folder).pack(side='left', padx=4)
        ttk.Button(btns, text='局を振り分け…', command=self.reassign).pack(side='left', padx=(16, 4))
        ttk.Button(btns, text='一覧から外す', command=self.remove_selected).pack(side='left')
        ttk.Button(btns, text='すべてクリア', command=self.clear_all).pack(side='left', padx=4)
        hint = 'ここにファイル・フォルダ・zipをドロップできます。' if TkinterDnD else \
            '（tkinterdnd2 が入っていないためドラッグ＆ドロップは使えません）'
        ttk.Label(btns, text=hint + '　対象列のクリック／スペースキーでチェック切替',
                  foreground='#555').pack(side='left', padx=12)

        fr, tv = make_tree(tab, [('chk', '対象'), ('node', '本番局'), ('type', '種別'),
                                 ('enc', '文字コード')],
                           [50, 180, 60, 120], show='tree headings', height=20)
        tv.heading('#0', text='ファイル', anchor='w')
        tv.column('#0', width=420, stretch=True)
        tv.column('chk', anchor='center')
        fr.pack(fill='both', expand=True, pady=(6, 0))
        tv.bind('<Button-1>', self.on_click)
        tv.bind('<space>', lambda e: self.toggle(tv.selection()))
        tv.tag_configure('off', foreground='#999')
        tv.tag_configure('unassigned', foreground='#c00')
        self.tv = tv
        if TkinterDnD:
            for w in (tab, tv):
                w.drop_target_register(DND_FILES)
                w.dnd_bind('<<Drop>>', self.on_drop)

    # ------------------------------------------------------------ 追加・読み込み
    def add_files(self):
        ps = filedialog.askopenfilenames(title='スクリプト・zipを追加', filetypes=[
            ('すべてのファイル', '*.*'), ('zip', '*.zip'), ('スクリプト', '*.mos *.xml')])
        if ps:
            self.add_paths(ps)

    def add_folder(self):
        p = filedialog.askdirectory(title='フォルダを追加')
        if p:
            self.add_paths([p])

    def on_drop(self, event):
        self.add_paths(self.app.root.tk.splitlist(event.data))

    def add_paths(self, ps):
        for p in ps:
            if p not in self.app.paths:
                self.app.paths.append(p)
        self.reload_files()
        self.app.nb.select(self.frame)

    def reload_files(self):
        app = self.app
        try:
            app.files = rc.load_paths(p for p in app.paths if Path(p).exists())
        except Exception as e:
            messagebox.showerror('読み込みに失敗', str(e))
            return
        for f in app.files:
            if f.src not in app.seen:
                app.seen.add(f.src)
                if f.matched:
                    app.checked.add(f.src)
        app.schedule()

    # ------------------------------------------------------------ 一覧の操作
    def files_of(self, iid):
        """ツリーの行（フォルダ行なら配下すべて）に当たるファイル"""
        if iid.startswith('dir:'):
            return [f for f in self.app.visible() if 'dir:' + str(Path(f.relpath).parent) == iid]
        return [f for f in self.app.visible() if f.src == iid]

    def selected_files(self):
        return [f for iid in self.tv.selection() for f in self.files_of(iid)]

    def remove_selected(self):
        for f in self.selected_files():
            self.app.hidden.add(f.src)
        self.app.schedule()

    def clear_all(self):
        app = self.app
        app.paths.clear()
        app.files.clear()
        for s in (app.hidden, app.checked, app.seen, app.manual, app.keep, app.excluded,
                  app.overrides):
            s.clear()
        app.schedule()

    def on_click(self, e):
        if self.tv.identify_region(e.x, e.y) == 'cell' and self.tv.identify_column(e.x) == '#1':
            iid = self.tv.identify_row(e.y)
            if iid:
                self.toggle([iid])
                return 'break'

    def toggle(self, iids):
        fs = [f for iid in iids for f in self.files_of(iid)]
        if not fs:
            return
        checked = self.app.checked
        on = not all(f.src in checked for f in fs)
        for f in fs:
            (checked.add if on else checked.discard)(f.src)
        self.app.schedule()

    def reassign(self):
        """選んだファイルの本番局を手で指定する（空欄で自動に戻す）"""
        app = self.app
        fs = self.selected_files()
        if not fs:
            messagebox.showinfo('局を振り分け', '振り分けるファイル（またはフォルダ）を選んでください。')
            return
        nodes = sorted({f.node for f in app.visible() if f.src in app.checked and f.node})
        dlg = tk.Toplevel(app.root)
        dlg.title('局を振り分け')
        dlg.transient(app.root)
        dlg.grab_set()
        ttk.Label(dlg, padding=8, text=f'{len(fs)} ファイルの本番局を指定します。\n'
                  '既存の局を選ぶか、新しい局名を入力してください。空欄にすると自動に戻します。'
                  ).pack(anchor='w')
        var = tk.StringVar(value=fs[0].node if fs[0].src in app.manual else '')
        cb = ttk.Combobox(dlg, textvariable=var, values=nodes, width=40)
        cb.pack(padx=8, fill='x')
        cb.focus_set()

        def ok(_=None):
            v = var.get().strip()
            for f in fs:
                if v:
                    app.manual[f.src] = v
                else:
                    app.manual.pop(f.src, None)
            dlg.destroy()
            app.schedule()
        row = ttk.Frame(dlg, padding=8)
        row.pack(fill='x')
        ttk.Button(row, text='キャンセル', command=dlg.destroy).pack(side='right')
        ttk.Button(row, text='OK', command=ok).pack(side='right', padx=4)
        dlg.bind('<Return>', ok)
        dlg.bind('<Escape>', lambda e: dlg.destroy())

    # ------------------------------------------------------------ 表示
    def fill(self):
        app = self.app
        rows, dirs = [], defaultdict(list)
        for f in app.visible():
            dirs[str(Path(f.relpath).parent)].append(f)
        for d, fs in dirs.items():
            n = sum(f.src in app.checked for f in fs)
            mark = ON if n == len(fs) else OFF if n == 0 else PART
            nodes = uniq(f.node for f in fs if f.src in app.checked)
            rows.append(('dir:' + d, '', d, (mark, ', '.join(x or '（未割り当て）' for x in nodes),
                                            '', ''), ()))
            for f in fs:
                on = f.src in app.checked
                node = (f.node or '（未割り当て）') + ('（手動）' if f.src in app.manual else '') \
                    if on else ''
                enc = f.encoding + (' BOM' if f.bom else '') + \
                    (' CRLF' if '\r\n' in f.text else ' LF')
                tags = () if on else ('off',)
                if on and not f.node:
                    tags = ('unassigned',)
                rows.append((f.src, 'dir:' + d, f.name,
                             (ON if on else OFF, node, TYPE_LABEL[f.node_type], enc), tags))
        refill(self.tv, rows)
