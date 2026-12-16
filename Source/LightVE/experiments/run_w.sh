# usage: run_w.sh D|C [budget]   the confirmed cells (rows 15 to 85) with the rail kernel, every opening row, resumable
cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_rail OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
RPM=1400,1600,1800,2000,2100,2200,2300,2400,2550,2700,2800,2900,3000,3050,3100,3200,3300,3400,3500,3600,3700,3800,3900,4000,4200,4400,4600
if [ "$1" = D ]; then S="port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65"; N=port120_coolheaders_curtain065; else S="ex_delay=140 curtain_cd=0.65"; N=delay140_curtain065; fi
timeout 176 python3 check_map.py name=cells_rail_all_$N cells=$OPENWAM_DATA_ROOT/active/light_ve_map_proposal_20261215/cells.json rpm=$RPM ro=100,85,65,45,30,25,20,15 $S rail=1 jobs=4 cache=$HOME/lv/w_$1.jsonl budget=${2:-154} 2>&1 | tail -${TAIL:-1} | cut -c1-170
