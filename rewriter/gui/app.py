"""GUI本体：画面の枠組み、共有する状態、全体の再計算

流れ: 環境選択 → 入力追加 → 局の対応付け → 対応表の確認・編集 → 未分類・警告の確認 → プレビュー → 出力
入力・選択・対応を変えるたびに全体を計算し直す（処理はすべて rewriter のコア）。
各タブは tab_*.py / output.py のクラスで、App の状態を読み書きし、変更後は schedule() を呼ぶ。
"""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from types import SimpleNamespace

import rewriter as rc

from .common import mono_font, uniq
from .output import OutputPanel
from .tab_check import CheckTab
from .tab_input import TkinterDnD, InputTab
from .tab_mapping import NodesTab, TableTab
from .tab_preview import PreviewTab

BASE = Path(__file__).resolve().parents[2]     # プロジェクト直下（config/ がある場所）


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title('無線機スクリプト書き換えツール')
        root.geometry('1200x780')
        root.minsize(900, 600)

        # 利用者の操作で決まる状態（再計算しても保つ）
        self.paths: list[str] = []            # 追加したファイル・フォルダ・zip
        self.files: list[rc.ScriptFile] = []  # 読み込んだ全ファイル
        self.hidden: set[str] = set()         # 一覧から外したファイル（src）
        self.checked: set[str] = set()        # 対象にするファイル（src）
        self.seen: set[str] = set()           # 一度でも一覧に出したファイル（既定チェックは初回だけ）
        self.manual: dict[str, str] = {}      # 手動振り分け src → 本番局
        self.keep: dict[str, str] = {}        # 局の対応の選択 本番局 → 検証局
        self.overrides: dict[tuple, str] = {} # 対応表の手修正 (本番局, キー, 本番値) → 検証値
        self.excluded: set[str] = set()       # 未分類で「対象外」とした値（このセッションのみ）
        self.st = None                        # 最新の計算結果（recompute が作る）
        self._pending = False

        self.env_var = tk.StringVar()
        self.out_var = tk.StringVar(value=str(BASE / 'out'))
        self.status_var = tk.StringVar()
        self.mono = mono_font()

        self._build()
        if self.load_config():
            self.recompute()

    # ------------------------------------------------------------ 画面
    def _build(self):
        top = ttk.Frame(self.root, padding=(8, 6))
        top.pack(fill='x')
        ttk.Label(top, text='検証環境').pack(side='left')
        self.env_cb = ttk.Combobox(top, textvariable=self.env_var, state='readonly', width=16)
        self.env_cb.pack(side='left', padx=(4, 16))
        self.env_cb.bind('<<ComboboxSelected>>', self.on_env_change)
        ttk.Label(top, text='出力先').pack(side='left')
        ttk.Entry(top, textvariable=self.out_var, width=50).pack(side='left', padx=4)
        ttk.Button(top, text='参照…', command=self.choose_out).pack(side='left')
        ttk.Button(top, text='設定・ファイルを再読込', command=self.reload_all).pack(side='right')

        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill='both', expand=True, padx=8)
        self.input = InputTab(self)
        self.nodes = NodesTab(self)
        self.table = TableTab(self)
        self.check = CheckTab(self)
        self.preview = PreviewTab(self)
        self.output = OutputPanel(self, self.preview.frame)

        bar = ttk.Frame(self.root, padding=(8, 4))
        bar.pack(fill='x')
        ttk.Label(bar, textvariable=self.status_var).pack(side='left')

    def choose_out(self):
        p = filedialog.askdirectory(title='出力先フォルダ', initialdir=self.out_var.get())
        if p:
            self.out_var.set(p)

    # ------------------------------------------------------------ 設定
    def load_config(self) -> bool:
        try:
            self.rules = rc.load_yaml(BASE / 'config/rules.yaml')
            self.envs = rc.load_yaml(BASE / 'config/environments.yaml')
        except Exception as e:
            messagebox.showerror('設定の読み込みに失敗', f'config/ の YAML を読めません。\n\n{e}')
            return False
        names = list(self.envs)
        self.env_cb['values'] = names
        if self.env_var.get() not in names:
            self.env_var.set(names[0] if names else '')
        return True

    def reload_all(self):
        if self.load_config():
            self.input.reload_files()

    def on_env_change(self, _=None):
        if self.overrides:
            self.overrides.clear()
            self.status_var.set('環境を変えたため、対応表の手修正を取り消しました')
        self.keep.clear()
        self.schedule()

    # ------------------------------------------------------------ 計算
    def visible(self):
        return [f for f in self.files if f.src not in self.hidden]

    def schedule(self):
        """操作が続いても計算は1回にまとめる"""
        if not self._pending:
            self._pending = True
            self.root.after_idle(self.recompute)

    def recompute(self):
        self._pending = False
        env_name = self.env_var.get()
        env = self.envs.get(env_name) or {'nodes': {}}
        sel = [f for f in self.visible() if f.src in self.checked]
        node_types, nwarn = rc.assign_nodes(sel, self.rules, self.manual)
        node_map = rc.map_nodes(node_types, env, self.keep)
        res = rc.extract(sel, self.rules)
        own = rc.build_mapping(res, env, node_map, self.overrides)
        res.warnings = uniq(nwarn + res.warnings)
        outputs = rc.apply(sel, res)
        out_names = {f.relpath: rc.new_filename(f, res, self.rules) for f in sel}
        problems = rc.leftover_check(sel, outputs, out_names, res, self.rules) if sel else []
        self.st = SimpleNamespace(env_name=env_name, env=env, files=sel, node_types=node_types,
                                  node_map=node_map, res=res, own=own, outputs=outputs,
                                  out_names=out_names, problems=problems)
        self.keep.update(node_map)
        for part in (self.input, self.nodes, self.table, self.check, self.preview, self.output):
            part.fill()
        self.fill_status()

    def fill_status(self):
        st = self.st
        n = sum(1 for h in st.res.hits if h.target and h.target != h.value)
        unc = len({v for _, _, v in st.res.unclassified if v not in self.excluded})
        self.status_var.set(
            f'対象 {len(st.files)} ファイル／{len(st.node_types)} 局　置換 {n} 箇所　'
            f'未分類 {unc}　警告 {len(self.check.warns)}　残存 {len(st.problems)}')

    # ------------------------------------------------------------ 表示用の名前
    def lab_label(self, lab):
        d = self.st.env['nodes'].get(lab)
        return f'{lab}（{d["name"]}）' if d else '（なし）'

    def key_label(self, key):
        return self.rules['keys'].get(key, {}).get('label', key)


def main():
    root = TkinterDnD.Tk() if TkinterDnD else tk.Tk()
    try:
        ttk.Style(root).theme_use('vista')
    except tk.TclError:
        pass
    App(root)
    root.mainloop()
