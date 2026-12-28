import os,subprocess,sys,json,collections
from concurrent.futures import ThreadPoolExecutor
R='/opt/tt-metal'; H=R+'/tt_metal'
inc=['','ttnn','ttnn/cpp','tt_metal','tt_metal/hw/inc','tt_metal/hostdevcommon/api','tt_metal/api',
'tt_metal/hw/ckernels/blackhole/metal/common','tt_metal/hw/ckernels/blackhole/metal/llk_io','tt_metal/hw/inc/internal/tt-1xx','tt_metal/hw/inc/internal/tt-1xx/blackhole','tt_metal/hw/inc/internal/tt-1xx/blackhole/blackhole_defines','tt_metal/hw/inc/internal/tt-1xx/blackhole/noc','tt_metal/tt-llk/common','tt_metal/tt-llk/tt_llk_blackhole/common/inc','tt_metal/tt-llk/tt_llk_blackhole/llk_lib','tt_metal/tt-llk/tt_llk_blackhole/llk_lib/hal','tt_metal/hw/ckernels/blackhole/metal/llk_api','tt_metal/hw/ckernels/blackhole/metal/llk_api/llk_sfpu','tt_metal/hw/firmware/src/tt-1xx','runtime/hw/inc/blackhole']
I=sum([['-I',os.path.join(R,i)] for i in inc],[])
args=','.join(['1']*256)
COMMON=['-DARCH_BLACKHOLE','-DTENSIX_FIRMWARE','-DLOCAL_MEM_EN=0','-DKERNEL_BUILD','-DNUM_DRAM_BANKS=8','-DNUM_L1_BANKS=130','-DLOG_BASE_2_OF_NUM_DRAM_BANKS=3','-DLOG_BASE_2_OF_NUM_L1_BANKS=7','-DIS_NOT_POW2_NUM_L1_BANKS=1','-DDISPATCH_MESSAGE_ADDR=0xffb70438','-DPCIE_NOC_X=19','-DPCIE_NOC_Y=24','-DPROGRAMMABLE_CORE_TYPE=0','-DDYNAMIC_NOC_X=0','-DNOC_INDEX=0','-DNOC_MODE=0','-DKERNEL_COMPILE_TIME_ARGS='+args]
P={'brisc':(['-DCOMPILE_FOR_BRISC','-DPROCESSOR_INDEX=0'],'brisck.cc'),'ncrisc':(['-DCOMPILE_FOR_NCRISC','-DPROCESSOR_INDEX=1'],'ncrisck.cc')}
for i,n in enumerate(['UNPACK','MATH','PACK']): P[f'trisc{i}']=([f'-DCOMPILE_FOR_TRISC={i}',f'-DUCK_CHLKC_{n}',f'-DPROCESSOR_INDEX={i+2}'],'trisck.cc')
GCC=['/opt/tt-metal/runtime/sfpi/compiler/bin/riscv-tt-elf-g++','-std=c++17','-ftt-nttp','-ftt-constinit','-ftt-consteval','-O2','-ffast-math','-fno-exceptions','-fno-rtti','-w']
LIB=subprocess.run(GCC[:1]+['-mcpu=tt-bh','-E','-x','c++','/dev/null','-v'],capture_output=True,text=True).stderr
sysinc=[l.strip() for l in LIB.split('#include <...>')[1].split('End of search')[0].splitlines()[1:] if l.strip()]
CL=['clang++-23','--target=riscv32-unknown-elf','-march=rv32im_zmmul_zaamo_zba_zbb','-mabi=ilp32','-std=c++20','-O2','-ffast-math','-fno-exceptions','-fno-rtti','-w','-nostdinc++','-ferror-limit=0','-Wno-error=missing-template-arg-list-after-template-kw','-Wno-missing-template-arg-list-after-template-kw','-U__UINT32_TYPE__','-D__UINT32_TYPE__=long unsigned int','-U__INT32_TYPE__','-D__INT32_TYPE__=long int']+sum([['-isystem',s] for s in sysinc],[])
C=sys.argv[1]; N=int(sys.argv[2]) if len(sys.argv)>2 else 1
jobs=[]
for k in sorted(os.listdir(C)):
    seen=collections.Counter()
    for h in sorted(os.listdir(f'{C}/{k}')):
        d=f'{C}/{k}/{h}'
        for p in P:
            if os.path.isdir(f'{d}/{p}') and seen[p]<N: seen[p]+=1; jobs.append((k,h,p))
def one(j):
    k,h,p=j; d=f'{C}/{k}/{h}'; df,src=P[p]; tag=f'{k}.{h[:6]}.{p}'
    base=df+COMMON+['-I',d,'-I','/opt/tt-metal/runtime/sfpi/include']+I+['-c',f'{H}/hw/firmware/src/tt-1xx/{src}']
    g=subprocess.run(GCC+['-mcpu='+('tt-bh-tensix' if 'trisc' in p else 'tt-bh')]+base+['-o',f'/out/{tag}.gcc.o'],capture_output=True,text=True,cwd=d)
    c=subprocess.run(CL+base+['-o',f'/out/{tag}.clang.o'],capture_output=True,text=True,cwd=d)
    return dict(k=k,p=p,tag=tag,g=g.returncode,c=c.returncode,ge=[l for l in g.stderr.splitlines() if 'error' in l][:4],ce=[l for l in c.stderr.splitlines() if 'error:' in l][:400])
with ThreadPoolExecutor(64) as ex: r=list(ex.map(one,jobs))
json.dump(r,open('/out/r.json','w'))
for p in P:
    x=[a for a in r if a['p']==p]; ok=[a for a in x if a['g']==0]
    print(p,'jobs',len(x),'gcc ok',len(ok),'clang ok of those',sum(a['c']==0 for a in ok))
import re
def norm(l): return re.sub(r"'[^']*'","'…'",l.split('error:')[1]).strip()[:110]
print('GCC errs',collections.Counter(norm(l) for a in r for l in a['ge'][:1] if 'error:' in l).most_common(8))
print('CLANG errs (gcc ok)');
for m,n in collections.Counter(m for a in r if a['g']==0 for m in {norm(l) for l in a['ce']}).most_common(20): print(n,m)
