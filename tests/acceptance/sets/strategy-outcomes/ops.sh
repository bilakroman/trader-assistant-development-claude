# Host operations the checks of this set may request through the bridge (tests/acceptance/acceptance/bridge.py).
# Sourced by run-set.sh; `set_compose` is the Compose command line of the set's project.
declare -A SET_OPS=(
  [stop-outcomes-worker]="set_compose stop strategy-outcomes-worker"
  [start-outcomes-worker]="set_compose up -d --no-deps --wait strategy-outcomes-worker"
)
