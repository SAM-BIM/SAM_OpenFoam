#!/bin/bash
# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
# Mesh, bend, solve and check fitting cases (all cases given run at the same time).
#   bash run_fitting_cfd.sh <case>:<cores>[:<iterations>] ...     e.g. round_c:4 rect_c:4
# Cases: expansion round_c round_f rect_c rect_f round_c2 rect_c2. Needs Docker and a Python with numpy (PYTHON=...).
set -e
export MSYS_NO_PATHCONV=1   # Git Bash on Windows: keep container paths as written
HERE="$(cd "$(dirname "$0")" && pwd)"; TOOL="$HERE/fitting_cfd.py"; PY="${PYTHON:-python}"
IMG="${SAMFOAM_IMAGE:-opencfd/openfoam-run:2606}"; RUNS="$(cd "$HERE/../.." && pwd)/runs/fitting_feasibility"
command -v cygpath >/dev/null && { RUNS="$(cygpath -m "$RUNS")"; TOOL="$(cygpath -m "$TOOL")"; }
names=(); for a in "$@"; do names+=("${a%%:*}"); done
[ ${#names[@]} -gt 0 ] || { sed -n 4,7p "$0"; exit 2; }
"$PY" -B "$TOOL" write "$@"
of() { docker run --rm -v "$RUNS:/w" -w /w --shm-size=2g -e HOME=/tmp -e OMPI_ALLOW_RUN_AS_ROOT=1 \
  -e OMPI_ALLOW_RUN_AS_ROOT_CONFIRM=1 --entrypoint /bin/bash "$IMG" \
  -c "source ${SAMFOAM_BASHRC:-/usr/lib/openfoam/openfoam2606/etc/bashrc}; $1"; }
of "for c in ${names[*]}; do (cd \$c && rm -rf [1-9]* processor[0-9]* postProcessing && blockMesh > log.blockMesh 2>&1 || echo blockMesh FAILED \$c) & done; wait"
for n in "${names[@]}"; do "$PY" -B "$TOOL" bend "$n" & done; wait
of "for c in ${names[*]}; do (cd \$c && bash solve.sh || echo solve FAILED \$c) & done; wait"
for n in "${names[@]}"; do "$PY" -B "$TOOL" check "$n" & done; wait
