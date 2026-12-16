import json, os, statistics as st
rows = {tuple(r['key']): r for r in map(json.loads, open(os.path.expanduser('~/lv/box_cache.jsonl')))}
R = [1600, 1800, 2100, 2200, 2400, 2700, 2900, 3100, 3500, 3900, 4600, 5300]
FT = {1600: 95.4, 1800: 104.2, 2100: 93.2, 2200: 87.9, 2400: 86.8, 2700: 103.7, 2900: 102.7, 3100: 103.7, 3900: 115.7, 4600: 111.3, 5300: 110.1}
CT = {1600: 105.3, 1800: 81.0, 2100: 68.9, 2200: 76.1, 2400: 79.8, 2700: 74.8, 2900: 73.1, 3100: 68.4, 3900: 129.5, 4600: 118.2, 5300: 117.1}
LO = {1600: 100.8, 1800: 76.4, 2100: 55.6, 2200: 57.4, 2400: 58.7, 2700: 57.7, 2900: 58.4, 3100: 58.4, 3900: 119.9, 4600: 111.5, 5300: 117.1}
BN = {'none': '箱なし', 'own': '箱：2本が別々', 'open': '箱：中でつながる'}
def v(t, b, k, x, q='inlet_pct'):
    r = rows[(t, b, k, float(x))]; return r[q], ('' if r['converged'] else '*')
def line(name, f): return '| ' + name + ' | ' + ' | '.join(f(x) for x in R) + ' |'
def table(t, tab, extra=None):
    out = ['| | ' + ' | '.join(map(str, R)) + ' |', '|' + '---|' * (len(R) + 1), line('表', lambda x: f'{tab[x]:.1f}' if x in tab else '—')]
    if extra: out.append(line(extra[0], lambda x: f'{extra[1][x]:.1f}' if x in extra[1] else '—'))
    for k in 'DC':
        for b in BN: out.append(line(f'設定{k} {BN[b]}', lambda x: '%.1f%s' % v(t, b, k, x)))
    return out
def med(t, b, k, tab): return st.median(abs(v(t, b, k, x)[0] / tab[x] - 1) * 100 for x in tab)
def mx(t, b, k, tab): return max(abs(v(t, b, k, x)[0] / tab[x] - 1) * 100 for x in tab)
if __name__ == '__main__':
    print('\n'.join(table('F', FT))); print()
    for k in 'DC':
        for b in BN: print(f'F {k} {b}: median {med("F", b, k, FT):.1f}%  max {mx("F", b, k, FT):.1f}%   ratio ' + ' '.join(f'{v("F", b, k, x)[0] / FT[x]:.2f}' for x in FT))
    print(); print('\n'.join(table('O', CT, ('表 ÷ 増量係数の最大', LO)))); print()
    for k in 'DC':
        for b in BN:
            ins = [x for x in CT if LO[x] * 0.97 <= v('O', b, k, x)[0] <= CT[x] * 1.03]
            print(f'O {k} {b}: inside [lo-3%, table+3%] at {ins}   median vs table {med("O", b, k, CT):.1f}%')
    for b in BN: print('O D fresh', b, ' '.join('%.1f' % v('O', b, 'D', x, 'fresh_pct')[0] for x in R)); 
    for b in BN: print('O D resid', b, ' '.join('%.1f' % v('O', b, 'D', x, 'residual_pct')[0] for x in R))
