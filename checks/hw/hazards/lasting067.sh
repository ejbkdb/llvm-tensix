# HAZ-067 on the card with lasting.py. A pair without its wait can hang the unpacker: that is a stall for `card run`, which then resets the card itself.
# The pair of fp32 and bf16, which the row does not name, is the control: it must be right without a wait and must show differences.
# Run as: checks/hw/card session checks/hw/hazards/lasting067.sh, or between other jobs.
job() { checks/hw/card run --name lasting --kind v3 -- checks/hw/hazards/lasting.py --card --case "$@"; }
trap 'checks/hw/card reset; job health' EXIT
job health || exit 1
job 067-bf16-fp32-0
for c in bfp2-bf16 bfp2-fp32 bfp2-bfp8 bfp8-bfp2 bfp4-bfp2; do
    job 067-$c-wait; job 067-$c-0 --expect-wrong; job health || checks/hw/card reset
done
