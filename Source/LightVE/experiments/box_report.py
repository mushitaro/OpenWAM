import csv, json, os, time
from box_tab import rows, R, FT, CT, LO, BN, v, table, med, mx
D = os.path.expanduser('~/mnt/OpenWAM-data/active/light_ve_section2_box_20261216'); os.makedirs(D, exist_ok=True)
rid = time.strftime('%Y%m%dT%H%M%S', time.gmtime())
TN = {'F': 'factory', 'O': 'car'}
with open(os.path.join(D, 'runs.csv.part'), 'w', newline='') as fh:
    w = csv.writer(fh)
    w.writerow('topology,box,setting,rpm,cam_in,cam_ex,factory_table_pct,car_table_pct,inlet_pct,fresh_pct,residual_pct,backpressure_bar,converged,cycles,last_change_pct,mass_bal,energy_bal,args'.split(','))
    for k in sorted(rows):
        r = rows[k]; x = int(k[3])
        w.writerow([TN[k[0]], k[1], k[2], x, r['cam_in'], r['cam_ex'], FT.get(x, ''), CT.get(x, ''), r['inlet_pct'], r['fresh_pct'], r['residual_pct'], r['backpressure_bar'], r['converged'], r['cycles'], r['last_change_pct'], r['mass_bal'], r['energy_bal'], r['args']])
os.replace(os.path.join(D, 'runs.csv.part'), os.path.join(D, 'runs.csv'))
R8 = [x for x in R if x <= 3100]
def size(t):
    out = []
    for b, nm in [('none', '箱なし'), ('own_d75', '75mm（約63mm）'), ('own', '90mm（約91mm）'), ('own_d105', '105mm（約124mm）')]:
        out.append('| ' + nm + ' | ' + ' | '.join('%.1f' % rows[(t, b, 'D', float(x))]['inlet_pct'] for x in R8) + ' |')
    return out
hd8 = ['| 片側ぶんの内径（幅140mmの箱の厚み） | ' + ' | '.join(map(str, R8)) + ' |', '|' + '---|' * (len(R8) + 1)]
L = ['# セクション2の箱：無い / 2本が別々 / 中でつながる', '',
 '- 目的: 運営者の確認（2026-12-16 夜）「純正のセクション2の中ほどの箱は、この車にも付いている。溶接部を見ると、中で合流していそう」を入れて、計算し直す。箱の中身は外から分からないので、3通りを比べる。',
 f'- 担当: Claude（Cowork）  実行ID: {rid}',
 '- 計算核: Source/LightVE/light_ve.cpp sha256 4321ae6102ec2a6e（`res_join` を追加。既定0は以前とまったく同じ結果）、`rail=1`、960.5mbar・20℃、純正のVANOS角、全開。設定DとC。設定Nは計算していない。',
 '- 共通の引数（触媒から後ろ）: `post_cat_len=220 h_offset=50 sec2_d=60 cat_cpsi=300 cat_wall=0.05 res_offset=590 res_len=270 rear_tail_len=1010`。触媒300cpsi、触媒の出口からHまで270mm、セクション2の内径60mm、Hから箱まで790mm、箱270mm、箱から後ろのフランジまで1010mm（写真の比から。全長2200mm、読み取りの誤差±5%ほど）。',
 '- 箱: 箱なしは `res_d=60`。2本が別々は `res_d=90`（2本の管がそれぞれ内径90mmの部屋を通る。幅140mmの箱なら厚み約91mmに当たる。厚みは測っていない）。中でつながるは `res_d=90 res_join=1`（部屋の真ん中で左右がつながる）。',
 '- 純正: 上に `xpipe=0 sec_len=750 sec_len_r=440 mid_len=440` を足す。この車: 集合部 → 750 → クロスパイプ → 440 → 触媒（計算核の既定）。',
 f'- このフォルダ: `runs.csv`（{len(rows)}回、エラー0、未収束{sum(1 for r in rows.values() if not r["converged"])}）、この文書。', '',
 '## 純正のトポロジー（流入空気 %）', '', *table('F', FT), '',
 '純正の表との比の誤差（11点）: ' + '、'.join(f'設定{k} {BN[b]} 中央値{med("F", b, k, FT):.0f}%・最大{mx("F", b, k, FT):.0f}%' for k in 'DC' for b in BN) + '。', '',
 '## この車のトポロジー（流入空気 %）', '', *table('O', CT, ('表 ÷ 増量係数の最大（不足400℃）', LO)), '',
 '## 箱の太さを変える（設定D、2本が別々、流入空気 %）', '', '純正', '', *hd8, *size('F'), '', 'この車', '', *hd8, *size('O'), '',
 '## 読み取り', '',
 '- **箱の中で2本がつながっているかどうかは、結果をほとんど変えない。** 純正で最大1.0ポイント、この車で0.1以下。この車では、クロスパイプの後ろは左右の管が同じ流れになるので、つないでも流れるものがない。純正では、箱の前のHで左右がそろうためと見られる（確かめていない）。',
 '- **この車：箱を入れると、1600〜1800rpmが表に近づく。** 表は105.3 → 81.0で、1800rpmで落ちる。箱なしは96 → 107（設定D）で逆向き。箱ありは106 → 90（設定D）、116 → 81（設定C）。2400〜2700rpmは4〜7上がり、2900rpmは5下がる。3100rpm以上はほとんど変わらない（2.4以下）。',
 '- **純正：箱を入れると、2100〜2200rpmの谷が表よりさらに深くなる。** 箱なしで表の0.87〜0.89倍、箱ありで0.77〜0.83倍（設定D）。1600rpmは0.88 → 0.92倍、2400rpmは1.05 → 1.02倍。誤差の最大は15% → 23%。',
 '- **2100〜2200rpmは、純正でもこの車でも、計算が低い。** この車は52〜56で、「表 ÷ 増量係数の最大」（55.6〜57.4）の下の端。この車では、箱の有無でも太さでも3以下しか動かない。純正では、箱が太いほど谷が深くなる。',
 '- **箱の太さは、1600〜1800rpmを大きく動かす。** この車の1800rpmは、片側ぶんの内径75 / 90 / 105mmで101 / 90 / 73（表81.0）。1600rpmは99 / 106 / 118（表105.3）。1つの太さで両方は合わない。', '',
 '## 抜け穴', '',
 '- 箱の厚みは測っていない。幅（約140mm）と長さ（約270mm）は写真の比。',
 '- 箱の中が「穴のあいた管がそのまま通り、まわりに部屋がある」形なら、流れは太くならず、結果は「箱なし」と「箱あり」の間になる。この形は計算していない。',
 '- マフラー（セクション3）の入口の管の長さは計算核に入っていない。Hからマフラーの部屋までを2070mmとしている。',
 '- 設定N（合わせ込みなし）は計算していない。', '']
with open(os.path.join(D, 'REPORT.md.part'), 'w', encoding='utf-8', newline='\n') as fh: fh.write('\n'.join(L))
os.replace(os.path.join(D, 'REPORT.md.part'), os.path.join(D, 'REPORT.md'))
print(rid, len(rows))
