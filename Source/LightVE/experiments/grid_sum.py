import csv, os, sys
A = os.path.expanduser('~/mnt/OpenWAM-data/active')
def load(folder):
    rows = [{k: (float(v) if k not in ('stock',) and v not in ('', 'nan') else v) for k, v in r.items()} for r in csv.DictReader(open(f'{A}/{folder}/results.csv', encoding='utf-8'))]
    for r in rows: r['stock'] = str(r['stock']) in ('True', '1', '1.0')
    return rows
def nodes(rows):
    out = {}
    for r in rows: out.setdefault((round(r['ro'], 2), r['rpm']), []).append(r)
    return out
def best(rs):
    st = [r for r in rs if r['stock']][0]; g = [r for r in rs if not r['stock']]
    b = max(g, key=lambda r: r['fresh_pct'])
    return st, b
if __name__ == '__main__':
    for folder in sys.argv[1:]:
        rows = load(folder); N = nodes(rows)
        print(folder, ' runs', len(rows), ' not converged', sum(not r['converged'] for r in rows))
        print('   RO   rpm  table | stock in/ex   inlet  fresh  res | best in/ex  fresh  res   gain | model inlet/table-1 at stock')
        for (ro, rpm) in sorted(N, key=lambda k: (-k[0], k[1])):
            st, b = best(N[(ro, rpm)])
            tb = [r for r in N[(ro, rpm)]][0].get('rf_ecu_pct') or 0
            print(f"{ro:6.2f} {int(rpm):5d} | {st['in_spread']:5.1f}/{st['ex_spread']:5.1f} {st['inlet_pct']:6.1f} {st['fresh_pct']:6.1f} {st['residual_pct']:4.1f} | {b['in_spread']:3.0f}/{b['ex_spread']:3.0f} {b['fresh_pct']:6.1f} {b['residual_pct']:4.1f} {(b['fresh_pct']/st['fresh_pct']-1)*100:+6.1f}%")
