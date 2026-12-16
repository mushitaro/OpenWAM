import json, os, csv, datetime
app=os.path.expanduser('~/mnt/OpenWAM-data/active/app_data')
out=os.path.expanduser('~/mnt/OpenWAM-data/active/light_ve_factory_topology_'+datetime.datetime.utcnow().strftime('%Y%m%d')); os.makedirs(out,exist_ok=True)
fm=json.load(open(os.path.join(app,'csl_ecu_maps.factory.bak.json')))['kf_rf_soll']; j=len(fm['y_axis'])-1; fac={x:fm['values'][j][i]*100 for i,x in enumerate(fm['x_axis'])}
res={tuple(json.loads(l)['key']):json.loads(l) for l in open('fac_cache.jsonl')}
RA=[1600,1800,2100,2200,2400,2700,2900,3100,3900,4600,5300,6300,6900,7300,7900]; RB=[1600,1900,2200,2350,3000,3200,4000,5000]
kx=[1100,1200,1400,1600,1900,2200,2350,3000,3200,4000,5000,5100]
K={100:[1.000,1.020,1.027,1.034,1.034,1.045,1.068,1.045,1.045,1.042,1.020,1.000],200:[1.000,1.050,1.044,1.006,1.018,1.139,1.161,1.100,1.076,1.053,1.050,1.000],400:[1.000,1.050,1.050,1.045,1.068,1.325,1.371,1.231,1.112,1.076,1.050,1.000]}
def c(key,f='inlet_pct'):
    r=res.get(key); return '—' if r is None else f"{r[f]:.1f}"+('' if r['converged'] else '*')
cols=['topology','setting','cam','dTw_K','rpm','cam_in','cam_ex','factory_table_pct','inlet_pct','fresh_pct','residual_pct','T_primary_K','T_frontpipe_K','backpressure_bar','cyl_spread_pct','converged','cycles','last_change_pct','mass_bal','energy_bal','secs','args']
with open(os.path.join(out,'runs.csv'),'w',newline='',encoding='utf-8') as fh:
    w=csv.DictWriter(fh,cols,extrasaction='ignore'); w.writeheader()
    for (t,k,cam,dT,x),r in sorted(res.items()):
        w.writerow({**r,'topology':t,'setting':k,'cam':cam,'dTw_K':dT,'rpm':x,'factory_table_pct':fac.get(x,'')})
hA='| | '+' | '.join(str(x) for x in RA)+' |\n|'+'---|'*(len(RA)+1); hB='| | '+' | '.join(str(x) for x in RB)+' |\n|'+'---|'*(len(RB)+1)
nc=sum(1 for r in res.values() if not r['converged'])
L=['# 純正の車のトポロジーを計算核に作り、純正の値と比べる','',
'- 目的: 増量（`rf_korr`）が入っていない基準2つ（純正のCSLの表、BMWの増量係数のテーブル `KF_RF_KORR_DRREL`）で計算核を確かめる（運営者の承認、2026-12-16）。',
'- 担当: Claude（Cowork）  実行ID: '+datetime.datetime.utcnow().strftime('%Y%m%dT%H%M%S'),
'- 計算核: Source/LightVE/light_ve.cpp sha256 77efdcf978f14d99（バンク2の長さの引数 `sec_len_r` を足した版。既定は前の版と同じ結果、2点で一致）、`rail=1`、960.5mbar・20℃、純正のVANOS角、全開。',
'- 設定: D `port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65`、C `ex_delay=140 curtain_cd=0.65`、N（合わせ込みなし。計算核の既定）。',
'- 純正のトポロジー（F）: `xpipe=0 sec_len=380 sec_len_r=180 mid_len=100 post_cat_len=30 h_offset=50`。クロスパイプなし。集合部から触媒のテーパーまでがバンク1は480mm、バンク2は280mm。触媒（テーパー120 + 180 × 内径105.6）はこの車と同じ。Hは触媒の出口から80mm。Hから後ろと吸気はこの車と同じ。',
'- 480 / 280mmは、この車の実測の内訳（480+270、280+470）の前半を純正の長さと読んだもので、確かめていない（運営者の承認済みの仮定）。',
'- 切り分け: F_eq（両バンク380mmの等長）、F_noH（Hなし、`h_pipe=0`）、カム268/264（`in_dur=268 ex_dur=264`。リフトは変えていない）。',
f'- このフォルダ: `runs.csv`（{len(res)}回、エラー0、未収束{nc}）、この文書。DMEには書いていない。','',
'## A. 純正の表と比べる（流入空気 %、* は未収束）','',hA,'| 純正のCSLの表 | '+' | '.join(f'{fac[x]:.1f}' for x in RA)+' |']
for t,k,cam,n in [('F','D','260','F 設定D'),('F','C','260','F 設定C'),('F','N','260','F 設定N'),('F','D','268','F 設定D カム268/264'),('F','C','268','F 設定C カム268/264'),('F','N','268','F 設定N カム268/264'),('F_eq','D','260','等長 設定D'),('F_eq','N','260','等長 設定N'),('F_noH','D','260','Hなし 設定D'),('F_noH','N','260','Hなし 設定N')]:
    L.append(f'| {n} | '+' | '.join(c((t,k,cam,0,float(x))) for x in RA)+' |')
L+=['','**モデル ÷ 純正の表**','',hA]
for t,k,n in [('F','D','F 設定D'),('F','C','F 設定C'),('F','N','F 設定N'),('F_noH','D','Hなし 設定D')]:
    L.append(f'| {n} | '+' | '.join((f"{res[(t,k,'260',0,float(x))]['inlet_pct']/fac[x]:.2f}" if (t,k,'260',0,float(x)) in res else '—') for x in RA)+' |')
L+=['','**残留ガス %**','',hA]
for t,k,n in [('F','D','F 設定D'),('F','N','F 設定N'),('F_noH','N','Hなし 設定N')]:
    L.append(f'| {n} | '+' | '.join(c((t,k,'260',0,float(x)),'residual_pct') for x in RA)+' |')
def lin(xs,ys,x):
    k=next(i for i in range(1,len(xs)) if x<=xs[i]); return ys[k-1]+(ys[k]-ys[k-1])*(x-xs[k-1])/(xs[k]-xs[k-1])
L+=['','## B. 排気を冷やしたときの増え方を、BMWのテーブルと比べる','','排気の壁温（ポート、一次管、集合部、フロントパイプ、触媒、後ろ）を一律に下げた。値は捕捉新気の比（冷やした ÷ 元）。BMWの行は `KF_RF_KORR_DRREL` の値。','',hB]
for d in (100,200,400): L.append(f'| BMW 排気温度の不足 {d}℃ | '+' | '.join(f'{lin(kx,K[d],x):.3f}' for x in RB)+' |')
for k in ('C','N'):
    for dT in (-100,-200,-400):
        row=[];tr=[]
        for x in RB:
            a=res.get(('F',k,'260',0,float(x))); b=res.get(('F',k,'260',dT,float(x)))
            row.append('—' if not(a and b) else f"{b['fresh_pct']/a['fresh_pct']:.3f}"+('' if a['converged'] and b['converged'] else '*'))
            tr.append('—' if not(a and b) else f"{a['T_primary_K']-b['T_primary_K']:.0f}")
        L.append(f'| 設定{k} 壁温{dT}℃ | '+' | '.join(row)+' |'); L.append(f'| 　一次管のガス温度の下がり ℃ | '+' | '.join(tr)+' |')
open(os.path.join(out,'REPORT.part'),'w',encoding='utf-8',newline='\n').write('\n'.join(L)+'\n')
print(out); print('\n'.join(L[-34:]))
