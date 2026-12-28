# The cases of lasting.py on the card, one job each. Behind each case that can last: is the core still wrong for a healthy program, and does a reset
# cure it? `card reset` proves the card with a known GCC program. Run as: checks/hw/card session checks/hw/hazards/lasting.sh, or between other jobs.
# A case that stops the core is a stall for `card run`, which then resets the card itself.
job() { checks/hw/card run --name lasting --kind v3 -- checks/hw/hazards/lasting.py --card --case "$@"; }
trap 'checks/hw/card reset; job health' EXIT      # also after a failure: nothing damaged is left behind
job health || exit 1
for c in 062-wait 062-0 062-1 062-3 062-4 062-6 065a-wait 065b-wait 067-fp32-fp32-0; do job $c || { job health || checks/hw/card reset; }; done
for c in bfp2-fp32 bfp2-bf16 bfp8-bfp2 bfp4-bfp2; do
    job 067-$c-wait; job 067-$c-0 --expect-wrong; job health || checks/hw/card reset
done
for c in 062-2 065a-0 065b-0 065b-3; do
    job $c --expect-wrong; job health; checks/hw/card reset; job health || exit 1
done
