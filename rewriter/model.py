"""データ構造・共通の定数と小道具（コメントの塗りつぶし、値の形式チェック、YAML）"""
from __future__ import annotations

import datetime as _dt
import ipaddress
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

NOTE_BAD_FORMAT = '形式不一致のため置換しない'   # Hit.note：形式チェックに落ちた値
FILE_RE = re.compile(r'^(?P<prefix>(?P<type>L|NR)-\d+_)(?P<rest>.*)$')


# ---------------------------------------------------------------- データ構造
@dataclass
class ScriptFile:
    relpath: str            # 入力内の相対パス（表示用）
    folder: str             # 局名（フォルダ名）
    name: str               # ファイル名
    text: str
    encoding: str = 'utf-8'
    bom: bool = False
    kind: str = ''          # xml / mos
    node_type: str = ''     # lte / nr / ''（ファイル名が規則外）
    src: str = ''           # 元ファイルの識別子（絶対パス）
    node: str = ''          # 本番の局（assign_nodes で決める。'' は未割り当て）
    matched: bool = True    # ファイル名が L-数字_ / NR-数字_ に一致するか

@dataclass
class Hit:
    file: ScriptFile
    key: str
    value: str
    start: int
    end: int
    ref: bool
    line: int
    target: str | None = None
    note: str = ''

@dataclass
class Result:
    hits: list[Hit] = field(default_factory=list)
    unclassified: list[tuple[ScriptFile, int, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

# ---------------------------------------------------------------- コメントの塗りつぶし
def _blank(m: re.Match) -> str:
    return re.sub(r'[^\n]', ' ', m.group(0))

def mask_comments(text: str, kind: str) -> str:
    """コメントを同じ文字数の空白にする（位置がずれない）"""
    if kind == 'xml':
        return re.sub(r'<!--.*?-->', _blank, text, flags=re.S)
    return re.sub(r'(?m)(?:^|(?<=\s))#.*$', _blank, text)


def line_of(text: str, pos: int) -> int:
    return text.count('\n', 0, pos) + 1

def check_value(v: str, kind: str | None) -> bool:
    if kind == 'int':
        return v.isdigit()
    if kind == 'ipv4':
        try:
            ipaddress.IPv4Address(v)
            return True
        except ValueError:
            return False
    return True

# ---------------------------------------------------------------- 設定・日付
def load_yaml(p: Path) -> dict:
    return yaml.safe_load(p.read_text(encoding='utf-8'))


def today() -> str:
    return _dt.date.today().isoformat()
