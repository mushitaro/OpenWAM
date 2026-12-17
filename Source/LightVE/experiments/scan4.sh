T="11:105,95,83|7.6:110,95,83"
P() { echo "$T|4.8:$1,$4,$5|2.4:$2,$4,$5|1.6:$3,$4,$5"; }
C="$(P S S S 95 86);$(P S S S 95 83);$(P S S S 100 86);$(P S S S 105 86);$(P 115 120 125 95 86);$(P S S S 105 83)"
cd $HOME/lv && SETTINGS=${SET:-C} PYTHONDONTWRITEBYTECODE=1 timeout 176 python3 rows_scan.py ${1:-150} ${RPM:-3300,3400,3500,3600,3700,3800} ${RO:-5,3.2,2.39,1.61} "$C" 2>&1 | tail -${TAIL:-1}
