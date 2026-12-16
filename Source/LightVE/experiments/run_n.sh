# usage: run_n.sh <intake 3100> <exhaust 3100> D|C [ro] [rpm list] [budget] [tail]   cells below 3100 rpm as in the proposal, exhaust 3800 rpm at 83
cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_throat OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
IN="2200:90,2700:105,2900:105,3100:$1"; EX="2100:128,2400:115,2700:120,2900:125,3000:125,3100:$2,3800:83"
RO=${4:-100}; RPM=${5:-2900,3000,3050,3100,3200,3300,3400,3500,3600,3700,3800,3900,4000,4200,4400,4600}
TAG=$([ "$RO" = 100 ] && echo wot || echo ro$(echo $RO | tr , _))
if [ "$3" = D ]; then S="port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65"; N=port120_coolheaders_curtain065; CA=g_d.json; else S="ex_delay=140 curtain_cd=0.65"; N=delay140_curtain065; CA=g_c.json; fi
timeout 174 python3 check_map.py name=in3100_${1}_ex3100_${2}_ex3800_83_${TAG}_$N in=$IN ex=$EX rpm=$RPM ro=$RO $S jobs=4 cache=$HOME/lv/$CA budget=${6:-150} 2>&1 | tail -${7:-21} | cut -c1-150
