# usage: run_g.sh D|C [budget] [tail]   coarse cam grids at the rpm between 3100 and 4000 that are still missing
cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_throat OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
G="rpm=3200,3400,3600,3800,4000 ro=100 snap=0"
if [ "$1" = D ]; then S="port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65"; N=port120_coolheaders_curtain065; CA=g_d.json; else S="ex_delay=140 curtain_cd=0.65"; N=delay140_curtain065; CA=g_c.json; fi
timeout 174 python3 cam_grid.py name=mid100_$N $G $S jobs=4 cache=$HOME/lv/$CA budget=${2:-152} 2>&1 | tail -${3:-2} | cut -c1-170
