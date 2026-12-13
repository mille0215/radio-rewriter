"""出力パネル（プレビュータブの下段）：残存検査の表示、出力形式、出力前の確認と書き出し

出力を止める条件: 対象なし／局が未割り当て／検証局がない／出力ファイル名の重なり／残存（強制しない限り）
確認だけする条件: 残存の強制出力、未判断の未分類IP、警告
"""
from __future__ import annotations

import os
import subprocess
import tkinter as tk
from collections import defaultdict
from pathlib import Path
from tkinter import messagebox, ttk

import rewriter as rc


class OutputPanel:
    def __init__(self, app, parent):
        self.app = app
        self.force_var = tk.BooleanVar(value=False)
        self.zip_var = tk.BooleanVar(value=False)
        bottom = ttk.Frame(parent)
        bottom.pack(fill='x', pady=(6, 0))
        ttk.Label(bottom, text='残存検査').pack(anchor='w')
        self.left_lb = tk.Listbox(bottom, height=4, font=app.mono)
        self.left_lb.pack(fill='x')
        row = ttk.Frame(bottom)
        row.pack(fill='x', pady=(6, 0))
        ttk.Checkbutton(row, text='残存があっても出力する', variable=self.force_var).pack(side='left')
        ttk.Button(row, text='出力', command=self.do_output).pack(side='right')
        ttk.Radiobutton(row, text='zip', variable=self.zip_var, value=True).pack(side='right',
                                                                               padx=(0, 16))
        ttk.Radiobutton(row, text='フォルダ', variable=self.zip_var, value=False).pack(side='right')
        ttk.Label(row, text='出力形式').pack(side='right', padx=4)

    def fill(self):
        problems = self.app.st.problems
        self.left_lb.delete(0, 'end')
        for p in problems or ['問題なし']:
            self.left_lb.insert('end', p)
        self.left_lb.configure(foreground='#c00' if problems else '#060')

    # ------------------------------------------------------------ 出力前の確認
    def blocking_errors(self, st) -> list[str]:
        errs = []
        if not st.files:
            errs.append('対象のファイルがありません。')
        if any(not f.node for f in st.files):
            errs.append('本番局が決まっていないファイルがあります（1. 入力 で振り分け）。')
        missing = [n for n in st.node_types if n not in st.node_map]
        if missing:
            errs.append('検証環境の局が割り当てられていない本番局があります: ' + ', '.join(missing))
        dests = defaultdict(list)
        for f in st.files:
            if f.node in st.node_map:
                dests[(st.node_map[f.node], st.out_names[f.relpath].lower())].append(f.relpath)
        dup = [v for v in dests.values() if len(v) > 1]
        if dup:
            errs.append('出力先のファイル名が重なります: ' + ' / '.join(', '.join(v) for v in dup))
        return errs

    def confirm(self, st) -> bool:
        if st.problems:
            if not self.force_var.get():
                messagebox.showerror('出力しません', f'本番値の残存が {len(st.problems)} 件あります。\n'
                                     'ルールまたは対応表を見直してください。\n\n'
                                     + '\n'.join(st.problems[:10]))
                return False
            if not messagebox.askyesno('確認', f'残存が {len(st.problems)} 件ありますが出力しますか？',
                                       icon='warning'):
                return False
        unc = self.app.check.unresolved()
        warns = self.app.check.warns
        notes = []
        if unc:
            notes.append(f'未判断の未分類IPが {len(unc)} 件あります（書き換えていません）: '
                         + ', '.join(unc[:5]) + (' …' if len(unc) > 5 else ''))
        if warns:
            notes.append(f'警告が {len(warns)} 件あります。')
        return not notes or messagebox.askyesno('確認', '\n'.join(notes) + '\n\n出力しますか？',
                                                icon='warning')

    # ------------------------------------------------------------ 書き出し
    def do_output(self):
        app = self.app
        app.recompute()       # 直前の状態で確定させる（ファイルは読み直さない）
        st = app.st
        errs = self.blocking_errors(st)
        if errs:
            messagebox.showerror('出力できません', '\n'.join(errs))
            return
        if not self.confirm(st):
            return

        as_zip = self.zip_var.get()
        out_dir = rc.output_dir(Path(app.out_var.get()), st.env_name)
        base, n = out_dir, 2
        taken = lambda d: d.exists() or d.with_name(d.name + '.zip').exists()
        while taken(out_dir):     # フォルダ・zip どちらかが既にあれば番号を付ける（上書きしない）
            out_dir, n = base.with_name(f'{base.name}_{n}'), n + 1
        try:
            dest = rc.write_output(st.files, st.outputs, st.out_names, st.node_map, st.env,
                                   out_dir, f'変換レポート {st.env_name}', as_zip=as_zip)
        except Exception as e:
            messagebox.showerror('出力に失敗', str(e))
            return
        app.status_var.set(f'出力しました: {dest}（{len(st.files)} ファイル＋レポート）')
        if messagebox.askyesno('出力完了', f'{dest}\nに {len(st.files)} ファイルと '
                               'report.html を出力しました。\n\nフォルダを開きますか？'):
            if as_zip:
                subprocess.run(['explorer', f'/select,{dest}'])
            else:
                os.startfile(dest)
