import csv, json, os, time
c = {tuple(r['key']): r for r in map(json.loads, open(os.path.expanduser('~/lv/cat2_cache.jsonl')))}
b = {tuple(r['key']): r for r in map(json.loads, open(os.path.expanduser('~/lv/box_cache.jsonl')))}
R = [1600, 1800, 2100, 2200, 2400, 2700, 2900, 3100, 3500, 3900, 4600, 5300]
FT = {1600: 95.4, 1800: 104.2, 2100: 93.2, 2200: 87.9, 2400: 86.8, 2700: 103.7, 2900: 102.7, 3100: 103.7, 3900: 115.7, 4600: 111.3, 5300: 110.1}
CT = {1600: 105.3, 1800: 81.0, 2100: 68.9, 2200: 76.1, 2400: 79.8, 2700: 74.8, 2900: 73.1, 3100: 68.4, 3900: 129.5, 4600: 118.2, 5300: 117.1}
V = [('empty', '空の缶'), ('c200_w050', '200cpsi・壁0.05mm'), ('c300_w050', '300cpsi・壁0.05mm'), ('c400_w050', '400cpsi・壁0.05mm'), ('c400_w165', '400cpsi・壁0.165mm')]
def g(t, v, x): return b[(t, 'own', 'D', float(x))] if v == 'c300_w050' else c[(t, v, 'D', float(x))]
def tab(t, T, q='inlet_pct', f='%.1f', head=True):
    o = ['| | ' + ' | '.join(map(str, R)) + ' |', '|' + '---|' * (len(R) + 1)]
    if head: o.append('| 表 | ' + ' | '.join(f'{T[x]:.1f}' if x in T else '—' for x in R) + ' |')
    for v, n in V: o.append('| ' + n + ' | ' + ' | '.join((f % g(t, v, x)[q]) + ('' if g(t, v, x)['converged'] else '*') for x in R) + ' |')
    return o
def ratio(v): return '| ' + dict(V)[v] + ' ÷ 表 | ' + ' | '.join(f'{g("F", v, x)["inlet_pct"] / FT[x]:.2f}' if x in FT else '—' for x in R) + ' |'
D = os.path.expanduser('~/mnt/OpenWAM-data/active/light_ve_catalyst_cells_box_topology_20261216'); os.makedirs(D, exist_ok=True)
with open(os.path.join(D, 'runs.csv.part'), 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow('topology,catalyst,setting,rpm,cam_in,cam_ex,factory_table_pct,car_table_pct,inlet_pct,fresh_pct,residual_pct,backpressure_bar,converged,cycles,last_change_pct,args'.split(','))
    for t in 'FO':
        for v, _ in V:
            for x in R:
                r = g(t, v, x); w.writerow([{'F': 'factory', 'O': 'car'}[t], v, 'D', x, r['cam_in'], r['cam_ex'], FT.get(x, ''), CT.get(x, ''), r['inlet_pct'], r['fresh_pct'], r['residual_pct'], r['backpressure_bar'], r['converged'], r['cycles'], r['last_change_pct'], r['args']])
os.replace(os.path.join(D, 'runs.csv.part'), os.path.join(D, 'runs.csv'))
L = ['# 触媒のセル密度：いまのトポロジー（セクション2の箱あり）で', '',
 '- 目的: 運営者の問い（2026-12-16 夜）「触媒のセルの影響はどうだっけ？純正のMのセルサイズは調べた？」に、いまのトポロジーで答える。以前の比較（`light_ve_catalyst_substrate_20261216`）は、Claudeの読み違えた純正の寸法と、古いこの車のトポロジーでの結果だった。',
 f'- 担当: Claude（Cowork）  実行ID: {time.strftime("%Y%m%dT%H%M%S", time.gmtime())}',
 '- 計算核: Source/LightVE/light_ve.cpp sha256 4321ae6102ec2a6e、`rail=1`、960.5mbar・20℃、純正のVANOS角、全開、設定D。',
 '- 共通の引数: `post_cat_len=220 h_offset=50 sec2_d=60 res_d=90 res_offset=590 res_len=270 rear_tail_len=1010`。純正はこれに `xpipe=0 sec_len=750 sec_len_r=440 mid_len=440`。',
 '- 300cpsi・壁0.05mmの行は `light_ve_section2_box_20261216` の「箱：2本が別々」と同じ計算。ほかの4行が今回の96回（エラー0）。* は未収束。',
 '- 壁0.05mmは金属の箔、壁0.165mmはセラミックの担体のふつうの厚さ。純正がどちらかは確かめていない。', '',
 '## 純正のトポロジー（流入空気 %）', '', *tab('F', FT), ratio('c300_w050'), ratio('c400_w050'), ratio('c400_w165'), '',
 '残留ガス %', '', *tab('F', FT, 'residual_pct', '%.1f', False), '',
 '## この車のトポロジー（流入空気 %）', '', *tab('O', CT), '',
 '残留ガス %', '', *tab('O', CT, 'residual_pct', '%.1f', False), '',
 '## 排気の背圧（bar、設定D）', '', '純正', '', *tab('F', FT, 'backpressure_bar', '%.3f', False), '', 'この車', '', *tab('O', CT, 'backpressure_bar', '%.3f', False), '',
 '## 読み取り', '',
 '- **純正：セルが細かいほど、全体が表に近づく。** 2100〜2200rpmの谷は、空の缶63 / 62、300cpsiで72 / 73、400cpsi（壁0.05mm）で76 / 76、400cpsi（壁0.165mm）で82 / 80（表は93.2 / 87.9）。残留ガスが18% → 9%に減る。2700〜3100rpmは下がって表に近づき、1600〜1800rpmは上がって表に近づく。3900rpmだけは少し離れる（0.96 → 0.93倍）。',
 '- **この車：セルで動くのは1600〜1800rpm、2900rpm、3500rpmだけ。** 2100〜2400rpmの谷は、空の缶から400cpsiまで3以下しか動かない（2700rpmは4以下）。1800rpmは79 → 93（表81.0）、1600rpmは106 → 100（表105.3）。',
 '- 背圧の増え方は0.01〜0.04barで小さい。効いているのは背圧より、触媒を通る圧力の波が弱まること。',
 '- 純正のセル密度：ウェブでは、スポーツ触媒の販売店の商品説明2件（Supersprint、Topgear）が「純正は400cpsi」と書いている。BMWの資料は見つけていない。運営者の指定は300cpsi。', '']
with open(os.path.join(D, 'REPORT.md.part'), 'w', encoding='utf-8', newline='\n') as fh: fh.write('\n'.join(L))
os.replace(os.path.join(D, 'REPORT.md.part'), os.path.join(D, 'REPORT.md'))
print('\n'.join([ratio('c300_w050'), ratio('c400_w050'), ratio('c400_w165')])); print(os.listdir(D))
