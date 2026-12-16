# usage: run_r.sh D|C <label> <rows> <rail args> [out folder]   stock-cam comparison with the rail kernel, resumable
cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_rail OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
if [ "$1" = D ]; then S="port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65"; N=port120_coolheaders_curtain065; else S="ex_delay=140 curtain_cd=0.65"; N=delay140_curtain065; fi
O=""; [ -n "$5" ] && O="out=$5"
timeout 176 python3 compare_stock.py name=${2}_$N rows=$3 rpms=2100,2200,2400,2700,2900,3100,3900,4600,5300 $S $4 jobs=4 cache=$HOME/lv/r_${1}_$(echo $4 | tr ' =' '__').jsonl budget=${BUDGET:-150} $O 2>&1 | tail -${TAIL:-24} | cut -c1-200
