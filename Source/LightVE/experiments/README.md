# 実験のスクリプト（計算を回したもの、文書と表を作ったもの）

運営者の言葉（2026-12-16）：「実験のプロセスそのものが資産」。ここには、2026-12-11〜12-16に計算核 `light_ve` で行った実験の、計算を回したスクリプトと、結果の文書・表を作ったスクリプトを、**実行したときのまま**置いています。直していません。

- もとの場所は、PCの中のClaudeの作業場所（`device_bash` の `~/lv`。運営者からは見えない所）でした。スクリプトの中の `~/lv/...` はその場所です。そのままでは動きません。動かすには、計算核を `Source/LightVE/light_ve.cpp` から作り、`LIGHT_VE_EXE` と生の出力の場所を合わせます。
- 生の出力（計算核の出力の全部）は `OpenWAM-data/active/light_ve_raw_runs_and_scripts_until_20261216` にあります。
- 結果（文書 `REPORT.md` と `runs.csv`）は `OpenWAM-data/active/light_ve_*` の各フォルダにあります。下の表の「結果のフォルダ」は、スクリプトの中の名前と、引数の突き合わせで自動で出したものです。空欄は、突き合わせできなかったものです（結果の文書を、スクリプトを残さずに作った実験があります）。
- `box.py` は、実験の途中で2回書き足しています（箱の太さの行を追加）。`cat2.py`、`box3.py`、`box4.py` は `box.py` から作りました。
- `save_process.py` は、このフォルダと生の出力のフォルダを作ったスクリプトです（下の表には入っていません）。
- **これからの実験は、スクリプトと生の出力を、結果のフォルダに一緒に入れます**（`driver.py`、`report.py`、`runs_raw.jsonl`。最初の例は `light_ve_section2_box_70x146_20261216`）。ここには足しません。

| スクリプト | 日付（UTC） | 何をしたか（スクリプトの先頭の説明） | 計算核の実行ファイル | 生の出力 | 結果のフォルダ |
|---|---|---|---|---|---|
| `box.py` | 2026-12-16 | Box in section 2 (owner confirmed it is on the car, 2026-12-16): no box / each pipe its own chamber / chambers open to each other half-way. | light_ve_box | box_cache.jsonl | light_ve_section2_box_20261216 |
| `box3.py` | 2026-12-16 | Box in section 2 (owner confirmed it is on the car, 2026-12-16): no box / each pipe its own chamber / chambers open to each other half-way. | light_ve_box | box3_cache.jsonl | light_ve_section2_box_dimensions_20261216 |
| `box3_report.py` | 2026-12-16 |  |  | box3_cache.jsonl cat2_cache.jsonl | light_ve_catalyst_cells_box_topology_20261216<br>light_ve_section2_box_dimensions_20261216 |
| `box4.py` | 2026-12-16 | Box in section 2 (owner confirmed it is on the car, 2026-12-16): no box / each pipe its own chamber / chambers open to each other half-way. | light_ve_box | box4_cache.jsonl | light_ve_section2_box_70x146_20261216 |
| `box4_report.py` | 2026-12-16 |  |  | box4_cache.jsonl | light_ve_section2_box_70x146_20261216 |
| `box_report.py` | 2026-12-16 |  |  |  | light_ve_section2_box_20261216 |
| `box_tab.py` | 2026-12-16 |  |  | box_cache.jsonl | light_ve_section2_box_20261216 |
| `cat.py` | 2026-12-16 | Catalyst substrate (laminar channels) in the can: factory topology against the factory table, and the owner's topology with its 200 cpsi catalysts. | light_ve_cat | cat_cache.jsonl | light_ve_catalyst_substrate_20261216 |
| `cat2.py` | 2026-12-16 | Catalyst cell density on the current topology (box in section 2, own chambers, res_d=90), setting D.  cat2_cache.jsonl | light_ve_box | cat2_cache.jsonl | light_ve_catalyst_cells_box_topology_20261216 |
| `cat2_report.py` | 2026-12-16 |  |  | box_cache.jsonl cat2_cache.jsonl | light_ve_catalyst_cells_box_topology_20261216<br>light_ve_catalyst_substrate_20261216<br>light_ve_section2_box_20261216 |
| `fac.py` | 2026-12-16 | Factory exhaust topology in the kernel: no crosspipe, unequal front pipes (bank 1 480 mm, bank 2 280 mm from collector to catalyst), H 80 mm after the catalysts. | light_ve_fac | fac_cache.jsonl | light_ve_factory_topology_20261216 |
| `fac2.py` | 2026-12-16 | Factory exhaust with the owner's dimensions (2026-12-16): no crosspipe, collector to catalyst taper 1190 mm (bank 1) / 880 mm (bank 2), catalyst 300 cpsi, | light_ve_cat | fac2_cache.jsonl | light_ve_factory_topology_owner_dims_20261216 |
| `fac2b.py` | 2026-12-16 | Factory exhaust (owner's dimensions): colder exhaust walls against BMW's KF_RF_KORR_DRREL.  usage: fac2b.py <budget s> | light_ve_cat | fac2b_cache.jsonl | light_ve_factory_topology_owner_dims_20261216 |
| `fac3.py` | 2026-12-16 | Section 2 bore 60 mm (owner, 2026-12-16): factory topology against the factory table, and the owner's car (crosspipe, catalysts at 300 cpsi: the factory figure; the car's own are SACLAM, cell count unknown, owner 2026-12-30; H 270 mm after them, no resonator). | light_ve_cat | fac3_cache.jsonl | light_ve_section2_bore60_20261216 |
| `fac_report.py` | 2026-12-16 |  |  | fac_cache.jsonl | light_ve_factory_topology_20261216 |
| `gains.py` | 2026-12-15 |  |  |  |  |
| `grid_sum.py` | 2026-12-15 |  |  |  |  |
| `proposal.py` | 2026-12-14 |  |  |  |  |
| `proposal2.py` | 2026-12-15 |  |  | cells_v2i.json | light_ve_map_proposal_20261214 |
| `proposal3.py` | 2026-12-15 |  |  | cells_v3.json | light_ve_map_proposal_20261215 |
| `proposal4.py` | 2026-12-15 |  |  | cells_v4.json | light_ve_map_proposal_rail_20261215<br>light_ve_map_search_low_rows_rail_20261215 |
| `pulls.py` | 2026-12-14 |  |  |  |  |
| `rail_check.py` | 2026-12-15 |  |  |  |  |
| `rail_report.py` | 2026-12-15 |  |  |  | light_ve_rail_icv_check_20261215<br>light_ve_stock_cam_rail_only_ro5_15_port120_coolheaders_curtain065_20261215 |
| `recheck.py` | 2026-12-15 |  |  |  |  |
| `recheck2.py` | 2026-12-15 |  |  |  |  |
| `row30.py` | 2026-12-15 | Scan of the row-30 cells around 3100 rpm with the rail kernel: fresh gain against the stock map at RO 30, both settings. | light_ve_rail | row30_cache.jsonl | light_ve_map_proposal_20261215 |
| `rows_scan.py` | 2026-12-15 | Scan of the cells around 3100 rpm of the low rows (11, 7.6, 4.8, 2.4, 1.6 %) with the rail kernel: fresh gain against the stock map, both settings. | light_ve_rail | cells_low_base.json rows_cache.jsonl |  |
| `search.py` | 2026-12-14 |  |  | g_c.json g_d.json |  |
| `search2.py` | 2026-12-14 |  |  | g_c.json g_d.json |  |
| `search3.py` | 2026-12-15 |  |  | g_c.json g_d.json |  |
| `sens.py` | 2026-12-16 | Owner's car, corrected topology: one unverified dimension at a time (setting D, wide open, stock angles).  usage: sens.py <budget s> | light_ve_h | sens_cache.jsonl | light_ve_exhaust_dimension_sensitivity_20261216 |
| `valley.py` | 2026-12-15 |  |  | g_c.json g_d.json |  |
| `valley2.py` | 2026-12-15 |  |  | g_rail_C.jsonl g_rail_D.jsonl |  |
| `valley3.py` | 2026-12-15 |  |  | g_rail_C.jsonl g_rail_D.jsonl |  |
| `valley_cause.py` | 2026-12-15 | Cause of the wide-open valley: crosspipe (with / without) x intake (as the car is / narrow inlet pipe), stock VANOS angles, both settings, rail=1. | light_ve_rail | vc_cache.jsonl |  |
| `vc_report.py` | 2026-12-15 |  |  | vc_cache.jsonl | light_ve_valley_cause_crosspipe_intake_pipe_20261215 |
| `xpos.py` | 2026-12-15 | Crosspipe moved rearward: front pipe length (collector to crosspipe, sec_len, measured 750 mm) swept at the stock VANOS angles, wide open, both settings, rail=1. | light_ve_rail | xpos_cache.jsonl |  |
| `xpos_report.py` | 2026-12-15 |  |  | xpos_cache.jsonl | light_ve_crosspipe_position_sweep_20261215 |
| `xres.py` | 2026-12-16 | Crosspipe moved rearward: front pipe length (collector to crosspipe, sec_len, measured 750 mm) swept at the stock VANOS angles, wide open, both settings, rail=1. | light_ve_rail | xres_cache.jsonl |  |
| `xshape.py` | 2026-12-15 | Crosspipe moved rearward: front pipe length (collector to crosspipe, sec_len, measured 750 mm) swept at the stock VANOS angles, wide open, both settings, rail=1. | light_ve_rail | xshape_cache.jsonl |  |
| `run_c.sh` | 2026-12-12 |  | light_ve_throat | g_c.json |  |
| `run_d.sh` | 2026-12-12 |  | light_ve_throat | g_d.json |  |
| `run_f.sh` | 2026-12-12 |  | light_ve_throat | g_c.json g_d.json |  |
| `run_g.sh` | 2026-12-14 |  | light_ve_throat | g_c.json g_d.json |  |
| `run_g2.sh` | 2026-12-15 |  | light_ve_rail |  |  |
| `run_k.sh` | 2026-12-14 |  | light_ve_throat | g_c.json g_d.json |  |
| `run_l.sh` | 2026-12-15 |  | light_ve_throat | g_c.json g_d.json |  |
| `run_m.sh` | 2026-12-14 |  | light_ve_throat | g_c.json g_d.json |  |
| `run_n.sh` | 2026-12-14 |  | light_ve_throat | g_c.json g_d.json |  |
| `run_p.sh` | 2026-12-14 |  | light_ve_throat | g_c.json g_d.json |  |
| `run_q.sh` | 2026-12-15 |  | light_ve_throat | g_c.json g_d.json |  |
| `run_r.sh` | 2026-12-15 |  | light_ve_rail |  |  |
| `run_v.sh` | 2026-12-15 |  | light_ve_throat | g_c.json g_d.json |  |
| `run_w.sh` | 2026-12-15 |  | light_ve_rail |  | light_ve_map_proposal_20261215 |
| `run_x.sh` | 2026-12-15 |  | light_ve_rail |  |  |

## 追記（2026-12-17）

- `scan1.sh`〜`scan5.sh` を足しました。2026-12-16に保存したときに、名前が `run_*.sh` でなかったために取りこぼしていたシェルです（上の表には入っていません。中身は実行したときのまま）。
- `pages/` は、アーティファクトのページを作るもとです（`topo_build.py` と `topology_page.html` が「排気のトポロジーと寸法」、`vanos_map_page_template_v2_20261217.html` と `vanos_map_page_build.py` が「VANOSマップ変更案」。`*_v1_*` と `vanos_map_page_template.html` は直す前の版）。
