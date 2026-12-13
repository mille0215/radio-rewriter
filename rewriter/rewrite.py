"""対応表の作成、置換、出力ファイル名、残存検査"""
from __future__ import annotations

import dataclasses
import re

from .extract import extract
from .model import FILE_RE, Result, ScriptFile, line_of, mask_comments


# ---------------------------------------------------------------- 対応表
def build_mapping(res: Result, env: dict, node_map: dict[str, str],
                  overrides: dict[tuple[str, str, str], str] | None = None):
    """overrides: GUIで手修正した (本番局, キー, 本番値) → 検証値。環境定義より優先する"""
    overrides = overrides or {}
    own: dict[tuple[str, str, str], str] = {}     # (本番局, キー, 本番値) → 検証値
    for h in res.hits:
        if h.ref or h.note:
            continue
        sig = (h.file.node, h.key, h.value)
        if sig in own:
            continue
        if sig in overrides:
            own[sig] = overrides[sig]
            continue
        if h.file.node not in node_map:
            res.warnings.append(f'局 {h.file.node or "（未割り当て）"} に検証環境の局が割り当てられていません')
            continue
        node = env['nodes'][node_map[h.file.node]]
        tv = node.get(h.key)
        if tv is None:
            res.warnings.append(f'検証環境の {node_map[h.file.node]} に {h.key} の定義がありません')
            continue
        if isinstance(tv, list):
            used = sum(1 for s in own if s[:2] == sig[:2])
            if used >= len(tv):
                res.warnings.append(f'{h.file.node} の {h.key} の本番値が検証環境の候補数（{len(tv)}）より多い')
                continue
            tv = tv[used]
        own[sig] = str(tv)
    by_value = {(k, v): t for (_, k, v), t in own.items()}
    for h in res.hits:
        if h.note:
            continue
        if h.ref:
            h.target = by_value.get((h.key, h.value))
            if h.target is None:
                h.note = 'セット外の参照（据え置き）'
        else:
            h.target = own.get((h.file.node, h.key, h.value))
    return own


# ---------------------------------------------------------------- 置換と出力名
def apply(files: list[ScriptFile], res: Result) -> dict[str, str]:
    out = {}
    for f in files:
        spans = sorted((h for h in res.hits if h.file is f and h.target), key=lambda h: h.start,
                       reverse=True)
        t = f.text
        for h in spans:
            t = t[:h.start] + h.target + t[h.end:]
        out[f.relpath] = t
    return out


def new_filename(f: ScriptFile, res: Result, rules: dict) -> str:
    m = FILE_RE.match(f.name)
    prefix, rest = (m['prefix'], m['rest']) if m else ('', f.name)
    for h in res.hits:
        if h.file.node == f.node and not h.ref and h.target \
                and rules['keys'][h.key].get('filename'):
            rest = re.sub(rf'(?<!\d){re.escape(h.value)}(?!\d)', h.target, rest)
    return prefix + rest


# ---------------------------------------------------------------- 残存検査
def leftover_check(files, outputs, out_names, res: Result, rules: dict) -> list[str]:
    problems = []
    prod = {}   # 本番値 → キー（literal_check の対象のみ。セット内の自局の値）
    for h in res.hits:
        if not h.ref and h.target and rules['keys'][h.key].get('literal_check'):
            prod[h.value] = h.key
    for f in files:
        masked = mask_comments(outputs[f.relpath], f.kind)
        for v, key in prod.items():
            for m in re.finditer(rf'(?<![\d.]){re.escape(v)}(?![\d.])', masked):
                problems.append(f'{f.relpath}:{line_of(masked, m.start())} {key} の本番値 {v} が残存')
            if re.search(rf'(?<![\d.]){re.escape(v)}(?![\d.])', out_names[f.relpath]):
                problems.append(f'{f.relpath}: ファイル名に {key} の本番値 {v} が残存')
    # 短い値（TACなど）は文脈付きで再抽出して確認
    re_files = [dataclasses.replace(f, text=outputs[f.relpath]) for f in files]
    again = extract(re_files, rules)
    mapped = {(h.file.node, h.key, h.value) for h in res.hits if not h.ref and h.target
              and h.value != h.target}
    for h in again.hits:
        if not h.ref and (h.file.node, h.key, h.value) in mapped:
            problems.append(f'{h.file.relpath}:{h.line} {h.key} の本番値 {h.value} が残存')
    return sorted(set(problems))
