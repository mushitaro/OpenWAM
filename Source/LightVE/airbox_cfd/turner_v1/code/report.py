"""Read back completed solver files, plot results and document their conditions."""
import csv
import hashlib
import json
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from matplotlib import font_manager
from app.simulator.turner_plenum_boundary import replay_boundary
from geometry import Grid
from mean_flow import field,read_case
from acoustics import PORT_NAMES,straight_tube_check

def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def sha(path):
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

def collect_flow(out):
    rows=[]; summary={}
    for case in sorted(out.glob("RANS_*")):
        _,hh,qq,control=case.name.split("_")
        h=int(hh[:-2]); q=int(qq[:-2])
        grid=Grid.make(h,45)
        cells,_,_,_,_,ports=grid.network()
        vals=read_case(case,ports,h,len(cells))
        log=(case/"simpleFoam.log").read_text()
        if ("Mesh OK." not in (case/"checkMesh.log").read_text() or "End" not in log or
                len(vals)!=2 or vals[-1]["iteration"]!=350):
            raise ValueError(f"Incomplete flow case {case.name}")
        prev,now=vals
        rows.extend([{"grid_mm":h,"control":control,"nominal_Ls_each":q,"port":i+1,
                      "flow_Ls":now["outward_m3s"][i+1]*1000,"loss_Pa":p,
                      "last_50_iterations_change_Pa":p-prev["loss_Pa"][i]}
                     for i,p in enumerate(now["loss_Pa"])])
        summary[case.name]=vals
    if len(rows)!=30: raise ValueError("Expected two equal-flow rates at two grids and one common-pressure check")
    with (out/"mean_pressure_loss.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,rows[0].keys());writer.writeheader();writer.writerows(rows)
    save(out/"flow_results.json",summary)
    return rows,summary

def figures(out,rows):
    for font in ("Yu Gothic","Meiryo","Noto Sans CJK JP"):
        if any(f.name==font for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"]=font;break
    fig,(ax,bx)=plt.subplots(1,2,figsize=(11,4.3),layout="constrained",gridspec_kw={"width_ratios":[1.4,1]})
    p=np.loadtxt(out/"gap45_h8_r40_pulse.csv",delimiter=",",skiprows=1)
    colors=["#778593","#007da5","#314252","#d46528","#378c72","#886caa"]
    for i,k in enumerate(colors):
        ax.plot(1000*p[:,0],p[:,i+3],color=k,lw=2 if i in (1,3) else 1,label=f"{i+1}番")
    ax.axhline(0,color="#80909d",lw=.6);ax.set(xlim=(0,3.5),xlabel="パルス開始からの時間 [ms]",ylabel="入口圧力の変化 [Pa]",
             title="3番をピーク 1 L/s で吸引 · 基準奥行き 45 mm")
    ax.legend(ncol=3,fontsize=8)
    for i in [1,3]:
        vals=[]
        for depth in (25,45,65):
            pp=np.loadtxt(out/f"gap{depth}_h8_r40_pulse.csv",delimiter=",",skiprows=1)
            vals.append(np.min(pp[pp[:,0]<.004,i+3]))
        bx.plot([25,45,65],vals,"o-",color=colors[i],label=f"{i+1}番")
    bx.set(xlabel="フィルター面から吸い口まで [mm]",ylabel="初めの4 msの最低圧力 [Pa]",xticks=[25,45,65],title="隣の2口で負圧を比較")
    bx.legend()
    for a in (ax,bx):a.grid(alpha=.18)
    fig.savefig(out/"runner_pressure.png",dpi=160);plt.close(fig)
    # Cell-centred CFD velocity in a physical slice, with the six excluded trumpet mouths visible.
    grid=Grid.make(8,45);cells,_,_,_,_,_=grid.network()
    path=out/"RANS_8mm_3Ls_commonP"/"350"/"U"
    u=field(path.read_text(),"internalField",True,len(cells))
    idx=np.argmin(abs(grid.axes[2]-22));sel=cells[:,2]==idx
    uv=np.full(grid.tags.shape[:2]+(3,),np.nan)
    uv[cells[sel,0],cells[sel,1]]=u[sel]
    fig,ax=plt.subplots(figsize=(9,5.4),layout="constrained")
    x,y=grid.axes[:2]
    speed=np.linalg.norm(uv,axis=2)
    img=ax.pcolormesh(x,y,speed.T,shading="nearest",cmap="viridis",vmin=0,
                      vmax=max(1.,float(np.nanpercentile(speed,99))))
    step=3
    ax.quiver(x[::step],y[::step],uv[::step,::step,0].T,uv[::step,::step,1].T,
              color="white",width=.0021,scale=24)
    ax.axhline(0,color="#ca6b30",lw=.8,ls="--")
    ax.set(aspect="equal",xlabel="気筒列方向 x [mm]　（左が1番）",ylabel="フィルター面からの距離 y [mm]",
           title=f"フィルターとファンネルを通る断面　z = {grid.axes[2][idx]:.0f} mm\n総流量 18 L/s、6口を同じ静圧に設定")
    fig.colorbar(img,ax=ax,label="流速 [m/s]");fig.savefig(out/"flow_slice.png",dpi=155);plt.close(fig)

def finalize(out):
    plane_wave=straight_tube_check()
    rows,flow=collect_flow(out)
    a=read(out/"acoustic_results.json"); g=read(out/"geometry_results.json"); photos=read(out/"photo_registration.json")
    tc=read(out/"compressible_results.json")
    held=np.loadtxt(out/"holdout.csv",delimiter=",",skiprows=1)
    production=replay_boundary(out/"boundary_kernel.npz",held[:,0],held[:,1:8])
    replay_error=float(np.max(abs(production-held[:,15:22])))
    if replay_error>1e-9: raise ValueError("Published 1D replay failed")
    harmonic={}
    reciprocal=[]
    dissipative=[]
    for h,n in ((10,15),(8,5)):
        with (out/f"impedance_{h}mm.csv").open() as f: table=list(csv.DictReader(f))
        if len(table)!=n*49 or len({(r["Hz"],r["source"],r["receiver"]) for r in table})!=len(table):
            raise ValueError("Incomplete harmonic matrix")
        harmonic[h]=max(float(r["relative_linear_residual"]) for r in table)
        for hz in {row["Hz"] for row in table}:
            z=np.empty((7,7),complex)
            for r in table:
                if r["Hz"]==hz:
                    z[PORT_NAMES.index(r["receiver"]),PORT_NAMES.index(r["source"])]=complex(
                        float(r["real_Pa_s_m3"]),float(r["imag_Pa_s_m3"]))
            reciprocal.append(float(np.linalg.norm(z-z.T)/np.linalg.norm(z)))
            dissipative.append(float(np.linalg.eigvalsh((z+z.conj().T)/2).min()))
    if max(reciprocal)>1e-6 or min(dissipative)<-1e-5:
        raise ValueError("No-flow transfer violates reciprocity or passivity at a sampled frequency")
    if any(case["STL"]["non_two_face_edges"] for case in g.values()):
        raise ValueError("Unclosed STL")
    figures(out,rows)
    per=a["pulse"]["gap45_h8_r40"]
    depths="\n".join(f"| {d} | {g[str(d)]['volumes']['inlet_L']:.2f} | {g[str(d)]['volumes']['plenum_free_L']:.2f} | {sum(g[str(d)]['volumes']['funnel_L']):.2f} | {g[str(d)]['volumes']['whole_L']:.2f} |" for d in [25,45,65])
    pulses="\n".join(f"| {i+1} | {x['min_Pa']:.2f} | {x['ten_percent_ms']:.3f} | {x['trough_ms']:.3f} |" for i,x in enumerate(per))
    steady="\n".join(f"| {q} | "+" | ".join(f"{r['loss_Pa']:.2f}" for r in rows if r['control']=='equalQ' and r['grid_mm']==8 and r['nominal_Ls_each']==q)+" |" for q in (3,6))
    rms=a["holdout"]; st=g["45"]["STL"]
    opening=g["45"]["effective_filter_face_m2_at_8mm"]
    qsplit=[r["flow_Ls"] for r in rows if r["control"]=="commonP"]
    maxgrid=max(abs(r["loss_Pa"]-next(t["loss_Pa"] for t in rows if t["control"]=="equalQ" and t["grid_mm"]==10 and (t["nominal_Ls_each"],t["port"])==(r["nominal_Ls_each"],r["port"]))) for r in rows if r["grid_mm"]==8 and r["control"]=="equalQ")
    maxdrift=max(abs(r["last_50_iterations_change_Pa"]) for r in rows)
    report=f"""# Turner S54 エアボックス　形状・圧力・1D受け渡し

3番だけを短く吸引すると隣の2番と4番に圧力低下が生じた。吸い口前を25 mmから65 mmに動かすと、どちらの低下が強いかが逆転した。この順位を実車仕様として固定できる段階には達していない。

## 写真と形状
実車装着品と同じTurner製品の提供写真9枚を使用。5枚目の透視図で6口・柱・入口を、2枚目で口の縁と柱を、8枚目でスロットル側を照合した。1・4・7・9枚目は入口と外殻、3枚目は車載方向、6枚目は接続口の参考とした。独立したカメラ姿勢で3D輪郭を再投影した [重ね合わせ](photo_overlays.png) の黄色×はカメラ計算から除外した画像上の手動目印。原寸ピクセルでの残差・全対応点は [登録データ](photo_registration.json) に収録。
透視図の3・5番の中心残差は {photos['085940']['error_px']['L3']:.0f} / {photos['085940']['error_px']['L5']:.0f} px、フィルター奥側の上下端は {photos['085940']['error_px']['Ftr']:.0f} / {photos['085940']['error_px']['Fbr']:.0f} px。フィルター縁の同定・断面の角度・奥行きに大きな不確かさがある。画像はカメラ校正済みの正投影図ではない。

入口内径190 mm、フィルター接続面550 × 190 mm、ファンネル長170 mmを基準にした。軸方向投影長と高さ変化による中心線長は170 mm。入口中心からフィルター中心までの直線距離は約398 mmで、記録のダクト長400 mmとは定義が異なる。外枠8 mm、向かって奥側下部の切欠き、柱径14 mm、気筒ピッチ91 mm、口径70→52 mm、リップから先の中心線高さ変化26 mm、殻の断面は近似値。ファンネル上流の口面はフィルターと平行と仮定した。8 mm格子の実連通フィルター面積は {opening*1e4:.1f} cm²（550 × 190 mm の外接面積は1045 cm²）。ろ材の繊維・プリーツは等価抵抗で扱う。ICV・ブローバイなどの戻り枝はこの単体試験では閉止。

| 吸い口前 mm | 入口→フィルター L | 共通プレナム L | ファンネル6本 L | 全体 L |
|---:|---:|---:|---:|---:|
{depths}

22.9 Lは測定区間が不明。形状合わせには使っていない。体積は2.5 mm格子を集計した。基準STLは {st['triangles']:,} 面、2面で共有されない辺は {st['non_two_face_edges']}、STL積分容積は {st['signed_volume_abs_L']:.3f} L。STLはmm単位で入口・出口を閉じた空気領域。[部位ラベル付き格子](labelled_fluid_mm.npz) は0=外部・固体、1=入口側、2=箱、3～8=1～6番の管内。最優先の追加寸法は中央ファンネルの最前縁からフィルター取付面までの垂直距離。

## 3番の短時間吸引
最大1 L/s、幅0.70 msの正弦二乗パルス。表は静止空気の3D圧縮性線形有限体積計算での断面平均。音速343 m/s、密度1.20 kg/m³、入口は平面波整合終端、他の5口は変動流量ゼロ、フィルター抵抗40 Pa/(m/s)を仮定した。開始時から初めの4 msの最低圧力と、その負圧の10%に初めて達した時刻を示す。遅れには励振波形と判定しきい値の影響がある。[波形図](runner_pressure.png)

| 受け側 | 最低圧力 Pa | 10%時刻 ms | 最低圧時刻 ms |
|---:|---:|---:|---:|
{pulses}

8 mm格子で吸い口前を25・45・65 mm、基準奥行きで格子を10・8・6 mm、フィルター抵抗を0・40・80 Pa/(m/s)として比較した。[全数値](acoustic_results.json)。6 mmも独立の実測参照ではない。直管の進行波の解析解との照合では、圧力波形の相対誤差 {plane_wave['relative_waveform_error']*100:.2f}%、ピーク {plane_wave['model_peak_Pa']:.3f} Pa（解析解 {plane_wave['analytic_peak_Pa']:.3f} Pa）。

## 平均流と有限流量での圧力波
OpenFOAM v1912 simpleFoam、非圧縮RANS・k-ω SST。速度入口と6口の体積流量を指定し、入口から各ファンネル口までの流束加重全圧差を採った。フィルターは20 mm厚相当、平均面速から求める一様圧力ジャンプを仮定。2点とも6口均等吸引の条件なので、1口だけが吸う場合への外挿は未評価。

| 各口流量 L/s | 1番 Pa | 2番 Pa | 3番 Pa | 4番 Pa | 5番 Pa | 6番 Pa |
|---:|---:|---:|---:|---:|---:|---:|
{steady}

10→8 mm格子で全圧差の最大差は {maxgrid:.2f} Pa、最後の50反復での最大変化は {maxdrift:.2f} Pa。小さな気筒順位にはこの数値差が含まれる。別試験で総入口18 L/s、6口を同じ静圧にして得た各流量は順に {', '.join(f'{q:.2f}' for q in qsplit)} L/s。[速度断面](flow_slice.png)・[ケース別の全圧差と流量](mean_pressure_loss.csv)

rhoPimpleFoamでも各口3 L/sを基準に3番へ同じ追加パルスを与えた。10 mm格子・完全気体・粘性層流・9 µs刻みの {tc['time_ms']:.2f} ms計算。初期流・圧力は定常ケースを使用し、同じ初期状態からの無励振計算を引いた。丸入口の流量を固定し、最初の波を比較した。この区間の2番・4番の最低圧力は {tc['CFD_min_Pa'][1]:.2f} / {tc['CFD_min_Pa'][3]:.2f} Pa。同じ格子・区間での線形音響との差のRMSは {tc['rms_difference_Pa'][1]:.2f} / {tc['rms_difference_Pa'][3]:.2f} Pa。[2方式の時系列](compressible_check.csv)

## OpenWAMへの受け渡し
境界は丸入口と6つのファンネルのリップで切った7ポート。収録範囲には入口ダクト・フィルター・共通プレナムが含まれる。1D側はファンネルのリップから下流を担当する。定常損失と変動圧は別の出力。
- [周波数別インピーダンス](impedance_10mm.csv) は45～550 Hz中の15周波数で3D圧力方程式を直接評価した7×7の複素行列（線形方程式は反復解法）。[8 mm格子による照合](impedance_8mm.csv) は5周波数。複素位相は exp(+iωt) 規約、Pa·s/m³。各列に単独入力を与えた。最大相対残差は {max(harmonic.values()):.2g}。
- [時間領域の応答](boundary_kernel.npz) は8 mm・奥行き45 mm、9 µs刻み、25.2 ms履歴。配列は [遅れ、受信側、励振側]、順番は入口、1番～6番。正の体積流量は箱へ流入。入口には A/(ρc) の整合終端が並列に入っており、1Dからの入射圧 p+ を与えるときの入口入力は 2A p+/(ρc)。ファンネルの正吸引は負の入力。既存プレナムに圧を加算すると容積が二重になる。
- 6口の時間・幅・符号を変えた未使用の同時入力について、6 mmの3D計算を基準にした。6口全時刻の圧力RMS誤差は単一圧力の計算 {rms['uniform_vs_fine']['rms_Pa']:.2f} Pa、応答行列 {rms['kernel_vs_fine']['rms_Pa']:.2f} Pa。共通圧力の比較は同じ上流ダクト・格子・フィルターを保ち、箱内圧力を各時刻に容積平均したもの。現行エンジン全体との比較ではない。公開アダプターでの保存データの再生誤差 {replay_error:.2g} Pa。[同時入力と比較波形](holdout.csv)
- 有限窓のFFTには打切り誤差がある。定常周波数には impedance CSV を使う。境界は単体の開発用で、実車のランナー圧・VE改善・エンジン連成安定性は未検証。長時間・完全エンジン周期計算は実施していない。

## 再現
OpenWAMチェックアウトから `python CSL_Simulator/backend/scripts/turner_plenum/run.py --run-id new_run` を実行すると、新しい実行IDの下に同じ解析を生成する。元画像のフォルダは `--photos` で指定できる。Pythonパッケージの版とソースのSHA-256は [manifest.json](manifest.json) に記録した。定常・非定常流にはOpenFOAM v1912の checkMesh、simpleFoam、rhoPimpleFoamを使用する。実行済みの全7格子で checkMesh の Mesh OK を確認した。周波数行列の最大相反誤差は {max(reciprocal):.2g}、散逸に対応するエルミート部の最小固有値はサンプルした全周波数で {min(dissipative):.1f} Pa·s/m³。時間応答は短区間用で、離散時間の全帯域で受動性を検定した値ではない。

保存波形はバックエンドの `app.simulator.turner_plenum_boundary.replay_boundary(path, time_s, flows_m3s)` で再生できる。time_s は dt から始まる等間隔、flows_m3s は時刻数×7の配列。戻り値は同じ形の圧力変化［Pa］。起動時の画面・モデル選択には登録していない。
"""
    (out/"REPORT.md").write_text(report,encoding="utf-8")
    return {"status":"component_bench","production_replay_max_Pa":replay_error,"harmonic_max_residual":harmonic,
            "analytic_straight_tube":plane_wave,
            "maximum_relative_reciprocity_error":max(reciprocal),"minimum_sampled_passivity_eigenvalue":min(dissipative),
            "grid_max_loss_difference_Pa":maxgrid,"last50_max_loss_change_Pa":maxdrift}

