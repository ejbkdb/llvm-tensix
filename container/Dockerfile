# tt-llvm-dev: the one image every package agent uses. Built once by container/setup.sh.
# Base: tt-dev, the image recursive_tbd runs in. It supplies the reference compiler (SFPI 7.94.0), the tt-metal tree
# (/opt/venv/lib/python3.10/site-packages/ttnn), clang 20 and 23, lld 20, cmake and ninja.
ARG BASE
FROM ${BASE}

USER root

# ccache for LLVM builds; time for memory measurements; dejagnu runs GCC's own tests in V2.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ccache time jq dejagnu \
 && rm -rf /var/lib/apt/lists/*

# The host compiler for LLVM is clang 20 with lld 20, both from the base image.
RUN ln -sf /usr/bin/ld.lld-20 /usr/local/bin/ld.lld \
 && ln -sf /usr/bin/lld-20 /usr/local/bin/lld \
 && ld.lld --version

# The kernel library tests pin older Python packages than ttnn needs, so they get an environment of their own.
COPY llk-requirements.txt /opt/tt-llvm/llk-requirements.txt
RUN uv venv --python 3.10 /opt/llk-venv \
 && uv pip install --python /opt/llk-venv/bin/python --no-cache --index-strategy unsafe-best-match \
      -r /opt/tt-llvm/llk-requirements.txt \
 && chmod -R a+rX /opt/llk-venv /usr/local/share/uv

# The simulator. It looks for soc_descriptor.yaml next to itself.
ARG TTSIM_SHA256
COPY libttsim_bh.so /opt/ttsim/libttsim_bh.so
RUN echo "${TTSIM_SHA256}  /opt/ttsim/libttsim_bh.so" | sha256sum -c - \
 && cp /opt/venv/lib/python3.10/site-packages/ttnn/tt_metal/soc_descriptors/blackhole_140_arch.yaml \
       /opt/ttsim/soc_descriptor.yaml \
 && chmod -R a+rX /opt/ttsim

ENV TT_METAL_SIMULATOR=/opt/ttsim/libttsim_bh.so \
    TT_METAL_DISABLE_SFPLOADMACRO=1 \
    TT_METAL_SLOW_DISPATCH_MODE=1 \
    PYTHONDONTWRITEBYTECODE=1

ENTRYPOINT []
CMD ["bash"]
