# usage: run_v.sh <cells name in ~/lv without .json> D|C [ro list] [rpm list] [budget]   direct check of a whole candidate map
cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_throat OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
RO=${3:-30,25,20,15}; RPM=${4:-3100,3200,3300,3400,3500,3600,3700,3800,3900,4000}
if [ "$2" = D ]; then S="port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65"; N=port120_coolheaders_curtain065; CA=g_d.json; else S="ex_delay=140 curtain_cd=0.65"; N=delay140_curtain065; CA=g_c.json; fi
timeout 176 python3 check_map.py name=${1}_ro$(echo $RO | tr , _)_${5:-hi}_$N cells=$HOME/lv/$1.json rpm=$RPM ro=$RO $S jobs=4 cache=$HOME/lv/$CA budget=${6:-154} 2>&1 | tail -1 | cut -c1-150
