"""Robustness matrix: every (rpm, relative opening, cam pair) must run, conserve mass, and report convergence."""
import concurrent.futures as cf, itertools, sys
from sweep import run, ro_factor
rpms = [800, 1500, 2400, 3900, 5500, 7900]
ros = [0.391, 1.001, 3.198, 14.99, 44.995, 100]
cams = [(130, 128), (100, 100), (70, 83)]
grid = list(itertools.product(rpms, ros, cams))
def one(g):
    rpm, ro, (i, e) = g
    return run([f"rpm={rpm}", f"ro={ro}", f"ro_factor={ro_factor(rpm)}", f"in={i}", f"ex={e}", "cycles=60"])
with cf.ThreadPoolExecutor(2) as pool:
    res = list(pool.map(one, grid))
bad = [(g, r) for g, r in zip(grid, res) if "error" in r]
nc = [(g, r) for g, r in zip(grid, res) if "error" not in r and not r["converged"]]
ok = [r for r in res if "error" not in r]
print(f"cases {len(grid)}  errors {len(bad)}  not converged {len(nc)}  worst mass balance {max(r['mass_bal'] for r in ok):.1e}  "
      f"worst energy balance {max(r['energy_bal'] for r in ok):.1e}  cpu {sum(r['wall_s'] for r in ok):.0f} s  "
      f"mean cycles {sum(r['cycles'] for r in ok)/len(ok):.1f}")
for g, r in bad: print("ERROR", g, r["error"])
for g, r in nc: print("not converged", g, f"fresh {r['fresh_pct']:.1f} residual {r['residual_pct']:.1f} last change {r['last_change_pct']:+.2f} %")
for cam in cams:
    print(f"\nfresh charge [% rf], cams {cam[0]}/{cam[1]}   rows: rpm, columns: relative opening [%]")
    print("       " + "".join(f"{ro:9.3f}" for ro in ros))
    for rpm in rpms:
        row = [next(r for g, r in zip(grid, res) if g == (rpm, ro, cam)) for ro in ros]
        print(f"{rpm:6d} " + "".join(("    error" if "error" in r else f"{r['fresh_pct']:8.2f}" + (" " if r["converged"] else "*")) for r in row))
