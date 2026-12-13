"""2. 局の対応タブ（本番局 → 検証局）と 3. 対応表タブ（自局の値・他局への参照、検証値の手修正）"""
from __future__ import annotations

from collections import defaultdict
from tkinter import messagebox, simpledialog, ttk

import rewriter as rc
from rewriter import NOTE_BAD_FORMAT

from .common import TYPE_LABEL, make_tree, refill, uniq


class NodesTab:
    def __init__(self, app):
        self.app = app
        self.frame = tab = ttk.Frame(app.nb, padding=6)
        app.nb.add(tab, text='2. 局の対応')
        ttk.Label(tab, text='本番の局ごとに、種別が一致する検証環境の局を選びます。'
                            '既に別の局に割り当て済みの局を選ぶと入れ替えます。').pack(anchor='w')
        fr, tv = make_tree(tab, [('prod', '本番局'), ('type', '種別'), ('files', 'ファイル数'),
                                 ('lab', '検証環境の局')], [220, 60, 80, 300], height=12)
        fr.pack(fill='both', expand=True, pady=6)
        tv.bind('<<TreeviewSelect>>', self.on_select)
        tv.tag_configure('missing', foreground='#c00')
        self.tv = tv
        row = ttk.Frame(tab)
        row.pack(fill='x')
        ttk.Label(row, text='選択中の本番局に割り当てる検証局').pack(side='left')
        self.lab_cb = ttk.Combobox(row, state='readonly', width=30)
        self.lab_cb.pack(side='left', padx=6)
        self.lab_cb.bind('<<ComboboxSelected>>', self.on_choose)
        self.choices: list[str] = []

    def fill(self):
        app, st = self.app, self.app.st
        cnt = defaultdict(int)
        for f in st.files:
            cnt[f.node] += 1
        rows = []
        for n, t in st.node_types.items():
            lab = st.node_map.get(n)
            rows.append((n, '', '', (n, TYPE_LABEL[t], cnt[n],
                                     app.lab_label(lab) if lab else '（割り当てられる局がありません）'),
                         () if lab else ('missing',)))
        refill(self.tv, rows)
        self.on_select()

    def on_select(self, _=None):
        app = self.app
        sel = self.tv.selection()
        if not sel or not app.st:
            self.lab_cb.set('')
            self.lab_cb['values'] = []
            return
        n = sel[0]
        t = app.st.node_types.get(n, '')
        self.choices = [l for l, d in app.st.env['nodes'].items() if d['type'] == t]
        self.lab_cb['values'] = [app.lab_label(l) for l in self.choices]
        cur = app.st.node_map.get(n)
        self.lab_cb.set(app.lab_label(cur) if cur else '')

    def on_choose(self, _=None):
        """選んだ検証局が他の本番局に割り当て済みなら入れ替える"""
        app = self.app
        sel = self.tv.selection()
        if not sel:
            return
        n, lab = sel[0], self.choices[self.lab_cb.current()]
        old = app.st.node_map.get(n)
        for m, l in list(app.keep.items()):
            if l == lab and m != n:
                if old:
                    app.keep[m] = old
                else:
                    del app.keep[m]
        app.keep[n] = lab
        app.schedule()


class TableTab:
    def __init__(self, app):
        self.app = app
        self.frame = tab = ttk.Frame(app.nb, padding=6)
        app.nb.add(tab, text='3. 対応表')
        pw = ttk.PanedWindow(tab, orient='vertical')
        pw.pack(fill='both', expand=True)

        up = ttk.Frame(pw)
        row = ttk.Frame(up)
        row.pack(fill='x')
        ttk.Label(row, text='自局の値（ダブルクリックで検証値を修正）').pack(side='left')
        ttk.Button(row, text='手修正を戻す', command=self.revert_override).pack(side='right')
        ttk.Button(row, text='検証値を修正…', command=self.edit_override).pack(side='right', padx=4)
        fr, tv = make_tree(up, [('prod', '本番局'), ('lab', '検証局'), ('key', '項目'),
                                ('pv', '本番値'), ('tv', '検証値'), ('n', '件数'),
                                ('note', '備考')], [150, 110, 130, 130, 130, 50, 200])
        fr.pack(fill='both', expand=True, pady=4)
        tv.bind('<Double-1>', lambda e: self.edit_override())
        tv.tag_configure('manual', foreground='#06c')
        tv.tag_configure('missing', foreground='#c00')
        self.map_tv = tv
        self.sigs: dict[str, tuple] = {}
        pw.add(up, weight=3)

        lo = ttk.Frame(pw)
        ttk.Label(lo, text='他局への参照（セット内の局の値なら同じ検証値、セット外なら据え置き）'
                  ).pack(anchor='w')
        fr, tv = make_tree(lo, [('key', '項目'), ('pv', '参照している値'), ('tv', '置換後'),
                                ('n', '件数'), ('where', '出現箇所')], [130, 130, 130, 50, 400],
                           height=6)
        fr.pack(fill='both', expand=True, pady=4)
        tv.tag_configure('keep', foreground='#a60')
        self.ref_tv = tv
        pw.add(lo, weight=2)

    def fill(self):
        app, st = self.app, self.app.st
        order = {k: i for i, k in enumerate(app.rules['keys'])}
        groups: dict[tuple, int] = {}
        for h in st.res.hits:
            if not h.ref and not h.note:
                sig = (h.file.node, h.key, h.value)
                groups[sig] = groups.get(sig, 0) + 1
        rows = []
        for sig in sorted(groups, key=lambda s: (s[0], order.get(s[1], 99))):
            node, key, pv = sig
            tv = st.own.get(sig)
            note, tags = '', ()
            if sig in app.overrides:
                note, tags = '手修正', ('manual',)
            elif tv is None:
                note, tags = '検証値がありません（置換しない）', ('missing',)
            lab_name = st.env['nodes'].get(st.node_map.get(node), {}).get('name', '-')
            rows.append((repr(sig), '', '', (node, lab_name, app.key_label(key), pv, tv or '',
                                             groups[sig], note), tags))
        refill(self.map_tv, rows)
        self.sigs = {repr(s): s for s in groups}

        refs = defaultdict(list)
        for h in st.res.hits:
            if h.ref and h.note != NOTE_BAD_FORMAT:
                refs[(h.key, h.value, h.target)].append(h)
        rows = []
        for (key, pv, tgt), hs in sorted(refs.items(), key=lambda kv: (order.get(kv[0][0], 99),
                                                                         kv[0][1])):
            where = ', '.join(uniq(f'{h.file.name}:{h.line}' for h in hs))
            rows.append((repr((key, pv, tgt)), '', '',
                         (app.key_label(key), pv, tgt or '据え置き', len(hs), where),
                         () if tgt else ('keep',)))
        refill(self.ref_tv, rows)

    def edit_override(self):
        app = self.app
        sel = self.map_tv.selection()
        if not sel:
            return
        sig = self.sigs[sel[0]]
        k = app.rules['keys'][sig[1]]
        cur = app.st.own.get(sig, '')
        v = simpledialog.askstring('検証値を修正',
                                   f'{sig[0]} の {k.get("label", sig[1])}\n本番値 {sig[2]} の置換先',
                                   initialvalue=cur, parent=app.root)
        if v is None or not v.strip():
            return
        v = v.strip()
        if not rc.check_value(v, k.get('check')):
            messagebox.showerror('形式が違います', f'{v} は {k.get("check")} の形式ではありません。')
            return
        app.overrides[sig] = v
        app.schedule()

    def revert_override(self):
        for iid in self.map_tv.selection():
            self.app.overrides.pop(self.sigs[iid], None)
        self.app.schedule()
