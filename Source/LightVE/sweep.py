"""VANOS grid sweep at one operating point: runs light_ve for every (intake, exhaust) spread pair.

usage: python3 sweep.py rpm=3100 ro=100 [in=70,85,100,115,130] [ex=83,98,113,128] [jobs=2] [any light_ve key=value]
Prints the fresh-charge table and the best pair. No optimiser: evaluate the grid, take the maximum.
"""
import concurrent.futures as cf, os, subprocess, sys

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

def run(args):
    out = subprocess.run([exe(), "quiet", *args], capture_output=True, text=True)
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
