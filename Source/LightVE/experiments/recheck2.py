import csv, os, sys
A = os.path.expanduser('~/mnt/OpenWAM-data/active')
S = {'D': 'port120_coolheaders_curtain065', 'C': 'delay140_curtain065'}
def rd(path):
    return [{k: (float(v) if v not in ('', 'nan') else float('nan')) for k, v in r.items()} for r in csv.DictReader(open(path, encoding='utf-8'))]
name = sys.argv[1]
for k in sys.argv[2:]:
    p = f'{A}/light_ve_map_check_{name}_{S[k]}_20261215/results.csv'
    if not os.path.exists(p): print('not written yet:', k); continue
    rows = rd(p); ros = sorted({round(r['ro'], 2) for r in rows}, reverse=True); rpms = sorted({r['rpm'] for r in rows})
    by = {(r['rpm'], round(r['ro'], 2)): r for r in rows}
    print(f'=== setting {k}: fresh gain [%], new map vs stock map (rail)   * = not converged')
    print('  RO   ' + ''.join(f'{int(x):>6d}' for x in rpms))
    for ro in ros:
        print(f'{ro:6.2f} ' + ''.join(f"{by[(x, ro)]['fresh_gain_pct']:+6.1f}" if by[(x, ro)]['stock_converged'] and by[(x, ro)]['new_converged'] else f"{by[(x, ro)]['fresh_gain_pct']:+5.1f}*" for x in rpms))
    neg = sorted((round(r['fresh_gain_pct'], 2), int(r['rpm']), round(r['ro'], 2), bool(r['stock_converged'] and r['new_converged'])) for r in rows if r['fresh_gain_pct'] < -0.05)
    print('below stock (< -0.05 %):', neg)
    print('not converged:', sorted({(int(r['rpm']), round(r['ro'], 2), int(r['stock_converged']), int(r['new_converged'])) for r in rows if not (r['stock_converged'] and r['new_converged'])}))
