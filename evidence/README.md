# Evidence

One small JSON file for each run of a check that counts: a run behind a tag, a merge or a published number. Failed runs are here too.
Files are never edited and never removed. A newer run adds a file. The rules are in [`docs/STANDARD.md`](../docs/STANDARD.md).

## Writing one from a check

Works with the Python in the container and on the host. It needs only the standard library.

```python
sys.path.insert(0, f'{HERE}/../../tools/trace')
import evidence

evidence.start('v3', target='simulator')        # optional, first: keeps all output as the log, and records a run that stops early

evidence.write('v3', target='simulator',        # last, after the summary is printed. This call alone is enough
               seed=a.seed,
               counts={'programs': 20, 'passed': 20},
               failures=[],                      # one line for each failure. Empty means the run passed
               ids=['MSK-001'],                  # every ID the run covered, in full. No patterns
               failed_ids=[],                    # optional, for a failed run: those of `ids` that failed. The others then count as passed
               compilers={'reference': (GXX, seen_ref),     # the compiler, and what binaries.check() found in its output,
                          'test': (a.cc, seen_test)})       # or a list of the ELF files and folders it made
```

`target` is `simulator`, `card`, or `none` for a check that only compiles or compares and runs nothing on either.
A run in which nothing was counted is saved as failed.

A failed run counts as failed for all its `ids`, unless `failed_ids` names at least one of them. Leave it out if a failure may concern IDs
the check cannot name.

A requirement can need several checks (`needs:` in `docs/requirements.yaml`). Each record names the ID, and `tools/trace` counts it as met only if all have passed.

Name a `REQ-` ID only in a run where LLVM built the code under test. With GCC on both sides a run proves the check, not the requirement,
and `tools/trace` refuses it.

For a command that does not use the library:

```sh
python3 tools/trace/evidence.py run --check llvm-lit --target none -- ninja -C "$LLVM_BUILD" check-llvm-codegen-riscv
```

A run that is meant to fail, such as a planted fault inside a check's own tests, sets `EVIDENCE=off`.

## What a container cannot see

A container cannot read its own image ID, and a job on the card may not see git or the card's firmware version. The script that
starts the container passes these in as `TTLLVM_` variables: `dev.sh` does, and any other script can take them from here.
`--card` adds the card type and firmware version, never the serial number.

```sh
docker run --env-file <(python3 tools/trace/evidence.py env --image tt-llvm-dev:latest) ...
```

Without this the run is still saved. Whatever is unknown is `null` and listed under `missing` with the reason. Nothing is guessed.

## Keeping a run

Every run is written to `$OUT/evidence`, with its log. After a run that counts, on the host:

```sh
python3 tools/trace/evidence.py keep work/out/MAIN/evidence
```

This copies every run in that folder into `evidence/`, failed ones included, and the logs into `work/evidence/`. It refuses a run
from a tree with uncommitted changes, because no commit describes what was tested. Then commit the new files.

## Withdrawing a run

A result that was wrong stays here, unchanged, and is listed in `withdrawn.yaml`:

```yaml
- file: v3-20261227T213306Z-simulator-898d3f4.json
  date: 2026-12-27
  reason: what was wrong with it, and who found out how
  replaced_by: null      # the new evidence file, once it exists
```

It then counts for no ID. `tools/trace` still checks that the file is there and has not changed.

## Which compiler was it

LLVM is built without its commit in the version text, so only the SHA-256 of the program names it for certain. [`compilers.yaml`](compilers.yaml) gives the commit for each. Add a row when a compiler is
frozen for use. `tools/trace` shows that commit beside each result, warns of a compiler that is not listed, and refuses a record of format 2 that names another commit. Older records may do so: they hold the
commit of the checkout beside the check, and the table corrects them.

A frozen compiler has a file `llvm-commit` beside its `bin`, as `checks/hw/compiler.py freeze` writes it: `<whole commit> <whole SHA-256>`.

## Fields

| Field | Meaning |
|---|---|
| `check`, `command`, `package`, `seed` | What was run, by which package's container, and how to repeat it |
| `target` | `simulator`, `card` or `none` |
| `started`, `seconds` | UTC start and duration |
| `result`, `counts`, `failures` | `pass` only if something was counted and nothing failed |
| `ids` | Entries this run covered |
| `failed_ids` | Those of them that failed. Only in a failed run that could tell. Without it all of them failed |
| `repo`, `llvm` | Commit and branch of the two checkouts, and whether they had uncommitted changes. The `llvm` commit is that of the compiler under test, from its file `llvm-commit`, from `compilers.yaml`, or from the source tree if the compiler is that tree's own build. Otherwise it is `null`. In records of format 1 it is the source tree's, whatever compiler ran |
| `compilers` | For each role: the program, its SHA-256 (with a gate in front, the one of the compiler behind it, which `stands_before` then names), and the compiler names read from the binaries it made, with their number |
| `image` | ID of the container image |
| `simulator` | SHA-256 of the simulator file, and its version if the file is the one in `pins.env` |
| `card` | Card type and firmware version |
| `log` | Name, size and SHA-256 of the full log. Logs are not published, because they hold local paths |
| `missing` | Each unknown value with the reason |

Home folders, machine and user names and addresses are taken out of the text before it is written.
