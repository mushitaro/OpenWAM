import json, os, datetime
app=os.path.expanduser('~/mnt/OpenWAM-data/active/app_data'); out=os.path.expanduser('~/mnt/OpenWAM-data/active/light_ve_valley_cause_crosspipe_intake_pipe_20261215')
R=[1800,2100,2200,2400,2700,2900,3100,3900,4600,5300,6300,6900,7300,7900]
def top(n):
    m=json.load(open(os.path.join(app,n)))['kf_rf_soll']; j=len(m['y_axis'])-1
    return {x:m['values'][j][i]*100 for i,x in enumerate(m['x_axis'])}
car,fac=top('csl_ecu_maps.json'),top('csl_ecu_maps.factory.bak.json')
res={tuple(json.loads(l)['key']):json.loads(l) for l in open('vc_cache.jsonl')}
def g(k,i,e,x,f='inlet_pct'): return res[(k,i,e,float(x))][f]
def cell(k,i,e,x,f='inlet_pct'): return f"{g(k,i,e,x,f):.1f}"+('' if res[(k,i,e,float(x))]['converged'] else '*')
hdr='| | '+' | '.join(str(x) for x in R)+' |\n|'+'---|'*(len(R)+1)
L=[]
L+=['# 全開の谷の原因の切り分け：クロスパイプ × 細い吸気管','',
'- 目的: 全開の谷（2100〜3100rpm）の原因が、クロスパイプ（排気側）と、純正のCSLにある細い吸気管を外したこと（吸気側）のどちらかを、計算核の上で切り分ける（運営者の指示、2026-12-16）。',
'- 担当: Claude（Cowork）  実行ID: '+datetime.datetime.utcnow().strftime('%Y%m%dT%H%M%S'),
'- 計算核: Source/LightVE/light_ve.cpp sha256 00f322629a6d253d、`rail=1`、960.5mbar・20℃、純正のVANOS角、全開（RO 100）。設定D: `port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65`　設定C: `ex_delay=140 curtain_cd=0.65`',
'- 排気: クロスパイプあり（既定）／なし（`xpipe=0`、左右独立）。',
'- 吸気: エアボックスなし（既定の `airbox=0`）／箱だけ（`airbox=1`、入口はこの車の形）／細い管 内径50 × 700mm（`airbox=1 duct_d=50 duct_len=700 duct_exit_w=44.311 duct_exit_h=44.311`）／細い管 内径70 × 900mm（`airbox=1 duct_d=70 duct_len=900 duct_exit_w=62.036 duct_exit_h=62.036`）。細い管は、22.9Lの箱へのただ1つの入口として入れた（フラップ閉じの状態）。寸法は `CSL_Simulator/docs/EXHAUST_STABILIZATION_NOTES.md` の記録にある2通りで、実物は確かめていない。',
f'- このフォルダ: `runs.csv`（{len(res)}回、未収束 {sum(1 for r in res.values() if not r["converged"])}、エラー 0）、この文書。DMEには書いていない。',
'- 表: 「この車の表」は `active/app_data/csl_ecu_maps.json`（補正後）、「純正のCSLの表」は `csl_ecu_maps.factory.bak.json` の `kf_rf_soll` の全開の行。','',
'## 結果（流入空気 %、* は未収束）','']
for k in 'DC':
    L+=[f'**設定{k}**','',hdr,
        '| この車の表 | '+' | '.join(f'{car[x]:.1f}' for x in R)+' |',
        '| 純正のCSLの表 | '+' | '.join(f'{fac[x]:.1f}' for x in R)+' |']
    for e,en in (('cross','クロスパイプあり'),('nocross','クロスパイプなし')):
        for i,inn in (('box0','エアボックスなし'),('box1','箱だけ'),('pipe50x700','細い管 50×700'),('pipe70x900','細い管 70×900')):
            L.append(f'| {en}・{inn} | '+' | '.join(cell(k,i,e,x) for x in R)+' |')
    L.append('')
L+=['## 捕捉新気と残留ガス（エアボックスなし）','']
for k in 'DC':
    L+=[f'**設定{k}**','',hdr]
    for e,en in (('cross','あり'),('nocross','なし')):
        L.append(f'| 捕捉新気 % クロスパイプ{en} | '+' | '.join(cell(k,'box0',e,x,'fresh_pct') for x in R)+' |')
    for e,en in (('cross','あり'),('nocross','なし')):
        L.append(f'| 残留ガス % クロスパイプ{en} | '+' | '.join(cell(k,'box0',e,x,'residual_pct') for x in R)+' |')
    L.append('')
L+=['## 表の差とモデルの差（比）','',hdr,
    '| 表：この車 ÷ 純正のCSL | '+' | '.join(f'{car[x]/fac[x]:.2f}' for x in R)+' |']
for k in 'DC':
    L.append(f'| モデル（設定{k}）：クロスパイプあり ÷ なし、流入空気 | '+' | '.join(f'{g(k,"box0","cross",x)/g(k,"box0","nocross",x):.2f}' for x in R)+' |')
for k in 'DC':
    L.append(f'| モデル（設定{k}）：同、捕捉新気 | '+' | '.join(f'{g(k,"box0","cross",x,"fresh_pct")/g(k,"box0","nocross",x,"fresh_pct"):.2f}' for x in R)+' |')
for k in 'DC':
    for p,pn in (('pipe50x700','50×700'),('pipe70x900','70×900')):
        L.append(f'| モデル（設定{k}）：細い管 {pn} ÷ 箱だけ、クロスパイプあり | '+' | '.join(f'{g(k,p,"cross",x)/g(k,"box1","cross",x):.2f}' for x in R)+' |')
L+=['','## 読み取り','',
'- **この計算核では、谷はクロスパイプが作っている。** クロスパイプをなくすと、2100〜3100rpmの流入空気は設定Dで90〜121、設定Cで100〜122になる（ありは59〜75）。残留ガスは12〜20%から、2200〜2900rpmで1%以下になる。',
'- **細い吸気管は谷を埋めない。** 2100〜3100rpmの変化は−3〜+3で、高回転は下がる（内径50mmは3900rpm以上で−4〜−9、内径70mmは−1〜−3）。クロスパイプのあり・なしのどちらでも同じ。',
'- **クロスパイプの利得は3900〜5300rpmだけ。** 流入空気で+2〜+17%、捕捉新気で+1〜+6%。6300rpm以上は差が0.3%以内。',
'- **表の差の形と合う。** 「この車 ÷ 純正のCSL」は、2100〜3100rpmで0.66〜0.92、3900〜5300rpmで1.06〜1.12、6300rpm以上で1.00〜1.01。モデルの「あり ÷ なし」は同じ並びになる。違うのは深さで、モデルは谷を深く出す（2100〜3100rpmで0.54〜0.67）。2200・2400rpm（表0.87・0.92、モデル0.56〜0.66）と1800rpm（表0.78、モデル0.93〜0.98）は合わない。',
'- **クロスパイプなし・純正の角度では、捕捉新気が2200〜7900rpmで96〜111とほぼ平ら**（2100rpmは89〜98、1800rpmは66）。流入空気が捕捉新気より多い分（2200〜2900rpmで7〜17）は、オーバーラップ中に排気へ抜けた新気。','',
'## 注意','',
'- 純正のCSLの表は別の車の値で、違いはクロスパイプと吸気管だけではない（`EXHAUST_STABILIZATION_NOTES.md` のBMW研修資料の読み取りでは、カムの作用角もCSLは268/264、この車は260/260）。「純正は左右独立」は `CSL_Simulator` の `models.py` の扱いによる。',
'- 細い管は1容積の箱（`airbox=1`）への入口として入れた。箱の中のバンク間の動きは解いていない。重いモデル（Stage 67）の「細い管で2700rpmが+33〜35」は、この計算核では出なかった。Stage 67 は管を「常時開の並列管」として足していて、その記録の中で形が疑わしいとされている。',
'- 2200rpmのクロスパイプありは未収束が多い（設定Cは4つとも）。',
'- モデルの谷は実車より深い（2700rpm・全開で63〜65、この車の表は74.8）。クロスパイプなしの値がそのまま実車で出るとは言えない。',
'- 実車での確認はしていない。']
open(os.path.join(out,'REPORT.md'),'w',encoding='utf-8',newline='\n').write('\n'.join(L)+'\n')
print('\n'.join(L[10:]))
