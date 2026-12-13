"""本番の局の決定（フォルダ・種別・自局ID）と、本番局 → 検証環境の局の割り当て"""
from __future__ import annotations

import re
from collections import defaultdict

from .extract import extract
from .model import FILE_RE, ScriptFile


# ---------------------------------------------------------------- 本番の局
def node_ids(f: ScriptFile, rules: dict) -> set[str]:
    """ファイル中の自局ID（rules で node_id: true のキーの自局値）"""
    sub = {'keys': {k: v for k, v in rules['keys'].items() if v.get('node_id')}}
    return {h.value for h in extract([f], sub).hits if not h.ref and not h.note}


def assign_nodes(files: list[ScriptFile], rules: dict,
                 manual: dict[str, str] | None = None) -> tuple[dict[str, str], list[str]]:
    """各ファイルの本番局（f.node）を決め、{局: 種別} と警告を返す

    基本はフォルダ名。1フォルダに LTE と NR があれば種別で分け、
    同じ種別で自局IDが複数あればIDで分ける（IDのないファイルは未割り当て ''）。
    manual（src → 局名）はGUIでの手動振り分けで、自動より優先する。
    """
    manual = manual or {}
    warnings = []
    ids = {f.src or f.relpath: node_ids(f, rules) for f in files}
    fid = lambda f: f.src or f.relpath
    by_folder = defaultdict(list)
    for f in files:
        by_folder[f.folder].append(f)
    for folder, fs in by_folder.items():
        types = sorted({f.node_type for f in fs if f.node_type})
        nodes = set()
        for t in types:
            tf = [f for f in fs if f.node_type == t]
            tids = set().union(*(ids[fid(f)] for f in tf))
            base = f'{folder} ({t.upper()})' if len(types) > 1 else folder
            for f in tf:
                if len(tids) <= 1:
                    f.node = base
                elif len(ids[fid(f)]) == 1:
                    f.node = f'{base} #{next(iter(ids[fid(f)]))}'
                else:
                    f.node = ''
                if f.node:
                    nodes.add(f.node)
        for f in fs:            # ファイル名が規則外のもの
            if not f.node_type:
                f.node = next(iter(nodes)) if len(nodes) == 1 else (folder if not nodes else '')
    for f in files:
        if fid(f) in manual:
            f.node = manual[fid(f)]

    node_types: dict[str, str] = {}
    by_node = defaultdict(list)
    for f in files:
        if f.node:
            by_node[f.node].append(f)
        else:
            warnings.append(f'{f.relpath}: 局を決められません（手動で振り分けてください）')
    for n, fs in by_node.items():
        ts = sorted({f.node_type for f in fs if f.node_type})
        if len(ts) > 1:
            warnings.append(f'局 {n} に LTE と NR のファイルが混在しています')
        elif not ts:
            warnings.append(f'局 {n} の種別が分かりません（L-/NR- のファイルがない）')
        node_types[n] = ts[0] if len(ts) == 1 else ''
        # ファイル名のIDと中身の突き合わせ（確認のみ）
        nid = set().union(*(ids[fid(f)] for f in fs))
        lens = {len(v) for v in nid}
        for f in fs:
            m = FILE_RE.match(f.name)
            if not m or not nid:
                continue
            for tok in re.findall(r'(?<!\d)\d+(?!\d)', m['rest']):
                if len(tok) in lens and tok not in nid:
                    warnings.append(f'{f.relpath}: ファイル名の {tok} が中身の自局ID'
                                    f'（{", ".join(sorted(nid))}）と一致しません')
    return node_types, warnings


# ---------------------------------------------------------------- 対応表
def map_nodes(node_types: dict[str, str], env: dict,
              keep: dict[str, str] | None = None) -> dict[str, str]:
    """本番の局 → 検証環境の局。keep（GUIでの選択）を優先し、残りは種別が一致する局を定義順に割り当てる。
    割り当てられない局は結果に含めない"""
    keep = keep or {}
    mapping, used = {}, set()
    for n, t in node_types.items():
        lab = keep.get(n)
        if lab in env['nodes'] and env['nodes'][lab]['type'] == t and lab not in used:
            mapping[n] = lab
            used.add(lab)
    for n, t in node_types.items():
        if n in mapping:
            continue
        free = [l for l, d in env['nodes'].items() if d['type'] == t and l not in used]
        if free:
            mapping[n] = free[0]
            used.add(free[0])
    return mapping
