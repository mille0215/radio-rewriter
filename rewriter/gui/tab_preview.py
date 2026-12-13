"""5. プレビュータブ：出力ファイルの一覧と、変更行の前後だけの差分表示（該当箇所を強調）

表示の約束:
  -/+ 行   置換される行（赤＝本番値、緑＝検証値）
  黄色     抽出したが置換しない値（セット外の参照・形式不一致など）。行末に理由
  灰色     前後1行の文脈。離れた箇所の間は ⋮
"""
from __future__ import annotations

import tkinter as tk
from collections import defaultdict
from tkinter import ttk

from .common import make_tree, refill, uniq


class PreviewTab:
    def __init__(self, app):
        self.app = app
        self.frame = tab = ttk.Frame(app.nb, padding=6)
        app.nb.add(tab, text='5. プレビュー・出力')
        pw = ttk.PanedWindow(tab, orient='horizontal')
        pw.pack(fill='both', expand=True)

        left = ttk.Frame(pw)
        fr, tv = make_tree(left, [('n', '置換'), ('k', '据置')], [50, 50],
                           show='tree headings', height=20)
        tv.heading('#0', text='出力ファイル', anchor='w')
        tv.column('#0', width=280, stretch=True)
        fr.pack(fill='both', expand=True)
        tv.bind('<<TreeviewSelect>>', self.on_select)
        self.tv = tv
        pw.add(left, weight=1)

        right = ttk.Frame(pw)
        txt = tk.Text(right, wrap='none', font=app.mono, state='disabled')
        ys = ttk.Scrollbar(right, orient='vertical', command=txt.yview)
        xs = ttk.Scrollbar(right, orient='horizontal', command=txt.xview)
        txt.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        xs.pack(side='bottom', fill='x')
        ys.pack(side='right', fill='y')
        txt.pack(fill='both', expand=True)
        bold = (app.mono[0], app.mono[1], 'bold')
        txt.tag_configure('hdr', font=bold, spacing1=4, spacing3=4)
        txt.tag_configure('ctx', foreground='#666')
        txt.tag_configure('gap', foreground='#999')
        txt.tag_configure('del', background='#fde8e8')
        txt.tag_configure('add', background='#e6f6e6')
        txt.tag_configure('delhl', background='#f5a3a3', font=bold)
        txt.tag_configure('addhl', background='#8fd68f', font=bold)
        txt.tag_configure('keep', background='#fff2a8')
        txt.tag_configure('note', foreground='#a60')
        self.txt = txt
        pw.add(right, weight=3)

    def fill(self):
        st = self.app.st
        cur = self.tv.selection()
        rows, by_lab = [], defaultdict(list)
        for f in st.files:
            by_lab[st.node_map.get(f.node)].append(f)
        for lab, fs in by_lab.items():
            name = st.env['nodes'][lab]['name'] if lab else '（検証局なし）'
            rows.append(('lab:' + str(lab), '', name, ('', ''), ()))
            for f in fs:
                hs = [h for h in st.res.hits if h.file is f]
                n = sum(1 for h in hs if h.target and h.target != h.value)
                rows.append((f.src, 'lab:' + str(lab), st.out_names[f.relpath],
                             (n, sum(1 for h in hs if not h.target)), ()))
        refill(self.tv, rows)
        if not self.tv.selection():
            first = next((r[0] for r in rows if r[1]), None)
            if first:
                self.tv.selection_set(first)
        if tuple(self.tv.selection()) == tuple(cur):
            self.on_select()

    def on_select(self, _=None):
        st, t = self.app.st, self.txt
        t.configure(state='normal')
        t.delete('1.0', 'end')
        sel = self.tv.selection()
        fs = [f for iid in sel for f in st.files if f.src == iid]
        if not fs:   # 局を選んだときはその局の全ファイル
            labs = [i[4:] for i in sel if i.startswith('lab:')]
            fs = [f for f in st.files if str(st.node_map.get(f.node)) in labs]
        for f in fs:
            self.render_file(f)
        t.configure(state='disabled')

    def render_file(self, f):
        st, t = self.app.st, self.txt
        lab = st.node_map.get(f.node)
        dest = f'{st.env["nodes"][lab]["name"] if lab else "?"}/{st.out_names[f.relpath]}'
        t.insert('end', f'{f.relpath}  →  {dest}\n', 'hdr')
        by_line = defaultdict(list)
        for h in sorted((h for h in st.res.hits if h.file is f), key=lambda h: h.start):
            by_line[h.line - 1].append(h)
        if not by_line:
            t.insert('end', '  （書き換え箇所なし）\n\n', 'ctx')
            return
        lines = f.text.split('\n')
        starts = [0]
        for ln in lines:
            starts.append(starts[-1] + len(ln) + 1)
        show = sorted({j for i in by_line for j in (i - 1, i, i + 1) if 0 <= j < len(lines)})
        prev = -1
        for i in show:
            if i != prev + 1:
                t.insert('end', '      ⋮\n', 'gap')
            prev = i
            ln = lines[i].rstrip('\r')
            if i in by_line:
                self._render_hit_line(i, ln, starts[i], by_line[i])
            else:
                t.insert('end', f'{i + 1:>5}   {ln}\n', 'ctx')
        t.insert('end', '\n')

    def _render_hit_line(self, i, ln, line_start, hs):
        t = self.txt
        changed = {id(h) for h in hs if h.target and h.target != h.value}
        segs, pos = [], 0     # (行内の開始, 終了, hit)。重なりは先のものを優先
        for h in hs:
            s, e = h.start - line_start, min(h.end - line_start, len(ln))
            if s >= pos:
                segs.append((s, e, h))
                pos = e
        notes = uniq(h.note for h in hs if not h.target and h.note)
        if not changed:
            t.insert('end', f'{i + 1:>5}   ')
            pos = 0
            for s, e, h in segs:
                t.insert('end', ln[pos:s])
                t.insert('end', ln[s:e], 'keep')
                pos = e
            t.insert('end', ln[pos:])
            t.insert('end', '   ← ' + ('／'.join(notes) or '変更なし') + '\n', 'note')
            return
        for sign, base, hl in (('-', 'del', 'delhl'), ('+', 'add', 'addhl')):
            t.insert('end', f'{i + 1:>5} {sign} ', base)
            pos = 0
            for s, e, h in segs:
                t.insert('end', ln[pos:s], base)
                if id(h) in changed:
                    t.insert('end', ln[s:e] if sign == '-' else h.target, hl)
                else:
                    t.insert('end', ln[s:e], 'keep')
                pos = e
            t.insert('end', ln[pos:], base)
            if sign == '+' and notes:
                t.insert('end', '   ← ' + '／'.join(notes), 'note')
            t.insert('end', '\n')
