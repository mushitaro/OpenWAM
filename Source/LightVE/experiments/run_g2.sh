# usage: run_g2.sh D|C <label> <ro list> <rpm list> [budget] [extra cam_grid args]   cam grids with the rail kernel, resumable
cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_rail OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
if [ "$1" = D ]; then S="port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65"; N=port120_coolheaders_curtain065; else S="ex_delay=140 curtain_cd=0.65"; N=delay140_curtain065; fi
timeout 176 python3 cam_grid.py name=${2}_$N rpm=$4 ro=$3 $6 $S rail=1 jobs=4 cache=$HOME/lv/g_rail_$1.jsonl budget=${5:-145} 2>&1 | tail -${TAIL:-1} | cut -c1-170
