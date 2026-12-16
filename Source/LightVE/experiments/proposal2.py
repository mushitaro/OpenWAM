# The confirmed VANOS map proposal as data: both maps (stock and changed) and the fill table with its estimate at the changed angles.
import copy, csv, datetime, json, os, sys
root = os.environ["OPENWAM_DATA_ROOT"]
repo = os.path.expanduser("~/mnt/OpenWAM")
sys.path.insert(0, os.path.join(repo, "CSL_Simulator", "backend")); sys.path.insert(0, os.path.join(repo, "Source", "LightVE"))
from app.calibration_maps import load_maps, vanos_target
from sweep import ro_factor
m = load_maps(os.path.join(root, "active", "app_data"))
rf, s_in, s_ex = m["kf_rf_soll"], m["kf_evan1_soll"], m["kf_avan1_soll"]
row = lambda t, y: min(range(len(t["y_axis"])), key=lambda k: abs(t["y_axis"][k] - y))
def changed(stock, cells):                      # cells: {load row %: {rpm: display angle}}
    new = copy.deepcopy(stock)
    for y, c in cells.items():
        for rpm, a in c.items(): new["values"][row(new, y)][new["x_axis"].index(rpm)] = float(a)
    return new
CELLS = json.load(open(os.path.expanduser("~/lv/cells_v2i.json")))      # every changed cell: load row -> rpm -> display angle
IN = {int(y): {int(r): a for r, a in c.items()} for y, c in CELLS["intake"].items()}
EX = {int(y): {int(r): a for r, a in c.items()} for y, c in CELLS["exhaust"].items()}
n_in, n_ex = changed(s_in, IN), changed(s_ex, EX)
ang = lambda ti, te, rpm, ro: (vanos_target(ti, rpm, ro * ro_factor(rpm)), vanos_target(te, rpm, ro * ro_factor(rpm)))
S = {"D": "port120_coolheaders_curtain065", "C": "delay140_curtain065"}
def runs(s):                                    # every direct run of a changed map, keyed by (rpm, fill-table row)
    out = {}
    for name, day in (("to2900_wot", "20261214"), ("to2900_ro45_65_85", "20261214"), ("to2900_low_ro45_65_85", "20261214"), ("in3100_76_ex3100_85_ex3800_83_wot", "20261214"),
                      ("in3100_76_ex3100_85_ex3800_83_ro45_65_85", "20261214"), ("row45_stock3100_ex3800_83", "20261214"),
                      ("cells_v2i_ro30_25_20_15_all", "20261215"), ("cells_v2i_ro45_low", "20261215")):
        folder = f"light_ve_map_check_{name}_{S[s]}_{day}"
        for r in csv.DictReader(open(os.path.join(root, "active", folder, "results.csv"))):
            out.setdefault((float(r["rpm"]), float(r["ro"])), []).append((folder, {k: float(v) for k, v in r.items()}))
    return out
R = {s: runs(s) for s in S}
est = {s: [list(map(lambda v: 100 * v, r)) for r in rf["values"]] for s in S}
cells, problems = [], []
for yi, ro in enumerate(rf["y_axis"]):
    for xi, rpm in enumerate(rf["x_axis"]):
        a0, a1 = ang(s_in, s_ex, rpm, ro), ang(n_in, n_ex, rpm, ro)
        if max(abs(a1[0] - a0[0]), abs(a1[1] - a0[1])) < 0.05: continue           # the angles here do not change: the table value stays
        c = {"rpm": rpm, "ro": round(ro, 2), "table": round(100 * rf["values"][yi][xi], 2), "stock_in": round(a0[0], 2), "stock_ex": round(a0[1], 2), "new_in": round(a1[0], 2), "new_ex": round(a1[1], 2)}
        for s in S:
            hit = [(f, r) for f, r in R[s].get((float(rpm), float(ro)), []) if abs(r["new_in"] - a1[0]) < 0.05 and abs(r["new_ex"] - a1[1]) < 0.05 and abs(r["stock_in"] - a0[0]) < 0.05 and abs(r["stock_ex"] - a0[1]) < 0.05]
            if not hit: problems.append(f"no run with the proposal's angles: {s} {rpm} rpm RO {ro:.1f} ({a1[0]:.1f}/{a1[1]:.1f})"); continue
            f, r = hit[-1]
            ratio = r["new_inlet_pct"] / r["stock_inlet_pct"]
            est[s][yi][xi] = round(100 * rf["values"][yi][xi] * ratio, 2)
            c[s] = {"folder": f, "stock_inlet": r["stock_inlet_pct"], "new_inlet": r["new_inlet_pct"], "stock_fresh": r["stock_fresh_pct"], "new_fresh": r["new_fresh_pct"],
                    "fresh_gain_pct": round(r["fresh_gain_pct"], 2), "inlet_gain_pct": round((ratio - 1) * 100, 2), "estimate": est[s][yi][xi], "converged": bool(r["stock_converged"] and r["new_converged"])}
        cells.append(c)
data = {"made": datetime.datetime.now().strftime("%Y%m%dT%H%M%S"), "decision": "45 to 85 % rows as confirmed by the owner on 2026-12-15 (3100 rpm cells: intake 76 / exhaust 85 in the 65 % and 85 % rows); the 15 to 30 % rows added the same day, not yet confirmed",
        "vanos": {"y_axis": [round(v, 3) for v in s_in["y_axis"]], "intake": {"x_axis": s_in["x_axis"], "stock": s_in["values"], "new": n_in["values"], "changed": {str(k): v for k, v in IN.items()}},
                  "exhaust": {"x_axis": s_ex["x_axis"], "stock": s_ex["values"], "new": n_ex["values"], "changed": {str(k): v for k, v in EX.items()}}},
        "fill": {"x_axis": rf["x_axis"], "y_axis": [round(v, 2) for v in rf["y_axis"]], "table": [[round(100 * v, 2) for v in r] for r in rf["values"]], "estimate": est, "cells": cells}}
out = [f"changed cells of the fill table: {len(cells)}   problems: {len(problems)}"] + ["  " + p for p in problems] + ["",
       "   rpm     RO  table | angles stock -> new          | D: inlet ratio  estimate  fresh | C: inlet ratio  estimate  fresh   (* = not converged)"]
for c in cells:
    f = lambda s: (f"{c[s]['inlet_gain_pct']:+6.1f}%  {c[s]['estimate']:6.1f}  {c[s]['fresh_gain_pct']:+6.1f}%" + (" " if c[s]["converged"] else "*")) if s in c else "   (no run)             "
    out.append(f"  {c['rpm']:5.0f} {c['ro']:6.1f} {c['table']:6.1f} | {c['stock_in']:5.1f}/{c['stock_ex']:5.1f} -> {c['new_in']:5.1f}/{c['new_ex']:5.1f} | {f('D')} | {f('C')}")
text = "\n".join(out); print(text)
if problems: raise SystemExit("not written: some cells have no run")
folder = os.path.join(root, "active", "light_ve_map_proposal_" + datetime.datetime.now().strftime("%Y%m%d"))
if os.path.exists(os.path.join(folder, "REPORT.md")): raise SystemExit("already written: " + folder)
os.makedirs(folder, exist_ok=True)
json.dump(data, open(os.path.join(folder, "proposal.json"), "w", encoding="utf-8"), ensure_ascii=False)
json.dump(CELLS, open(os.path.join(folder, "cells.json"), "w", encoding="utf-8"), indent=1)
fmt = lambda t, rows: "\n".join(f"  {t['y_axis'][row(t, y)]:5.1f} % | " + " ".join(f"{v:5.0f}" for v in t["values"][row(t, y)]) for y in rows)
ROWS = (15, 20, 25, 30, 45, 65, 85)
with open(os.path.join(folder, "REPORT.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("# VANOSマップの変更案（15〜85%行）\n\n"
            "- 目的: 変更案を、VANOSマップ2枚（純正と変更後、16×16）と、変更後の角度での kf_rf_soll の見込み（20×24）として1つにまとめる。15〜30%行を足した版で、light_ve_map_proposal_20261214（45〜85%行だけ）の次の版。3Dグラフ（view.html）は proposal.json の値を埋め込んで描く。cells.json は変更したセルの一覧で、check_map.py の cells= にそのまま渡せる。\n"
            f"- 担当: Claude（Cowork）  実行ID: {data['made']}\n"
            "- 決定: 45〜85%行は確定済み（運営者、2026-12-15。3100rpmのセルは65・85%行で吸気76 / 排気85）。15〜30%行は、この版で足した案で、まだ運営者の確定を受けていない。\n"
            "- 入力: active/app_data の VANOSマップ（uploaded_mss54.bin）と kf_rf_soll（csl_ecu_maps.json）、直接計算の結果 light_ve_map_check_*_20261214 と light_ve_map_check_cells_v2i_*_20261215（設定DとC）。\n"
            "- 見込みの計算: 変更後の kf_rf_soll = いまの表 ×（モデルの流入空気：変更後 ÷ 純正）。角度が変わらないセルは、いまの表のまま。使った計算は、純正と変更後の角度がこの変更案と0.05°以内で一致するものだけ。\n"
            "- 限界: モデルの上の数字で、実車では確かめていない。DMEには書いていない。RO 45以上の1400rpmは純正を下回る（RO 65以上は未収束）。設定Dの2300rpmは純正を下回る。VANOSマップの行と行の間（充填効率表に行が無い開口）と、15%行より下は確かめていない。詳しくは Source/LightVE/README.md。\n\n"
            "## 吸気 KF_EVAN1_SOLL（15〜85%行、表示角）\n\n```\n  軸 rpm  | " + " ".join(f"{v:5.0f}" for v in s_in["x_axis"]) + "\n純正\n" + fmt(s_in, ROWS) + "\n変更案\n" + fmt(n_in, ROWS) + "\n```\n\n"
            "## 排気 KF_AVAN1_SOLL（15〜85%行、表示角）\n\n```\n  軸 rpm  | " + " ".join(f"{v:5.0f}" for v in s_ex["x_axis"]) + "\n純正\n" + fmt(s_ex, ROWS) + "\n変更案\n" + fmt(n_ex, ROWS) + "\n```\n\n"
            "## kf_rf_soll の変わるセル\n\n```\n" + text + "\n```\n\n## 作り方（この1回のための手順。リポジトリには置いていない）\n\n```python\n" + open(__file__, encoding="utf-8").read() + "```\n")
print("\nwritten:", folder)
