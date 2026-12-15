"""VANOS grid sweep at one operating point: runs light_ve for every (intake, exhaust) spread pair.

usage: python3 sweep.py rpm=3100 ro=100 [in=70,85,100,115,130] [ex=83,98,113,128] [jobs=2] [any light_ve key=value]
Prints the fresh-charge table and the best pair. No optimiser: evaluate the grid, take the maximum.
With rail=1 (equalising rail and idle valve) the idle valve's share of the opening is read from the DME image in the data root, unless icv_mm2= is given.
"""
import concurrent.futures as cf, os, struct, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
# ECU opening correction: area = map-node relative opening x factor(rpm)  (project: scripts/ve20_model_cells.py)
FACTOR = [(0, .7), (900, .7), (1100, .7), (1300, .75), (1400, .8), (1600, .85), (1800, .9), (2100, .95), (2400, 1.0), (99999, 1.0)]

def ro_factor(rpm):
    for (a, fa), (b, fb) in zip(FACTOR, FACTOR[1:]):
        if a <= rpm <= b:
            return fa + (fb - fa) * (rpm - a) / (b - a)
    return 1.0

def exe():
    """LIGHT_VE_EXE, else the binary beside this file, else the CMake output under the repository's build folder."""
    ext = ".exe" if os.name == "nt" else ""
    repo = os.path.dirname(os.path.dirname(HERE))
    for p in (os.environ.get("LIGHT_VE_EXE"), os.path.join(HERE, "light_ve" + ext),
              os.path.join(repo, "build", "light_ve", "Release", "light_ve" + ext), os.path.join(repo, "build", "light_ve", "light_ve" + ext)):
        if p and os.path.isfile(p):
            return p
    raise SystemExit("light_ve executable not found: build it (see README.md) or set LIGHT_VE_EXE")

def lin(xs, ys, x):
    """Linear interpolation, held at the ends, as the DME reads its tables."""
    x = min(max(x, xs[0]), xs[-1])
    k = next(i for i in range(1, len(xs)) if x <= xs[i])
    return ys[k - 1] + (ys[k] - ys[k - 1]) * (x - xs[k - 1]) / (xs[k] - xs[k - 1])

_DME = {}

def icv_area(rpm):
    """The idle valve's share of the DME's opening area [mm2] while the throttles are open.
    The DME hands the air request to the valve first, up to a ceiling, and only the rest to the throttles, so with the throttles open
    the valve sits at  KL_AQ_ABS_LLS(KF_LLS_TV(N, KL_LFR_SOLL_MAX_LLS(N)))  (TUNER docs/ecu-logic/67-tuning-procedure.md 1.2.4, 1.3.2).
    light_ve limits the share to the whole opening: below it the valve carries everything and the throttles are shut."""
    if not _DME:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "CSL_Simulator", "backend"))
        from app.project_storage import data_root
        b = open(os.path.join(str(data_root()), "active", "app_data", "uploaded_mss54.bin"), "rb").read()
        u = lambda at, n, k=1: [x / k for x in struct.unpack(f">{n}H", b[at:at + 2 * n])]
        _DME.update(ceil_x=u(0x9A32, 6), ceil_y=u(0x9A3E, 6, 40),                                       # KL_LFR_SOLL_MAX_LLS: rpm -> kg/h
                    tv_x=u(0x9DE2, 10), tv_y=u(0x9DF6, 13, 40), tv_z=[u(0x9E10 + 20 * j, 10, 50) for j in range(13)],   # KF_LLS_TV: rpm, kg/h -> duty %
                    aq_x=u(0xE014, 8, 50), aq_y=u(0xE024, 8),                                           # KL_AQ_ABS_LLS: duty % -> mm2
                    tv_min=u(0x9DAE, 1, 50)[0], tv_max=u(0x9DAC, 1, 50)[0])                             # K_LLS_TV_MIN / _MAX
    d = _DME
    duty = lin(d["tv_y"], [lin(d["tv_x"], row, rpm) for row in d["tv_z"]], lin(d["ceil_x"], d["ceil_y"], rpm))
    return lin(d["aq_x"], d["aq_y"], min(max(duty, d["tv_min"]), d["tv_max"]))

def icv_share(args):
    """rail=1 without icv_mm2=: the argument that gives light_ve the idle valve's share at this rpm."""
    kv = dict(a.split("=", 1) for a in args if "=" in a)
    if float(kv.get("rail", 0)) == 0 or "icv_mm2" in kv:
        return []
    return [f"icv_mm2={icv_area(float(kv.get('rpm', 2400))):.2f}"]

def run(args):
    out = subprocess.run([exe(), "quiet", *args, *icv_share(args)], capture_output=True, text=True)
    line = next((l for l in out.stdout.splitlines() if l.startswith("RESULT")), None)
    if line is None:
        return {"error": (out.stderr or out.stdout).strip()[-200:]}
    return {k: float(v) for k, v in (kv.split("=") for kv in line.split()[1:])}

def main():
    kv = dict(a.split("=", 1) for a in sys.argv[1:])
    ins = [float(x) for x in kv.pop("in", "70,85,100,115,130").split(",")]
    exs = [float(x) for x in kv.pop("ex", "83,98,113,128").split(",")]
    jobs = int(kv.pop("jobs", os.cpu_count() or 1))
    kv.setdefault("ro_factor", ro_factor(float(kv.get("rpm", 2400))))
    base = [f"{k}={v}" for k, v in kv.items()]
    grid = [(i, e) for e in exs for i in ins]
    with cf.ThreadPoolExecutor(jobs) as pool:
        res = dict(zip(grid, pool.map(lambda g: run(base + [f"in={g[0]}", f"ex={g[1]}"]), grid)))
    def cell(r, key, fmt):
        if "error" in r:
            return "  error"
        return format(r[key], fmt) + ("" if r["converged"] else "*")
    for title, key, fmt in (("fresh charge [% rf]", "fresh_pct", "7.2f"), ("residual gas [%]", "residual_pct", "7.1f")):
        print(f"\n{title}   rows: exhaust spread, columns: intake spread   (* = not converged)")
        print("        " + "".join(f"{i:8.0f}" for i in ins))
        for e in exs:
            print(f"{e:6.0f}  " + "".join(f"{cell(res[(i, e)], key, fmt):>8}" for i in ins))
    good = {g: r for g, r in res.items() if "error" not in r and r["converged"]}
    if good:
        (bi, be), br = max(good.items(), key=lambda x: x[1]["fresh_pct"])
        print(f"\nbest converged: intake {bi:.0f} / exhaust {be:.0f} -> fresh {br['fresh_pct']:.2f} %   (overlap {260 - bi - be:.0f} deg)")
    cyc = [r["cycles"] for r in res.values() if "error" not in r]
    wall = sum(r["wall_s"] for r in res.values() if "error" not in r)
    print(f"cases {len(grid)}  mean cycles {sum(cyc) / max(1, len(cyc)):.1f}  cpu {wall:.0f} s  "
          f"worst mass balance {max(r['mass_bal'] for r in res.values() if 'error' not in r):.1e}")

if __name__ == "__main__":
    main()
