import csv, sys
for f in sys.argv[1:]:
    rows = list(csv.DictReader(open(f + "/results.csv")))
    print(f.split("light_ve_map_check_")[1][:70])
    for ro in sorted({r["ro"] for r in rows}, key=float, reverse=True):
        rr = [r for r in rows if r["ro"] == ro]
        print(f"   RO {float(ro):5.1f}  " + "  ".join(f"{float(r['rpm']):.0f}:{float(r['fresh_gain_pct']):+.1f}" + ("" if float(r['stock_converged']) and float(r['new_converged']) else "*") for r in rr))
