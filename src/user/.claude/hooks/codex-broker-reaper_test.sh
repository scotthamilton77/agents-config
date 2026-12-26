#!/usr/bin/env bash
# Tests for codex-broker-reaper.py.
#
# The fixtures are real processes: the hook classifies by command line and by
# live socket state, so nothing short of an actual listening process exercises
# it honestly. The stub is therefore named after what it stands in for — the
# hook looks for `app-server-broker.mjs serve`, so the fixture's command line
# has to be exactly that shape.
#
# Every run is scoped to its own temp directory: CODEX_BROKER_REAPER_SCOPE keeps
# the sweep to this run's own fixtures, and the hook's state roots are all
# redirected beneath that directory, so neither a real session's broker nor a
# real session's record can reach a test. The age gate is lowered so a freshly
# spawned fixture is judged rather than deferred.
set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
HOOK="$SCRIPT_DIR/codex-broker-reaper.py"
PASS=0; FAIL=0

assert_contains() { case "$3" in *"$2"*) PASS=$((PASS+1));; *) FAIL=$((FAIL+1)); echo "FAIL: $1"; echo "  expected to contain: $2"; echo "  got: $3";; esac; }
assert_missing()  { case "$3" in *"$2"*) FAIL=$((FAIL+1)); echo "FAIL: $1"; echo "  expected NOT to contain: $2"; echo "  got: $3";; *) PASS=$((PASS+1));; esac; }
assert_rc()       { if [ "$2" -eq "$3" ]; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); echo "FAIL: $1 (expected rc=$2, got $3)"; fi; }
assert_alive()    { if kill -0 "$2" 2>/dev/null; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); echo "FAIL: $1 (pid $2 died)"; fi; }
assert_dead()     { if wait_until "! kill -0 $2 2>/dev/null"; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); echo "FAIL: $1 (pid $2 still alive)"; fi; }

# Poll a condition for up to ~5s. A bare spin loop is not a wait: it retries
# faster than a process can bind a socket or exit, and reports a false verdict.
wait_until() { local n=0; while [ $n -lt 100 ]; do if eval "$1"; then return 0; fi; sleep 0.05; n=$((n+1)); done; return 1; }

WORK="$(mktemp -d)"

# Every stub this suite starts is recorded here and its process group signalled
# on the way out. The stubs are deliberately given sessions of their own, so
# they are in no group this script could sweep wholesale — a suite for a leak
# reaper that leaked its own fixtures would be a poor advertisement.
STARTED="$WORK/started.pids"; : > "$STARTED"
cleanup() {
  while read -r pid; do kill -TERM -- "-$pid" 2>/dev/null; done < "$STARTED"
  command rm -rf "$WORK"
}
trap cleanup EXIT

export CODEX_BROKER_REAPER_SCOPE="$WORK"
export CODEX_BROKER_REAPER_MIN_AGE_SECONDS=0
export CLAUDE_PLUGIN_DATA="$WORK/plugin-data"
STATE="$CLAUDE_PLUGIN_DATA/state"; mkdir -p "$STATE"

# CLAUDE_PLUGIN_DATA is one of three state roots the hook reads. The other two —
# `~/.claude/plugins/data/*/state` and `$TMPDIR/codex-companion` — are
# machine-wide, and between them hold a record for every broker any session or
# plugin test on the machine has ever started. A fixture that draws a pid one of
# those records names is judged reachable and is not reaped, so under the real
# HOME and TMPDIR this suite's verdict turns on the machine's history and on
# where the pid counter has wrapped to rather than on the hook's behaviour.
# Handing the hook a home and a temp directory of this run's own leaves the
# records the suite itself writes as the only ones it can see.
HOOK_HOME="$WORK/home"; HOOK_TMPDIR="$WORK/tmp"; mkdir -p "$HOOK_HOME" "$HOOK_TMPDIR"

# Stands in for the plugin's broker: binds the endpoint socket, writes its pid
# file, then idles. Its filename is load-bearing — see the header.
STUB="$WORK/app-server-broker.mjs"
cat > "$STUB" <<'PY'
import os, socket, sys, threading, time
argv = sys.argv[1:]
def value_of(flag): return argv[argv.index(flag) + 1]
path = value_of("--endpoint").removeprefix("unix:")
open(value_of("--pid-file"), "w").write(str(os.getpid()))
server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
server.bind(path); server.listen(8)

# Accept and hold, as the real broker does. An unaccepted connection sits in the
# backlog and the server holds no descriptor for it, so a stub that only listens
# would look idle to the hook however many clients were waiting.
accepted = []
def serve():
    while True:
        try: accepted.append(server.accept()[0])
        except OSError: return
threading.Thread(target=serve, daemon=True).start()

sys.stdout.write("ready\n"); sys.stdout.flush()
time.sleep(120)
PY

# Each stub leads its own process group, exactly as the plugin's detached
# broker does — the hook declines to signal anything that does not.
start_stub() { # $1 = name, $2 and $3 = names of vars to receive the pid and socket, $4 = --cwd
  local dir="$WORK/$1"; mkdir -p "$dir"
  local sock="$dir/broker.sock"
  setsid python3 "$STUB" serve --endpoint "unix:$sock" --cwd "${4:-$dir}" --pid-file "$dir/broker.pid" \
    > "$dir/out" 2>&1 &
  wait_until "[ -S '$sock' ]" || echo "stub $1 never bound its socket" >&2
  # The stub's own pid file, not $!. Where setsid is emulated, the job pid is the
  # wrapper's and the process that survives the exec is a different one — the
  # pid the hook will see, and the only one worth tracking or asserting on.
  #
  # A stub that never wrote that file has no pid, and everything downstream takes
  # whatever this reports for a process identity: a fabricated `0` reaches the
  # cleanup trap as process group 0, which is this script's own — signalling the
  # gate run rather than a fixture. There is no verdict to salvage once a fixture
  # is missing, so the run says which one and stops instead of inventing a pid.
  local pid; pid="$(cat "$dir/broker.pid" 2>/dev/null)"
  case "$pid" in
    '' | *[!0-9]* | 0)
      echo "FATAL: stub $1 reported no usable pid (got '$pid'); output in $dir/out" >&2
      exit 1
      ;;
  esac
  echo "$pid" >> "$STARTED"
  printf -v "$2" '%s' "$pid"
  printf -v "$3" '%s' "$sock"
}

record_at() { # $1 = workspace directory, $2 = pid, $3 = sockpath
  mkdir -p "$1"
  printf '{"endpoint":"unix:%s","pid":%s}\n' "$3" "$2" > "$1/broker.json"
}

# The common case: a record under the root CLAUDE_PLUGIN_DATA names. The hook
# reads two others, reached by globbing the home plugin directory and by joining
# TMPDIR; those are addressed with record_at directly, below.
record_broker() { record_at "$STATE/$1" "$2" "$3"; } # $1 = state slug, $2 = pid, $3 = sockpath

run_hook() { OUT="$(printf '{}' | HOME="$HOOK_HOME" TMPDIR="$HOOK_TMPDIR" python3 "$HOOK" "$@" 2>&1)"; RC=$?; }

# --- setsid must be available, or the fixtures are not group leaders ---------
if ! command -v setsid >/dev/null 2>&1; then
  # macOS has no setsid(1); python can do the same thing.
  setsid() { python3 -c 'import os,sys; os.setsid(); os.execvp(sys.argv[1], sys.argv[1:])' "$@"; }
fi

# --- an unreferenced broker with no client is terminated ---------------------
start_stub orphan ORPHAN_PID ORPHAN_SOCK
run_hook --verbose
assert_rc      "hook always exits 0"                       0 "$RC"
assert_contains "unreferenced idle broker is reaped"       "REAP $ORPHAN_PID" "$OUT"
assert_contains "and says why"                             "no client connected" "$OUT"
assert_dead    "unreferenced idle broker is gone"          "$ORPHAN_PID"

# --- a broker named by a session record is left alone ------------------------
start_stub recorded KEPT_PID KEPT_SOCK
record_broker recorded-workspace "$KEPT_PID" "$KEPT_SOCK"
run_hook --verbose
assert_contains "recorded broker is kept"                  "keep $KEPT_PID" "$OUT"
assert_contains "and says why"                             "named by a session record" "$OUT"
assert_missing  "recorded broker is never reaped"          "REAP $KEPT_PID" "$OUT"
assert_alive    "recorded broker survives"                 "$KEPT_PID"

# --- a pid-only match from a stale record is not protection ------------------
# macOS pids wrap at ~99,999. A record whose process died long ago can still
# name the pid a live, unrelated broker now holds by coincidence. Simulated
# here without waiting on the OS to actually recycle anything: a record naming
# this broker's pid but a DIFFERENT (nonexistent) endpoint stands in for "a
# dead process's record, which pointed at its own now-gone socket" — the pid
# collides, nothing else does. Bare pid matching would spare this broker
# forever; corroborating against the endpoint must not.
start_stub recycled RECYCLED_PID RECYCLED_SOCK
record_broker recycled-workspace "$RECYCLED_PID" "$WORK/stale-dead-brokers-own.sock"
run_hook --verbose
assert_contains "pid-recycled orphan is reaped despite the stale record" \
  "REAP $RECYCLED_PID" "$OUT"
assert_dead     "and is gone"                              "$RECYCLED_PID"

# --- the other two state roots confer the same protection --------------------
# Redirecting HOME and TMPDIR into this run costs the coverage those two roots
# would otherwise get from the machine's own records, and a root the hook skips
# is a root whose glob and path joining nothing checks. Each therefore gets a
# record of its own here: a root that is merely reachable proves nothing about
# the scan that reads it. The plugin directory name is arbitrary on purpose —
# the hook reaches this root by globbing `*` between `data` and `state`.
start_stub homerec HOMEREC_PID HOMEREC_SOCK
record_at "$HOOK_HOME/.claude/plugins/data/installed-plugin/state/homerec-workspace" \
  "$HOMEREC_PID" "$HOMEREC_SOCK"
run_hook --verbose
assert_contains "a record under the home plugin root protects its broker" \
  "keep $HOMEREC_PID: named by a session record" "$OUT"
assert_alive    "and that broker survives"                 "$HOMEREC_PID"

start_stub tmprec TMPREC_PID TMPREC_SOCK
record_at "$HOOK_TMPDIR/codex-companion/tmprec-workspace" "$TMPREC_PID" "$TMPREC_SOCK"
run_hook --verbose
assert_contains "a record under the temp companion root protects its broker" \
  "keep $TMPREC_PID: named by a session record" "$OUT"
assert_alive    "and that broker survives"                 "$TMPREC_PID"

# --- an unreferenced broker with a live client is left alone -----------------
# This is the race loser: absent from every record, yet serving a real task.
start_stub busy BUSY_PID BUSY_SOCK
python3 -c 'import socket,sys,time
c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); c.connect(sys.argv[1])
sys.stdout.write("connected\n"); sys.stdout.flush(); time.sleep(60)' "$BUSY_SOCK" > "$WORK/client-out" &
CLIENT_PID=$!
wait_until "grep -q connected '$WORK/client-out' 2>/dev/null" || echo "client never connected" >&2
run_hook --verbose
assert_contains "in-use orphan is kept"                    "keep $BUSY_PID" "$OUT"
assert_contains "and counts the client"                    "1 client(s) connected" "$OUT"
assert_alive    "in-use orphan survives"                   "$BUSY_PID"
kill "$CLIENT_PID" 2>/dev/null

# --- a record that will not parse confers no protection ----------------------
# Deliberate, not incidental: the plugin reads these the same way and treats a
# parse failure as no session, so it will never reuse the broker such a record
# names. The age gate, not this lookup, is what protects a record mid-write.
start_stub corrupt CORRUPT_PID CORRUPT_SOCK
mkdir -p "$STATE/corrupt-workspace"
printf '{"endpoint":"unix:%s","pid":' "$CORRUPT_SOCK" > "$STATE/corrupt-workspace/broker.json"
run_hook --verbose
assert_contains "broker behind a truncated record is reaped"  "REAP $CORRUPT_PID" "$OUT"
assert_dead     "and is gone"                                 "$CORRUPT_PID"

# A record that parses but names no pid is likewise no protection.
start_stub nopid NOPID_PID NOPID_SOCK
mkdir -p "$STATE/nopid-workspace"
printf '{"endpoint":"unix:%s"}\n' "$NOPID_SOCK" > "$STATE/nopid-workspace/broker.json"
run_hook --verbose
assert_contains "broker behind a pid-less record is reaped"   "REAP $NOPID_PID" "$OUT"
assert_dead     "and is gone"                                 "$NOPID_PID"

# --- a broker younger than the age gate is deferred --------------------------
start_stub young YOUNG_PID YOUNG_SOCK
CODEX_BROKER_REAPER_MIN_AGE_SECONDS=3600 run_hook --verbose
assert_contains "young broker is deferred"                 "too young to judge" "$OUT"
assert_alive    "young broker survives"                    "$YOUNG_PID"

# --- an unreferenced broker whose socket is gone is terminated ---------------
rm -f "$YOUNG_SOCK"
run_hook --verbose
assert_contains "socket-less orphan is reaped"             "socket removed" "$OUT"
assert_dead     "socket-less orphan is gone"               "$YOUNG_PID"

# --- dry run decides but does not act ----------------------------------------
start_stub dryrun DRY_PID DRY_SOCK
run_hook --dry-run --verbose
assert_contains "dry run reports the verdict"              "would terminate" "$OUT"
assert_alive    "dry run leaves the process running"       "$DRY_PID"

# --- an old record does not protect an idle broker in a temp directory ------
# The age gate for recorded brokers is lowered only for these cases.
start_stub scratch SCRATCH_PID SCRATCH_SOCK
record_broker scratch-workspace "$SCRATCH_PID" "$SCRATCH_SOCK"
start_stub project PROJECT_PID PROJECT_SOCK /usr
record_broker project-workspace "$PROJECT_PID" "$PROJECT_SOCK"
start_stub inuse INUSE_PID INUSE_SOCK
record_broker inuse-workspace "$INUSE_PID" "$INUSE_SOCK"
python3 -c 'import socket,sys,time
c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); c.connect(sys.argv[1])
sys.stdout.write("connected\n"); sys.stdout.flush(); time.sleep(60)' "$INUSE_SOCK" > "$WORK/inuse-out" &
INUSE_CLIENT=$!
wait_until "grep -q connected '$WORK/inuse-out' 2>/dev/null" || echo "client never connected" >&2
CODEX_BROKER_REAPER_IDLE_AGE_SECONDS=0 run_hook --verbose
assert_contains "idle recorded temp-dir broker is reaped" \
  "REAP $SCRATCH_PID: idle in a temporary directory" "$OUT"
assert_dead     "and is gone"                              "$SCRATCH_PID"
assert_contains "recorded broker outside temp is kept" \
  "keep $PROJECT_PID: named by a session record" "$OUT"
assert_alive    "and survives"                             "$PROJECT_PID"
assert_contains "recorded temp-dir broker in use is kept" \
  "keep $INUSE_PID: 1 client(s) connected" "$OUT"
assert_alive    "and survives"                             "$INUSE_PID"
kill "$INUSE_CLIENT" 2>/dev/null

# --- a removed socket file does not hide a recorded broker's client ----------
start_stub unlinked UNLINKED_PID UNLINKED_SOCK
record_broker unlinked-workspace "$UNLINKED_PID" "$UNLINKED_SOCK"
python3 -c 'import socket,sys,time
c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); c.connect(sys.argv[1])
sys.stdout.write("connected\n"); sys.stdout.flush(); time.sleep(60)' "$UNLINKED_SOCK" > "$WORK/unlinked-out" &
UNLINKED_CLIENT=$!
wait_until "grep -q connected '$WORK/unlinked-out' 2>/dev/null" || echo "client never connected" >&2
rm -f "$UNLINKED_SOCK"
CODEX_BROKER_REAPER_IDLE_AGE_SECONDS=0 run_hook --verbose
assert_contains "recorded broker with no socket file keeps its client" \
  "keep $UNLINKED_PID: 1 client(s) connected" "$OUT"
assert_alive    "and survives"                             "$UNLINKED_PID"
kill "$UNLINKED_CLIENT" 2>/dev/null
wait "$UNLINKED_CLIENT" 2>/dev/null

start_stub bare BARE_PID BARE_SOCK
record_broker bare-workspace "$BARE_PID" "$BARE_SOCK"
rm -f "$BARE_SOCK"
CODEX_BROKER_REAPER_IDLE_AGE_SECONDS=0 run_hook --verbose
assert_contains "idle recorded broker with no socket file is reaped" "REAP $BARE_PID" "$OUT"
assert_dead     "and is gone"                              "$BARE_PID"

# --- /var/tmp counts as temporary --------------------------------------------
start_stub vartmp VARTMP_PID VARTMP_SOCK /var/tmp
record_broker vartmp-workspace "$VARTMP_PID" "$VARTMP_SOCK"
CODEX_BROKER_REAPER_IDLE_AGE_SECONDS=0 run_hook --verbose
assert_contains "recorded broker under /var/tmp is reaped" "REAP $VARTMP_PID" "$OUT"

# --- TMPDIR names a temporary directory, and an empty one names nothing -------
# /usr stands in for a directory no fixed root covers.
start_stub customtmp CUSTOM_PID CUSTOM_SOCK /usr/share
record_broker customtmp-workspace "$CUSTOM_PID" "$CUSTOM_SOCK"
EMPTY="$(cd /usr && printf '{}' | HOME="$HOOK_HOME" TMPDIR='' CODEX_BROKER_REAPER_IDLE_AGE_SECONDS=0 \
  python3 "$HOOK" --dry-run --verbose 2>&1)"
assert_contains "an empty TMPDIR does not make the current directory temporary" \
  "keep $CUSTOM_PID: named by a session record" "$EMPTY"
CUSTOM="$(printf '{}' | HOME="$HOOK_HOME" TMPDIR=/usr CODEX_BROKER_REAPER_IDLE_AGE_SECONDS=0 \
  python3 "$HOOK" --dry-run --verbose 2>&1)"
assert_contains "a broker under a custom TMPDIR is reaped" "REAP $CUSTOM_PID" "$CUSTOM"

# --- the default idle age is six hours, inclusive ----------------------------
# A process cannot be aged in a test, so the verdict is asked directly.
BOUNDARY="$(python3 - "$HOOK" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("reaper", sys.argv[1])
reaper = importlib.util.module_from_spec(spec); spec.loader.exec_module(reaper)
reaper.is_group_leader = lambda pid: True
reaper.socket_holders = lambda pid, path: 1
for cwd in ("/var/folders/x", "/usr/a --b"):
    print(cwd, reaper.in_temp_dir(f"x --cwd {cwd} --pid-file p"))
import os
os.environ["TMPDIR"] = "/usr/a"
print("outside", reaper.in_temp_dir("x --cwd /usr/a --b --pid-file p"))
os.environ["TMPDIR"] = "/tmp"
for age in (21599, 21600):
    broker = {"pid": 2, "age": age, "socket": "/", "cmdline": "x --cwd /tmp/w --pid-file p"}
    print(age, reaper.should_reap(broker, {2: {"/"}})[0])
PY
)"
assert_contains "under six hours is kept"                  "21599 False" "$BOUNDARY"
assert_contains "six hours is reaped"                      "21600 True" "$BOUNDARY"
assert_contains "/var/folders is temporary"                "/var/folders/x True" "$BOUNDARY"
assert_contains "a path holding ' --' is read whole"       "outside False" "$BOUNDARY"

# --- silence when there is nothing to do -------------------------------------
record_broker dryrun-workspace "$DRY_PID" "$DRY_SOCK"
run_hook
assert_rc       "quiet run exits 0"                        0 "$RC"
assert_contains "quiet run says nothing"                   "" "$OUT"
if [ -n "$OUT" ]; then FAIL=$((FAIL+1)); echo "FAIL: hook spoke when it had nothing to report: $OUT"; else PASS=$((PASS+1)); fi

echo "----"
echo "PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ]
