import csv, os, statistics as st, sys
A = os.path.expanduser('~/mnt/OpenWAM-data/active')
S = {'D': 'port120_coolheaders_curtain065', 'C': 'delay140_curtain065'}
def load(name):
    return {(float(r['rpm']), round(float(r['ro']), 2)): r for r in csv.DictReader(open(f'{A}/{name}/results.csv', encoding='utf-8'))}
out = {}
for k, n in S.items():
    ref, nor, rail = load(f'light_ve_stock_cam_region_ref_{n}_20261212'), load(f'light_ve_stock_cam_region_norail_{n}_20261215'), load(f'light_ve_stock_cam_region_rail_icv_{n}_20261215')
    same = [c for c in nor if c[0] >= 2400]
    diff = [c for c in same if ref[c]['inlet_pct'] != nor[c]['inlet_pct'] or ref[c]['fresh_pct'] != nor[c]['fresh_pct']]
    print(f'{k}: rail=0 vs kernel 370ba96b at rpm >= 2400: {len(same)} cells, {len(diff)} differ;  2100/2200 max |d inlet| {max(abs(float(ref[c]["inlet_pct"])-float(nor[c]["inlet_pct"])) for c in nor if c[0] < 2400):.2f} pp (VANOS lookup fix)')
    out[k] = (nor, rail)
if 'tables' in sys.argv:
    for k, (nor, rail) in out.items():
        rpms = sorted({c[0] for c in nor}); ros = sorted({c[1] for c in nor})
        e = lambda d, c: (float(d[c]['inlet_pct']) / float(d[c]['rf_ecu_pct']) - 1) * 100
        ok = lambda c: nor[c]['converged'] in ('1', '1.0') and rail[c]['converged'] in ('1', '1.0')
        print(f'\nsetting {k}: median over 9 rpm of model/table-1 [%] (signed), and of |.|;  idle valve air / inlet air')
        for ro in ros:
            cs = [(n, ro) for n in rpms if ok((n, ro))]
            a, b = [e(nor, c) for c in cs], [e(rail, c) for c in cs]
            sh = st.median(float(rail[c]['icv_pct']) / float(rail[c]['inlet_pct']) * 100 for c in cs)
            print(f'  RO {ro:6.2f}  signed {st.median(a):+6.1f} -> {st.median(b):+6.1f}   abs {st.median(map(abs, a)):5.1f} -> {st.median(map(abs, b)):5.1f}   min/max {min(b):+4.0f}/{max(b):+4.0f}   icv share {sh:5.1f} %   n {len(cs)}')
        for nm, sel in (('all', lambda c: True), ('RO<1', lambda c: c[1] < 1), ('RO 1-3.2', lambda c: 1 <= c[1] < 4), ('RO 5-15', lambda c: 4 < c[1] < 16), ('RO 20-30', lambda c: 16 < c[1] < 40), ('RO 45-100', lambda c: c[1] > 40)):
            cs = [c for c in nor if sel(c) and ok(c)]
            print(f'  {nm:10s} median |err| {st.median(abs(e(nor, c)) for c in cs):5.1f} -> {st.median(abs(e(rail, c)) for c in cs):5.1f}   n {len(cs)}')
        print('  not converged:', [c for c in nor if not ok(c)])
        print('  cyl spread max with rail', max(float(r['cyl_spread_pct']) for r in rail.values()), ' fresh change at RO100:', ' '.join(f"{int(n)}:{(float(rail[(n,100.0)]['fresh_pct'])/float(nor[(n,100.0)]['fresh_pct'])-1)*100:+.1f}" for n in rpms))
