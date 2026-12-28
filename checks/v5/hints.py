"""Candidate define sets for reader and writer kernels, for solve.py only. Nothing here is trusted: a set counts only
if GCC rebuilds the cached ELF from it bit for bit.

DOMAINS lists the values the host code can give each define (None: not defined). MACROS found in the kernel source as
`constexpr T name = MACRO;` need no guess: GCC records the value of `name` in the debug information.
"""
import itertools, re, subprocess

FLAG = (None, '1')
BIT = ('1', '0')
# ttnn/cpp/ttnn/operations/matmul/device/factory/*.cpp
MATMUL_IN0 = {'IN0_SHARDED': FLAG, 'SKIP_MCAST': FLAG}
MATMUL_IN1 = {'FUSE_BIAS': FLAG, 'SKIP_MCAST': FLAG, 'IN1_SHARDED': FLAG, 'OUT_SHARDED': FLAG,
              'IN1_DRAM_WIDTH_SHARDED': FLAG, 'IN1_DRAM_HEIGHT_SHARDED': FLAG, 'BIAS_SHARDED': FLAG}
NG = {'SRC_SHARDED': ('0', '1'), 'SRC_SHARDED_B': ('0', '1'), 'BCAST_LLK': ('0', '1')}  # eltwise/binary_ng/device/*.cpp
FILL = {'FILL_WITH_VALUE_FLOAT': (None, 'fill_with_val<1024, float>'),
        'FILL_WITH_VALUE': (None, 'fill_with_val_bfloat16', 'fill_with_val<1024, int32_t>',
                            'fill_with_val<1024, uint32_t>', 'fill_with_val_bfp8')}
LN = {'FUSE_PRE_ADD': FLAG, 'FUSE_GAMMA': FLAG, 'FUSE_BETA': FLAG, 'TILIZE_IN': FLAG}  # normalization/layernorm
CACHE = {'SLOTTED': FLAG, 'PAGED': FLAG}  # inkling2/tt/fast/attn_prefill.py

def fills(shape):
    kinds = [f'fill_tile_with_first_{shape}{x}' for x in ('_bfloat16', '', '_bfp8', '_bfp4')]
    name = f'FILL_TILE_WITH_FIRST_{shape.upper()}'
    return {name: kinds, name + '_B': kinds}


DOMAINS = {
    'reader_bmm_tile_layout_in0_sender_padding': MATMUL_IN0,
    'reader_bmm_tile_layout_in1_sender_writer_padding': MATMUL_IN1,
    'reader_unary_interleaved_ln': LN,
    'reader_unary_interleaved_ln_rm_gb': LN,
    'reader_interleaved_no_bcast': NG,
    'reader_interleaved_row_bcast': {**NG, **fills('row'), 'SRC_BCAST': ('1', '0'), 'SRC_BCAST_B': ('0', '1')},
    'reader_interleaved_col_bcast': {**NG, **fills('column'), 'SRC_BCAST': ('1', '0'), 'SRC_BCAST_B': ('0', '1')},
    'writer_interleaved_no_bcast': {**NG, 'DST_SHARDED': ('0', '1')},
    'writer_interleaved_scalar': {**FILL, 'SRC_SHARDED': ('0',), 'DST_SHARDED': ('0', '1')},
    'attn_prefill_conv': CACHE, 'attn_prefill_kv_reader': CACHE, 'attn_prefill_kv_writer': CACHE,
    'attn_prefill_reader': CACHE, 'attn_prefill_ring': CACHE,
    'residual_norm_reader': {'RN_NO_RESIDUAL': FLAG}, 'residual_norm_writer': {'RN_NO_RESIDUAL': FLAG},
    'moe_decode': {'MOE_ROLE': ('0', '1', '2'), 'K_ALIGNED': BIT, 'INK_MOE_NOOP': FLAG},
    'core_output_kernel': {'RMSNORM': ('1',), 'OUTPUT_GATE_SIGMOID': FLAG},
    'reader_unary_reduce_universal_start_id': {
        'REDUCE_OP': tuple(f'ckernel::PoolType::{x}' for x in ('SUM', 'AVG', 'MAX', 'MIN')),
        'REDUCE_DIM': tuple(f'ckernel::ReduceDim::REDUCE_{x}' for x in ('ROW', 'COL', 'SCALAR'))},
}


def product(domain):
    keys = list(domain)
    sets = [{k: v for k, v in zip(keys, vs) if v is not None} for vs in itertools.product(*domain.values())]
    return sorted(sets, key=len)


def constant(info, name):
    m = re.search(r'DW_AT_name[^\n]*: ' + name + r' *\n(?:(?! <\d+><).*\n)*?.*DW_AT_const_value *: (?:\(\w+\) )?([^\n]*)', info)
    if not m:
        return None
    v = m.group(1).strip()
    b = re.fullmatch(r'\d+ byte block: ([0-9a-f ]+)', v)
    return int.from_bytes(bytes.fromhex(b.group(1).replace(' ', '')), 'little') if b else int(v, 0)


def from_debug_info(p, readelf):
    """Values of the macros the kernel assigns to constants, with 0 for those GCC dropped as unused."""
    src = p.kernel_source()
    if not src:
        return []
    text = open(src).read()
    own = {'NOC_INDEX', 'PCIE_ALIGNMENT', 'MEM_WORD_ADDR_WIDTH', 'BRISC_WR_CMD_BUF', 'BRISC_WR_REG_CMD_BUF'}
    pairs = re.findall(r'constexpr \w+ (\w+) =\s*(!?)(?:static_cast<\w+>\()?([A-Z][A-Z0-9_]+)\)?;', text)
    coords = re.findall(r'constexpr \w+ (\w+) =\s*uint32_t\(NOC_XY_ENCODING\((\w+), (\w+)\)\);', text)
    pairs = [x for x in pairs if x[2] not in own]
    if not pairs:
        return []
    info = subprocess.run([readelf, '-W', '--debug-dump=info', p.cached], capture_output=True, text=True, errors='replace').stdout
    vals = {}
    for name, neg, macro in pairs:
        v = constant(info, name) or 0
        vals[macro] = str(int(not v)) if neg else str(v)
    for name, x, y in coords:
        v = constant(info, name) or 0
        vals[x], vals[y] = str(v & 63), str(v >> 6)
    if not p.k.startswith('cq_'):
        return [vals]
    vals.update(IS_CQ_DRAM_BACKED='0', UPSTREAM_NOC_INDEX=vals.get('UPSTREAM_NOC_INDEX', '0'),
                DISTRIBUTED_DISPATCHER=vals.get('DISTRIBUTED_DISPATCHER', '0'), OFFSETOF_MY_DEV_ID='0', OFFSETOF_TO_DEV_ID='0',
                OFFSETOF_ROUTER_DIRECTION='0')
    if 'DEVICE_PRINT_NOC_LOCATIONS_COUNT' in vals:
        vals.update(DEVICE_PRINT_DISPATCH_ENABLED='0', DEVICE_PRINT_MAX_NOC_LOCATIONS='0')
    # The mailbox lies between the dispatch progress word and the telemetry block.
    return [dict(vals, DISPATCH_KERNEL='1', FORCE_DPRINT_OFF='1', REALTIME_PROFILER_MSG_ADDR=str(a), PREFETCH_Q_ENTRY_BITS=b)
            for a in range(111840, 112096, 16) for b in ('32', '16')]


def is_dram(p):
    src = p.kernel_source()
    names = sorted(set(re.findall(r'\b[A-Z][A-Z0-9_]*(?:_IS_DRAM|_DRAM)\b', open(src).read()))) if src else []
    return product({n: BIT for n in names}) if names else []


def lm_head(p):
    """models/demos/blackhole/qwen36/tt/packed_matmul.py: the derived defines follow from the arguments."""
    ct = p.rec['ct']
    n_tiles, per_core, k_tiles = ct[1], ct[3], ct[5] * ct[7]
    own = {'QWEN_LMHEAD_PACKED_LAYOUT': '1', 'SKIP_MCAST': '1', 'QWEN_PACKED_LAST_WORKER': str((n_tiles - 1) // per_core),
           'QWEN_PACKED_PAGES_PER_WORKER_PER_BANK': str(k_tiles // 8 * per_core)}
    if p.rec['noc_mode'] == '1':
        own['QWEN_PACKED_DUAL_NOC'] = '1'
    return [dict(own, QWEN_LMHEAD_CB_SLOTS=str(s), QWEN_LMHEAD_OUTSTANDING=str(o),
                 **({'QWEN_LMHEAD_PIPELINED': '1'} if o > 1 else {}), **e)
            for s in range(2, 9) for o in range(1, min(s, 5)) for e in ({}, {'OUT_SHARDED': '1'})]


def candidates(p, readelf):
    if p.k == 'reader_bmm_tile_layout_qwen_lmhead_packed':
        return lm_head(p)
    return from_debug_info(p, readelf) + is_dram(p) + (product(DOMAINS[p.k]) if p.k in DOMAINS else [])
