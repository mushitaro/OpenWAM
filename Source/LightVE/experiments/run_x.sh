# usage: run_x.sh D|C <cells name in ~/lv> <label> [budget]   whole-map check of a candidate with the low rows, rail kernel, resumable
cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_rail OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
RPM=${RPM:-1400,1600,1800,2000,2100,2200,2300,2400,2550,2700,2800,2900,3000,3050,3100,3200,3300,3400,3500,3600,3700,3800,3900,4000,4200,4400,4600}
if [ "$1" = D ]; then S="port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65"; N=port120_coolheaders_curtain065; else S="ex_delay=140 curtain_cd=0.65"; N=delay140_curtain065; fi
timeout 176 python3 check_map.py name=${3}_$N cells=$HOME/lv/$2.json rpm=$RPM ro=${RO:-15,10,7.5,5,3.2,2.39,1.61,1.39} $S rail=1 jobs=4 cache=$HOME/lv/w_$1.jsonl budget=${4:-150} 2>&1 | tail -${TAIL:-1} | cut -c1-170
