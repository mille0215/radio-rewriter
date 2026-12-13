"""入力（ファイル・フォルダ・zip の読み込み）と出力（フォルダ・zip、差分レポート）"""
from __future__ import annotations

import difflib
import zipfile
from pathlib import Path

from .model import FILE_RE, ScriptFile, today


# ---------------------------------------------------------------- 入力
def read_text(raw: bytes) -> tuple[str, str, bool]:
    bom = raw.startswith(b'\xef\xbb\xbf')
    if bom:
        raw = raw[3:]
    for enc in ('utf-8', 'cp932'):
        try:
            return raw.decode(enc), enc, bom
        except UnicodeDecodeError:
            pass
    return raw.decode('latin-1'), 'latin-1', bom


def make_file(raw: bytes, name: str, relpath: str, folder: str, src: str) -> ScriptFile:
    text, enc, bom = read_text(raw)
    m = FILE_RE.match(name)
    return ScriptFile(
        relpath=relpath, folder=folder, name=name, text=text, encoding=enc, bom=bom,
        kind='xml' if name.lower().endswith('.xml') else 'mos',
        node_type=('lte' if m['type'] == 'L' else 'nr') if m else '',
        src=src, node=folder, matched=bool(m))


def load_folder(root: Path) -> list[ScriptFile]:
    """フォルダ内の対象ファイル（ファイル名が規則に一致するもの）だけを読む"""
    files = []
    for p in sorted(root.rglob('*')):
        if p.is_file() and FILE_RE.match(p.name):
            files.append(make_file(p.read_bytes(), p.name, str(p.relative_to(root)),
                                   p.parent.name, str(p.resolve())))
    return files


def zip_name(info: zipfile.ZipInfo) -> str:
    """zip内のファイル名。UTF-8フラグがなければ utf-8 → cp932 の順に試す（日本語名対策）"""
    if info.flag_bits & 0x800:
        return info.filename
    raw = info.filename.encode('cp437')
    for enc in ('utf-8', 'cp932'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return info.filename


def zip_members(path: Path):
    """zip を解凍せずに読む: (zip内のパス, 中身) を返す。ディレクトリと __MACOSX は除く"""
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist():
            name = zip_name(info).replace('\\', '/')
            if info.is_dir() or name.endswith('/') or name.startswith('__MACOSX/'):
                continue
            yield name, zf.read(info)


def load_paths(paths) -> list[ScriptFile]:
    """ファイル・フォルダ・zip を読む（GUI用）。規則外のファイルも matched=False で含める。
    relpath は「追加したもの」の親からの相対パス（zip は zip名/中のパス。重複時は番号を付ける）。
    zip の直下にあるファイルの局名（folder）は zip名（拡張子なし）"""
    files, seen, names = [], set(), set()

    def add(raw, name, rel, folder, src):
        if src in seen:
            return
        seen.add(src)
        r, n = rel, 2
        while r in names:
            r, n = f'{rel} ({n})', n + 1
        names.add(r)
        files.append(make_file(raw, name, r, folder, src))

    for root in map(Path, paths):
        if root.is_file() and root.suffix.lower() == '.zip':
            zsrc = str(root.resolve())
            for inner, raw in zip_members(root):
                parts = inner.split('/')
                rel = str(Path(root.name, *parts))
                folder = parts[-2] if len(parts) > 1 else root.stem
                add(raw, parts[-1], rel, folder, f'{zsrc}::{inner}')
            continue
        items = sorted(p for p in root.rglob('*') if p.is_file()) if root.is_dir() else [root]
        for p in items:
            add(p.read_bytes(), p.name, str(p.relative_to(root.parent)), p.parent.name,
                str(p.resolve()))
    return files

# ---------------------------------------------------------------- 出力
def output_dir(base: Path, env_name: str) -> Path:
    return Path(base) / f'{env_name}_{today()}'


def output_entries(files, outputs, out_names, node_map, env: dict,
                   title: str) -> list[tuple[str, bytes]]:
    """出力する (相対パス '<検証局名>/<ファイル名>', 中身) の一覧。元の文字コード・BOMで符号化する"""
    entries = []
    for f in files:
        data = outputs[f.relpath].encode(f.encoding)
        entries.append((f'{env["nodes"][node_map[f.node]]["name"]}/{out_names[f.relpath]}',
                        (b'\xef\xbb\xbf' if f.bom else b'') + data))
    entries.append(('report.html', html_report(files, outputs, out_names, title).encode('utf-8')))
    return entries


def write_output(files, outputs, out_names, node_map, env: dict, out_dir: Path,
                 title: str, as_zip: bool = False) -> Path:
    """<out_dir>/<検証局名>/<書き換え後のファイル名> と report.html を書き、書いた先を返す。
    as_zip なら <out_dir>.zip を作り、中に <out_dir名>/... の同じ構成で入れる"""
    out_dir = Path(out_dir)
    entries = output_entries(files, outputs, out_names, node_map, env, title)
    if as_zip:
        dest = out_dir.with_name(out_dir.name + '.zip')
        dest.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dest, 'x', zipfile.ZIP_DEFLATED) as zf:
            for rel, data in entries:
                zf.writestr(f'{out_dir.name}/{rel}', data)
        return dest
    for rel, data in entries:
        p = out_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return out_dir

# ---------------------------------------------------------------- 差分レポート
def html_report(files, outputs, out_names, title: str) -> str:
    hd = difflib.HtmlDiff(wrapcolumn=90)
    parts = []
    for f in files:
        a, b = f.text.splitlines(), outputs[f.relpath].splitlines()
        if a != b:
            parts.append(hd.make_table(a, b, f.relpath, out_names[f.relpath],
                                       context=True, numlines=2))
    head = hd.make_file([], [], '', '').split('<body>')[0]
    return head + f'<body><h1>{title}</h1>' + '<hr>'.join(parts) + '</body></html>'
