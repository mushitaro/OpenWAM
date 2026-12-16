import csv, json, os, shutil, statistics as st, time
b = {tuple(r['key']): r for r in map(json.loads, open(os.path.expanduser('~/lv/box4_cache.jsonl')))}
R = [1600, 1800, 2100, 2200, 2400, 2700, 2900, 3100, 3500, 3900, 4600, 5300]
FT = {1600: 95.4, 1800: 104.2, 2100: 93.2, 2200: 87.9, 2400: 86.8, 2700: 103.7, 2900: 102.7, 3100: 103.7, 3900: 115.7, 4600: 111.3, 5300: 110.1}
CT = {1600: 105.3, 1800: 81.0, 2100: 68.9, 2200: 76.1, 2400: 79.8, 2700: 74.8, 2900: 73.1, 3100: 68.4, 3900: 129.5, 4600: 118.2, 5300: 117.1}
LO = {1600: 100.8, 1800: 76.4, 2100: 55.6, 2200: 57.4, 2400: 58.7, 2700: 57.7, 2900: 58.4, 3100: 58.4, 3900: 119.9, 4600: 111.5, 5300: 117.1}
def g(t, k, x): return b[(t, 'box70x146', k, float(x))]
def row(n, f): return '| ' + n + ' | ' + ' | '.join(f(x) for x in R) + ' |'
def tab(t, T, extra=None):
    o = ['| | ' + ' | '.join(map(str, R)) + ' |', '|' + '---|' * (len(R) + 1), row('表', lambda x: f'{T[x]:.1f}' if x in T else '—')]
    if extra: o.append(row(extra[0], lambda x: f'{extra[1][x]:.1f}' if x in extra[1] else '—'))
    for k in 'DC':
        o.append(row(f'設定{k} 流入空気', lambda x: '%.1f%s' % (g(t, k, x)['inlet_pct'], '' if g(t, k, x)['converged'] else '*')))
        o.append(row(f'設定{k} ÷ 表', lambda x: f'{g(t, k, x)["inlet_pct"] / T[x]:.2f}' if x in T else '—'))
    o.append(row('設定D 残留ガス', lambda x: '%.1f' % g(t, 'D', x)['residual_pct']))
    return o
D = os.path.expanduser('~/mnt/OpenWAM-data/active/light_ve_section2_box_70x146_20261216'); os.makedirs(D, exist_ok=True)
with open(os.path.join(D, 'runs.csv.part'), 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow('topology,box,setting,rpm,cam_in,cam_ex,factory_table_pct,car_table_pct,inlet_pct,fresh_pct,residual_pct,backpressure_bar,converged,cycles,last_change_pct,args'.split(','))
    for k in sorted(b):
        r = b[k]; x = int(k[3]); w.writerow([{'F': 'factory', 'O': 'car'}[k[0]], k[1], k[2], x, r['cam_in'], r['cam_ex'], FT.get(x, ''), CT.get(x, ''), r['inlet_pct'], r['fresh_pct'], r['residual_pct'], r['backpressure_bar'], r['converged'], r['cycles'], r['last_change_pct'], r['args']])
os.replace(os.path.join(D, 'runs.csv.part'), os.path.join(D, 'runs.csv'))
for src, dst in (('box4.py', 'driver.py'), ('box4_report.py', 'report.py'), ('box4_cache.jsonl', 'runs_raw.jsonl')):
    shutil.copyfile(os.path.expanduser('~/lv/' + src), os.path.join(D, dst + '.part')); os.replace(os.path.join(D, dst + '.part'), os.path.join(D, dst))
m = {(t, k): (st.median(abs(g(t, k, x)['inlet_pct'] / T[x] - 1) * 100 for x in T), max(abs(g(t, k, x)['inlet_pct'] / T[x] - 1) * 100 for x in T)) for t, T in (('F', FT), ('O', CT)) for k in 'DC'}
L = ['# セクション2の箱を、運営者の見立ての大きさにする（厚み約70mm、幅約146mm、触媒400cpsi）', '',
 '- 目的: 運営者の見立て（2026-12-16 夜）「厚みは写真から察するに70mm前後。幅は63×2+20mm程度」を入れて計算する。',
 f'- 担当: Claude（Cowork）  実行ID: {time.strftime("%Y%m%dT%H%M%S", time.gmtime())}',
 '- 計算核: Source/LightVE/light_ve.cpp sha256 4321ae6102ec2a6e、`rail=1`、960.5mbar・20℃、純正のVANOS角、全開、設定DとC。',
 '- 箱の太さ: 70 × 146mm ＝ 10220mm²。2本の管で分けて片側5110mm²、内径に直して80.7mm。板の厚みを見て `res_d=80` とした。',
 '- 引数: `post_cat_len=220 h_offset=50 sec2_d=60 cat_cpsi=400 cat_wall=0.05 res_d=80 res_offset=590 res_len=270 rear_tail_len=1010`。純正はこれに `xpipe=0 sec_len=750 sec_len_r=440 mid_len=440`。担体の壁0.05mm（金属の箔）は仮定。箱の長さ270mmとHからの距離790mmは写真の比。',
 '- このフォルダ: `runs.csv`（48回、エラー0）、`runs_raw.jsonl`（計算核の出力の全部）、`driver.py`（計算を回したスクリプト）、`report.py`（この文書と `runs.csv` を作ったスクリプト）、この文書。* は未収束。', '',
 '## 純正のトポロジー', '', *tab('F', FT), '',
 f'表との比の誤差（11点）: 設定D 中央値{m[("F", "D")][0]:.0f}%・最大{m[("F", "D")][1]:.0f}%、設定C 中央値{m[("F", "C")][0]:.0f}%・最大{m[("F", "C")][1]:.0f}%。', '',
 '## この車のトポロジー', '', *tab('O', CT, ('表 ÷ 増量係数の最大（不足400℃）', LO)), '',
 '## 読み取り', '',
 '- **この車：1800rpmが表より高い。** 設定Dで98.7、設定Cで89.3（表は81.0）。表にある「1600rpmから1800rpmで落ちる」形は、設定Cでは出る（109 → 89）が、設定Dではほとんど出ない（100 → 99）。箱を厚み約91mmと置いたときは、設定Dでも出ていた（105 → 91）。',
 '- **この車：2100〜2400rpmは表より18〜28%低い。** 「表 ÷ 増量係数の最大」（55.6〜58.7）と比べると、2100〜2200rpmは下の端より少し低く、2400rpmは中に入る。箱の大きさでは動かない所。',
 '- **この車：2700〜4600rpmは、表と「表 ÷ 増量係数の最大」の間か、その近くに入る**（設定Dは3100rpmも入る）。5300rpmは表より6%低い。',
 '- **純正：2100〜2200rpmの谷は表の0.83〜0.90倍。** 厚み約91mmと置いたとき（0.81〜0.86倍）より少し近い。2700〜2900rpmは12〜14%高い。3900〜5300rpmは0.95〜1.00倍。', '',
 '## 抜け穴', '',
 '- 厚みと幅は写真からの見立てで、実測ではない。効くのは内側の断面積。',
 '- 箱を表に合うように太らせることはしていない（合わせ込みになる）。',
 '- 担体の壁の厚さ（金属かセラミックか）は未確定。', '']
with open(os.path.join(D, 'REPORT.md.part'), 'w', encoding='utf-8', newline='\n') as fh: fh.write('\n'.join(L))
os.replace(os.path.join(D, 'REPORT.md.part'), os.path.join(D, 'REPORT.md'))
print(m); print(os.listdir(D))
for k in 'DC': print(k, [x for x in CT if LO[x] <= g('O', k, x)['inlet_pct'] <= CT[x]], [(x, round(g('O', k, x)['inlet_pct'] / CT[x], 2)) for x in CT])
