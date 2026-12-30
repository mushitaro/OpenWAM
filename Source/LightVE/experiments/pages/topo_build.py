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
    o = f'<line x1="{x_at(ticks[0][0]):.1f}" y1="{y}" x2="{x_at(ticks[-1][0]):.1f}" y2="{y}" stroke="{DIM}" stroke-width="1"/>'
    for t in ticks:
        mm, name = t[0], t[1]; anchor = t[2] if len(t) > 2 else 'middle'
        x = x_at(mm)
        o += f'<line x1="{x:.1f}" y1="{y - 4}" x2="{x:.1f}" y2="{y + 4}" stroke="{DIM}" stroke-width="1"/>'
        if name is not None: o += f'<text x="{x:.1f}" y="{y + 17}" text-anchor="middle" class="n">{mm}</text>'
        if name:
            o += f'<text x="{x:.1f}" y="{y + 29}" text-anchor="{anchor}" class="s">{html.escape(name)}</text>'
    return o


def rear(x, y, up):
    """H -> box -> muffler, the same on the car and on the factory exhaust. Returns (svg, x of the box, x of the muffler)."""
    o = ''
    b, x = seg(x, y, 790, 60, '790', '内径60・写真の比', warn=True, up=up); o += b
    xb = x; x += 270 * S
    b, x = seg(x, y, 1010, 60, '1010', '内径60・写真の比', warn=True, up=up); o += b
    return o, xb, x


def box_and_muffler(xb, xm, y1, y2):
    ym = (y1 + y2) / 2
    o = f'<rect x="{xb:.1f}" y="{y1 - 13}" width="{270 * S:.1f}" height="{y2 - y1 + 26}" rx="3" fill="#17171C" stroke="{WARN}" stroke-width="1.4" stroke-dasharray="5 3"/>'
    o += f'<text x="{xb + 270 * S / 2:.1f}" y="{ym - 9:.1f}" text-anchor="middle" class="l w">箱 270</text>'
    o += f'<text x="{xb + 270 * S / 2:.1f}" y="{ym + 4:.1f}" text-anchor="middle" class="s">厚み約70</text><text x="{xb + 270 * S / 2:.1f}" y="{ym + 16:.1f}" text-anchor="middle" class="s">幅約146</text>'
    o += f'<rect x="{xm:.1f}" y="{y1 - 22}" width="46" height="{y2 - y1 + 44}" rx="3" fill="#17171C" stroke="{PIPE}" stroke-width="1.4"/><text x="{xm + 23:.1f}" y="{ym - 2:.1f}" text-anchor="middle" class="s">マフラー</text><text x="{xm + 23:.1f}" y="{ym + 11:.1f}" text-anchor="middle" class="s">46L</text>'
    return o


def hline(xh, y1, y2):
    ym = (y1 + y2) / 2
    return (f'<line x1="{xh:.1f}" y1="{y1 + 4}" x2="{xh:.1f}" y2="{y2 - 4}" stroke="{NODE}" stroke-width="2.4"/>'
            f'<text x="{xh + 8:.1f}" y="{ym - 3:.1f}" class="k">H</text><text x="{xh + 8:.1f}" y="{ym + 9:.1f}" class="s">つなぎ管150・内径60（仮定）</text>')


def owner_svg():
    W, H = 1180, 372
    y1, y2 = 118, 226
    o = f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="この車の排気のトポロジー。集合部からクロスパイプまで750mm、触媒400cpsi、触媒の出口から270mmでH、Hから790mmで箱、箱から1010mmでマフラー。">'
    for y, tag, up in ((y1, 'バンク1', True), (y2, 'バンク2', False)):
        o += header(X0, y, tag)
        x = X0
        b, x = seg(x, y, 750, 52.6, '750', '内径52.6', up=up); o += b
        xc = x
        b, x = seg(x, y, 440, 52.6, '440', '内径52.6', up=up); o += b
        b, x = taper(x, y, 120, 52.6, 105.6); o += b
        b, x = seg(x, y, 180, 105.6, '触媒 180', '内径105.6・400cpsi', up=up, cat=True, lvl=1, lab_dx=-14); o += b
        b, x = seg(x, y, 270, 56, '270', '内径52.6 → 60', up=up); o += b
        xh = x
        b, xb, xm = rear(x, y, up); o += b
    ym = (y1 + y2) / 2
    o += f'<line x1="{xc:.1f}" y1="{y1 + 5}" x2="{xc:.1f}" y2="{y2 - 5}" stroke="{NODE}" stroke-width="2.4"/><circle cx="{xc:.1f}" cy="{ym:.1f}" r="5.5" fill="{NODE}"/>'
    o += f'<text x="{xc + 10:.1f}" y="{ym - 3:.1f}" class="k">クロスパイプ</text><text x="{xc + 10:.1f}" y="{ym + 9:.1f}" class="s">4本の端を1点でつなぐ</text>'
    o += hline(xh, y1, y2) + box_and_muffler(xb, xm, y1, y2)
    xa = lambda mm: X0 + mm * S
    o += axis(302, [(0, '集合部の出口'), (750, 'クロスパイプ'), (1190, '触媒の入口'), (1490, '触媒の出口'), (1760, 'H'), (2550, '箱'), (2820, ''), (3830, 'マフラー')], xa)
    o += f'<text x="{X0 - 12}" y="306" text-anchor="end" class="s">集合部の出口からの距離 mm</text>'
    o += '</svg>'
    return o


def factory_svg():
    W, H = 1180, 372
    y1, y2 = 118, 226
    o = f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="純正の排気。クロスパイプなし。集合部から触媒のテーパー入口まで、バンク1は1190mm、バンク2は880mm。触媒から後ろはこの車と同じ。">'
    for y, tag, up, L in ((y1, 'バンク1', True, 1190), (y2, 'バンク2', False, 880)):
        x = X0 + (1190 - L) * S
        o += header(x, y, tag)
        b, x = seg(x, y, L, 52.6, str(L), '内径52.6', up=up); o += b
        b, x = taper(x, y, 120, 52.6, 105.6); o += b
        b, x = seg(x, y, 180, 105.6, '触媒 180', '内径105.6・400cpsi', up=up, cat=True, lvl=1, lab_dx=-14); o += b
        b, x = seg(x, y, 270, 56, '270', '内径52.6 → 60', up=up); o += b
        xh = x
        b, xb, xm = rear(x, y, up); o += b
    o += hline(xh, y1, y2) + box_and_muffler(xb, xm, y1, y2)
    xa = lambda mm: X0 + mm * S
    o += axis(302, [(0, 'バンク1の集合部の出口', 'end'), (310, 'バンク2の集合部の出口', 'start'), (1190, '触媒の入口'), (1490, '触媒の出口'), (1760, 'H'), (2550, '箱'), (2820, ''), (3830, 'マフラー')], xa)
    o += '</svg>'
    return o


ROWS = [  # piece, OpenWAM pipe, OpenWAM value (preset, not changed), current kernel arguments, source, flag (1 = not measured / preset differs)
    ('排気ポート', 'exhaust_port', '90 × 内径48', 'port_ex_len=90（設定Dは120）', '推測', 1),
    ('一次管（3本ずつ）', 'Header_1〜6', '300 × 内径37.6', 'prim_len=300 prim_d=37.6', '実測（2026-07-12）', 0),
    ('集合部', 'Col_Out_L / R', '90 × 内径65', 'col_len=90 col_d=65', '実測', 0),
    ('集合部 → クロスパイプ', 'Sec1_1_L / R', '750 × 内径52.6（両バンク）', 'sec_len=750 sec_d=52.6', '実測。純正は、この管と次の管がクロスせずに1本で、バンク1が1190、バンク2が880', 0),
    ('クロスパイプ', 'X-Pipe の接合', '4本の端を1点でつなぐ', 'xpipe=1（同じ形）。純正は xpipe=0', 'サクラム製。純正の寸法がもとで、触媒の位置は純正と同じ（運営者）。実物は2本を縦に並べて楕円でつなぐ形で、楕円52.6 × 105.2で計算しても差は小さい', 0),
    ('クロスパイプ → 触媒', 'Sec1_Mid_L / R', '440 × 内径52.6', 'mid_len=440', '実測', 0),
    ('触媒の入口のテーパー', 'Sec1_CatTaper_L / R', '120（52.6 → 105.6）', 'cat_taper=120', '実測', 0),
    ('触媒', 'FrontCat', '180 × 内径105.6、200cpsi', 'cat_len=180 cat_d=105.6 cat_cpsi=400 cat_wall=0.05', 'この車の触媒はサクラム製（運営者、2026-12-30）で、セル密度は分からない。400cpsiは運営者の決定（2026-12-16）で、販売店の商品説明2件の「純正は400cpsi」を当てたもの。担体の壁0.05mm（金属の箔）は仮定。プリセットは200cpsiのまま', 1),
    ('触媒の出口 → H', 'Sec1_2 ＋ Sec2_1', '270 × 内径52.6 ＋ 80 × 内径49.6（Hは350後ろ）', 'post_cat_len=220 h_offset=50（合わせて270）', '270は運営者の値（2026-12-16）。内径が52.6から60に変わる位置は仮定。プリセットは350のまま', 1),
    ('セクション2の内径', 'Sec2_*', '49.6', 'sec2_d=60', '運営者（2026-12-16）。プリセットは49.6のまま', 1),
    ('H', 'H_Junc_L / R ＋ Sec2_H_Cross', 'つなぎ管150 × 内径49.6。両端は2ccの容積', 'h_cross_len=150（内径はセクション2と同じ60。両端は体積なしの接合）', 'つなぎ管の長さと内径は仮定', 1),
    ('H → 箱', 'Sec2_H ＋ Sec2_2', '200 + 800 × 内径49.6', 'h_len=200 res_offset=590（合わせて790）', '純正のセクション2の写真の比（全長2200、読み取りの誤差±5%ほど）。プリセットは1000のまま', 1),
    ('箱（レゾネーター）', 'Resonator_L / R', '300 × 内径90（左右別々）', 'res_len=270 res_d=80（左右別々。中でつなぐ res_join=1 にしても差は1.0以下）', '実物にも純正にもある（運営者、2026-12-16）。長さは写真の比。厚み約70・幅約146は運営者の見立てで、片側ぶんの内径80に当たる。実測ではない', 1),
    ('箱 → マフラー', 'Sec2_3_L / R', '820 × 内径49.6', 'rear_tail_len=1010', '写真の比。セクション2の全長2200は運営者の実測', 1),
    ('マフラー', 'Muf_ChamberA / B、Muf_Pass1 / 2', '46L（27.6 + 18.4）、通し管1130と1930 × 内径65', 'muf_vol_l=46 muf_split=0.6 pass1_len=1130 pass2_len=1930 pass_d=65', 'ケースの外寸は運営者の実測（1000 × 300 × 160、外形で約48L）。通し管の長さは、ケースの長さから割り出した値。入口の管の長さは計算に入っていない', 0),
    ('テールパイプ', '—', '150 × 内径68', 'tail_len=150 tail_d=68', 'プリセット', 0),
]

OPEN = [  # dimension not settled, what it moves, how much
    ('箱の厚み・幅（内側の断面積）', 'この車の1600〜1800rpm、純正の1800〜2200rpm', '厚み10mmで、この車の1800rpmが約4ポイント、1600rpmが約3ポイント（向きは逆）。幅10mmは厚み約6mmと同じ'),
    ('箱の長さ', 'この車の1600〜1800rpm', '10mmで約0.5ポイント'),
    ('箱の位置（Hからの距離）', 'この車の1600〜1800rpm', '10mmで約0.4ポイント'),
    ('触媒の担体の壁（金属の箔かセラミックか）', '純正の2100〜2200rpm', 'セラミックの厚さ（0.165mm）にすると5〜6ポイント上がる'),
    ('Hのつなぎ管の長さ・内径、Hの位置', '1600〜1800rpm', '3〜5ポイント以下（箱を入れる前の形での計算）'),
    ('マフラーの入口の管の長さ', '—', '計算に入っていない'),
]

FAC = [('b1', '純正のバンク1：集合部 → 触媒のテーパー入口', 1190, 'mm'), ('b2', '純正のバンク2：集合部 → 触媒のテーパー入口', 880, 'mm'), ('pd', '触媒の前の管の内径', 52.6, 'mm'),
       ('tp', '触媒の入口のテーパー', 120, 'mm'), ('cl', '触媒の長さ', 180, 'mm'), ('cd', '触媒の内径', 105.6, 'mm'), ('cp', '触媒のセル密度', 400, 'cpsi'),
       ('ho', '触媒の出口 → H', 270, 'mm'), ('s2', 'セクション2の内径', 60, 'mm'), ('hc', 'Hのつなぎ管の長さ', 150, 'mm'),
       ('hb', 'H → 箱', 790, 'mm'), ('bl', '箱の長さ', 270, 'mm'), ('bt', '箱の厚み', 70, 'mm'), ('bw', '箱の幅', 146, 'mm'), ('bm', '箱 → マフラー', 1010, 'mm')]

rows = ''.join(f'<tr><th>{html.escape(a)}</th><td class="m">{html.escape(b)}</td><td class="m">{html.escape(c)}</td><td class="m">{html.escape(d)}</td><td class="{"w" if w else ""}">{html.escape(e)}</td></tr>' for a, b, c, d, e, w in ROWS)
opens = ''.join(f'<tr><th>{html.escape(a)}</th><td>{html.escape(b)}</td><td>{html.escape(c)}</td></tr>' for a, b, c in OPEN)
fac = ''.join(f'<label for="{i}"><span>{html.escape(n)}</span><input id="{i}" type="number" step="any" value="{v}" data-name="{html.escape(n)}" data-unit="{u}" data-was="{v}"><em>{u}</em></label>' for i, n, v, u in FAC)

page = open(os.path.join(os.path.dirname(__file__), 'topology_page.html'), encoding='utf-8').read()
page = page.replace('__OWNER__', owner_svg()).replace('__FACTORY__', factory_svg()).replace('__ROWS__', rows).replace('__OPEN__', opens).replace('__FAC__', fac)
open(os.path.join(os.path.dirname(__file__), 'topology.html'), 'w', encoding='utf-8', newline='\n').write(page)
print(len(page))
