# usage: run_k.sh <to2900|to3100> D|C [ro] [rpm list] [budget]
cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_throat OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
IN="2200:90,2700:105,2900:105"; EX="2100:128,2400:115,2700:120,2900:125,3000:125"
[ "$1" = to3100 ] && IN="$IN,3100:105" && EX="$EX,3100:125"
RO=${3:-100}; RPM=${4:-1400,1600,1800,2000,2100,2200,2300,2400,2550,2700,2800,2900,3000,3050,3100,3300,3500,3700,3900}
TAG=$([ "$RO" = 100 ] && echo wot || echo ro$(echo $RO | tr , _))
if [ "$2" = D ]; then S="port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65"; N=port120_coolheaders_curtain065; CA=g_d.json; else S="ex_delay=140 curtain_cd=0.65"; N=delay140_curtain065; CA=g_c.json; fi
timeout 174 python3 check_map.py name=${1}_${TAG}_$N in=$IN ex=$EX rpm=$RPM ro=$RO $S jobs=4 cache=$HOME/lv/$CA budget=${5:-150} 2>&1 | tail -${6:-40} | cut -c1-150
