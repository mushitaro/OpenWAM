# usage: run_m.sh D|C [budget] [tail]
cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_throat OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
G="rpm=3300,3500,3700 ro=100 snap=0"
if [ "$1" = D ]; then timeout 172 python3 cam_grid.py name=mid_port120_coolheaders_curtain065 $G port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65 jobs=4 cache=$HOME/lv/g_d.json budget=${2:-158} 2>&1 | tail -${3:-2} | cut -c1-170; wc -l < $HOME/lv/g_d.json
else timeout 172 python3 cam_grid.py name=mid_delay140_curtain065 $G ex_delay=140 curtain_cd=0.65 jobs=4 cache=$HOME/lv/g_c.json budget=${2:-158} 2>&1 | tail -${3:-2} | cut -c1-170; wc -l < $HOME/lv/g_c.json; fi
