# usage: run_l.sh D|C <ro list> <label>   coarse cam grids at small openings, at the nine fill-table rpm of the corrected range
cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_throat OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
if [ "$1" = D ]; then S="port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65"; N=port120_coolheaders_curtain065; CA=g_d.json; else S="ex_delay=140 curtain_cd=0.65"; N=delay140_curtain065; CA=g_c.json; fi
timeout 176 python3 cam_grid.py name=${3}_$N rpm=2100,2200,2400,2700,2900,3100,3900,4600,5300 ro=$2 $S jobs=4 cache=$HOME/lv/$CA budget=154 2>&1 | tail -1 | cut -c1-170
