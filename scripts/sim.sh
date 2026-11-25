#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# sv_studio simulation helper - accepts the same VCS-style command shape as a
# commercial flow, so switching tools needs no script rewrite.
#
#   ./scripts/sim.sh clean    remove generated artefacts
#   ./scripts/sim.sh build    compile a snapshot, do not run
#   ./scripts/sim.sh simple   compile and run (default)
#   ./scripts/sim.sh dump     compile, run with UCLI dump, open DVE-style GUI
#   ./scripts/sim.sh gui      compile and run with -gui=dve
#
# Override PYTHON, TOP, FILELIST, OUTPUT, LOG, VCD, VPD, UCLI_SCRIPT,
# TIMESCALE, DEFINES or INCDIRS through the environment. Extra arguments after
# the mode are passed to the generated simulator (for example `+NAME=17`).
# ---------------------------------------------------------------------------
set -euo pipefail

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  PYTHON="python"
fi

TOP="${TOP:-adder_tb}"
FILELIST="${FILELIST:-examples/adder.f}"
OUTPUT="${OUTPUT:-simv}"
LOG="${LOG:-sim.log}"
VCD="${VCD:-waves.vcd}"
VPD="${VPD:-waves.vpd}"
UCLI_SCRIPT="${UCLI_SCRIPT:-scripts/dump.tcl}"
HTML="${HTML:-waves.html}"
TIMESCALE="${TIMESCALE:-1ns/1ps}"
DEFINES="${DEFINES:-+define+RTL_SIM +define+DELAY=0.0 +define+MPS_ONLY}"
INCDIRS="${INCDIRS:-+incdir+examples}"

# ---------------------------------------------------------------------------
# Required function: clean generated files from compilation and runtime.
# ---------------------------------------------------------------------------
cleaning_func() {
  rm -rf ./simv ./simv.cmd ./simv.svstudio.json
  rm -rf ./ucli.key ./.restartSimSession.tcl.old
  rm -rf ./csrc/ ./simv.daidir/ ./simv.vdb/ ./inter.vpd ./DVEfiles/
  rm -rf ./work/ ./transcript ./vsim.wlf ./jgproject
  rm -rf ./.synopsys_dve_rebuild.tcl
  rm -rf ./sim.log ./core.*
  rm -rf ./waves.vcd ./waves.vpd ./waves.html
  rm -rf ./wavedump.vcd ./wavedump.vpd ./wavedump.html
  rm -rf ./examples/adder.vcd ./examples/adder_gui.html
  rm -rf ./build/ ./dist/ ./sv_studio.egg-info/
  echo "!! Files and directories created during compilation and runtime cleaned !!"
}

# ---------------------------------------------------------------------------
# Main code
# ---------------------------------------------------------------------------
compile_func() {
  local -a define_args=()
  local -a incdir_args=()
  read -r -a define_args <<< "$DEFINES"
  read -r -a incdir_args <<< "$INCDIRS"

  "$PYTHON" -m svstudio vcs \
    -sverilog \
    -full64 \
    -debug_all \
    -f "$FILELIST" \
    -s "$TOP" \
    -o "$OUTPUT" \
    -l "$LOG" \
    -timescale="$TIMESCALE" \
    "${incdir_args[@]}" \
    "${define_args[@]}" \
    +vcs+lic+wait \
    --stats \
    --assert-exit
}

run_func() {
  "$PYTHON" "$OUTPUT" "$@"
}

dve_func() {
  "$PYTHON" -m svstudio dve -vpd "$VPD"
}

mode="${1:-simple}"
shift || true

case "$mode" in
  clean)
    cleaning_func
    ;;
  build)
    cleaning_func
    compile_func
    ;;
  dump)
    cleaning_func
    compile_func
    run_func -ucli -i "$UCLI_SCRIPT"
    dve_func
    ;;
  gui)
    cleaning_func
    compile_func
    run_func -gui=dve
    ;;
  simple | run | "")
    cleaning_func
    compile_func
    run_func "$@"
    ;;
  *)
    echo "usage: $0 {clean|build|simple|dump|gui} [runtime args...]" >&2
    exit 2
    ;;
esac
