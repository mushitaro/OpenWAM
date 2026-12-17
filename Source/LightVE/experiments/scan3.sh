P() { echo "11:$1,$2,$3|7.6:$4,$2,$3"; }
C="$(P 105 95 83 110);$(P 105 100 83 110);$(P 110 95 83 115);$(P 105 90 83 110);$(P S 95 83 S);$(P 110 100 83 115)"
cd $HOME/lv && SETTINGS=${SET:-C} PYTHONDONTWRITEBYTECODE=1 timeout 176 python3 rows_scan.py ${1:-150} ${RPM:-3300,3400,3500,3600,3700,3800} ${RO:-10.01,7.5} "$C" 2>&1 | tail -${TAIL:-1} | cut -c1-150
