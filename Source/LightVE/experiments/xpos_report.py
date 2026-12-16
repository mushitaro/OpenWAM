import json, os, datetime
out=os.path.expanduser('~/mnt/OpenWAM-data/active/light_ve_crosspipe_position_sweep_20261215')
app=os.path.expanduser('~/mnt/OpenWAM-data/active/app_data')
R=[1600,1800,2100,2200,2400,2700,2900,3100,3300,3500,3700,3900,4600,5300,6300,6900,7300,7900]; LENS=[750,900,1050,1200,1350,1500]
m=json.load(open(os.path.join(app,'csl_ecu_maps.json')))['kf_rf_soll']; j=len(m['y_axis'])-1; car={x:m['values'][j][i]*100 for i,x in enumerate(m['x_axis'])}
res={tuple(json.loads(l)['key']):json.loads(l) for l in open('xpos_cache.jsonl')}
c=lambda k,L,x,f: f"{res[(k,L,float(x))][f]:.1f}"+('' if res[(k,L,float(x))]['converged'] else '*')
hdr='| | '+' | '.join(str(x) for x in R)+' |\n|'+'---|'*(len(R)+1)
nc=[k for k,r in res.items() if not r['converged']]
L=['# クロスパイプを後ろへ動かしたとき、山と落ち込みがどこへ動くか','',
'- 目的: 運営者の案（2026-12-16）「3900rpmの山を低い回転数へずらせばよいのではないか」を、計算核の上で確かめる。',
'- 担当: Claude（Cowork）  実行ID: '+datetime.datetime.utcnow().strftime('%Y%m%dT%H%M%S'),
'- 計算核: Source/LightVE/light_ve.cpp sha256 00f322629a6d253d、`rail=1`、960.5mbar・20℃、純正のVANOS角、全開（RO 100）。設定D: `port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65`　設定C: `ex_delay=140 curtain_cd=0.65`',
'- 変えたもの: 集合部からクロスパイプまでの長さ `sec_len`（実測は750mm）を750・900・1050・1200・1350・1500mm。クロスパイプから触媒までの長さ（`mid_len=440`）は変えていないので、触媒から後ろは、クロスパイプと一緒に後ろへ動く。',
'- 回転数: 表のブレークポイント1600〜7900rpmと、表にセルが無い3300・3500・3700rpm（角度はVANOSマップの補間）。',
f'- このフォルダ: `runs.csv`（{len(res)}回、エラー0、未収束{len(nc)}）、この文書。DMEには書いていない。','']
for f,t in (('inlet_pct','流入空気 %'),('fresh_pct','捕捉新気 %'),('residual_pct','残留ガス %')):
    L+=[f'## {t}（* は未収束）','']
    for k in 'DC':
        L+=[f'**設定{k}**','',hdr]
        if f=='inlet_pct': L.append('| この車の表 | '+' | '.join(f'{car[x]:.1f}' if x in car else '—' for x in R)+' |')
        for n in LENS: L.append(f'| {n}mm | '+' | '.join(c(k,n,x,f) for x in R)+' |')
        L.append('')
def edge(k,n):   # first rpm from below 2100.. where fresh >= 95 and stays
    xs=[x for x in R if x>=2100]
    for a,b in zip(xs,xs[1:]):
        fa,fb=res[(k,n,float(a))]['fresh_pct'],res[(k,n,float(b))]['fresh_pct']
        if fa<95<=fb: return round(a+(b-a)*(95-fa)/(fb-fa),-1)
L+=['## 立ち上がりの位置（捕捉新気が95を超える回転数。隣り合う2点の直線補間）','','| 長さ | '+' | '.join(f'{n}mm' for n in LENS)+' |','|'+'---|'*(len(LENS)+1)]
for k in 'DC': L.append(f'| 設定{k} | '+' | '.join(f'{edge(k,n):.0f}' for n in LENS)+' |')
print('\n'.join(L[-4:]))
open(os.path.join(out,'REPORT.md.part'),'w',encoding='utf-8',newline='\n').write('\n'.join(L)+'\n')
print('not converged:',sorted(nc))
