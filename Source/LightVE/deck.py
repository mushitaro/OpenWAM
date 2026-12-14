"""Write a light_ve deck (key value lines) from the project's vehicle preset, so geometry has one source.

usage: python3 deck.py <path to v14_owner.json> > v14.deck      then: ./light_ve deck=v14.deck rpm=... ro=... in=... ex=...

Not in the preset, kept at the kernel defaults: DME cam reference offsets (-2 / +1 deg), lift exponent 1.6,
wall temperatures, throttle discharge, and the three lengths the project's deck generator fixes in code
(H-pipe straight 200 mm, H cross pipe 150 mm, muffler adapter 150 mm), and the airbox length along the
cylinder row (550 mm) and cylinder pitch (91 mm), which are the plenum_box defaults in app/models.py.
"""
import json, math, sys

p = json.load(open(sys.argv[1], encoding="utf-8"))
eng, head, intake, ex = p["engine"], p["engine"]["head"], p["intake"], p["exhaust"]
hdr, s1, cat, s2, s3 = ex["headers"], ex["section1_1"], ex["catalyst"], ex["section2"], ex["section3"]
H_LEN, ADAPTER = 200, 150   # fixed in the deck generator
deck = {
    "bore": eng["geometry"]["bore"], "stroke": eng["geometry"]["stroke"], "rod": eng["geometry"]["rod_length"],
    "cr": eng["geometry"]["compression_ratio"],
    "in_lift": head["intake_valve"]["max_lift"], "in_dur": head["intake_valve"]["duration"], "in_dia": head["intake_valve"]["diameter"],
    "ex_lift": head["exhaust_valve"]["max_lift"], "ex_dur": head["exhaust_valve"]["duration"], "ex_dia": head["exhaust_valve"]["diameter"],
    "wiebe_start": eng["combustion"]["start_angle"], "wiebe_dur": eng["combustion"]["duration"],
    "wiebe_a": eng["combustion"]["efficiency_a"], "wiebe_m": eng["combustion"]["shape_parameter_m"],
    "lhv": p["fuel"]["lcv"], "afr": p["fuel"]["stoich_ratio"], "T_cylwall": head["wall_temp"],
    "duct_len": intake["inlet"]["duct_length"], "duct_d": intake["inlet"]["duct_diameter"],
    "duct_exit_w": intake["inlet"]["exit_width"], "duct_exit_h": intake["inlet"]["exit_height"], "box_vol_l": intake["plenum_vol"],
    "trumpet_len": intake["bellmouth"]["length"], "trumpet_d0": intake["runner"]["entry_diameter"], "bore_itb": intake["itb"]["diameter"],
    "runner_len": intake["runner"]["upper_length"] + intake["runner"]["lower_length"], "port_in_len": head["intake_port"]["length"],
    "port_ex_len": head["exhaust_port"]["length"], "prim_len": hdr["primary_length"], "prim_d": hdr["primary_diameter"],
    "col_d": hdr["collector_dia"], "col_len": hdr["collector_length"],
    "sec_d": s1["diameter"], "sec_len": s1["cat_offset"], "mid_len": s1["cross_to_cat"],
    "cat_vol_l": round(math.pi / 4 * cat["diameter"] ** 2 * cat["length"] * 1e-6, 3),   # used by exhaust=0 only
    "cat_taper": s1["cat_taper_length"], "cat_d": cat["diameter"], "cat_len": cat["length"],
    "post_cat_len": max(100, s1["length"] - s1["cat_offset"] - cat["length"]),
    "sec2_d": s2["diameter"], "h_offset": s2["h_offset"],
    "res_offset": s2["resonator_offset"], "res_len": s2["resonator_length"], "res_d": s2["resonator_diameter"],
    "rear_tail_len": s2["length"] - s2["h_offset"] - H_LEN - s2["resonator_offset"] - s2["resonator_length"] + ADAPTER,
    "muf_vol_l": s3["volume"], "muf_split": s3["chamber_split"], "pass1_len": s3["pass1_length"], "pass2_len": s3["pass2_length"],
    "pass_d": s3["pass_diameter"], "tail_len": s3["tailpipe_length"], "tail_d": s3["diameter"],
}
print("# light_ve deck written by deck.py from", sys.argv[1].replace("\\", "/").split("/")[-1])
for k, v in deck.items():
    print(k, v)
