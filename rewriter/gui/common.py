"""GUI共通の小道具：表示記号、等幅フォント選び、Treeview の作成と再描画"""
from __future__ import annotations

import tkinter.font as tkfont
from tkinter import ttk

ON, OFF, PART = '☑', '☐', '▣'
TYPE_LABEL = {'lte': 'LTE', 'nr': 'NR', '': '?'}


def uniq(items):
    """順序を保って重複を除く"""
    return list(dict.fromkeys(items))


def mono_font(size=10):
    """日本語が等幅で出るフォントを選ぶ"""
    fams = set(tkfont.families())
    name = next((f for f in ('BIZ UDゴシック', 'BIZ UDGothic', 'MS Gothic', 'ＭＳ ゴシック',
                             'Consolas') if f in fams), 'TkFixedFont')
    return (name, size)


def make_tree(parent, cols, widths, show='headings', height=10):
    """スクロールバー付きの Treeview。cols は [(列ID, 見出し)]。(枠, Treeview) を返す"""
    fr = ttk.Frame(parent)
    tv = ttk.Treeview(fr, columns=[c for c, _ in cols], show=show, height=height,
                      selectmode='extended')
    for (c, label), w in zip(cols, widths):
        tv.heading(c, text=label, anchor='w')
        tv.column(c, width=w, stretch=w > 150, anchor='w')
    sb = ttk.Scrollbar(fr, orient='vertical', command=tv.yview)
    tv.configure(yscrollcommand=sb.set)
    tv.pack(side='left', fill='both', expand=True)
    sb.pack(side='right', fill='y')
    return fr, tv


def all_iids(tv, parent=''):
    out = []
    for i in tv.get_children(parent):
        out.append(i)
        out.extend(all_iids(tv, i))
    return out


def refill(tv, rows):
    """rows: [(iid, 親iid, 表示名, 値, タグ)] で中身を入れ替える。開閉・選択・スクロール位置を保つ"""
    sel = set(tv.selection())
    opened = {i for i in all_iids(tv) if tv.item(i, 'open')}
    y = tv.yview()[0]
    tv.delete(*tv.get_children())
    for iid, parent, text, values, tags in rows:
        tv.insert(parent, 'end', iid=iid, text=text, values=values, tags=tags,
                  open=(iid in opened) or not opened)
    tv.selection_set([i for i in sel if tv.exists(i)])
    tv.yview_moveto(y)
