"""Builds view/topology.html: the exhaust topology and its dimensions as the OpenWAM deck and the light kernel hold them. Static SVG, written here."""
import html, os

S = 0.235          # px per mm
X0 = 196           # x of the collector exit
PIPE, NODE, WARN, DIM, TXT = '#9A9AA8', '#26AEE4', '#F64A50', '#70707E', '#C6C6CF'


def seg(x, y, mm, d, label, sub, warn=False, up=True, cat=False, res=False, lab_dx=0, lvl=0):
    """One pipe piece from x, mm long; returns (svg, x_end). Thickness follows the inner diameter."""
    w = mm * S
    h = max(5.0, d * 0.16)
    col = WARN if warn else PIPE
    dash = ' stroke-dasharray="5 3"' if warn else ''
    fill = '#17171C' if (cat or res) else 'none'
    o = f'<rect x="{x:.1f}" y="{y - h / 2:.1f}" width="{w:.1f}" height="{h:.1f}" rx="1.5" fill="{fill}" stroke="{col}" stroke-width="1.4"{dash}/>'
    if cat:
        for k in range(1, int(w // 6)):
            o += f'<line x1="{x + k * 6:.1f}" y1="{y - h / 2 + 2:.1f}" x2="{x + k * 6:.1f}" y2="{y + h / 2 - 2:.1f}" stroke="{DIM}" stroke-width="0.6"/>'
    cx = x + w / 2 + lab_dx
    ty = (y - 26 - 27 * lvl) if up else (y + 24 + 27 * lvl)
    o += f'<text x="{cx:.1f}" y="{ty:.1f}" text-anchor="middle" class="l{" w" if warn else ""}">{html.escape(label)}</text>'
    o += f'<text x="{cx:.1f}" y="{ty + 11:.1f}" text-anchor="middle" class="s">{html.escape(sub)}</text>'
    return o, x + w


def taper(x, y, mm, d0, d1, warn=False):
    w = mm * S; h0, h1 = d0 * 0.16, d1 * 0.16
    col = WARN if warn else PIPE
    return (f'<polygon points="{x:.1f},{y - h0 / 2:.1f} {x + w:.1f},{y - h1 / 2:.1f} {x + w:.1f},{y + h1 / 2:.1f} {x:.1f},{y + h0 / 2:.1f}" fill="none" stroke="{col}" stroke-width="1.4"/>', x + w)


def header(x_end, y, tag):
    """Three primaries and the collector, ending at x_end (collector exit)."""
    xc = x_end - 90 * S; xp = xc - 300 * S
    o = ''
    for dy in (-12, 0, 12):
        o += f'<line x1="{xp:.1f}" y1="{y + dy:.1f}" x2="{xc:.1f}" y2="{y + dy * 0.35:.1f}" stroke="{PIPE}" stroke-width="2.2"/>'
    o += f'<rect x="{xc:.1f}" y="{y - 5.2:.1f}" width="{90 * S:.1f}" height="10.4" rx="1.5" fill="none" stroke="{PIPE}" stroke-width="1.4"/>'
    o += f'<text x="{xp - 6:.1f}" y="{y + 4:.1f}" text-anchor="end" class="b">{tag}</text>'
    return o


def axis(y, ticks, x_at):
    o = f'<line x1="{x_at(0):.1f}" y1="{y}" x2="{x_at(ticks[-1][0]):.1f}" y2="{y}" stroke="{DIM}" stroke-width="1"/>'
    for mm, name in ticks:
        x = x_at(mm)
        o += f'<line x1="{x:.1f}" y1="{y - 4}" x2="{x:.1f}" y2="{y + 4}" stroke="{DIM}" stroke-width="1"/>'
        if name is not None: o += f'<text x="{x:.1f}" y="{y + 17}" text-anchor="middle" class="n">{mm}</text>'
        if name:
            o += f'<text x="{x:.1f}" y="{y + 29}" text-anchor="middle" class="s">{html.escape(name)}</text>'
    return o


def owner_svg():
    W, H = 1180, 372
    y1, y2 = 118, 226
    o = f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="この車の排気のトポロジー。集合部からクロスパイプまで750mm、触媒、270mmの管、80mm先にH。">'
    for y, tag, up in ((y1, 'バンク1', True), (y2, 'バンク2', False)):
        o += header(X0, y, tag)
        x = X0
        b, x = seg(x, y, 750, 52.6, '750', '内径52.6' + ('　内訳480+270' if up else '　内訳280+470'), up=up); o += b
        xc = x
        b, x = seg(x, y, 440, 52.6, '440', '内径52.6', up=up); o += b
        b, x = taper(x, y, 120, 52.6, 105.6); o += b
        b, x = seg(x, y, 180, 105.6, '触媒 180', 'テーパー120・内径105.6', up=up, cat=True, lvl=1, lab_dx=-14); o += b
        b, x = seg(x, y, 270, 52.6, '270', '実測ではない', warn=True, up=up); o += b
        b, x = seg(x, y, 80, 49.6, '80', '', up=up, lab_dx=2, lvl=1); o += b
        xh = x
        b, x = seg(x, y, 1000, 49.6, '200 + 800', '内径49.6', up=up); o += b
        b, x = seg(x, y, 300, 90, 'レゾネーター 300', '実物には無い', up=up, res=True, warn=True); o += b
        b, x = seg(x, y, 820, 49.6, '820', 'OpenWAM（計算核は970）', up=up); o += b
        xm = x
    # crosspipe and H
    o += f'<line x1="{xc:.1f}" y1="{y1 + 5}" x2="{xc:.1f}" y2="{y2 - 5}" stroke="{NODE}" stroke-width="2.4"/><circle cx="{xc:.1f}" cy="{(y1 + y2) / 2:.1f}" r="5.5" fill="{NODE}"/>'
    o += f'<text x="{xc + 10:.1f}" y="{(y1 + y2) / 2 - 3:.1f}" class="k">クロスパイプ</text><text x="{xc + 10:.1f}" y="{(y1 + y2) / 2 + 9:.1f}" class="s">4本の端を1点でつなぐ</text>'
    o += f'<line x1="{xh:.1f}" y1="{y1 + 4}" x2="{xh:.1f}" y2="{y2 - 4}" stroke="{NODE}" stroke-width="2.4"/>'
    o += f'<text x="{xh + 8:.1f}" y="{(y1 + y2) / 2 - 3:.1f}" class="k">H</text><text x="{xh + 8:.1f}" y="{(y1 + y2) / 2 + 9:.1f}" class="s">つなぎ管150・内径49.6</text>'
    o += f'<rect x="{xm:.1f}" y="{y1 - 22}" width="46" height="{y2 - y1 + 44}" rx="3" fill="#17171C" stroke="{PIPE}" stroke-width="1.4"/><text x="{xm + 23:.1f}" y="{(y1 + y2) / 2 + 4:.1f}" text-anchor="middle" class="s">マフラー</text>'
    xa = lambda mm: X0 + mm * S
    o += axis(302, [(0, '集合部の出口'), (750, 'クロスパイプ'), (1190, '触媒の入口'), (1490, '触媒の出口'), (1760, None), (1840, 'H'), (2840, ''), (3140, ''), (3960, 'マフラー')], xa)
    o += f'<text x="{X0 - 12}" y="306" text-anchor="end" class="s">集合部の出口からの距離 mm</text>'
    o += '</svg>'
    return o


def factory_svg():
    W, H = 1180, 372
    y1, y2 = 118, 226
    xH = X0 + 860 * S
    o = f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Claudeが純正として組んだ排気。クロスパイプなし、集合部から触媒までバンク1は480mm、バンク2は280mm、触媒の80mm先にH。">'
    for y, tag, up, L in ((y1, 'バンク1', True, 480), (y2, 'バンク2', False, 280)):
        x = xH - (L + 120 + 180 + 80) * S
        o += header(x, y, tag)
        b, x = seg(x, y, L, 52.6, str(L), 'Claudeの読み', warn=True, up=up); o += b
        b, x = taper(x, y, 120, 52.6, 105.6); o += b
        b, x = seg(x, y, 180, 105.6, '触媒 180', 'テーパー120・セル密度は仮', up=up, cat=True, lvl=1); o += b
        b, x = seg(x, y, 80, 49.6, '80', '', up=up, lab_dx=2); o += b
        b, x = seg(x, y, 1000, 49.6, '200 + 800', '内径49.6', up=up); o += b
        b, x = seg(x, y, 300, 90, 'レゾネーター 300', '実物には無い', up=up, res=True, warn=True); o += b
        b, x = seg(x, y, 970, 49.6, '970', '内径49.6', up=up); o += b
        xm = x
    o += f'<line x1="{xH:.1f}" y1="{y1 + 4}" x2="{xH:.1f}" y2="{y2 - 4}" stroke="{NODE}" stroke-width="2.4"/>'
    o += f'<text x="{xH + 8:.1f}" y="{(y1 + y2) / 2 - 3:.1f}" class="k">H</text><text x="{xH + 8:.1f}" y="{(y1 + y2) / 2 + 9:.1f}" class="s">触媒の出口から80</text>'
    o += f'<rect x="{xm:.1f}" y="{y1 - 22}" width="46" height="{y2 - y1 + 44}" rx="3" fill="#17171C" stroke="{PIPE}" stroke-width="1.4"/><text x="{xm + 23:.1f}" y="{(y1 + y2) / 2 + 4:.1f}" text-anchor="middle" class="s">マフラー</text>'
    xa = lambda mm: xH + mm * S
    o += f'<line x1="{xH - 860 * S:.1f}" y1="302" x2="{xH:.1f}" y2="302" stroke="{DIM}" stroke-width="1"/>'
    for mm, name in ((-860, 'バンク1の集合部の出口'), (-660, 'バンク2の集合部の出口'), (0, 'H')):
        x = xH + mm * S
        o += f'<line x1="{x:.1f}" y1="298" x2="{x:.1f}" y2="306" stroke="{DIM}" stroke-width="1"/><text x="{x:.1f}" y="319" text-anchor="middle" class="n">{-mm}</text><text x="{x:.1f}" y="331" text-anchor="{"end" if mm == -860 else "start" if mm == -660 else "middle"}" class="s">{name}</text>'
    o += f'<text x="{xH + 16:.1f}" y="306" class="s">← Hまでの距離 mm</text>'
    o += '</svg>'
    return o


ROWS = [  # piece, OpenWAM pipe, OpenWAM value, kernel argument = value, source
    ('排気ポート', 'exhaust_port', '90 × 内径48', 'port_ex_len=90（設定Dは120）', '推測'),
    ('一次管（3本ずつ）', 'Header_1〜6', '300 × 内径37.6', 'prim_len=300 prim_d=37.6', '実測（2026-07-12）'),
    ('集合部', 'Col_Out_L / R', '90 × 内径65', 'col_len=90 col_d=65', '実測'),
    ('集合部 → クロスパイプ', 'Sec1_1_L / R', '750 × 内径52.6（両バンク）', 'sec_len=750 sec_d=52.6', '実測。内訳はバンク1が480+270、バンク2が280+470'),
    ('クロスパイプ', 'X-Pipe の接合', '4本の端を1点でつなぐ', 'xpipe=1（同じ形）', '実測の記録は「クロス部30mm × 2本ぶん」。楕円52.6 × 105.2で計算しても差は小さい'),
    ('クロスパイプ → 触媒', 'Sec1_Mid_L / R', '440 × 内径52.6', 'mid_len=440', '実測'),
    ('触媒の入口のテーパー', 'Sec1_CatTaper_L / R', '120（52.6 → 105.6）', 'cat_taper=120', '実測'),
    ('触媒', 'FrontCat', '180 × 内径105.6、200cpsi', 'cat_len=180 cat_d=105.6（担体は cat_cpsi で入れる。既定は空の缶）', '実測（外径108）'),
    ('触媒の後ろの管', 'Sec1_2_L / R', '270 × 内径52.6', 'post_cat_len=270', '実測ではない。セクション1の全長1200 − 750 − 触媒180 の残り'),
    ('セクション2の入口 → H', 'Sec2_1_L / R', '80 × 内径49.6', 'h_offset=80', '純正の排気の図面（Hは触媒の直後）'),
    ('H', 'H_Junc_L / R ＋ Sec2_H_Cross', 'つなぎ管150 × 内径49.6。両端は2ccの容積', 'h_cross_len=150（両端は体積なしの接合）', '図面。つなぎ管の長さは仮'),
    ('H → レゾネーター', 'Sec2_H_L / R ＋ Sec2_2_L / R', '200 + 800 × 内径49.6', 'h_len=200 res_offset=800', '図面'),
    ('レゾネーター', 'Resonator_L / R', '300 × 内径90', 'res_len=300 res_d=90', '実物には無い（運営者、2026-12-16）。プリセットに入っていて、計算核はそれを写していた'),
    ('レゾネーター → マフラー', 'Sec2_3_L / R', '820 × 内径49.6（セクション2の全長2200の残り）', 'rear_tail_len=970', '計算核のほうが150長い。食い違い'),
    ('マフラー', 'Muf_ChamberA / B、Muf_Pass1 / 2', '46L（27.6 + 18.4）、通し管1130と1930 × 内径65', 'muf_vol_l=46 muf_split=0.6 pass1_len=1130 pass2_len=1930 pass_d=65', '図面からの推定'),
    ('テールパイプ', '—', '150 × 内径68', 'tail_len=150 tail_d=68', 'プリセット'),
]

FAC = [('b1', 'バンク1：集合部 → 触媒のテーパー入口', 480, 'mm'), ('b2', 'バンク2：集合部 → 触媒のテーパー入口', 280, 'mm'), ('pd', '触媒の前の管の内径', 52.6, 'mm'),
       ('tp', '触媒の入口のテーパー', 120, 'mm'), ('cl', '触媒の長さ', 180, 'mm'), ('cd', '触媒の内径', 105.6, 'mm'), ('cp', '触媒のセル密度', 400, 'cpsi'),
       ('ho', '触媒の出口 → H', 80, 'mm'), ('hc', 'Hのつなぎ管の長さ', 150, 'mm'), ('hd', 'Hのつなぎ管の内径', 49.6, 'mm')]

rows = ''.join(f'<tr><th>{html.escape(a)}</th><td class="m">{html.escape(b)}</td><td class="m">{html.escape(c)}</td><td class="m">{html.escape(d)}</td><td class="{"w" if ("実測ではない" in e or "実物には無い" in e or "食い違い" in e or "仮" in e or "推測" in e or "推定" in e) else ""}">{html.escape(e)}</td></tr>' for a, b, c, d, e in ROWS)
fac = ''.join(f'<label for="{i}"><span>{html.escape(n)}</span><input id="{i}" type="number" step="any" value="{v}" data-name="{html.escape(n)}" data-unit="{u}" data-was="{v}"><em>{u}</em></label>' for i, n, v, u in FAC)

page = open(os.path.join(os.path.dirname(__file__), 'topology_page.html'), encoding='utf-8').read()
page = page.replace('__OWNER__', owner_svg()).replace('__FACTORY__', factory_svg()).replace('__ROWS__', rows).replace('__FAC__', fac)
open(os.path.join(os.path.dirname(__file__), 'topology.html'), 'w', encoding='utf-8', newline='\n').write(page)
print(len(page))
