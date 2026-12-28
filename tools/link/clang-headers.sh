#!/usr/bin/env bash
# Make corrected copies of the tt-metal headers that clang rejects and GCC accepts.
#   clang-headers.sh <tt-metal tree> <new folder>      then compile with -I<new folder> before all other -I
# The tree is not changed. It relies on tt-metal including these headers by their path below tt_metal/hw/inc.
#
# api/dataflow/endpoints.h: `src.template get_noc_addr_from_bank_id(...)` names a function that is no template. C++ does not allow
# that. GCC ignores the word; clang stops where the code is used. Without the word it means the same in both.
set -euo pipefail
[ $# = 2 ] || { sed -n '2,3p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
H=api/dataflow/endpoints.h
[ -f "$1/tt_metal/hw/inc/$H" ] || exit 0         # older trees do not have it
mkdir -p "$2/$(dirname "$H")"
sed -E 's/\b(src|dst)\.template (get_noc_addr_from_bank_id\()/\1.\2/' "$1/tt_metal/hw/inc/$H" > "$2/$H"
