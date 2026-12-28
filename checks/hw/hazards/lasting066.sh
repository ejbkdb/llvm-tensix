# Which UNPACR pair of HAZ-066 leaves the core damaged? Each pair and distance alone, then the health program, and a reset if that finds a fault.
# The trap makes sure that no damaged core is handed on: the last thing is a health check that passed.
# Run as: checks/hw/card session checks/hw/hazards/lasting066.sh, or between other jobs.
health() { checks/hw/card run --name lasting --kind v3 -- checks/hw/hazards/lasting.py --card --case health; }
clean() { health || { checks/hw/card reset; health; }; }
trap clean EXIT
clean || exit 1
for n in 128 256; do
    for pair in "$n words to Dst, UNPACR to SrcA: SrcA" "$n words to SrcA, UNPACR to Dst: SrcA"; do
        for gap in STALLWAIT "3 NOP" nothing; do
            checks/hw/card run --name vector --kind v3 -- checks/hw/hazards/vector.py --card --rows HAZ-066 --name "$pair" --gap "$gap"
            clean || exit 1
        done
    done
done
