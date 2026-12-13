r"""開発用：GUIなしで一括実行し、抽出結果の全件・未分類・警告・残存検査を表示して出力する

ルールの正規表現を調整するときや、変更前後の出力を比べるときに使う（利用者向けではない）。

使い方（プロジェクト直下で）:
  .venv\Scripts\python tools/run_demo.py samples 環境A out
  .venv\Scripts\python tools/run_demo.py set.zip 環境A out     （zip入力）
  .venv\Scripts\python tools/run_demo.py samples 環境A out.zip （zip出力。out/<環境名>_<日付>.zip）
"""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]     # プロジェクト直下（rewriter/ と config/ がある場所）
sys.path.insert(0, str(BASE))

import rewriter as rc  # noqa: E402


def main(src='samples', env_name='環境A', out='out'):
    rules = rc.load_yaml(BASE / 'config/rules.yaml')
    env = rc.load_yaml(BASE / 'config/environments.yaml')[env_name]
    if src.lower().endswith('.zip'):
        files = [f for f in rc.load_paths([src]) if f.matched]
    else:
        files = rc.load_folder(Path(src))
    node_types, node_warn = rc.assign_nodes(files, rules)
    node_map = rc.map_nodes(node_types, env)
    missing = [n for n in node_types if n not in node_map]
    if missing:
        print(f'検証環境の局が足りません: {", ".join(missing)}')
        return 1
    res = rc.extract(files, rules)
    res.warnings[:0] = node_warn
    rc.build_mapping(res, env, node_map)
    outputs = rc.apply(files, res)
    out_names = {f.relpath: rc.new_filename(f, res, rules) for f in files}

    print('== 局の対応 ==')
    for prod, lab in node_map.items():
        print(f'  {prod} → {lab}（{env["nodes"][lab]["name"]}）')

    print('\n== 抽出結果 ==')
    for h in sorted(res.hits, key=lambda h: (h.file.relpath, h.start)):
        kind = '参照' if h.ref else '自局'
        tgt = h.target if h.target else '-'
        print(f'  {h.file.relpath}:{h.line:<3} {h.key:<8} {kind} {h.value:>14} → {tgt:<14}'
              f' {h.note}')

    print('\n== 未分類のIP ==')
    for f, ln, v in res.unclassified or []:
        print(f'  {f.relpath}:{ln} {v}')
    if not res.unclassified:
        print('  なし')

    print('\n== 警告 ==')
    print('\n'.join('  ' + w for w in res.warnings) or '  なし')

    problems = rc.leftover_check(files, outputs, out_names, res, rules)
    print('\n== 残存検査 ==')
    print('\n'.join('  ' + p for p in problems) or '  問題なし')

    if problems:
        print('\n残存があるため出力しません')
        return 1
    as_zip = out.lower().endswith('.zip')
    out_dir = rc.output_dir(Path(out[:-4] if as_zip else out), env_name)
    dest = rc.write_output(files, outputs, out_names, node_map, env, out_dir,
                           f'変換レポート {env_name}', as_zip=as_zip)
    print(f'\n出力: {dest}')
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
