cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_throat OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
timeout 172 python3 cam_grid.py name=wot_delay140_curtain065 rpm=2100,2200,2400,2700,2900,3100,3900,4600,5300 ro=100 ex_delay=140 curtain_cd=0.65 jobs=4 cache=$HOME/lv/g_c.json budget=${1:-158} 2>&1 | tail -${2:-2} | cut -c1-170
wc -l < $HOME/lv/g_c.json
