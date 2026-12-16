import csv, glob, os, sys
A = os.path.expanduser('~/mnt/OpenWAM-data/active')
S = {'D': 'port120_coolheaders_curtain065', 'C': 'delay140_curtain065'}
def rd(path):
    return [{k: (float(v) if v not in ('', 'nan') else float('nan')) for k, v in r.items()} for r in csv.DictReader(open(path, encoding='utf-8'))]
def old(n):
    """no-rail results for the same angles, from the earlier check folders (newest first)"""
    pri = ['cells_v2i_ro30_25_20_15_all', 'cells_v2i_ro45_low', 'row45_stock3100_ex3800_83', 'in3100_76_ex3100_85_ex3800_83_ro45_65_85', 'in3100_76_ex3100_85_ex3800_83_wot',
           'to2900_low_ro45_65_85', 'to2900_ro45_65_85', 'to2900_wot']
    out = {}
    for p in pri:
        for f in glob.glob(f'{A}/light_ve_map_check_{p}_{n}_2026121[45]/results.csv'):
            for r in rd(f):
                out.setdefault((r['rpm'], round(r['ro'], 2)), []).append(r)
    return out
def match(new, cands):
    for o in cands or []:
        if all(abs(o[k] - new[k]) < 0.05 for k in ('stock_in', 'stock_ex', 'new_in', 'new_ex')):
            return o
for k in sys.argv[1:]:
    n = S[k]; rows = rd(f'{A}/light_ve_map_check_cells_rail_all_{n}_20261215/results.csv'); o = old(n)
    ros = sorted({round(r['ro'], 2) for r in rows}, reverse=True); rpms = sorted({r['rpm'] for r in rows})
    by = {(r['rpm'], round(r['ro'], 2)): r for r in rows}
    print(f'=== setting {k}: fresh gain [%] with rail (new map vs stock map);  second line: same point without rail (blank = no earlier run with the same angles)   * = not converged')
    print('  RO   ' + ''.join(f'{int(x):>6d}' for x in rpms))
    for ro in ros:
        a = ''.join(f"{by[(x, ro)]['fresh_gain_pct']:+6.1f}" if by[(x, ro)]['stock_converged'] and by[(x, ro)]['new_converged'] else f"{by[(x, ro)]['fresh_gain_pct']:+5.1f}*" for x in rpms)
        b = ''
        for x in rpms:
            m = match(by[(x, ro)], o.get((x, ro)))
            b += '      ' if m is None else (f"{m['fresh_gain_pct']:+6.1f}" if m['stock_converged'] and m['new_converged'] else f"{m['fresh_gain_pct']:+5.1f}*")
        print(f'{ro:6.2f} ' + a); print('  (no) ' + b)
    neg = sorted((r['fresh_gain_pct'], int(r['rpm']), round(r['ro'], 2), bool(r['stock_converged'] and r['new_converged'])) for r in rows if r['fresh_gain_pct'] < -0.05)
    print('below stock (gain < -0.05 %):', len(neg)); [print('   ', x) for x in neg]
    print('not converged points:', sorted({(int(r['rpm']), round(r['ro'], 2), int(r['stock_converged']), int(r['new_converged'])) for r in rows if not (r['stock_converged'] and r['new_converged'])}))
