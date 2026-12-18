#!/usr/bin/env bash
# Rebuild the bundled Chrono 8 Python runtime (src/sim/vendor/chrono8) so that one copy loads on
# old and new Linux x86_64 hosts: conda-forge GCC 10 against the glibc 2.17 sysroot, Chrono's
# SIMD detection off (it would compile with -march=native), core module only. The script checks
# the symbol versions and instruction set of the result and installs it into the vendor
# directory; commit the three changed files and update the hashes in the vendor README.
#
# Usage: scripts/build_chrono8_runtime.sh CHRONO_SRC [WORK_DIR]
#   CHRONO_SRC  Project Chrono source checked out at tag 8.0.0
#   WORK_DIR    build and staging directory (default /tmp/chrono8_portable)
#   CHRONO8_ENV conda environment with the toolchain (default chrono8-build; created if missing)
# Needs conda on PATH. See src/sim/vendor/chrono8/README.md.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VENDOR="${REPO_ROOT}/src/sim/vendor/chrono8"
SRC="$(cd "${1:?usage: $0 CHRONO_SRC [WORK_DIR]}" && pwd)"
WORK="${2:-/tmp/chrono8_portable}"
ENV_NAME="${CHRONO8_ENV:-chrono8-build}"
# Ubuntu 20.04 (sjtu01) has glibc 2.31 and GLIBCXX_3.4.28; stay at or below both.
MAX_GLIBC=2.17
MAX_GLIBCXX=3.4.28

set +u  # conda's activation scripts read unset variables
source "$(conda info --base)/etc/profile.d/conda.sh"
if ! conda env list | awk '{print $1}' | grep -qx "${ENV_NAME}"; then
  # CMake 4 rejects Chrono 8's policy settings; SWIG 4.5 does not compile Chrono 8.
  conda create -y -n "${ENV_NAME}" -c conda-forge --override-channels python=3.12 \
    "gcc_linux-64=10.4" "gxx_linux-64=10.4" "sysroot_linux-64=2.17" "cmake=3.28" ninja \
    "swig=4.1.1" "eigen=3.4.0" patchelf
fi
conda activate "${ENV_NAME}"
set -u

version="$(git -C "${SRC}" describe --tags 2>/dev/null || echo unknown)"
[[ "${version}" == "8.0.0" ]] || echo "warning: ${SRC} is at ${version}, not Chrono 8.0.0" >&2

cmake -S "${SRC}" -B "${WORK}/build" -G Ninja -Wno-dev \
  -DCMAKE_BUILD_TYPE=Release -DUSE_SIMD=OFF -DENABLE_OPENMP=OFF -DENABLE_MODULE_PYTHON=ON \
  -DBUILD_DEMOS=OFF -DBUILD_TESTING=OFF -DBUILD_BENCHMARKING=OFF \
  -DEIGEN3_INCLUDE_DIR="${CONDA_PREFIX}/include/eigen3" \
  -DPYTHON_EXECUTABLE="${CONDA_PREFIX}/bin/python" -DSWIG_EXECUTABLE="${CONDA_PREFIX}/bin/swig" \
  -DCMAKE_DISABLE_FIND_PACKAGE_CUDA=ON -DCMAKE_DISABLE_FIND_PACKAGE_MPI=ON
ninja -C "${WORK}/build" _core

stage="${WORK}/stage"
rm -rf "${stage}"
mkdir -p "${stage}/lib" "${stage}/pychrono"
cp "${WORK}/build/bin/_core.so" "${stage}/"
cp "${WORK}/build/lib/libChronoEngine.so" "${stage}/lib/"
cp "${WORK}/build/bin/pychrono/core.py" "${stage}/pychrono/"
# Resolve Python symbols from the running interpreter, find libChronoEngine.so next to
# _core.so, and drop the build machine's library paths.
patchelf --remove-needed libpython3.12.so.1.0 "${stage}/_core.so"
patchelf --set-rpath '$ORIGIN/lib' "${stage}/_core.so"
patchelf --remove-rpath "${stage}/lib/libChronoEngine.so"
strip --strip-unneeded "${stage}/_core.so" "${stage}/lib/libChronoEngine.so"

highest() {  # highest symbol version with prefix $1 that library $2 needs
  objdump -T "$2" | grep -o "$1[0-9.]*" | sed "s/^$1//" | sort -V | tail -1
}
for library in "${stage}/_core.so" "${stage}/lib/libChronoEngine.so"; do
  glibc="$(highest GLIBC_ "${library}")"
  glibcxx="$(highest GLIBCXX_ "${library}")"
  wide="$(objdump -d "${library}" | grep -cE '%[yz]mm' || true)"
  echo "$(basename "${library}"): GLIBC_${glibc}, GLIBCXX_${glibcxx}, AVX register uses ${wide}"
  [[ "$(printf '%s\n' "${glibc}" "${MAX_GLIBC}" | sort -V | tail -1)" == "${MAX_GLIBC}" ]] \
    || { echo "error: needs GLIBC_${glibc} > ${MAX_GLIBC}" >&2; exit 1; }
  [[ "$(printf '%s\n' "${glibcxx}" "${MAX_GLIBCXX}" | sort -V | tail -1)" == "${MAX_GLIBCXX}" ]] \
    || { echo "error: needs GLIBCXX_${glibcxx} > ${MAX_GLIBCXX}" >&2; exit 1; }
  [[ "${wide}" == 0 ]] || { echo "error: uses AVX registers" >&2; exit 1; }
done

install -m 644 "${stage}/_core.so" "${VENDOR}/_core.so"
install -m 644 "${stage}/lib/libChronoEngine.so" "${VENDOR}/lib/libChronoEngine.so"
install -m 644 "${stage}/pychrono/core.py" "${VENDOR}/pychrono/core.py"
sha256sum "${VENDOR}/_core.so" "${VENDOR}/lib/libChronoEngine.so"
