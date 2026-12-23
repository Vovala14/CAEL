export CAEL_WEB_SEARCH=0 CAEL_ONLINE=0 PYTHONUTF8=1
for s in test27 test28 test29 test30 test31 test33 test34 test35 test36 test37 test38 test39 test40 dev19 dev27 dev28 dev29 smoke19 dev41 dev42 dev43; do
  f=research/everyday_chat/${s}_cases.json
  [ -f $f ] || continue
  python -X utf8 research/everyday_chat/run_cli.py $f research/integ/${s}_p49.jsonl . >/dev/null 2>&1
done
python -X utf8 research/everyday_chat/run_cli.py research/everyday_chat/dev49_cases.json research/integ/results49/dev49_p49.jsonl . > research/integ/results49/dev49_p49.log 2>&1
echo done
