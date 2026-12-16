# usage: run_f.sh D|C [budget] [tail]
cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_throat OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
G="rpm=2100,2200,2400,2700,2900,3100 ro=100 in=85,90,95,100,105,110,115 ex=100,105,110,115,120,125,128"
if [ "$1" = D ]; then timeout 172 python3 cam_grid.py name=fine_valley_port120_coolheaders_curtain065 $G port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65 jobs=4 cache=$HOME/lv/g_d.json budget=${2:-158} 2>&1 | tail -${3:-2} | cut -c1-170; wc -l < $HOME/lv/g_d.json
else timeout 172 python3 cam_grid.py name=fine_valley_delay140_curtain065 $G ex_delay=140 curtain_cd=0.65 jobs=4 cache=$HOME/lv/g_c.json budget=${2:-158} 2>&1 | tail -${3:-2} | cut -c1-170; wc -l < $HOME/lv/g_c.json; fi
