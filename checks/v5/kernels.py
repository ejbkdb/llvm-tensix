"""Rebuild a cached tt-metal kernel exactly as tt-metal's jit_build/build.cpp did.

`corpus/<model>.jsonl` holds what the cache itself does not store (see recover.py). Everything else is read from
the cache folder and from the model's own tt-metal tree.
"""
import hashlib, json, os, re, shutil, subprocess

SFPI = 'runtime/sfpi'
PROCS = ('brisc', 'ncrisc', 'trisc0', 'trisc1', 'trisc2')
HERE = os.path.dirname(os.path.abspath(__file__))

STD = ['-std=c++17', '-ftt-nttp', '-ftt-constinit', '-ftt-consteval', '-ftt-no-dyninit', '-flto=auto', '-ffast-math',
       '-fno-exceptions', '-fno-rtti', '-fno-use-cxa-atexit', '-g']
WARN = ['-Wall', '-Werror', '-Wno-error=deprecated-declarations', '-Wno-error=multistatement-macros',
        '-Wno-error=parentheses', '-Wno-error=unused-but-set-variable', '-Wno-unused-variable', '-Wno-unused-function']
# The p150. The caches hold builds from two setups that differ in the number of L1 banks: 130, or 110 (field `l1`).
DEVICE = {'NUM_DRAM_BANKS': 8, 'LOG_BASE_2_OF_NUM_DRAM_BANKS': 3, 'IS_NOT_POW2_NUM_L1_BANKS': 1,
          'PCIE_NOC_X': 19, 'PCIE_NOC_Y': 24}
DISPATCH_MESSAGE_ADDR = 4290184248
COMMON_INC = ['', 'ttnn', 'ttnn/cpp', 'tt_metal', 'tt_metal/hw/inc', 'tt_metal/tt-llk/common', 'tt_metal/hostdevcommon/api',
              'tt_metal/api/']
BH = 'tt_metal/hw/inc/internal/tt-1xx/blackhole'
BH_INC = ['tt_metal/hw/ckernels/blackhole/metal/common', 'tt_metal/hw/ckernels/blackhole/metal/llk_io',
          'tt_metal/hw/inc/internal/tt-1xx', BH, f'{BH}/blackhole_defines', f'{BH}/noc',
          'tt_metal/tt-llk/tt_llk_blackhole/common/inc', 'tt_metal/tt-llk/tt_llk_blackhole/llk_lib']
LLK_INC = ['tt_metal/hw/ckernels/blackhole/metal/llk_api', 'tt_metal/hw/ckernels/blackhole/metal/llk_api/llk_sfpu']


class Program:
    def __init__(self, model, rec, cache, root):
        self.model, self.rec, self.root = model, rec, root
        self.k, self.h, self.p = rec['k'], rec['h'], rec['p']
        self.src = f'{cache}/{self.k}/{self.h}'
        self.cached = f'{self.src}/{self.p}/{self.p}.elf'
        self.compute = self.p.startswith('trisc')
        self.obj = 'trisck.o' if self.compute else f'{self.p}k.o'
        self.tag = f'{model}/{self.k}/{self.h}/{self.p}'

    def setup(self, out):
        """Lay out the generated sources as tt-metal does. Returns the folder to build in."""
        gen = f'{out}/{self.model}/{self.k}/{self.h}'
        d = f'{gen}/{self.p}'
        os.makedirs(d, exist_ok=True)
        for f in os.listdir(self.src):
            if os.path.isfile(f'{self.src}/{f}') and not os.path.exists(f'{gen}/{f}'):
                text = open(f'{self.src}/{f}').read().replace('/opt/tt-metal/', self.root + '/')
                tmp = f'{gen}/{f}.{self.p}.tmp'
                open(tmp, 'w').write(text)
                os.replace(tmp, f'{gen}/{f}')
        return d

    def kernel_source(self):
        for f in ('kernel_includes.hpp', 'chlkc_unpack.cpp'):
            p = f'{self.src}/{f}'
            if os.path.exists(p):
                m = re.findall(r'^#include "(/opt/tt-metal/[^"]+\.cpp)"', open(p).read(), re.M)
                m += re.findall(r'^# *(?:line )?1 "(/opt/tt-metal/[^"]+)"', open(p).read(), re.M)
                if m:
                    return m[-1].replace('/opt/tt-metal/', self.root + '/')
        return None

    def named(self):
        p = f'{self.src}/named_args_generated.h'
        if 'named_args_map' not in self.rec or not os.path.exists(p):
            return []
        return re.findall(r'static constexpr uint32_t (\w+) = (\d+);', open(p).read())

    def compile_args(self):
        r, R = self.rec, self.root
        inc = ['-I.', '-I..'] + [f'-I{R}/{i}' for i in COMMON_INC]
        if self.compute:
            inc.append(f'-I{R}/{SFPI}/include')
        inc += [f'-I{R}/{i}' for i in BH_INC + (LLK_INC if self.compute else []) + ['tt_metal/hw/firmware/src/tt-1xx']]
        d = [f'-D{k}={v}' for k, v in sorted({**DEVICE, 'NUM_L1_BANKS': r.get('l1', 130)}.items())] + ['-DTENSIX_FIRMWARE', '-DLOCAL_MEM_EN=0']
        d.append(f'-DPROCESSOR_INDEX={PROCS.index(self.p)}')
        if self.compute:
            i = int(self.p[-1])
            d += ['-DUCK_CHLKC_' + ('UNPACK', 'MATH', 'PACK')[i], f'-DCOMPILE_FOR_TRISC={i}']
        else:
            d.append(f'-DCOMPILE_FOR_{self.p.upper()}')
        d += ['-DPROGRAMMABLE_CORE_TYPE=0', '-DARCH_BLACKHOLE', f'-DDISPATCH_MESSAGE_ADDR={DISPATCH_MESSAGE_ADDR}',
              '-DKERNEL_BUILD']
        if not self.compute:
            d += [f'-D{k}={v}' if v != '' else f'-D{k}=' for k, v in sorted(r.get('defs', {}).items())]
            d += [f'-DNOC_INDEX={r["noc_index"]}', f'-DNOC_MODE={r["noc_mode"]}']
        d.append(f'-DFULL_KERNEL_NAME="{self.k}/{self.h}/"')
        if r['ct']:
            d.append('-DKERNEL_COMPILE_TIME_ARGS=' + ','.join(map(str, r['ct'])))
        named = self.named()
        if named:
            d.append('-DKERNEL_COMPILE_TIME_ARG_MAP=' + ''.join('{"%s",%s},' % kv for kv in named))
        src = self.kernel_source()
        if src:
            inc.append('-I' + os.path.dirname(src))
        return ['-O' + r['O'], *STD, '-MMD', *WARN, *self.arch(), *inc, *d, '-c', '-o', self.obj,
                f'{R}/tt_metal/hw/firmware/src/tt-1xx/' + ('trisck.cc' if self.compute else f'{self.p}k.cc'),
                '-MF', self.obj[:-1] + 'd']

    def arch(self):
        return ['-mcpu=tt-bh-tensix'] if self.compute else ['-mcpu=tt-bh', '-fno-tree-loop-distribute-patterns']

    def link_args(self, fw):
        R = self.root
        lib = f'{R}/runtime/hw/lib/blackhole'
        return ['-O' + self.rec['O'], f'-Wl,--just-symbols={fw}/{self.p}/{self.p}_weakened.elf', *STD,
                '-Wl,-z,max-page-size=16', '-Wl,-z,common-page-size=16', '-nostartfiles', *self.arch(),
                '-Wno-stringop-overflow', f'-T{R}/runtime/hw/toolchain/blackhole/kernel_{self.p}.ld', '-Wl,--emit-relocs',
                *([f'{lib}/noc.o'] if self.p == 'brisc' else []), f'{lib}/substitutes.o', self.obj, '-o', f'{self.p}.elf']


def load(model, cache, root):
    with open(f'{HERE}/corpus/{model}.jsonl') as f:
        return [Program(model, json.loads(l), cache, root) for l in f]


def sections(objcopy, elf, names=('.text', '.data')):
    """The bytes the chip gets: what the loader copies out of the ELF."""
    out = {}
    for n in names:
        t = f'{elf}{n}.{os.getpid()}'
        r = subprocess.run([objcopy, '-O', 'binary', f'--only-section={n}', elf, t], capture_output=True)
        out[n] = open(t, 'rb').read() if r.returncode == 0 and os.path.exists(t) else None
        if os.path.exists(t):
            os.unlink(t)
    return out
