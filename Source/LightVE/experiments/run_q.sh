# usage: run_q.sh D|C [ro list]   coarse cam grids between 3100 and 3900 rpm at part load
cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_throat OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
RO=${2:-30,25,20,15}
if [ "$1" = D ]; then S="port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65"; N=port120_coolheaders_curtain065; CA=g_d.json; else S="ex_delay=140 curtain_cd=0.65"; N=delay140_curtain065; CA=g_c.json; fi
timeout 176 python3 cam_grid.py name=mid_ro$(echo $RO | tr , _)_$N rpm=3300,3500,3700 snap=0 ro=$RO $S jobs=4 cache=$HOME/lv/$CA budget=154 2>&1 | tail -1 | cut -c1-170
