"""Save the experiment scripts and the raw kernel output from the agent's scratch folder (owner's approval, 2026-12-16)."""
import ast, csv, glob, hashlib, json, os, re, shutil, time
LV = os.path.expanduser('~/lv'); os.chdir(LV)
EXP = os.path.expanduser('~/mnt/OpenWAM/Source/LightVE/experiments')
ACT = os.path.expanduser('~/mnt/OpenWAM-data/active'); RAW = os.path.join(ACT, 'light_ve_raw_runs_and_scripts_until_20261216')
assert not os.path.exists(EXP) and not os.path.exists(RAW)
os.makedirs(EXP); os.makedirs(RAW)
day = lambda f: time.strftime('%Y-%m-%d', time.gmtime(os.path.getmtime(f)))
scripts = sorted(f for f in glob.glob('*.py') if f != 'save_process.py') + sorted(glob.glob('run_*.sh'))
raws = sorted(glob.glob('*.jsonl')) + sorted(glob.glob('c_*.json')) + sorted(glob.glob('g_*.json')) + sorted(glob.glob('cells_*.json')) + sorted(glob.glob('*.log'))
bins = sorted(f for f in glob.glob('light_ve*') if '.' not in f)
# result folders whose runs.csv shares argument strings with a raw file
fargs = {}
for d in sorted(glob.glob(os.path.join(ACT, 'light_ve_*'))):
    p = os.path.join(d, 'runs.csv')
    if os.path.exists(p):
        try:
            with open(p, newline='', encoding='utf-8', errors='replace') as fh:
                rd = csv.DictReader(fh); a = {r['args'] for r in rd if r.get('args')} if 'args' in (rd.fieldnames or []) else set()
        except Exception: a = set()
        if a: fargs[os.path.basename(d)] = a
def raw_args(f):
    a = set()
    if f.endswith('.jsonl'):
        for l in open(f):
            try: r = json.loads(l)
            except Exception: continue
            if isinstance(r, dict) and r.get('args'): a.add(r['args'])
    return a
rawdirs = {}
for f in raws:
    a = raw_args(f); rawdirs[f] = sorted(d for d, s in fargs.items() if a and len(a & s) >= max(1, min(len(a), len(s)) // 2))
info = {}
for f in scripts:
    s = open(f, encoding='utf-8', errors='replace').read(); doc = ''
    if f.endswith('.py'):
        try: doc = (ast.get_docstring(ast.parse(s)) or '').split('\n')[0]
        except Exception: doc = ''
    rw = sorted(set(re.findall(r'[\w]+\.jsonl|\bc_\w+\.json|\bg_\w\.json|cells_\w+\.json', s)) & set(raws))
    dirs = set(re.findall(r'light_ve_[a-z0-9_]+_2026\d{4}', s))
    for r in rw: dirs |= set(rawdirs.get(r, []))
    exe = sorted(set(re.findall(r'lv/(light_ve\w*)', s)) & set(bins))
    info[f] = (day(f), doc, exe, rw, sorted(dirs))
for f in scripts: shutil.copy2(f, os.path.join(EXP, f))
for f in raws: shutil.copy2(f, os.path.join(RAW, f))
esc = lambda t: t.replace('|', '/')
L = ['# 実験のスクリプト（計算を回したもの、文書と表を作ったもの）', '',
 '運営者の言葉（2026-12-16）：「実験のプロセスそのものが資産」。ここには、2026-12-11〜12-16に計算核 `light_ve` で行った実験の、計算を回したスクリプトと、結果の文書・表を作ったスクリプトを、**実行したときのまま**置いています。直していません。', '',
 '- もとの場所は、PCの中のClaudeの作業場所（`device_bash` の `~/lv`。運営者からは見えない所）でした。スクリプトの中の `~/lv/...` はその場所です。そのままでは動きません。動かすには、計算核を `Source/LightVE/light_ve.cpp` から作り、`LIGHT_VE_EXE` と生の出力の場所を合わせます。',
 '- 生の出力（計算核の出力の全部）は `OpenWAM-data/active/light_ve_raw_runs_and_scripts_until_20261216` にあります。',
 '- 結果（文書 `REPORT.md` と `runs.csv`）は `OpenWAM-data/active/light_ve_*` の各フォルダにあります。下の表の「結果のフォルダ」は、スクリプトの中の名前と、引数の突き合わせで自動で出したものです。空欄は、突き合わせできなかったものです（結果の文書を、スクリプトを残さずに作った実験があります）。',
 '- `box.py` は、実験の途中で2回書き足しています（箱の太さの行を追加）。`cat2.py`、`box3.py`、`box4.py` は `box.py` から作りました。',
 '- **これからの実験は、スクリプトと生の出力を、結果のフォルダに一緒に入れます**（`driver.py`、`report.py`、`runs_raw.jsonl`。最初の例は `light_ve_section2_box_70x146_20261216`）。ここには足しません。', '',
 '| スクリプト | 日付（UTC） | 何をしたか（スクリプトの先頭の説明） | 計算核の実行ファイル | 生の出力 | 結果のフォルダ |', '|---|---|---|---|---|---|']
for f in scripts:
    d, doc, exe, rw, dirs = info[f]; L.append(f'| `{f}` | {d} | {esc(doc)} | {" ".join(exe)} | {" ".join(rw)} | {"<br>".join(dirs)} |')
open(os.path.join(EXP, 'README.md'), 'w', encoding='utf-8', newline='\n').write('\n'.join(L) + '\n')
who = {r: sorted(f for f in scripts if r in info[f][3]) for r in raws}
sha = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()[:16]
M = ['# 計算核の生の出力（2026-12-11〜12-16の実験）', '',
 '- 目的: 運営者の言葉（2026-12-16）「実験のプロセスそのものが資産」を受けて、これまでClaudeの作業場所（PCの中の `device_bash` の `~/lv`。運営者からは見えない所）にしか無かった、計算核の出力の全部を保存する。運営者の承認（2026-12-16「はい。」）。',
 f'- 担当: Claude（Cowork）  実行ID: {time.strftime("%Y%m%dT%H%M%S", time.gmtime())}',
 '- 中身は、作業場所にあったファイルをそのまま写したもの。直していない。各実験の結果のフォルダ（`light_ve_*`）の `runs.csv` は、ここの出力から列を選んで作った表。',
 '- 計算を回したスクリプトは `OpenWAM/Source/LightVE/experiments` にある（対応表もそこ）。',
 '- `.jsonl` は1行が1回の計算。同じ計算を二度しないための控えを兼ねている（途中で止まっても続きから回せる）。`c_*.json`・`g_*.json` はカム角の総当たりなどの控え、`cells_*.json` はVANOSマップの変更案のセル、`.log` は初期の比較の出力。',
 '- 計算核の実行ファイルは保存していない（`Source/LightVE/light_ve.cpp` のGitの履歴から作り直せる）。名前と作った日は下の表。', '',
 '| ファイル | 大きさ | 行数 | 日付（UTC） | 書いた・読んだスクリプト | 結果のフォルダ（引数の突き合わせ） |', '|---|---|---|---|---|---|']
for f in raws:
    n = sum(1 for _ in open(f, errors='replace')) if f.endswith(('.jsonl', '.log')) else ''
    M.append(f'| `{f}` | {os.path.getsize(f)} | {n} | {day(f)} | {" ".join(who[f])} | {"<br>".join(rawdirs[f])} |')
M += ['', '## 計算核の実行ファイル（保存していない）', '', '| 名前 | 作った日（UTC） | 大きさ | sha256の先頭 |', '|---|---|---|---|']
for f in bins: M.append(f'| `{f}` | {day(f)} | {os.path.getsize(f)} | {sha(f)} |')
open(os.path.join(RAW, 'REPORT.md'), 'w', encoding='utf-8', newline='\n').write('\n'.join(M) + '\n')
print('scripts', len(scripts), 'raw', len(raws), 'bins', len(bins))
print('scripts with result folder:', sum(1 for f in scripts if info[f][4]), ' raw with folder:', sum(1 for f in raws if rawdirs[f]))
