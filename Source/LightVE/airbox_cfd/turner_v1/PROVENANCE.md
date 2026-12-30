# 11月の3D計算（turner_v1）の写し

2026年11月23日にPCで行った、Turner製エアボックス単体の計算の記録です。元のファイルをそのまま写しました。内容と限界は `REPORT.md` にあります。`REPORT.md` の中の画像・STLへのリンクは、ここでは開きません（下の「写していないもの」）。

元の場所は、PCのホームフォルダの下の `OpenWAM-data` と `OpenWAM` です。計算に使ったコードは、写した時点でまだコミットされていないファイルでしたが、`manifest.json` に記録された計算時のSHA-256と一致しています。

## 7口の応答（boundary_kernel.npz）の使い方

- `kernel` は float64、形は `[2800, 7, 7]` で、順に `[遅れ, 圧力を読む口, 流量を入れる口]`。口の番号は 0 が丸入口、1〜6 が1〜6番のファンネルの口。
- 刻み `dt_s` は 9e-6 秒、長さは 25.2 ms。格子は 8 mm、フィルター面から口までは 45 mm、フィルターの抵抗は 40 Pa/(m/s)。**7×7の応答があるのは、この1条件だけ**。25 mm と 65 mm、10 mm と 6 mm の格子は、3番だけを吸った波形（`gap*_pulse.csv`）だけがある。
- 入力は体積流量（m³/s）で、**箱に入る向きが正**。エンジンが吸うときは負。質量流量ではない。
- 出力は、各口の断面で平均した圧力の、静止状態からの変化（Pa）。
- 係数は「1刻みだけ 1 m³/s を流したときの圧力」。すでに単位入力の応答なので、割り戻しはいらない。`p[n] = Σ kernel[k] @ q[n-k]` で、**dt は掛けない**。圧力は、その刻みの流量を入れ終えた時刻の値。
- 流量を入れていない口は、流量ゼロ（閉じた壁）として扱った。
- 丸入口は、外から波が来ず、出ていく波も反射しない終端（ρc/A）。大気に開いた口ではない。外から圧力の波 p+ が来るときは、入口の流量に `2 A p+/(ρc)` を入れる。
- 音速 343 m/s、密度 1.20 kg/m³。損失はフィルターの抵抗だけで、壁の摩擦や熱の損失は入っていない。流れのない空気で計算した。
- 口の面積（格子で数えた値）は `port_area_m2`。丸入口 280.3 cm²（直径190 mmの設定）、ファンネルの口 35.2〜36.5 cm²（直径70 mmの設定）。

### つなぐときの注意（写すときに確かめたこと）

- `kernel` を遅れについて足し合わせると、どの組も約 14,000〜17,000 Pa/(m³/s) になる。反射しない丸入口の ρc/A（14,683）にほぼ等しい。つまり、平均の流量をそのまま入れると、1 L/s あたり約 15 Pa の圧力低下が続けて出る。これは入口の終端の仮定から出る値で、実際の圧力損失ではない。平均の損失は `mean_pressure_loss.csv` を使い、応答には平均からの変動だけを入れるか、11月にOpenWAMへつないだときのように6口の平均を引いて使う。
- 25.2 ms は、エンジン2回転（3,000 rpmで40.0 ms、3,900 rpmで30.8 ms）より短い。

## 写したファイル

日時はPCの時計（日本時間）。

| ファイル | 元の場所 | バイト | 更新日時 |
|---|---|---:|---|
| `acoustic_results.json` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/acoustic_results.json` | 6,341 | 2026-11-23 09:35 |
| `boundary_kernel.npz` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/boundary_kernel.npz` | 757,787 | 2026-11-23 09:35 |
| `code/acoustics.py` | `OpenWAM/CSL_Simulator/backend/scripts/turner_plenum/acoustics.py` | 7,421 | 2026-11-23 09:45 |
| `code/geometry.py` | `OpenWAM/CSL_Simulator/backend/scripts/turner_plenum/geometry.py` | 6,778 | 2026-11-23 09:32 |
| `code/harmonic.py` | `OpenWAM/CSL_Simulator/backend/scripts/turner_plenum/harmonic.py` | 2,825 | 2026-11-23 09:36 |
| `code/mean_flow.py` | `OpenWAM/CSL_Simulator/backend/scripts/turner_plenum/mean_flow.py` | 9,706 | 2026-11-23 09:33 |
| `code/photos.py` | `OpenWAM/CSL_Simulator/backend/scripts/turner_plenum/photos.py` | 8,465 | 2026-11-23 09:46 |
| `code/report.py` | `OpenWAM/CSL_Simulator/backend/scripts/turner_plenum/report.py` | 16,547 | 2026-11-23 09:45 |
| `code/run.py` | `OpenWAM/CSL_Simulator/backend/scripts/turner_plenum/run.py` | 3,951 | 2026-11-23 09:44 |
| `code/transient.py` | `OpenWAM/CSL_Simulator/backend/scripts/turner_plenum/transient.py` | 5,957 | 2026-11-23 09:41 |
| `code/turner_plenum_boundary.py` | `OpenWAM/CSL_Simulator/backend/app/simulator/turner_plenum_boundary.py` | 2,021 | 2026-11-23 09:37 |
| `compressible_check.csv` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/compressible_check.csv` | 15,674 | 2026-11-23 09:42 |
| `compressible_results.json` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/compressible_results.json` | 645 | 2026-11-23 09:42 |
| `flow_results.json` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/flow_results.json` | 5,551 | 2026-11-23 09:46 |
| `frequency_response.csv` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/frequency_response.csv` | 83,712 | 2026-11-23 09:35 |
| `gap25_h8_r40_pulse.csv` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/gap25_h8_r40_pulse.csv` | 323,450 | 2026-11-23 09:34 |
| `gap45_h10_r40_pulse.csv` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/gap45_h10_r40_pulse.csv` | 323,469 | 2026-11-23 09:34 |
| `gap45_h6_r40_pulse.csv` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/gap45_h6_r40_pulse.csv` | 323,419 | 2026-11-23 09:34 |
| `gap45_h8_r0_pulse.csv` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/gap45_h8_r0_pulse.csv` | 323,440 | 2026-11-23 09:34 |
| `gap45_h8_r40_pulse.csv` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/gap45_h8_r40_pulse.csv` | 323,541 | 2026-11-23 09:34 |
| `gap45_h8_r80_pulse.csv` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/gap45_h8_r80_pulse.csv` | 323,658 | 2026-11-23 09:34 |
| `gap65_h8_r40_pulse.csv` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/gap65_h8_r40_pulse.csv` | 323,491 | 2026-11-23 09:34 |
| `geometry_results.json` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/geometry_results.json` | 1,628 | 2026-11-23 09:34 |
| `holdout.csv` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/holdout.csv` | 1,047,054 | 2026-11-23 09:35 |
| `impedance_10mm.csv` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/impedance_10mm.csv` | 98,470 | 2026-11-23 09:37 |
| `impedance_8mm.csv` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/impedance_8mm.csv` | 31,871 | 2026-11-23 09:37 |
| `labelled_fluid_mm.npz` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/labelled_fluid_mm.npz` | 54,964 | 2026-11-23 09:34 |
| `manifest.json` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/manifest.json` | 18,745 | 2026-11-23 09:46 |
| `mean_pressure_loss.csv` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/mean_pressure_loss.csv` | 2,219 | 2026-11-23 09:46 |
| `REPORT.md` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/REPORT.md` | 8,553 | 2026-11-23 09:46 |
| `run_info.json` | `OpenWAM-data/active/turner_plenum_20261123/turner_v1/run_info.json` | 427 | 2026-11-23 09:45 |

`holdout.csv` は、複数の口を同時に動かした確認用の試験。列は時刻、7口の流量（`Q_`）、6 mm格子の3D計算（`reference_`）、応答からの再現（`kernel_`）、箱の中の圧力を一つにまとめた計算（`uniform_`）。

## 写していないもの

- 形状のSTL 3つ（25・45・65 mm、各21〜22 MB）。20 MBを超えるため。形は `code/geometry.py` で作れ、45 mmの格子は `labelled_fluid_mm.npz` にある。
- OpenFOAMの計算フォルダ（`RANS_*`、`transient_*` など、約340 MB）。
- 製品写真を使った図と、写真の対応点の記録（`photo_overlays.png`、`geometry_preview.png`、`photo_registration.json`）。このリポジトリは公開されているため。
- 空のファイル `harmonic_10mm.csv`、図の `runner_pressure.png` と `flow_slice.png`。
