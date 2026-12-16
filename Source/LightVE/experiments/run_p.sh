# usage: run_p.sh D|C [ro list] [rpm list] [budget] [tail]   coarse cam grids at part load
cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_throat OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
RO=${2:-30,25,20,15}; RPM=${3:-2100,2200,2400,2700,2900,3100,3900,4600,5300}
if [ "$1" = D ]; then S="port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65"; N=port120_coolheaders_curtain065; CA=g_d.json; else S="ex_delay=140 curtain_cd=0.65"; N=delay140_curtain065; CA=g_c.json; fi
timeout 176 python3 cam_grid.py name=ro$(echo $RO | tr , _)_$N rpm=$RPM ro=$RO $S jobs=4 cache=$HOME/lv/$CA budget=${4:-154} 2>&1 | tail -${5:-1} | cut -c1-170
