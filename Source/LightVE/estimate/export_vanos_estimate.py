"""Write a VANOS estimate file (Motion design 0.7 §4.3) from a decided proposal folder.

The estimate file is what TUNER's VANOS work reads: which car tables the calculation assumed (byte
for byte), the angles of stock / proposal / intermediate steps in both units, the model's estimate for
every fill-table cell those angles move, reference-only candidates, and the angle transitions the
cam may not follow. Shape: vanos_estimate.schema.json beside this file, checked here with
jsonschema and in TUNER by src/lib/vanos/estimate.ts.

usage:
  python Source/LightVE/estimate/export_vanos_estimate.py <out-folder-name> [previous-estimate.json]
  python Source/LightVE/estimate/export_vanos_estimate.py --dry      (build and check, write nothing)

Reads (all under OPENWAM_DATA_ROOT, default C:/Users/kazuh/OpenWAM-data):
  active/light_ve_map_proposal_decided_cells_20261217/{proposal.json,cells.json}
  active/light_ve_crosspipe_position_and_vanos_3100_3500_20261217/vanos_grid_runs.jsonl
  active/app_data/{uploaded_mss54.bin,csl_ecu_maps.json}
Writes active/<out-folder-name>/{estimate.json,estimate.json.sha256,REPORT.md,check_review.txt}
and refuses to overwrite a folder that already has a REPORT.md (records are added, never replaced).

What it does NOT do: compute estimates for the intermediate steps or for the fixed-angle rpm bands.
Those need light_ve runs (check_map.py with each step's maps); they are written as
status "not_computed" with the run count they would take, so a reader can never mistake an empty
estimate for a zero one.
"""
import datetime, hashlib, json, math, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "Source", "LightVE"))
sys.path.insert(0, os.path.join(REPO, "CSL_Simulator", "backend"))
sys.dont_write_bytecode = True
from app.calibration_maps import load_maps, vanos_target  # noqa: E402
from sweep import ro_factor  # noqa: E402

ROOT = os.environ.get("OPENWAM_DATA_ROOT", "C:/Users/kazuh/OpenWAM-data")
PROPOSAL_DIR = os.path.join(ROOT, "active", "light_ve_map_proposal_decided_cells_20261217")
GRID = os.path.join(ROOT, "active", "light_ve_crosspipe_position_and_vanos_3100_3500_20261217", "vanos_grid_runs.jsonl")
APP = os.path.join(ROOT, "active", "app_data")
SCHEMA = os.path.join(HERE, "vanos_estimate.schema.json")

# The calculation the proposal came from (its REPORT.md and the check folders' run lines).
KERNEL = os.path.join(REPO, "Source", "LightVE", "light_ve.cpp")
KERNEL_SHA_USED = "4321ae6102ec2a6e"          # the prefix the proposal's REPORT.md names
TOPOLOGY = "post_cat_len=220 h_offset=50 sec2_d=60 cat_cpsi=400 res_d=80 res_offset=590 res_len=270 rear_tail_len=1010 rail=1"
SETTINGS = {"C2": "ex_delay=140 curtain_cd=0.65 cat_wall=0.165",
            "D2": "port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65 cat_wall=0.165"}
ATMOSPHERE = {"pressure_mbar": 960.5, "intake_temp_c": 20.0}

# Byte layout of the 64 KiB MSS54HP 0401 calibration image (calibration_maps.extract_vanos and
# TUNER APP_CONFIG.MSS54HP.VE_TABLE). VANOS cells are signed bytes in degKW; kf_rf_soll is u16 / 1000.
LAYOUT = {
    "KF_EVAN1_SOLL": {"x": 0x18D0, "y": 0x18F0, "data": 0x1910, "nx": 16, "ny": 16, "cell": "s8"},
    "KF_AVAN1_SOLL": {"x": 0x1BF6, "y": 0x1C16, "data": 0x1C36, "nx": 16, "ny": 16, "cell": "s8"},
    "kf_rf_soll":    {"x": 0xD2FE, "y": 0xD326, "data": 0xD356, "nx": 20, "ny": 24, "cell": "u16"},
}
DMAX = {"intake": 0x1B54, "exhaust": 0x1E7A}  # KF_EVAN1_SOLL_DMAX / KF_AVAN1_SOLL_DMAX: 6x6, s16/10 degKW per 10 ms

WINDOW_DEG = 15          # one round trip moves a cell at most this far from the table now written (§11.1)
GEAR_RATE = {"gear3": 490.0, "gear4": 277.0}   # rpm/s at wide open, measured on the July logs (§8.3)
UNTRUSTED = [
    {"rpm_from": 1400, "rpm_to": 2200, "reason": "the model does not reproduce how the table changes with RO here (light_ve_part_load_against_table_corrected_topology_20261217)"},
    {"rpm_from": 600, "rpm_to": 7900, "reason": "with the crosspipe the kernel overstates the exhaust waves (cause not found): sizes of peak and valley are not trusted, directions and order are"},
]


def to_degkw(cam, display):
    return display - 70 if cam == "intake" else 128 - display


def sha(b):
    return hashlib.sha256(b).hexdigest()


def table_bytes(image, name):
    L = LAYOUT[name]
    n = L["nx"] * L["ny"] * (1 if L["cell"] == "s8" else 2)
    return {"address": L["data"], "length": n, "axis_x_address": L["x"], "axis_y_address": L["y"],
            "axes_hex": image[L["x"]:L["x"] + 2 * L["nx"]].hex() + image[L["y"]:L["y"] + 2 * L["ny"]].hex()}, image[L["data"]:L["data"] + n]


def grid(stock, prop, k):
    """Step k: every cell moves toward the proposal by at most WINDOW_DEG * k from stock."""
    out = []
    for rs, rp in zip(stock, prop):
        out.append([s + math.copysign(min(abs(p - s), WINDOW_DEG * k), p - s) if p != s else s for s, p in zip(rs, rp)])
    return out


def dmax_at(image, cam, rpm, row):
    a = DMAX[cam]
    xs = list(struct.unpack_from(">6H", image, a)); ys = [v * 100 / 32768 for v in struct.unpack_from(">6H", image, a + 12)]
    z = [v / 10 for v in struct.unpack_from(">36h", image, a + 24)]
    t = {"x_axis": xs, "y_axis": ys, "values": [z[i * 6:i * 6 + 6] for i in range(6)]}
    return vanos_target(t, rpm, row) * 100.0        # degKW per 10 ms -> per second


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    out_name = sys.argv[1]
    previous = None
    if len(sys.argv) > 2:
        prev_bytes = open(sys.argv[2], "rb").read()
        prev = json.loads(prev_bytes)
        previous = {"version": prev["identity"]["version"], "file_sha256": sha(prev_bytes)}
    folder = os.path.join(ROOT, "active", out_name)
    if out_name != "--dry" and os.path.exists(os.path.join(folder, "REPORT.md")):
        raise SystemExit("already written: " + folder)

    prop_bytes = open(os.path.join(PROPOSAL_DIR, "proposal.json"), "rb").read()
    cells_bytes = open(os.path.join(PROPOSAL_DIR, "cells.json"), "rb").read()
    P = json.loads(prop_bytes)
    image = open(os.path.join(APP, "uploaded_mss54.bin"), "rb").read()
    maps_path = os.path.join(APP, "csl_ecu_maps.json")
    maps = load_maps(APP)
    if len(image) != 65536:
        raise SystemExit("uploaded_mss54.bin is not a 64 KiB calibration image")

    # ---- the car tables the calculation assumed, byte for byte ---------------------------------
    base = {"vanos_source": {"file": "active/app_data/uploaded_mss54.bin", "sha256": sha(image)},
            "fill_source": {"file": "active/app_data/csl_ecu_maps.json", "sha256": sha(open(maps_path, "rb").read())},
            "tables": {}}
    for name, cam in (("KF_EVAN1_SOLL", "intake"), ("KF_AVAN1_SOLL", "exhaust")):
        meta, raw = table_bytes(image, name)
        stock = P["vanos"][cam]["stock"]
        disp = [70 + v if cam == "intake" else 128 - v for v in struct.unpack("256b", raw)]
        if disp != [v for r in stock for v in r]:
            raise SystemExit(f"{name} in the BIN is not the proposal's stock map")
        base["tables"][name] = {**meta, "bytes_hex": raw.hex(), "sha256": sha(raw)}
    # kf_rf_soll: the proposal's "current table" is csl_ecu_maps.json, NOT the BIN's (which is the CSL
    # 0401 reference and differs in 358 cells). Its bytes are rebuilt from the values (u16 = value x 1000).
    fill_vals = maps["kf_rf_soll"]["values"]
    if [[round(100 * v, 2) for v in r] for r in fill_vals] != P["fill"]["table"]:
        raise SystemExit("csl_ecu_maps.json kf_rf_soll is not the proposal's table")
    raw = b"".join(struct.pack(">H", round(v * 1000)) for r in fill_vals for v in r)
    meta, bin_raw = table_bytes(image, "kf_rf_soll")
    base["tables"]["kf_rf_soll"] = {**meta, "bytes_hex": raw.hex(), "sha256": sha(raw),
                                    "differs_from_vanos_source_cells": sum(1 for i in range(480) if raw[2 * i:2 * i + 2] != bin_raw[2 * i:2 * i + 2])}

    # ---- maps: stock, proposal and the steps between ------------------------------------------
    span = max(abs(p - s) for cam in ("intake", "exhaust") for rs, rp in zip(P["vanos"][cam]["stock"], P["vanos"][cam]["new"]) for s, p in zip(rs, rp))
    n_steps = math.ceil(span / WINDOW_DEG)
    vmaps, vcells = {}, []
    for cam in ("intake", "exhaust"):
        V = P["vanos"][cam]
        steps = [grid(V["stock"], V["new"], k) for k in range(1, n_steps + 1)]
        if steps[-1] != V["new"]:
            raise SystemExit("the last step is not the proposal")
        vmaps[cam] = {"x_axis": V["x_axis"], "y_axis": P["vanos"]["y_axis"], "stock": V["stock"], "proposal": V["new"], "steps": steps}
        for yi, row in enumerate(P["vanos"]["y_axis"]):
            for xi, rpm in enumerate(V["x_axis"]):
                s, p = V["stock"][yi][xi], V["new"][yi][xi]
                if s == p:
                    continue
                ang = lambda d: {"display": d, "degkw": to_degkw(cam, d)}
                vcells.append({"map": cam, "rpm": rpm, "row_pct": row, "stock": ang(s), "proposal": ang(p),
                               "steps": [ang(st[yi][xi]) for st in steps], "beyond_window": abs(p - s) > WINDOW_DEG})

    # ---- fill-table cells: angles at each stage, estimates where computed ----------------------
    fill = []
    for c in P["fill"]["cells"]:
        rpm, ro = c["rpm"], c["ro"]
        ro_eff = ro * ro_factor(rpm)
        angles = lambda mi, me: {"intake": round(vanos_target({**vmaps["intake"], "values": mi}, rpm, ro_eff), 2),
                                 "exhaust": round(vanos_target({**vmaps["exhaust"], "values": me}, rpm, ro_eff), 2)}
        est = {}
        for s in ("C2", "D2"):
            r = c[s]
            est[s] = {"inlet_gain_pct": r["inlet_gain_pct"], "estimate_pct": r["estimate"], "converged": r["converged"], "run_folder": r["folder"]}
        g = [est[s]["inlet_gain_pct"] for s in ("C2", "D2")]
        if all(x > 0 for x in g):
            direction, write = "up", max(est[s]["estimate_pct"] for s in ("C2", "D2"))
        elif all(x <= 0 for x in g):
            direction, write = "down", c["table"]
        else:
            direction, write = "split", None
        fill.append({
            "rpm": rpm, "ro": ro, "table_pct": c["table"],
            "angles": {"stock": {"intake": c["stock_in"], "exhaust": c["stock_ex"]},
                       "proposal": {"intake": c["new_in"], "exhaust": c["new_ex"]},
                       "steps": [angles(vmaps["intake"]["steps"][k], vmaps["exhaust"]["steps"][k]) for k in range(n_steps)]},
            "estimate": {"proposal": est,
                         "steps": [{"status": "not_computed"} if k < n_steps - 1 else {"status": "same_as_proposal"} for k in range(n_steps)]},
            "direction": direction,
            # §3.6: up -> the larger of C2 and D2; down -> the table stays; split -> not written.
            "write_candidate_pct": write,
        })

    # ---- reference only: the best grid angle per rpm (never planned, never scored) ------------
    refs, runs = [], [json.loads(l) for l in open(GRID, encoding="utf-8")]
    for s in ("C2", "D2"):
        for rpm in sorted({r["rpm"] for r in runs}):
            mine = [r for r in runs if r["key"][0] == s and r["rpm"] == rpm and r.get("converged")]
            stock = [r for r in mine if r["in"] == 70 and r["ex"] == 87]
            best = max(mine, key=lambda r: r["inlet_pct"])
            if stock:
                refs.append({"setting": s, "rpm": rpm, "ro": best["ro"], "intake_display": best["in"], "exhaust_display": best["ex"],
                             "inlet_pct": best["inlet_pct"], "stock_inlet_pct": stock[0]["inlet_pct"],
                             "ratio": round(best["inlet_pct"] / stock[0]["inlet_pct"], 3), "use": "reference_only"})

    # ---- transitions the cam may not follow ----------------------------------------------------
    trans = []
    for cam in ("intake", "exhaust"):
        M = vmaps[cam]
        for yi, row in enumerate(M["y_axis"]):
            for xi in range(len(M["x_axis"]) - 1):
                r0, r1 = M["x_axis"][xi], M["x_axis"][xi + 1]
                dp = M["proposal"][yi][xi + 1] - M["proposal"][yi][xi]
                ds = M["stock"][yi][xi + 1] - M["stock"][yi][xi]
                if dp == ds or abs(dp) < 5:
                    continue
                demand = {g: round(abs(dp) / ((r1 - r0) / rate), 1) for g, rate in GEAR_RATE.items()}
                dmax = round(min(dmax_at(image, cam, r0, row), dmax_at(image, cam, r1, row)), 1)
                trans.append({"map": cam, "row_pct": row, "from_rpm": r0, "to_rpm": r1, "delta_deg": dp, "stock_delta_deg": ds,
                              "demand_deg_per_s": demand, "dme_dmax_deg_per_s": dmax,
                              "dme_target_limited": any(v > dmax for v in demand.values()), "actuator_follows": "unknown"})

    n_step_runs = sum(1 for f in fill) * (n_steps - 1) * 2
    data = {
        "schema": "vanos-estimate/1",
        "identity": {
            "version": 1 if previous is None else previous["version"] + 1,
            "made": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "previous": previous,
            "changes_from_previous": [] if previous is None else ["(write what was corrected and why)"],
            "kernel": {"file": "Source/LightVE/light_ve.cpp", "sha256_used": KERNEL_SHA_USED, "sha256_now": sha(open(KERNEL, "rb").read())},
            "topology": TOPOLOGY, "settings": SETTINGS, "atmosphere": ATMOSPHERE,
            "proposal": {"folder": "active/light_ve_map_proposal_decided_cells_20261217", "proposal_sha256": sha(prop_bytes), "cells_sha256": sha(cells_bytes),
                         "decision": P["decision"], "made": P["made"]},
            "exporter": "Source/LightVE/estimate/export_vanos_estimate.py",
        },
        "angle_units": {"intake": {"degkw_equals": "display - 70"}, "exhaust": {"degkw_equals": "128 - display"},
                        "note": "Maps hold display values. DS2 commands and EVAN1_IST/AVAN1_IST are degKW. The exhaust is inverted: a larger display value is a smaller degKW."},
        "base": base,
        "window_deg": WINDOW_DEG,
        "vanos": {"maps": vmaps, "cells": vcells, "step_count": n_steps},
        "fill": {"x_axis": P["fill"]["x_axis"], "y_axis": P["fill"]["y_axis"], "estimate_rule": P["estimate_rule"], "cells": fill},
        "reference_candidates": refs,
        "transitions": trans,
        "band_estimates": {"status": "not_computed", "note": "fixed-angle estimates for each rpm band of step 1 need light_ve runs over each band"},
        "trust": {"verified_on_car": [], "untrusted": UNTRUSTED},
        "pending": {"step_estimate_runs": n_step_runs,
                    "note": "intermediate-step estimates: one check_map run per changed fill cell, per step before the last, per setting"},
    }

    import jsonschema
    jsonschema.validate(data, json.load(open(SCHEMA, encoding="utf-8")))

    text = json.dumps(data, ensure_ascii=False, indent=1)
    body = text.encode("utf-8")
    if out_name == "--dry":
        print(f"dry run, not written. sha256 {sha(body)}  {len(body)} bytes")
        print_summary(vcells, n_steps, fill, refs, trans, n_step_runs)
        return None, data, sha(body)
    os.makedirs(folder, exist_ok=True)
    open(os.path.join(folder, "estimate.json"), "wb").write(body)
    open(os.path.join(folder, "estimate.json.sha256"), "w").write(sha(body) + "  estimate.json\n")
    print(f"wrote {folder}\\estimate.json  sha256 {sha(body)}")
    print_summary(vcells, n_steps, fill, refs, trans, n_step_runs)
    return folder, data, sha(body)


def print_summary(vcells, n_steps, fill, refs, trans, n_step_runs):
    print(f"vanos cells {len(vcells)} (beyond the window {sum(c['beyond_window'] for c in vcells)}), steps {n_steps}, fill cells {len(fill)},"
          f" references {len(refs)}, transitions {len(trans)} (DME-limited {sum(t['dme_target_limited'] for t in trans)}), step runs pending {n_step_runs}")


if __name__ == "__main__":
    main()
