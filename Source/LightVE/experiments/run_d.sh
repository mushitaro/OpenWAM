cd $HOME/mnt/OpenWAM/Source/LightVE && export PYTHONDONTWRITEBYTECODE=1 LIGHT_VE_EXE=$HOME/lv/light_ve_throat OPENWAM_DATA_ROOT=$HOME/mnt/OpenWAM-data
timeout 172 python3 cam_grid.py name=hi_open_port120_coolheaders_curtain065 rpm=2100,2200,2400,2700,2900,3100,3900,4600,5300 ro=45,65,85,100 port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65 jobs=4 cache=$HOME/lv/g_d.json budget=${1:-158} 2>&1 | tail -${2:-2} | cut -c1-170
wc -l < $HOME/lv/g_d.json
