"""4. 未分類・警告タブ：ルール外の本番IP（対象外の判断）と、警告・形式不一致の一覧"""
from __future__ import annotations

from collections import defaultdict
from tkinter import ttk

from rewriter import NOTE_BAD_FORMAT

from .common import make_tree, refill

TITLE = '4. 未分類・警告'


class CheckTab:
    def __init__(self, app):
        self.app = app
        self.warns: list[str] = []      # 警告と形式不一致（出力時の確認・ステータスでも使う）
        self.frame = tab = ttk.Frame(app.nb, padding=6)
        app.nb.add(tab, text=TITLE)
        pw = ttk.PanedWindow(tab, orient='vertical')
        pw.pack(fill='both', expand=True)

        up = ttk.Frame(pw)
        row = ttk.Frame(up)
        row.pack(fill='x')
        ttk.Label(row, text='未分類のIP（どのルールにも当たらない本番IP範囲内の値。書き換えません）'
                  ).pack(side='left')
        ttk.Button(row, text='対象外にする／戻す', command=self.toggle_excluded).pack(side='right')
        fr, tv = make_tree(up, [('v', '値'), ('dec', '判断'), ('where', '出現箇所')],
                           [140, 80, 600], height=8)
        fr.pack(fill='both', expand=True, pady=4)
        tv.tag_configure('ex', foreground='#999')
        self.unc_tv = tv
        pw.add(up, weight=1)

        lo = ttk.Frame(pw)
        ttk.Label(lo, text='警告').pack(anchor='w')
        fr, tv = make_tree(lo, [('msg', '内容')], [900], height=8)
        fr.pack(fill='both', expand=True, pady=4)
        self.warn_tv = tv
        pw.add(lo, weight=1)

    def unresolved(self) -> list[str]:
        """「対象外」にしていない未分類の値"""
        st, ex = self.app.st, self.app.excluded
        return sorted({v for _, _, v in st.res.unclassified if v not in ex})

    def fill(self):
        app, st = self.app, self.app.st
        unc = defaultdict(list)
        for f, ln, v in st.res.unclassified:
            unc[v].append(f'{f.relpath}:{ln}')
        rows = [(v, '', '', (v, '対象外' if v in app.excluded else '未判断', ', '.join(ws)),
                 ('ex',) if v in app.excluded else ()) for v, ws in unc.items()]
        refill(self.unc_tv, rows)
        msgs = list(st.res.warnings)
        for h in st.res.hits:
            if h.note == NOTE_BAD_FORMAT:
                msgs.append(f'{h.file.relpath}:{h.line} {app.key_label(h.key)} の値 "{h.value}" が'
                            f'形式に合わないため置換しません')
        self.warns = msgs
        refill(self.warn_tv, [(str(i), '', '', (m,), ()) for i, m in enumerate(msgs)])
        n_unc = len(self.unresolved())
        app.nb.tab(self.frame, text=f'{TITLE}（{n_unc}/{len(msgs)}）' if n_unc or msgs else TITLE)

    def toggle_excluded(self):
        ex = self.app.excluded
        for v in self.unc_tv.selection():
            if v in ex:
                ex.discard(v)
            else:
                ex.add(v)
        self.fill()
        self.app.fill_status()
