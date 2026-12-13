"""抽出：NETCONF XML / moshell から rules.yaml のルールで値の位置を取り出す。未分類IPの検出"""
from __future__ import annotations

import ipaddress
import re
import xml.etree.ElementTree as ET
import xml.parsers.expat

from .model import NOTE_BAD_FORMAT, Hit, Result, ScriptFile, check_value, line_of, mask_comments

NC_DELIM = ']]>]]>'
IPV4_RE = re.compile(r'(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])')
LINE_RE = re.compile(r'(?m)^.*$')
CMD_RE = re.compile(r'^\s*(?P<cmd>\S+)(?:\s+(?P<mo>\S+))?(?P<rest>.*)$')
BLOCK_START = re.compile(r'^cr(n|ne|en)$', re.I)
BLOCK_END = re.compile(r'^\s*end\s*$', re.I)


# ---------------------------------------------------------------- XML抽出
def _parse_with_spans(s: str):
    """expatで木を組み立て、各要素のテキスト範囲（文字位置）を記録する"""
    b = s.encode('utf-8')
    p = xml.parsers.expat.ParserCreate(namespace_separator='}')
    stack, spans, holder = [], {}, {}

    def start(name, attrs):
        tag = '{' + name if '}' in name else name
        el = ET.SubElement(stack[-1][0], tag) if stack else ET.Element(tag)
        stack.append((el, p.CurrentByteIndex))

    def end(name):
        el, st = stack.pop()
        ts, te = b.index(b'>', st) + 1, p.CurrentByteIndex
        if ts <= te:
            spans[el] = (len(b[:ts].decode()), len(b[:te].decode()))
        if not stack:
            holder['root'] = el

    def chars(data):
        el = stack[-1][0]
        if len(el):
            el[-1].tail = (el[-1].tail or '') + data
        else:
            el.text = (el.text or '') + data

    p.StartElementHandler, p.EndElementHandler = start, end
    p.CharacterDataHandler = chars
    p.Parse(b, True)
    return holder['root'], spans


def extract_xml(f: ScriptFile, masked: str, key: str, rules: list, ref: bool, res: Result):
    pos = 0
    for chunk in masked.split(NC_DELIM):
        body = chunk.strip()
        if body:
            lead = len(chunk) - len(chunk.lstrip())
            try:
                root, spans = _parse_with_spans(body)
            except xml.parsers.expat.ExpatError as e:
                res.warnings.append(f'{f.relpath}: XML解析エラー（{e}）')
                pos += len(chunk) + len(NC_DELIM)
                continue
            for r in rules:
                for el in root.findall(r['xpath']):
                    if el not in spans:
                        continue
                    ts, te = spans[el]
                    m = re.search(r.get('value', r'^\s*(?P<v>.*?)\s*$'), body[ts:te], re.S)
                    if m and m['v']:
                        s = pos + lead + ts + m.start('v')
                        res.hits.append(Hit(f, key, m['v'], s, s + len(m['v']), ref,
                                            line_of(masked, s)))
        pos += len(chunk) + len(NC_DELIM)


# ---------------------------------------------------------------- moshell抽出
def _mos_units(masked: str):
    """コマンド単位に分解: ('line', cmd, mo, mo_start, rest, rest_start) / ('block', mo, body, body_start)"""
    lines = [(m.start(), m.group(0)) for m in LINE_RE.finditer(masked)]
    i = 0
    while i < len(lines):
        off, ln = lines[i]
        m = CMD_RE.match(ln)
        if not m or not ln.strip():
            i += 1
            continue
        mo_start = off + m.start('mo') if m['mo'] else off
        yield ('line', m['cmd'], m['mo'] or '', mo_start, m['rest'], off + m.start('rest'))
        if BLOCK_START.match(m['cmd']):
            j = i + 1
            while j < len(lines) and not BLOCK_END.match(lines[j][1]):
                j += 1
            body_start = lines[i + 1][0] if i + 1 < len(lines) else off + len(ln)
            body_end = lines[j][0] if j < len(lines) else len(masked)
            yield ('block', m['mo'] or '', masked[body_start:body_end], body_start)
            i = j + 1
        else:
            i += 1


def extract_mos(f: ScriptFile, masked: str, key: str, rules: list, ref: bool, res: Result):
    def add(m, base):
        s = base + m.start('v')
        res.hits.append(Hit(f, key, m['v'], s, s + len(m['v']), ref, line_of(masked, s)))

    for u in _mos_units(masked):
        for r in rules:
            if u[0] == 'block' and 'block' in r:
                _, mo, body, bstart = u
                if re.search(r['block'], mo, re.I):
                    for m in re.finditer(r['pattern'], body, re.I):
                        add(m, bstart)
            elif u[0] == 'line':
                _, cmd, mo, mo_start, rest, rest_start = u
                if 'mo_name' in r:
                    for m in re.finditer(r['mo_name'], mo, re.I):
                        add(m, mo_start)
                elif 'cmd' in r and re.fullmatch(r['cmd'], cmd, re.I) \
                        and re.search(r['mo'], mo, re.I):
                    for m in re.finditer(r['pattern'], rest, re.I):
                        add(m, rest_start)

# ---------------------------------------------------------------- 抽出の実行
def extract(files: list[ScriptFile], rules: dict) -> Result:
    res = Result()
    for f in files:
        masked = mask_comments(f.text, f.kind)
        for key, k in rules['keys'].items():
            for ref, sect in ((False, k.get('own', {})), (True, k.get('ref', {}))):
                rs = sect.get(f.kind, [])
                if rs:
                    (extract_xml if f.kind == 'xml' else extract_mos)(f, masked, key, rs, ref, res)
    # 同じ位置の重複を除く
    seen, uniq = set(), []
    for h in res.hits:
        sig = (h.file.relpath, h.start, h.end)
        if sig not in seen:
            seen.add(sig)
            uniq.append(h)
    res.hits = uniq
    # 形式チェック・種別チェック
    for h in res.hits:
        k = rules['keys'][h.key]
        if not check_value(h.value, k.get('check')):
            h.note = NOTE_BAD_FORMAT
        nt = k.get('node_type', 'any')
        if not h.ref and nt != 'any' and h.file.node_type and nt != h.file.node_type:
            res.warnings.append(f'{h.file.relpath}:{h.line} {k["label"]} は {nt} 局の値だが、'
                                f'ファイル名の種別は {h.file.node_type}')
    # 未分類のIP
    det = rules.get('detect', {})
    nets = [ipaddress.ip_network(n) for n in det.get('prod_ranges', [])]
    ignore = set(det.get('ignore_values', []))
    covered = {(h.file.relpath, h.start) for h in res.hits}
    for f in files:
        masked = mask_comments(f.text, f.kind)
        for m in IPV4_RE.finditer(masked):
            v = m.group(0)
            if (f.relpath, m.start()) in covered or v in ignore:
                continue
            try:
                ip = ipaddress.IPv4Address(v)
            except ValueError:
                continue
            if any(ip in n for n in nets):
                res.unclassified.append((f, line_of(masked, m.start()), v))
    return res
