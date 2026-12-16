import csv, datetime, hashlib, os, statistics as st
A = os.path.expanduser('~/mnt/OpenWAM-data/active'); SRC = os.path.expanduser('~/mnt/OpenWAM/Source/LightVE')
S = {'D': 'port120_coolheaders_curtain065', 'C': 'delay140_curtain065'}
load = lambda name: {(float(r['rpm']), round(float(r['ro']), 2)): r for r in csv.DictReader(open(f'{A}/{name}/results.csv', encoding='utf-8'))}
err = lambda r: (float(r['inlet_pct']) / float(r['rf_ecu_pct']) - 1) * 100
conv = lambda r: float(r['converged']) == 1
out = f'{A}/light_ve_rail_icv_check_20261215'
assert not os.path.exists(os.path.join(out, 'REPORT.md'))
os.makedirs(out, exist_ok=True)
rows, txt = [], []
only = load('light_ve_stock_cam_rail_only_ro5_15_port120_coolheaders_curtain065_20261215')
for k, n in S.items():
    ref, nor, rail = load(f'light_ve_stock_cam_region_ref_{n}_20261212'), load(f'light_ve_stock_cam_region_norail_{n}_20261215'), load(f'light_ve_stock_cam_region_rail_icv_{n}_20261215')
    same = [c for c in nor if c[0] >= 2400]
    ndiff = sum(ref[c]['inlet_pct'] != nor[c]['inlet_pct'] or ref[c]['fresh_pct'] != nor[c]['fresh_pct'] for c in same)
    rpms, ros = sorted({c[0] for c in nor}), sorted({c[1] for c in nor})
    ok = lambda c: conv(nor[c]) and conv(rail[c])
    for c in sorted(nor, key=lambda c: (c[1], c[0])):
        rows.append({'setting': k, 'rpm': c[0], 'ro': c[1], 'table_pct': nor[c]['rf_ecu_pct'], 'in_spread': nor[c]['in_spread'], 'ex_spread': nor[c]['ex_spread'],
                     'inlet_no_rail_pct': nor[c]['inlet_pct'], 'inlet_rail_icv_pct': rail[c]['inlet_pct'], 'err_no_rail_pct': round(err(nor[c]), 2), 'err_rail_icv_pct': round(err(rail[c]), 2),
                     'fresh_no_rail_pct': nor[c]['fresh_pct'], 'fresh_rail_icv_pct': rail[c]['fresh_pct'], 'icv_pct': rail[c]['icv_pct'], 'a_thr_mm2': rail[c]['a_thr_mm2'], 'a_icv_mm2': rail[c]['a_icv_mm2'],
                     'cyl_spread_no_rail_pct': nor[c]['cyl_spread_pct'], 'cyl_spread_rail_icv_pct': rail[c]['cyl_spread_pct'], 'converged_both': int(ok(c)),
                     'inlet_rail_only_pct': only[c]['inlet_pct'] if k == 'D' and c in only else '', 'err_rail_only_pct': round(err(only[c]), 2) if k == 'D' and c in only else ''})
    txt += [f'### 設定{k}（`{" ".join(a for a in open(f"{A}/light_ve_stock_cam_region_rail_icv_{n}_20261215/REPORT.md", encoding="utf-8").read().split("`")[1].split() if "=" in a and not a.startswith(("name=", "rows=", "rpms=", "jobs=", "cache=", "budget=", "rail=")))}`）', '',
            f'等圧管なし（`rail=0`）の{len(same)}点（2400rpm以上）は、変更前の計算核（sha 370ba96b）の結果 `light_ve_stock_cam_region_ref_{n}_20261212` と流入空気・捕捉新気が{"すべて一致" if ndiff == 0 else str(ndiff) + "点で不一致"}。', '',
            '| RO（`kf_rf_soll` の行） | なし：差の中央値 | あり：差の中央値 | あり：差の範囲 | 差の大きさの中央値（なし → あり） | ICVを通った空気の割合 |', '|---|---|---|---|---|---|']
    for ro in ros:
        cs = [(r, ro) for r in rpms if ok((r, ro))]
        a, b = [err(nor[c]) for c in cs], [err(rail[c]) for c in cs]
        sh = st.median(float(rail[c]['icv_pct']) / float(rail[c]['inlet_pct']) * 100 for c in cs)
        txt.append(f'| {ro:g} | {st.median(a):+.1f}% | {st.median(b):+.1f}% | {min(b):+.0f}〜{max(b):+.0f}% | {st.median(map(abs, a)):.1f}% → {st.median(map(abs, b)):.1f}% | {sh:.0f}% |')
    txt += ['', '| 範囲 | 点数（両方収束） | 差の大きさの中央値（なし → あり） |', '|---|---|---|']
    for nm, sel in (('補正域の全体', lambda c: True), ('RO 1未満', lambda c: c[1] < 1), ('RO 1〜3.2', lambda c: 1 <= c[1] < 4), ('RO 5〜15', lambda c: 4 < c[1] < 16), ('RO 20〜30', lambda c: 16 < c[1] < 40), ('RO 45〜100', lambda c: c[1] > 40)):
        cs = [c for c in nor if sel(c) and ok(c)]
        txt.append(f'| {nm} | {len(cs)} | {st.median(abs(err(nor[c])) for c in cs):.1f}% → {st.median(abs(err(rail[c])) for c in cs):.1f}% |')
    wot = ' '.join(f"{int(r)}rpm {(float(rail[(r, 100.0)]['fresh_pct']) / float(nor[(r, 100.0)]['fresh_pct']) - 1) * 100:+.1f}%" for r in rpms)
    bad = '、'.join(f'{int(c[0])}rpm・RO {c[1]:g}' for c in sorted(nor) if not ok(c))
    txt += ['', f'- 全開（RO 100）の捕捉新気の変化（あり ÷ なし）：{wot}', f'- 未収束：{bad or "なし"}（上の中央値から除外）',
            f'- 気筒間のばらつき（最大 − 最小 ÷ 平均）の最大：なし {max(float(nor[c]["cyl_spread_pct"]) for c in nor if ok(c)):.1f}% → あり {max(float(rail[c]["cyl_spread_pct"]) for c in nor if ok(c)):.1f}%', '']
rp = sorted({c[0] for c in only})
txt += ['### 等圧管だけ（ICVの取り分を0にして、開口を全部スロットルに置く。設定D、RO 5〜15）', '', '| RO | なし | 等圧管だけ | 等圧管＋ICV |', '|---|---|---|---|']
nor, rail = load(f'light_ve_stock_cam_region_norail_{S["D"]}_20261215'), load(f'light_ve_stock_cam_region_rail_icv_{S["D"]}_20261215')
for ro in sorted({c[1] for c in only}):
    txt.append(f'| {ro:g} | {st.median(err(nor[(r, ro)]) for r in rp):+.1f}% | {st.median(err(only[(r, ro)]) for r in rp):+.1f}% | {st.median(err(rail[(r, ro)]) for r in rp):+.1f}% |')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16]
head = f'''# 等圧管とICVを計算核に入れたときの、充填効率表との照合

- 目的: 純正のVANOS角で、モデルの流入空気が `kf_rf_soll` より RO 5〜10 で12〜19%低く出る原因が、ICVの経路（等圧管）かどうかを確かめる（運営者の指摘、2026-12-15）。
- 担当: Claude（Cowork）  実行ID: {datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}
- 計算核: Source/LightVE/light_ve.cpp sha256 {sha(SRC + '/light_ve.cpp')}（`rail=1` で等圧管・分岐管・戻りホース・ICVを足す。既定の `rail=0` は変更前と同じ結果）。`sweep.py` sha256 {sha(SRC + '/sweep.py')}、`compare_stock.py` sha256 {sha(SRC + '/compare_stock.py')}
- 元の結果（どれも `compare_stock.py`、補正域180点＝RO 0.61〜100 の20行 × 2100〜5300rpm の9列、純正のVANOS角、960.5mbar・20℃）:
  - なし: `light_ve_stock_cam_region_norail_<設定>_20261215`
  - あり: `light_ve_stock_cam_region_rail_icv_<設定>_20261215`
  - 等圧管だけ: `light_ve_stock_cam_rail_only_ro5_15_port120_coolheaders_curtain065_20261215`（設定D、RO 5〜15 の36点）
- このフォルダ: `compare.csv`（セルごとの、なし／あり／等圧管だけ）と、この文書。上の結果フォルダの `results.csv` から作った。
- 比べる量: モデルの流入空気（ファンネル入口とICVを通った空気）÷ 表の値 − 1。基準は補正後のDME表。

## 足したもの（寸法と出所）

| 部品 | 寸法 | 出所 |
|---|---|---|
| 等圧管 | 内径21mm × 570mm。6本のランナーにつながり、両端は閉じている | 実測（`CSL_Simulator/docs/MODEL_SPEC.md`） |
| 分岐管（ランナー → 等圧管） | 内径10mm × 50mm。スロットルの10mm下流 | オーナー実測 2026-07-12（`EXHAUST_STABILIZATION_NOTES.md` Stage 71）。位置は `MODEL_SPEC.md` |
| 戻りホース（等圧管の中央 → ICV） | 内径21mm × 550mm | オーナー車は500〜600mm（`parameters/manifest.py`） |
| ICV | ホースのエアボックス側の端の絞り。面積はDMEの表から | `KL_AQ_ABS_LLS(KF_LLS_TV(N, KL_LFR_SOLL_MAX_LLS(N)))`。DMEは空気の要求を先にICVに渡し、余りをスロットルに渡す（TUNER `docs/ecu-logic/67-tuning-procedure.md` 1.2.4・1.3.2） |

- ICVの取り分は、2100〜5300rpmで130〜136mm²（開口の合計がそれより小さいセルでは、全部がICV）。スロットルの面積は「開口の合計 − ICVの取り分」で、合計は変えていない。
- ICVの流量係数はスロットルと同じ値（小開度0.69）。分岐管の出入りに縮流の係数は掛けていない。
- 既存のモデル（CSL_Simulator）は、分岐管を内径30mm（数値の都合）で入れている。この計算核は実測の内径10mmのまま入れた。

## 結果

差は「モデルの流入空気 ÷ 表の値 − 1」。中央値は2100〜5300rpmの9列（両方が収束した点）。

'''
tail = '''
## 寸法の感度（設定D、等圧管＋ICV、純正の角度。流入空気の変化）

| 変えたもの | 2700rpm・RO 5 | 2700rpm・RO 10 | 3900rpm・RO 10 |
|---|---|---|---|
| 格子 10mm → 5mm | +0.4% | +0.2% | +0.3% |
| 分岐管の内径 10 → 8mm | −5.9% | −3.2% | −4.7% |
| 分岐管の内径 10 → 12mm | +5.3% | +2.9% | +4.6% |
| 分岐管の長さ 50 → 30mm | +0.6% | +0.3% | +0.7% |
| 戻りホース 550 → 250mm | +0.1% | +0.1% | +0.1% |
| 分岐管の位置 10 → 20mm | +0.2% | +0.1% | +0.2% |

`sweep.py` の `run()` に、各セルの純正の角度と `rail=1` と表の左の列の引数（`dx_in=0.005`、`tap_d=8`、`tap_d=12`、`tap_len=30`、`ret_len=250`、`tap_x=20`）を渡して回した（結果のファイルは残していない）。

## 言えること

- RO 5〜15 の低さの大半は、等圧管が無かったことで説明できる。効いているのは、等圧管が6本のランナーをつなぐことで、ICVを通る空気そのものではない（等圧管だけで RO 5 が−19%から−3%になる。ICVの取り分をホース経由に移すと−6%に下がる）。
- RO 20以上と RO 1未満は、ほとんど変わらない。
- 残る差：RO 5〜7.5 が中央値で−5〜−6%。2400rpmの RO 7.5〜20 が+14〜+23%（等圧管なしでも RO 15〜30 は+10〜+20%だった）。RO 0.61・0.81 の−8〜−12%。

## 言えないこと

- 分岐管の内径が2mm違うと、結果が3〜6%動く。内径10mmは実測値だが、流量係数（縮流）は入れていない。
- ICVの取り分は `active/app_data/uploaded_mss54.bin` の表から計算した。TUNERの文書では、この車の `KF_LLS_TV` はアイドル域で参照より6〜7ポイント開いている。走行中の取り分（デューティ86〜97%）への影響は小さいが、確かめていない。
- カムカバーからエアボックスへの戻りホース（内径15mm × 250mm）は入れていない。
- これまでのVANOS角の探索と確定したセル（15〜85%行）は、等圧管なしの計算核で求めた。等圧管ありでの確かめ直しは、していない。
'''
with open(os.path.join(out, 'compare.csv'), 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
with open(os.path.join(out, 'REPORT.md'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(head + '\n'.join(txt) + '\n' + tail)
print(open(os.path.join(out, 'REPORT.md'), encoding='utf-8').read()[1900:7000])
