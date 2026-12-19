#!/usr/bin/env bash
# Install the vendor SDK akai_fr_xmlrpc (pure Python, MIT licence, needs numpy) into the
# chosen Python. The SDK is vendored in src/robot/vendor/akai_fr_xmlrpc, so normally this
# runs as part of the standard environment setup (src/sim/environment.yml or the pip
# requirements); use this script to (re)install it into an existing interpreter, e.g. after
# editing the vendored copy.
#
# Usage: scripts/install_robot_sdk.sh [sdk-project-dir | case-package.zip | extracted-case-dir]
#   default: src/robot/vendor/akai_fr_xmlrpc
#   FR5_PYTHON selects the interpreter (default: python3).
# See docs/hardware/实机控制依赖与配置说明.md.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON_BIN="${FR5_PYTHON:-python3}"

src="${1:-${REPO_ROOT}/src/robot/vendor/akai_fr_xmlrpc}"

if [[ -f "${src}" ]]; then
  # A case-package zip from the course: extract it next to the zip. Python's zipfile
  # decodes the GBK file names that unzip would mangle.
  case_dir="$("${PYTHON_BIN}" - "${src}" <<'PY'
import sys, zipfile
from pathlib import Path
archive = Path(sys.argv[1]).resolve()
dest = archive.parent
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
  pkg_dir="${case_dir}/akai_fr_xmlrpc"
elif [[ -f "${src}/setup.py" ]]; then
  pkg_dir="${src}"
else
  pkg_dir="${src}/akai_fr_xmlrpc"
fi
[[ -f "${pkg_dir}/setup.py" ]] || { echo "setup.py not found under ${pkg_dir}" >&2; exit 1; }

echo "Installing akai_fr_xmlrpc from ${pkg_dir} into $("${PYTHON_BIN}" -c 'import sys; print(sys.executable)')"
"${PYTHON_BIN}" -m pip install --disable-pip-version-check -q "${pkg_dir}"

# Import from outside the repository so the installed package, not a source checkout, is checked.
(cd / && "${PYTHON_BIN}" -c '
import akai_fr_xmlrpc
from akai_fr_xmlrpc import AkaiFrXmlRPC, AkaiFrStatus
from akai_fr_xmlrpc.fr_status import RobotStatusPkg
print("akai_fr_xmlrpc", akai_fr_xmlrpc.__version__, "OK:", akai_fr_xmlrpc.__file__)
')
