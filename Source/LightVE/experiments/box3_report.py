import csv, json, os, time
c = {tuple(r['key']): r for r in map(json.loads, open(os.path.expanduser('~/lv/cat2_cache.jsonl')))}
b = {tuple(r['key']): r for r in map(json.loads, open(os.path.expanduser('~/lv/box3_cache.jsonl')))}
R = [1600, 1800, 2100, 2200, 2400, 2700, 2900, 3100, 3900]
FT = {1600: 95.4, 1800: 104.2, 2100: 93.2, 2200: 87.9, 2400: 86.8, 2700: 103.7, 2900: 102.7, 3100: 103.7, 3900: 115.7}
CT = {1600: 105.3, 1800: 81.0, 2100: 68.9, 2200: 76.1, 2400: 79.8, 2700: 74.8, 2900: 73.1, 3100: 68.4, 3900: 129.5}
V = [('thick63', '厚み 約63mm'), ('base', '基準：厚み約91mm、長さ270mm、Hから790mm'), ('thick124', '厚み 約124mm'), ('len200', '長さ 200mm'), ('len340', '長さ 340mm'), ('fwd150', '位置 150mm前（Hから640mm）'), ('back150', '位置 150mm後ろ（Hから940mm）')]
def g(t, v, x): return c[(t, 'c400_w050', 'D', float(x))] if v == 'base' else b[(t, v, 'D', float(x))]
def tab(t, T):
    o = ['| | ' + ' | '.join(map(str, R)) + ' |', '|' + '---|' * (len(R) + 1), '| 表 | ' + ' | '.join(f'{T[x]:.1f}' for x in R) + ' |']
    for v, n in V: o.append('| ' + n + ' | ' + ' | '.join(('%.1f' % g(t, v, x)['inlet_pct']) + ('' if g(t, v, x)['converged'] else '*') for x in R) + ' |')
    return o
D = os.path.expanduser('~/mnt/OpenWAM-data/active/light_ve_section2_box_dimensions_20261216'); os.makedirs(D, exist_ok=True)
with open(os.path.join(D, 'runs.csv.part'), 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow('topology,box,setting,rpm,cam_in,cam_ex,factory_table_pct,car_table_pct,inlet_pct,fresh_pct,residual_pct,backpressure_bar,converged,cycles,last_change_pct,args'.split(','))
    for t in 'FO':
        for v, _ in V:
            for x in R:
                r = g(t, v, x); w.writerow([{'F': 'factory', 'O': 'car'}[t], v, 'D', x, r['cam_in'], r['cam_ex'], FT[x], CT[x], r['inlet_pct'], r['fresh_pct'], r['residual_pct'], r['backpressure_bar'], r['converged'], r['cycles'], r['last_change_pct'], r['args']])
os.replace(os.path.join(D, 'runs.csv.part'), os.path.join(D, 'runs.csv'))
L = ['# セクション2の箱：厚み・長さ・位置を1つずつ変える（触媒400cpsi）', '',
 '- 目的: 運営者の指摘（2026-12-16 夜）「レゾネーターの影響は有り無しではなく、サイズや厚みを訊いているのに、その影響を答えていない」に答える。運営者の決定「触媒は400cpsiにする」も入れる。',
 f'- 担当: Claude（Cowork）  実行ID: {time.strftime("%Y%m%dT%H%M%S", time.gmtime())}',
 '- 計算核: Source/LightVE/light_ve.cpp sha256 4321ae6102ec2a6e、`rail=1`、960.5mbar・20℃、純正のVANOS角、全開、設定D。',
 '- 共通の引数: `post_cat_len=220 h_offset=50 sec2_d=60 cat_cpsi=400 cat_wall=0.05`。純正はこれに `xpipe=0 sec_len=750 sec_len_r=440 mid_len=440`。担体の壁0.05mm（金属の箔）は仮定。',
 '- 基準の箱: `res_d=90 res_offset=590 res_len=270 rear_tail_len=1010`（片側ぶんの内径90mm＝幅140mmなら厚み約91mm、Hから箱まで790mm、箱270mm、箱から後ろのフランジまで1010mm）。基準の行は `light_ve_catalyst_cells_box_topology_20261216` の400cpsi・壁0.05mmと同じ計算。',
 '- 変え方: 厚みは `res_d` 75 / 105（幅140mmなら約63 / 124mm）。長さは `res_len` 200 / 340（箱の前の端は動かさず、後ろの管を1080 / 940にして全長を保つ）。位置は `res_offset` 440 / 740（後ろの管を1160 / 860にして全長を保つ）。',
 '- 計算核は管を1本の太さで表すので、箱の幅と厚みは「断面積」としてだけ効く。幅を7%（10mm）変えるのは、厚みを7%（約6mm）変えるのと同じ。',
 '- このフォルダ: `runs.csv`（126行、うち今回108回、エラー0）、この文書。', '',
 '## この車のトポロジー（流入空気 %）', '', *tab('O', CT), '',
 '## 純正のトポロジー（流入空気 %）', '', *tab('F', FT), '',
 '## 読み取り', '',
 '- **いちばん効くのは厚み（断面積）。** この車の1800rpmは、厚み約63 / 91 / 124mmで101.6 / 91.2 / 75.3（表81.0）。厚み10mmで約4ポイント。1600rpmは98.0 / 104.8 / 114.8（表105.3）で、厚み10mmで約3ポイント、向きは逆。2400〜2900rpmは4以下、3100rpm以上は0.2以下。',
 '- **長さは、厚みの8分の1ほど。** この車の1800rpmは、長さ200 / 270 / 340mmで95.0 / 91.2 / 87.5。長さ10mmで約0.5ポイント。',
 '- **位置も同じくらい。** この車の1800rpmは、150mm前 / 基準 / 150mm後ろで86.9 / 91.2 / 96.9。位置10mmで約0.4ポイント。',
 '- **純正では、厚みが2100rpmの谷の深さと1800rpmを動かす。** 2100rpmは80.3 / 75.5 / 72.6（表93.2）、1800rpmは105.1 / 103.8 / 98.0（表104.2）。長さと位置は2以下。',
 '- 1つの厚みで、この車の1600rpmと1800rpmの両方が表に合うことはない（1600rpmは約91mm、1800rpmは約110mmで合う）。', '',
 '## 抜け穴', '',
 '- 効くのは箱の内側の断面積。外から測れるのは外寸で、板の厚みと、中の作り（管が箱の中まで続いているか）のぶんだけ、内側は小さい。',
 '- 設定Dだけ。担体の壁の厚さ（金属かセラミックか）は未確定。', '']
with open(os.path.join(D, 'REPORT.md.part'), 'w', encoding='utf-8', newline='\n') as fh: fh.write('\n'.join(L))
os.replace(os.path.join(D, 'REPORT.md.part'), os.path.join(D, 'REPORT.md'))
print(os.listdir(D))
