#!/bin/sh
# suite in 4 parts, guards in 4 lanes, everyday sets in 4 lanes: independent processes, separate outputs
cd /c/Users/vlavrik/PycharmProjects/CAEL_046_integ
export CAEL_WEB_SEARCH=0 CAEL_ONLINE=0 PYTHONUTF8=1
L=$1; mkdir -p $L; rm -f $L/*
for i in 0 1 2 3; do
  ( python -X utf8 -m pytest $(ls tests/test_*.py | awk "NR%4==$i") -q -p no:cacheprovider > $L/suite$i.log 2>&1 ) &
done; wait
D=research/decision_handoff
echo dev dev2 dev3 dev4 fix10a fix10b fix10c fix10d fix11e fix11f fix11g fix12h fix12i fix12s fix13b fix13d fix13s fix13t heldout heldout2 heldout3 heldout4 heldout5 | tr ' ' '\n' | xargs -P 6 -I{} sh -c "python -B -X utf8 $D/run_matrix.py $D/{}_cases.json $D/results/{}_p51.jsonl > $L/g_{}.log 2>&1 || echo GFAIL {} >> $L/errors"
E=research/everyday_chat
echo test27 test28 test29 test30 test31 test33 test34 test35 test36 test37 test38 test39 test40 dev19 dev27 dev28 dev29 smoke19 dev41 dev42 dev43 | tr ' ' '\n' | xargs -P 6 -I{} sh -c "[ ! -f $E/{}_cases.json ] || python -X utf8 $E/run_cli.py $E/{}_cases.json research/integ/{}_p51.jsonl . > $L/e_{}.log 2>&1 || echo EFAIL {} >> $L/errors"
mkdir -p research/integ/results50
python -X utf8 $E/run_cli.py $E/dev49_cases.json research/integ/results49/dev49_p51.jsonl . > research/integ/results49/dev49_p51.log 2>&1 &
python -X utf8 $E/run_cli.py $E/dev50_cases.json research/integ/results50/dev50_p51.jsonl . > research/integ/results50/dev50_p51.log 2>&1 &
wait
echo ALLDONE
