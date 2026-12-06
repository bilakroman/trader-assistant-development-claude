# shellcheck shell=bash
# The journal of named blocks of a run (docs/design-i6.md, TD-7; JOURNAL.md). Sourced by run-set.sh and run-sets.sh.
#
# One CSV file per run, columns time,run,set,block,event,result; time is UTC ISO 8601 with milliseconds. Rows:
#   begin    a block begins (result empty)              journal_begin BLOCK
#   end      a block ends: ok, failed or interrupted    journal_end BLOCK RESULT
#   check    the result of one check: pass, fail, skip  journal_check ID RESULT
#   snapshot block `host`: load1 and MemAvailable        journal_snapshot
# Blocks may nest. Every row is one `printf >>` (an append of one line, so a background job of the runner may write
# to the same file). The names of the blocks are fixed in journal-blocks.txt; an unknown name is written anyway with a
# warning on stderr. No function here stops or fails the run (NC-I6-02): an error is one line in the error log
# (journal_init ERRORS), the function returns 0 (journal_history alone returns 1 when nothing was copied).
#
# When the load collector (tools/load-monitor) writes no CSV, the boundaries of the blocks carry a snapshot of the
# host load; the journal never starts the collector.

JOURNAL_HEADER="time,run,set,block,event,result"
JOURNAL_BLOCKS_FILE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/journal-blocks.txt"
# A collector file modified within this many minutes counts as a running collector (-mmin of find: 60 s).
JOURNAL_COLLECTOR_FRESH_MIN=1
JOURNAL_SCENARIO_PREFIXES="config-change restart failure operation"
JOURNAL_FILE=""
JOURNAL_RUN=""
JOURNAL_SET=""
JOURNAL_ERRORS="/dev/null"

# journal_init FILE RUN SET ERRORS: the journal of this run; the header is written when the file is new or empty.
journal_init() {
  JOURNAL_FILE="${1:-}"
  JOURNAL_RUN="${2:-}"
  JOURNAL_SET="${3:-}"
  JOURNAL_ERRORS="${4:-/dev/null}"
  [[ -s "${JOURNAL_FILE}" ]] || journal_append_line "${JOURNAL_HEADER}"
  return 0
}

journal_error() {
  { printf '%s journal: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >>"${JOURNAL_ERRORS:-/dev/null}"; } 2>/dev/null
  return 0
}

journal_now() { date -u +%Y-%m-%dT%H:%M:%S.%3NZ; }

# A field of the CSV: no comma and no line break inside.
journal_field() {
  local value="${1:-}"
  value="${value//,/;}"
  value="${value//$'\n'/ }"
  printf '%s' "${value}"
}

journal_append_line() {
  if [[ -z "${JOURNAL_FILE:-}" ]]; then
    journal_error "no journal file (journal_init was not called): ${1:-}"
    return 0
  fi
  { printf '%s\n' "${1:-}" >>"${JOURNAL_FILE}"; } 2>/dev/null || journal_error "cannot write ${JOURNAL_FILE}: ${1:-}"
  return 0
}

# journal_row BLOCK EVENT RESULT
journal_row() {
  journal_append_line "$(journal_now),$(journal_field "${JOURNAL_RUN:-}"),$(journal_field "${JOURNAL_SET:-}"),$(journal_field "${1:-}"),$(journal_field "${2:-}"),$(journal_field "${3:-}")"
}

# journal_known BLOCK: exit 0 when the name is in journal-blocks.txt.
journal_known() {
  awk -v name="${1:-}" '$0 !~ /^#/ && $1 == name { found = 1 } END { exit found ? 0 : 1 }' "${JOURNAL_BLOCKS_FILE}" 2>/dev/null
}

journal_check_name() {
  if [[ ! -r "${JOURNAL_BLOCKS_FILE}" ]]; then
    journal_error "cannot read ${JOURNAL_BLOCKS_FILE}"
    return 0
  fi
  journal_known "${1:-}" || echo "journal: unknown block name '${1:-}' (not in journal-blocks.txt), written anyway" >&2
  return 0
}

journal_collector_running() {
  local fresh
  fresh="$(find "${LOAD_MONITOR_DIR:-${HOME:-/nonexistent}/.claude/dev-monitoring}" -maxdepth 1 -name 'load-*.csv' \
    -mmin "-${JOURNAL_COLLECTOR_FRESH_MIN}" -print -quit 2>/dev/null)"
  [[ -n "${fresh}" ]]
}

# journal_snapshot: a row `host,snapshot,load1=<x> mem_available_kib=<n>` from /proc/loadavg and /proc/meminfo.
journal_snapshot() {
  local load available
  read -r load _ </proc/loadavg 2>/dev/null || load=""
  available="$(awk '/^MemAvailable:/ { print $2 }' /proc/meminfo 2>/dev/null)"
  [[ -n "${load}" && -n "${available}" ]] || journal_error "cannot read /proc/loadavg or /proc/meminfo"
  journal_row host snapshot "load1=${load:-n/a} mem_available_kib=${available:-n/a}"
}

# At a boundary of a block: a snapshot only when no collector writes its CSV.
journal_boundary_snapshot() {
  journal_collector_running || journal_snapshot
  return 0
}

# journal_begin BLOCK
journal_begin() {
  journal_check_name "${1:-}"
  journal_row "${1:-}" begin ""
  journal_boundary_snapshot
}

# journal_end BLOCK RESULT (ok | failed | interrupted)
journal_end() {
  case "${2:-}" in
    ok | failed | interrupted) ;;
    *) journal_error "block ${1:-}: unexpected end result '${2:-}'" ;;
  esac
  journal_row "${1:-}" end "${2:-}"
  journal_boundary_snapshot
}

# journal_check ID RESULT (pass | fail | skip)
journal_check() {
  case "${2:-}" in
    pass | fail | skip) ;;
    *) journal_error "check ${1:-}: unexpected result '${2:-}'" ;;
  esac
  journal_row "${1:-}" check "${2:-}"
}

# The blocks of this run that have a begin and no end yet, innermost first (an end closes the latest open block of
# its name). Read from the file, so the blocks of a background job of the runner are seen too.
journal_open_blocks() {
  [[ -r "${JOURNAL_FILE:-}" ]] || return 0
  awk -F, -v run="${JOURNAL_RUN:-}" '
    NR > 1 && $2 == run && $5 == "begin" { open[++count] = $4 }
    NR > 1 && $2 == run && $5 == "end" {
      for (i = count; i > 0; i--) {
        if (open[i] == $4) { for (j = i; j < count; j++) open[j] = open[j + 1]; count--; break }
      }
    }
    END { for (i = count; i > 0; i--) print open[i] }' "${JOURNAL_FILE}" 2>/dev/null
  return 0
}

# journal_close_open RESULT: ends every open block, innermost first, with RESULT.
journal_close_open() {
  local block
  local -a blocks=()
  mapfile -t blocks < <(journal_open_blocks)
  for block in "${blocks[@]}"; do
    [[ -n "${block}" ]] && journal_end "${block}" "${1:-}"
  done
  return 0
}

# journal_operation_block OPERATION: the block of a bridge operation, `<class>:<operation>` as journal-blocks.txt
# classifies it; `operation:<operation>` when it is not classified (journal_begin then warns).
journal_operation_block() {
  local block="" prefix
  for prefix in ${JOURNAL_SCENARIO_PREFIXES}; do
    if journal_known "${prefix}:${1:-}"; then
      block="${prefix}:${1:-}"
      break
    fi
  done
  printf '%s\n' "${block:-operation:${1:-}}"
}

# journal_checks CHECKS: one check row per line of checks.txt (acceptance/setresults.py: `PASS  <id>  <test>  (<s> s)`);
# the block of the row is the test (its name carries the check id).
journal_checks() {
  local outcome check_id test _rest
  [[ -f "${1:-}" ]] || return 0
  while read -r outcome check_id test _rest; do
    [[ -n "${test:-}" ]] || continue
    case "${outcome}" in
      PASS) journal_check "${test}" pass ;;
      FAIL) journal_check "${test}" fail ;;
      SKIP) journal_check "${test}" skip ;;
      *) journal_error "unexpected line in ${1}: ${outcome} ${check_id} ${test}" ;;
    esac
  done <"${1}" 2>/dev/null
  return 0
}

# journal_durations OUT LOG...: the "slowest durations" section of each pytest log (`--durations=0`) as lines
# `<seconds> <phase> <test id>` in OUT (created, possibly empty).
journal_durations() {
  local out="${1:-}"
  shift
  { : >"${out}"; } 2>/dev/null || { journal_error "cannot write ${out}"; return 0; }
  local log
  for log in "$@"; do
    [[ -f "${log}" ]] || continue
    awk '
      /=+ slowest durations =+/ { inside = 1; next }
      inside && /^=+ / { inside = 0 }
      inside && $1 ~ /^[0-9.]+s$/ && NF >= 3 { sub(/s$/, "", $1); print $1, $2, $3 }' "${log}" >>"${out}" 2>/dev/null ||
      journal_error "cannot read the durations of ${log}"
  done
  return 0
}

# journal_history DIR FILE...: copies the files into DIR, which must not exist yet (an existing run directory is never
# overwritten). Returns 1 when nothing was copied (the error is in the error log); never removes anything.
journal_history() {
  local directory="${1:-}" file copied=0
  shift
  if ! { mkdir -p "$(dirname "${directory}")" && mkdir "${directory}"; } 2>/dev/null; then
    journal_error "history directory ${directory} exists or cannot be created; nothing copied"
    return 1
  fi
  for file in "$@"; do
    if [[ -f "${file}" ]] && cp "${file}" "${directory}/" 2>/dev/null; then
      copied=$((copied + 1))
    else
      journal_error "cannot copy ${file} to ${directory}"
    fi
  done
  ((copied > 0))
}
