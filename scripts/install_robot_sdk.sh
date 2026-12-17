#!/usr/bin/env bash
# Install the vendor SDK akai_fr_xmlrpc (pure Python, MIT-labelled, but distributed only
# through the paid course) into the chosen Python, from the local, git-ignored case package.
#
# Usage: scripts/install_robot_sdk.sh [case-package.zip | extracted-case-dir]
#   default: newest docs/hardware/akai_fr_course/sdk/*.zip
#   FR5_PYTHON selects the interpreter (default: python3).
# See docs/hardware/实机控制依赖与配置说明.md for where to obtain the package.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
SDK_DIR="${REPO_ROOT}/docs/hardware/akai_fr_course/sdk"
PYTHON_BIN="${FR5_PYTHON:-python3}"

src="${1:-}"
if [[ -z "${src}" ]]; then
  src="$(ls -t "${SDK_DIR}"/*.zip 2>/dev/null | head -1 || true)"
  [[ -n "${src}" ]] || { echo "No case package found in ${SDK_DIR}; pass the zip or extracted directory." >&2; exit 1; }
fi

if [[ -f "${src}" ]]; then
  # Python's zipfile decodes the GBK file names that unzip would mangle.
  case_dir="$("${PYTHON_BIN}" - "${src}" "${SDK_DIR}" <<'PY'
import sys, zipfile
from pathlib import Path
archive, dest = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
dest.mkdir(parents=True, exist_ok=True)
top = None
with zipfile.ZipFile(archive) as z:
    for info in z.infolist():
        name = info.filename if info.flag_bits & 0x800 else info.filename.encode("cp437").decode("gbk", "replace")
        out = (dest / name).resolve()
        if dest not in out.parents and out != dest:
            sys.exit(f"unsafe path in archive: {name}")
        top = top or name.split("/")[0]
        if name.endswith("/"):
            out.mkdir(parents=True, exist_ok=True)
        else:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(z.read(info))
print(dest / top)
PY
)"
else
  case_dir="${src}"
fi

pkg_dir="${case_dir}/akai_fr_xmlrpc"
[[ -f "${pkg_dir}/setup.py" ]] || { echo "setup.py not found under ${pkg_dir}" >&2; exit 1; }

echo "Installing akai_fr_xmlrpc from ${pkg_dir} into $("${PYTHON_BIN}" -c 'import sys; print(sys.executable)')"
"${PYTHON_BIN}" -m pip install --disable-pip-version-check -q "${pkg_dir}"

# Import from outside the repository so the src/sim stub cannot shadow the real package.
(cd / && "${PYTHON_BIN}" -c '
import akai_fr_xmlrpc
from akai_fr_xmlrpc import AkaiFrXmlRPC, AkaiFrStatus
from akai_fr_xmlrpc.fr_status import RobotStatusPkg
print("akai_fr_xmlrpc", akai_fr_xmlrpc.__version__, "OK:", akai_fr_xmlrpc.__file__)
')
