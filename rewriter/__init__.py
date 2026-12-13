"""無線機スクリプト書き換えツール：コア処理（GUIなし）

処理の流れ:
  load_paths → assign_nodes → map_nodes → extract → build_mapping → apply
  → leftover_check → write_output

モジュール:
  model    データ構造・定数・コメントの塗りつぶし・形式チェック・YAML
  fileio   入力（ファイル・フォルダ・zip）と出力（フォルダ・zip・HTMLレポート）
  extract  XML / moshell からの値の抽出、未分類IPの検出
  nodes    本番局の決定、本番局 → 検証局の割り当て
  rewrite  対応表、置換、出力ファイル名、残存検査
  gui/     tkinter GUI
"""
from .extract import extract
from .fileio import (html_report, load_folder, load_paths, output_dir, output_entries,
                     write_output)
from .model import (FILE_RE, NOTE_BAD_FORMAT, Hit, Result, ScriptFile, check_value, line_of,
                    load_yaml, mask_comments, today)
from .nodes import assign_nodes, map_nodes, node_ids
from .rewrite import apply, build_mapping, leftover_check, new_filename

__all__ = [
    'FILE_RE', 'NOTE_BAD_FORMAT', 'Hit', 'Result', 'ScriptFile', 'apply', 'assign_nodes',
    'build_mapping',
    'check_value', 'extract', 'html_report', 'leftover_check', 'line_of', 'load_folder',
    'load_paths', 'load_yaml', 'map_nodes', 'mask_comments', 'new_filename', 'node_ids',
    'output_dir', 'output_entries', 'today', 'write_output',
]
