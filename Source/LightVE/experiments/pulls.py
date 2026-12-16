import csv, glob, json, os, statistics as st, sys, datetime
root = os.environ["OPENWAM_DATA_ROOT"]
sys.path.insert(0, os.path.join(os.path.expanduser("~/mnt/OpenWAM"), "CSL_Simulator", "backend"))
from app.calibration_maps import load_maps, vanos_target
rf = load_maps(os.path.join(root, "active", "app_data"))["kf_rf_soll"]
rows = []
for f in sorted(glob.glob(os.path.join(root, "active", "app_data", "telemetry", "2026*.json"))):
    for p in json.load(open(f, encoding="utf-8"))["samples"]:
        if not (3200 <= (p.get("rpm") or 0) <= 3950 and (p.get("ro") or 0) >= 85 and (p.get("coolant") or 0) >= 75): continue
        if p["stft1"] == 1 and p["stft2"] == 1: continue                      # trim not active
        if abs(p["evanIst"] - p["evanSoll"]) > 2 or abs(p["avanIst"] - p["avanSoll"]) > 2 or p["evanSoll"] > 2: continue   # stock high-load angles reached
        s = (p["stft1"] + p["stft2"]) / 2
        t = 100 * vanos_target(rf, p["rpm"], p["ro"])
        rows.append({"file": os.path.basename(f), "t_s": round(p["t"], 2), "rpm": p["rpm"], "ro": round(p["ro"], 1), "rf": round(p["rf"], 1), "trim": round(s, 4),
                     "air": round(p["rf"] * s, 1), "in": round(70 + p["evanIst"], 1), "ex": round(128 - p["avanIst"], 1), "p_amb": p["ambientPressure"],
                     "t_amb": p["ambientTemp"], "iat": p["iat"], "table": round(t, 1), "rf_over_table": round(p["rf"] / t, 4)})
model = {}
for s, name in (("D", "port120_coolheaders_curtain065"), ("C", "delay140_curtain065")):
    d = {float(r["rpm"]): float(r["stock_inlet_pct"]) for r in csv.DictReader(open(os.path.join(root, "active", f"light_ve_map_check_to3100_wot_{name}_20261214", "results.csv")))}
    model[s] = {r: d[r] / (d[3100] + (d[3900] - d[3100]) * (r - 3100) / 800) for r in (3300, 3500, 3700)}
lines = ["samples %d from %d files" % (len(rows), len({r["file"] for r in rows})), "",
         "   rpm band   n   trim median (min .. max)   rf/table median |  model: inlet air / straight line between its own 3100 and 3900 values"]
for c in (3300, 3500, 3700, 3900):
    b = [r for r in rows if abs(r["rpm"] - c) <= 100]
    if not b: continue
    m = "" if c not in model["D"] else f"D {model['D'][c]:.2f}   C {model['C'][c]:.2f}"
    lines.append(f"  {c - 100}-{c + 100}  {len(b):2d}   {st.median(r['trim'] for r in b):.3f} ({min(r['trim'] for r in b):.3f} .. {max(r['trim'] for r in b):.3f})        {st.median(r['rf_over_table'] for r in b):.3f}       |  {m}")
lines += ["", "  file              t_s   rpm    ro    rf   trim    air   in/ex       p_amb t_amb iat  table  rf/table"]
lines += [f"  {r['file'][:15]} {r['t_s']:7.2f} {r['rpm']:5.0f} {r['ro']:5.1f} {r['rf']:5.1f} {r['trim']:.3f} {r['air']:6.1f}  {r['in']:5.1f}/{r['ex']:5.1f}  {r['p_amb']:4.0f} {r['t_amb']:3.0f}  {r['iat']:3.0f}  {r['table']:5.1f}  {r['rf_over_table']:.3f}" for r in rows]
text = "\n".join(lines); print(text)
folder = os.path.join(root, "active", "light_ve_pull_samples_" + datetime.datetime.now().strftime("%Y%m%d"))
if os.path.exists(os.path.join(folder, "REPORT.md")): raise SystemExit("already written: " + folder)
os.makedirs(folder, exist_ok=True)
with open(os.path.join(folder, "samples.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
code = open(__file__, encoding="utf-8").read()
with open(os.path.join(folder, "REPORT.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("# 3100〜3900rpm の間の実走サンプル（純正VANOS角・高開度）\n\n"
            "- 目的: 充填効率表の節点 3100rpm と 3900rpm の間で、実車の空気量が表の直線補間からどれだけ外れるかを、既にある走行記録で見る。モデルの設定CとDはこの区間で食い違う。\n"
            f"- 担当: Claude（Cowork）  実行ID: {datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}\n"
            "- 入力: active/app_data/telemetry/2026*.json（2026-07-17・18 の実車記録。読むだけ）、active/app_data/csl_ecu_maps.json の kf_rf_soll、"
            "active/light_ve_map_check_to3100_wot_*_20261214/results.csv（モデルの純正角の値）。\n"
            "- 選び方: 3200〜3950rpm、相対開口 85 以上、水温 75 ℃以上、吸気・排気の実角が目標から 2° 以内で吸気の目標が 72 以下、補正（stft1・stft2）が両方 1.000 のものは除く。\n"
            "- trim は stft1 と stft2 の平均。air = rf × trim。table は今の表を同じ回転数・開口で補間した値。\n"
            "- 限界: 加速中のサンプル（約0.4秒おき、毎秒500〜700rpmの上昇）で、定常ではない。長期の補正（LTFT）と frRegler は入れていない。記録時に車が持っていた表が今の表と同じかは確かめていない（rf/table が 0.96〜1.00 で動く）。\n\n"
            "```\n" + text + "\n```\n\n## 作り方（この1回のための手順。リポジトリには置いていない）\n\n```python\n" + code + "```\n")
print("\nwritten:", folder)
