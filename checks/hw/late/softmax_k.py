#!/usr/bin/env python3
"""A missing wait in Tenstorrent's kernel library: does _softmax_k_ give another result without it?

  softmax_k.py [--card] [--seed n]      seconds. On the card: checks/hw/card run --name softmax_k --kind v3 -- checks/hw/late/softmax_k.py --card

tt_llk_blackhole/common/inc/sfpu/experimental/ckernel_sfpu_softmax_k.h, the end of the reciprocal: an SFPMAD that writes L3 stands directly before
an SFPSWAP that reads L3. SFPMAD.md:110 asks for one instruction between them (HAZ-010). library.py found it. This runs the function itself, from
the installed header, in three forms in one program, on 5 random inputs of 16 values in each of 4 rows:
  as it is     the header unchanged
  waits        an SFPNOP between the two
  lost         without that SFPMAD, to show that the test can see its result at all
Passes if `as it is` equals `waits` in every word and `lost` does not.
Why no difference is expected: on Blackhole SFPSWAP compares the value from before the late write, but moves the new one (SFPSWAP.md, "Instruction
scheduling"). Here it takes the smaller of L3 and 1.0. Before the write L3 is e + e^2, after it e + e^2 + e^3, where e is the relative error of
SFPARECIP. Both are far below 1.0, so the comparison goes the same way. (The first version of this test expected `lost`, which was wrong.)
What it does not prove: anything about other inputs, or about other functions.
Covers: HAZ-010
"""
import argparse, os, shutil, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [f'{HERE}/..', f'{ROOT}/tools/trace']
import evidence, results
HEADER = '/opt/venv/lib/python3.10/site-packages/ttnn/tt_metal/tt-llk/tt_llk_blackhole/common/inc/sfpu/experimental/ckernel_sfpu_softmax_k.h'
MAD = '    TTI_SFPMAD(p_sfpu::LREG3, p_sfpu::LREG2, p_sfpu::LREG2, p_sfpu::LREG3, 0);\n'
FORMS = {'as_it_is': MAD, 'waits': MAD + '    TTI_SFPNOP;\n', 'lost': ''}
PROGRAM = '''// The library's _softmax_k_ in three forms with the same inputs. Written by softmax_k.py.
#include "llk_math_eltwise_unary_sfpu.h"
#include "{header}"
// The macros of V3's v3.h that this needs. That file clashes with the headers above.
#define ROW_IN(i) (2 * (i))
#define ROW_OUT(i) (64 + 2 * (i))
#define KEEP(i) (192 + 2 * (i))
template <int F> static void form(int j) {{
    for (int h = 0; h < 2; h++) {{      // x = 1.0 to 1.99, never zero. The caller passes the maximum of each row: 2.0 is as good, for it cancels
        TT_SFPLOAD(0, 4, ckernel::ADDR_MOD_7, KEEP(2 * j + h));
        TTI_SFPSETSGN(0, 0, 1, 1); TTI_SFPSETEXP(127, 1, 1, 1);
        TT_SFPSTORE(1, 4, ckernel::ADDR_MOD_7, 2 * h);
    }}
    TTI_SFPLOADI(0, 0, 0x4000); TT_SFPSTORE(0, 4, ckernel::ADDR_MOD_7, 8);
    if constexpr (F == 0) {{ ckernel::sfpu::_softmax_k_<16, true>(); }}
    if constexpr (F == 1) {{ ckernel::sfpu::_softmax_k_waits_<16, true>(); }}
    if constexpr (F == 2) {{ ckernel::sfpu::_softmax_k_lost_<16, true>(); }}
    ckernel::math::clear_dst_reg_addr();
    for (int h = 0; h < 2; h++) {{ TT_SFPLOAD(0, 4, ckernel::ADDR_MOD_7, 2 * h); TT_SFPSTORE(0, 4, ckernel::ADDR_MOD_7, ROW_OUT(6 * j + 2 * F + h)); }}
}}
void program() {{
    for (int i = 0; i < 32; i++) {{ TT_SFPLOAD(0, 4, ckernel::ADDR_MOD_7, ROW_IN(i)); TT_SFPSTORE(0, 4, ckernel::ADDR_MOD_7, KEEP(i)); }}
    _llk_math_eltwise_unary_sfpu_init_<SfpuType::unused>();
    ckernel::sfpu::_init_softmax_k_<true>();
    for (int j = 0; j < 5; j++) {{ form<0>(j); form<1>(j); form<2>(j); }}
    TTI_STALLWAIT(ckernel::p_stall::STALL_CFG | ckernel::p_stall::STALL_SFPU, ckernel::p_stall::MATH | ckernel::p_stall::WAIT_SFPU);
}}
'''
if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--card', action='store_true')
    ap.add_argument('--seed', type=int, default=1)
    a = ap.parse_args()
    target = 'card' if a.card else 'simulator'
    evidence.start('library_softmax_k', target=target)
    W = tempfile.mkdtemp(prefix='softmax-', dir=os.environ['OUT'])
    text = open(HEADER).read()
    assert text.count(MAD) == 1, 'the library is not the one this test was written for'
    start, end = text.index('template <int k, bool is_fp32_dest_acc_en>\ninline void _softmax_k_()'), text.index('} // namespace sfpu')
    copies = [text[start:end].replace(' _softmax_k_()', f' _softmax_k_{form}_()').replace(MAD, line) for form, line in list(FORMS.items())[1:]]
    with open(f'{W}/forms.h', 'w') as f:
        f.write(text[:end] + ''.join(copies) + text[end:])
    os.makedirs(f'{W}/programs')
    with open(f'{W}/programs/softmax_k.cc', 'w') as f:
        f.write(PROGRAM.format(header=f'{W}/forms.h'))
    got, missing = results.run(f'{W}/programs', target, W, a.seed)
    if missing:
        sys.exit(f'no result: {str(missing)[:1500]}')
    out, given, obj = got['softmax_k', 'ref']
    out = out[32:62].reshape(5, 3, 64)
    r = {form: out[:, i].reshape(-1) for i, form in enumerate(FORMS)}
    x = ((given[:10] & 0x7fffff) | 0x3f800000).view(np.float32).astype(np.float64)
    # 8 lanes of a result vector are one row's even or odd columns; two vectors hold the 16 values of 4 rows
    e = np.exp(x.reshape(5, 2, 4, 8))
    want = (e / e.sum((1, 3), keepdims=True)).reshape(-1)
    count = {'words': r['waits'].size, 'as_it_is_not_waits': int((r['as_it_is'] != r['waits']).sum()), 'as_it_is_not_lost': int((r['as_it_is'] != r['lost']).sum()),
             'lost_not_waits': int((r['lost'] != r['waits']).sum())}
    for form, v in r.items():
        f = v.view(np.float32).astype(np.float64)
        err = np.abs(f / want - 1)
        print(f'  {form:9} relative error against double precision: mean {err.mean():.3e}, largest {err.max():.3e}; sum of a row {f.reshape(5, 2, 4, 8).sum((1, 3)).mean():.8f}')
    d = np.abs(r['as_it_is'].astype(np.int64) - r['waits'].astype(np.int64))
    print(f'  as it is against waits: {count["as_it_is_not_waits"]} of {count["words"]} words differ, by up to {d.max()} in the last place')
    fail = [] if count['lost_not_waits'] else ['the test cannot tell: a lost write changes nothing']
    if count['as_it_is_not_waits']:
        fail.append('the library function gives another result without the wait')
    for f in fail:
        print('FAIL', f)
    print(f'softmax_k {"FAIL" if fail else "PASS"}: {count}, seed {a.seed}, {target}')
    evidence.write('library_softmax_k', target=target, seed=a.seed, counts=count, failures=fail, ids=['HAZ-010'],
                   compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', [obj])})
    shutil.rmtree(W)
    sys.exit(bool(fail))
