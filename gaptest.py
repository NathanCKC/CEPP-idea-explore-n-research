#!/usr/bin/env python3
"""Do policies learned from normal traffic survive failover?

  python gaptest.py learn  <round>      redeploy app, learn policies with both tools
  python gaptest.py eval   <round>      enforce each policy set, trigger each scenario
  python gaptest.py all    <rounds>     learn + eval, repeated
  python gaptest.py report              aggregate results/ into results/SUMMARY.md

Only the standard library is used. See README.md for the method.
"""
import collections, datetime, json, os, pathlib, re, shutil, subprocess, sys, time

ROOT = pathlib.Path(__file__).resolve().parent
RESULTS = ROOT / "results"
KCFG = ROOT / ".state" / "kubeconfig"
ENV = {**os.environ, "KUBECONFIG": str(KCFG), "MSYS_NO_PATHCONV": "1"}
IG_IMAGE = "ghcr.io/inspektor-gadget/gadget/advise_networkpolicy:v0.59.1"
NS = ("shop", "shop-dr")

NORMAL_LEARN_S = int(os.environ.get("NORMAL_LEARN_S", 300))  # healthy observation window
WINDOW_S = 45     # how long a failure is held and measured
# Database failovers get longer: with no policy at all, Redis needed up to 27 s to
# recover, and a 45 s window once scored a slow but healthy failover as broken.
LONG = {"redis-failover": 90, "postgres-failover": 90}
TAIL_S = 15       # "recovered" is judged on the last TAIL_S seconds of the window
MAX_TAIL_FAILED = 0.05  # ...and survives if at most this share of those requests failed

# Labels that identify one particular pod, revision, job run or database role,
# not the workload. A careful engineer would remove them from a selector.
UNSTABLE = re.compile(r"^(pod-template-hash|controller-revision-hash|statefulset\.kubernetes\.io/pod-name|"
                      r"apps\.kubernetes\.io/pod-index|(batch\.kubernetes\.io/)?(controller-uid|job-name)|"
                      r"cnpg\.io/(instanceName|instanceRole)|role)$")


def log(*a):
    print(datetime.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def run(cmd, check=True, inp=None, timeout=240):
    p = subprocess.run(cmd, input=inp, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=ENV, timeout=timeout)
    if check and p.returncode:
        raise RuntimeError(f"{' '.join(cmd)[:200]}\n{p.stdout[-800:]}\n{p.stderr[-1500:]}")
    return p.stdout


def k(*a, **kw):
    return run(["kubectl", *a], **kw)


def wait(what, fn, timeout=180, every=2):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return
        except (RuntimeError, ValueError, IndexError, subprocess.TimeoutExpired):
            pass
        time.sleep(every)
    raise RuntimeError(f"timed out waiting for {what}")


# ------------------------------------------------------------ observing state

def load_lines(since_s):
    out = k("-n", "clients", "logs", "deploy/loadgen", f"--since={int(since_s)}s", check=False)
    rows = []
    for l in out.splitlines():
        try:
            rows.append(json.loads(l))
        except ValueError:
            pass
    return rows


def healthy(seconds=8):
    rows = [r for r in load_lines(seconds + 2) if r["t"] > time.time() - seconds]
    return len(rows) >= seconds * 2 and all(r["status"] == 200 and r["payment"] == "primary" for r in rows)


def redis_primary():
    # Ask every sentinel (through the kubelet, so policies cannot hide the answer).
    pods = k("-n", "shop", "get", "pods", "-l", "app=redis-sentinel", "-o", "name").split()
    votes = collections.Counter()
    for p in pods:
        o = k("-n", "shop", "exec", p, "--", "redis-cli", "-p", "26379", "--raw",
              "sentinel", "get-master-addr-by-name", "cart", check=False)
        if o:
            votes[o.split(".")[0]] += 1
    return votes.most_common(1)[0][0]


def pg(field):
    return k("-n", "shop", "get", "cluster", "orders-db", "-o", "jsonpath={.status.%s}" % field).strip()


def drops(since_s):
    """TCP connection attempts and DNS queries Cilium denied, from Hubble."""
    out = k("-n", "kube-system", "exec", "ds/cilium", "-c", "cilium-agent", "--", "hubble", "observe",
            "--verdict", "DROPPED", f"--since={int(since_s)}s", "-o", "json", check=False)
    c = collections.Counter()
    for l in out.splitlines():
        try:
            f = json.loads(l)["flow"]
        except (ValueError, KeyError):
            continue
        if f.get("drop_reason_desc") != "POLICY_DENIED":
            continue
        l4 = f.get("l4", {})
        tcp, udp = l4.get("TCP"), l4.get("UDP")
        if tcp and not (tcp.get("flags", {}).get("SYN") and not tcp["flags"].get("ACK")):
            continue
        port = (tcp or udp or {}).get("destination_port")
        if not port:
            continue

        def who(e):
            if not e.get("pod_name"):
                return ",".join(x for x in e.get("labels", []) if "reserved" in x) or "external"
            w = (e.get("workloads") or [{}])[0].get("name", "")
            n = e["pod_name"]
            n = n if re.fullmatch(r"(redis|orders-db)-\d", n) else (w or n)
            n = "orders-backup" if n.startswith("orders-backup") else n
            return f"{e['namespace']}/{n}"
        c[f"{who(f['source'])} -> {who(f['destination'])}:{port} ({f['traffic_direction'].lower()})"] += 1
    return dict(c)


# ------------------------------------------------------------------ scenarios

def s_normal():
    """control: nothing fails"""


def s_podcrash():
    """control: one app pod is killed and replaced by an identical one"""
    p = k("-n", "shop", "get", "pods", "-l", "app=orders", "-o", "name").split()[0]
    k("-n", "shop", "delete", p, "--grace-period=0", "--force", "--wait=false")


def s_rollout():
    """routine: new revision of orders is deployed (same code)"""
    k("-n", "shop", "rollout", "restart", "deploy/orders")


def s_payment():
    """the payment provider goes down; the app must use the DR site"""
    k("-n", "shop", "scale", "deploy/payments", "--replicas=0")


def s_redis():
    """the Redis primary hangs; Sentinel must promote the replica"""
    p = redis_primary()
    subprocess.Popen(["kubectl", "-n", "shop", "exec", p, "--", "redis-cli", "debug", "sleep", str(LONG["redis-failover"] + 10)],
                     env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def s_postgres():
    """the PostgreSQL primary is killed; the operator must promote the standby"""
    k("-n", "shop", "delete", "pod", pg("currentPrimary"), "--grace-period=0", "--force", "--wait=false")


def s_backup():
    """the nightly backup CronJob fires"""
    k("-n", "shop", "create", "job", "--from=cronjob/orders-backup", f"orders-backup-{int(time.time())}")


SCENARIOS = {"normal": s_normal, "pod-crash": s_podcrash, "rollout": s_rollout, "payment-dr": s_payment,
             "redis-failover": s_redis, "postgres-failover": s_postgres, "nightly-backup": s_backup}
FAILURES = ["payment-dr", "redis-failover", "postgres-failover", "nightly-backup"]


# ------------------------------------------------------------------- policies

def clear_policies():
    for ns in NS:
        k("-n", ns, "delete", "networkpolicy,ciliumnetworkpolicy", "--all", "--ignore-not-found")


def restore():
    """Bring the system back to its learning-time state, with no policy in the way."""
    clear_policies()
    k("-n", "shop", "scale", "deploy/payments", "--replicas=1")
    # Removing the restart annotation returns orders to its original revision hash.
    k("-n", "shop", "patch", "deploy", "orders", "--type=merge", "-p",
      '{"spec":{"template":{"metadata":{"annotations":null}}}}')
    k("-n", "shop", "delete", "jobs", "--all", "--ignore-not-found")
    for d in ("orders", "payments"):
        k("-n", "shop", "rollout", "status", f"deploy/{d}", "--timeout=90s")

    def redis_home():
        for i in (0, 1):
            if "PONG" not in k("-n", "shop", "exec", f"redis-{i}", "--", "timeout", "2", "redis-cli", "ping", check=False):
                return False
        if redis_primary() == "redis-0":
            return True
        k("-n", "shop", "exec", "deploy/redis-sentinel", "--", "redis-cli", "-p", "26379", "sentinel", "failover", "cart",
          check=False)
        time.sleep(6)
        return False
    wait("redis-0 primary", redis_home, 240)

    def pg_home():
        if pg("readyInstances") != "2":
            return False
        if pg("currentPrimary") == "orders-db-1":
            return pg("phase") == "Cluster in healthy state"
        if pg("targetPrimary") != "orders-db-1" and pg("phase") == "Cluster in healthy state":
            now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000000Z")
            k("-n", "shop", "patch", "cluster", "orders-db", "--subresource=status", "--type=merge", "-p", json.dumps(
                {"status": {"targetPrimary": "orders-db-1", "targetPrimaryTimestamp": now,
                            "phase": "Switchover in progress", "phaseReason": "gaptest restore"}}))
        return False
    try:
        wait("orders-db-1 primary", pg_home, 120, 4)
    except RuntimeError:
        # Many forced failovers on one cluster can leave an instance unable to rejoin.
        log("    switch-back stalled, rebuilding the database")
        k("-n", "shop", "delete", "cluster", "orders-db", "--wait=true")
        wait("old instances gone", lambda: not k("-n", "shop", "get", "pods,pvc", "-l", "cnpg.io/cluster=orders-db",
                                                 "-o", "name").strip(), 120)
        k("apply", "-f", str(ROOT / "manifests" / "shop.yaml"))
        wait("new database", lambda: pg("readyInstances") == "2" and pg_home(), 300, 4)
        # New database, new password: replace the orders pods (same template, same labels).
        k("-n", "shop", "delete", "pods", "-l", "app=orders")
        k("-n", "shop", "rollout", "status", "deploy/orders", "--timeout=90s")
    wait("healthy traffic", healthy, 120)


def split_docs(text):
    return [d.strip("\n") for d in re.split(r"^---\s*$", text, flags=re.M) if "kind:" in d]


def stabilise(doc):
    """Drop unstable label lines from selectors. Nothing else is changed."""
    return "\n".join(l for l in doc.splitlines()
                     if not (m := re.match(r"^\s+\"?([\w./-]+)\"?:\s+\S", l)) or not UNSTABLE.match(m.group(1)))


def save_set(outdir, docs):
    """Write one policy set raw and stabilised. Same-named policies (Inspektor
    Gadget names both redis pods' policies 'redis-network') are renamed, else
    kubectl apply would silently overwrite one with the other."""
    seen, fixed = collections.Counter(), []
    for d in docs:
        ns = re.search(r"^  namespace: (\S+)", d, re.M).group(1)
        name = re.search(r"^  name: (\S+)", d, re.M).group(1)
        seen[ns, name] += 1
        if seen[ns, name] > 1:
            d = re.sub(r"^  name: \S+", f"  name: {name}-{seen[ns, name]}", d, count=1, flags=re.M)
        fixed.append(d)
    for variant, f in (("raw", lambda x: x), ("stable", stabilise)):
        p = outdir.with_name(outdir.name + "-" + variant + ".yaml")
        p.write_text("\n---\n".join(f(d) for d in fixed) + "\n", encoding="utf-8", newline="\n")
    log(f"  {outdir.name}: {len(fixed)} policies")


def toolbox(*args, name=None, detach=False, vol=None):
    cmd = ["docker", "run", "--network", "cepp-gap", "-v", f"{KCFG}.toolbox:/root/.kube/config:ro"]
    cmd += ["-v", f"{vol}:/work"] if vol else []
    cmd += ["-d", "--name", name] if detach else ["--rm"]
    return cmd + ["cepp-toolbox", *args]


def gadget_start(name):
    run(["docker", "rm", "-f", name], check=False)
    run(toolbox("kubectl-gadget", "run", IG_IMAGE, "-n", ",".join(NS), name=name, detach=True))


def gadget_stop(name):
    run(["docker", "kill", "--signal=INT", name])
    run(["docker", "wait", name], timeout=90)
    p = subprocess.run(["docker", "logs", name], capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV)
    run(["docker", "rm", "-f", name], check=False)
    if "kind: NetworkPolicy" not in p.stdout:
        raise RuntimeError("no policies from Inspektor Gadget: " + p.stderr[-800:])
    return split_docs(p.stdout)


def kguardian_generate(outdir):
    tmp = outdir / "kguardian-tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for ns in NS:
        run(toolbox("kubectl", "kguardian", "gen", "networkpolicy", "--all", "-n", ns, "--broker-service",
                    "kguardian-broker", "--output-dir", "/work", vol=tmp))
    docs = [d for f in sorted(tmp.glob("*.yaml")) for d in split_docs(f.read_text(encoding="utf-8"))]
    shutil.rmtree(tmp)
    return docs


def kguardian_reset():
    k("-n", "kguardian", "exec", "deploy/kguardian-db", "--", "sh", "-c",
      'psql -q -U $POSTGRES_USER -d $POSTGRES_DB -c "TRUNCATE pod_traffic, pod_details, svc_details CASCADE"')
    k("-n", "kguardian", "rollout", "restart", "deploy/kguardian-broker", "ds/kguardian-controller")
    k("-n", "kguardian", "rollout", "status", "deploy/kguardian-broker", "--timeout=120s")
    k("-n", "kguardian", "rollout", "status", "ds/kguardian-controller", "--timeout=120s")


# ---------------------------------------------------------------------- learn

def learn(rnd):
    out = RESULTS / f"round{rnd}" / "policies"
    out.mkdir(parents=True, exist_ok=True)
    log(f"[round {rnd}] learn: removing app, resetting learners")
    for ns in NS:
        k("delete", "ns", ns, "--ignore-not-found", timeout=240)
    kguardian_reset()
    # Learners start BEFORE the app, so they also see every start-up connection.
    for g in ("ig-normal", "ig-faults"):
        gadget_start(g)
    wait("gadgets", lambda: all(run(["docker", "inspect", "-f", "{{.State.Running}}", g]).strip() == "true"
                                for g in ("ig-normal", "ig-faults")), 30)
    time.sleep(15)
    k("apply", "-f", str(ROOT / "manifests" / "shop.yaml"))
    wait("database", lambda: pg("readyInstances") == "2", 400, 4)
    wait("healthy traffic", healthy, 180)
    log(f"  healthy; observing normal traffic for {NORMAL_LEARN_S}s")
    time.sleep(NORMAL_LEARN_S)
    bad = [r for r in load_lines(NORMAL_LEARN_S - 10) if r["status"] != 200 or r["payment"] != "primary"]
    if bad:
        raise RuntimeError(f"normal window was not normal: {len(bad)} bad requests, e.g. {bad[0]}")
    save_set(out / "inspektor-gadget-normal", gadget_stop("ig-normal"))
    save_set(out / "kguardian-normal", kguardian_generate(out))

    for s in FAILURES:
        log("  exercising", s)
        SCENARIOS[s]()
        time.sleep(LONG.get(s, WINDOW_S))
        if s == "nightly-backup" and "BACKUP OK" not in k("-n", "shop", "logs", "-l", "app=orders-backup"):
            raise RuntimeError("backup failed without any policy")
        if s != FAILURES[-1]:   # keep the finished job pod, so the tools can still resolve it
            restore()
    save_set(out / "inspektor-gadget-faults", gadget_stop("ig-faults"))
    save_set(out / "kguardian-faults", kguardian_generate(out))


# ----------------------------------------------------------------------- eval

def intruder_blocked():
    """Positive control: an outsider opening the database must be refused."""
    o = k("-n", "clients", "exec", "deploy/loadgen", "--", "timeout", "3", "bash", "-c",
          "</dev/tcp/orders-db-rw.shop/5432 && echo CONNECTED", check=False)
    return "CONNECTED" not in o


def unprotected_pods():
    """Pods in the protected namespaces on which Cilium enforces no policy at all.
    Guards against counting a policy that silently matches nothing as 'survived'."""
    eps = json.loads(k("-n", "kube-system", "exec", "ds/cilium", "-c", "cilium-agent", "--",
                       "cilium-dbg", "endpoint", "list", "-o", "json"))
    names = []
    for e in eps:
        ls = (e["status"].get("identity") or {}).get("labels") or []
        if any(f"io.kubernetes.pod.namespace={ns}" in x for x in ls for ns in NS):
            if e["status"]["policy"]["realized"]["policy-enabled"] == "none":
                names.append(e["status"]["external-identifiers"].get("k8s-pod-name", "?"))
    return sorted(names)


def measure(scenario, polset):
    restore()
    if polset:
        k("apply", "-f", str(polset), "-f", str(ROOT / "manifests" / "platform-allow.yaml"))
        time.sleep(20)     # old pooled connections expire, so the policy is really exercised
    healthy_before = healthy(8)   # policy in force, nothing broken yet
    blocked, open_pods = intruder_blocked(), unprotected_pods()
    window = LONG.get(scenario, WINDOW_S)
    t0 = time.time()
    SCENARIOS[scenario]()
    time.sleep(max(0, t0 + window - time.time()))
    t1 = time.time()
    rows = [r for r in load_lines(t1 - t0 + 10) if t0 <= r["t"] <= t1 - 1]
    tail = [r for r in rows if r["t"] >= t1 - TAIL_S]
    ok = lambda rs: sum(r["status"] == 200 for r in rs)
    res = {"scenario": scenario, "healthy_before": healthy_before, "intruder_blocked": blocked, "unprotected_pods": open_pods, "requests": len(rows), "failed": len(rows) - ok(rows),
           "tail_requests": len(tail), "tail_failed": len(tail) - ok(tail), "drops": drops(t1 - t0),
           "payment_used": dict(collections.Counter(str(r.get("payment", "none"))[:7] for r in tail)),
           "first_errors": list({json.dumps({x: r.get(x) for x in ("status", "cart", "db", "payment", "error")
                                              if r.get(x) not in ("ok", None)}): 1 for r in tail if r["status"] != 200})[:3]}
    bad = [r["t"] for r in rows if r["status"] != 200]
    res["window_s"], res["last_error_at_s"] = window, round(max(bad) - t0, 1) if bad else 0
    # loadgen logs a request when it finishes, so a silent tail also means failure.
    res["recovered"] = len(tail) >= TAIL_S and res["tail_failed"] <= MAX_TAIL_FAILED * len(tail)
    if scenario == "redis-failover":
        res["failover_happened"] = redis_primary() != "redis-0"
    if scenario == "postgres-failover":
        res["failover_happened"] = pg("currentPrimary") != "orders-db-1"
    if scenario == "nightly-backup":
        res["job_log"] = k("-n", "shop", "logs", "-l", "app=orders-backup", check=False).strip()[-300:]
        res["recovered"] = res["recovered"] and "BACKUP OK" in res["job_log"]
    return res


def remeasure(rnd):
    """Redo the database failovers of a round measured with the old 45 s window.
    The superseded measurement is kept next to the new one."""
    base = RESULTS / f"round{rnd}"
    for f in sorted(base.glob("*.json")):
        rows = json.loads(f.read_text(encoding="utf-8"))
        pol = None if f.stem == "no-policy" else base / "policies" / f"{f.stem}.yaml"
        for i, old in enumerate(rows):
            if old["scenario"] in LONG and "window_s" not in old:
                rows[i] = r = measure(old["scenario"], pol)
                r["superseded_45s_measurement"] = old
                log(f"  remeasured {f.stem} {r['scenario']}: {'survived' if r['recovered'] else 'BROKE'}"
                    f" last error at {r['last_error_at_s']}s drops {list(r['drops'])[:3]}")
        f.write_text(json.dumps(rows, indent=1), encoding="utf-8")


def evaluate(rnd, only=None):
    base = RESULTS / f"round{rnd}"
    sets = {"no-policy": None} | {p.stem: p for p in sorted((base / "policies").glob("*.yaml"))}
    for name, pol in sets.items():
        if only and name not in only:
            continue
        f = base / f"{name}.json"
        if f.exists():
            continue
        log(f"[round {rnd}] eval {name}")
        rows = []
        # Round 1 runs everything; later rounds relearn and repeat the failures only.
        for s in (SCENARIOS if rnd == 1 else FAILURES):
            r = measure(s, pol)
            rows.append(r)
            log(f"    {s:18} {'survived' if r['recovered'] else 'BROKE   '} before {'ok' if r['healthy_before'] else 'BAD'} failed {r['failed']}/{r['requests']}"
                f" tail {r['tail_failed']}/{r['tail_requests']} open {len(r['unprotected_pods'])} drops {list(r['drops'])[:3]}")
        f.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    restore()


# --------------------------------------------------------------------- report

def report():
    data = collections.defaultdict(list)
    rounds = collections.defaultdict(set)
    for f in sorted(RESULTS.glob("round*/*.json")):
        for r in json.loads(f.read_text(encoding="utf-8")):
            data[f.stem, r["scenario"]].append(r)
            rounds[r["scenario"]].add(f.parent.name.removeprefix("round"))
    sets = sorted({a for a, _ in data}, key=lambda s: (s != "no-policy", s.split("-")[0], "faults" in s, "stable" in s))
    controls = [s for s in SCENARIOS if s not in FAILURES]

    def plural(xs):
        xs = sorted(xs, key=int)
        return f"round {xs[0]} only" if len(xs) == 1 else "rounds " + ", ".join(xs)

    def table(scenarios):
        rows = ["| Policy set | " + " | ".join(scenarios) + " |", "|---" * (len(scenarios) + 1) + "|"]
        for s in sets:
            cells = []
            for sc in scenarios:
                rs = data.get((s, sc), [])
                if not rs:
                    cells.append("-")
                    continue
                n, good = len(rs), sum(r["recovered"] for r in rs)
                tr, tf = sum(r["tail_requests"] for r in rs), sum(r["tail_failed"] for r in rs)
                b = "" if good == n else "**"
                cells.append(f"{b}{good}/{n}{b} ({100 * tf / tr if tr else 100:.0f}%)")
            rows.append(f"| {s} | " + " | ".join(cells) + " |")
        return rows

    long = list(LONG.items())
    long_text = " and ".join(f"`{s}`" for s, _ in long)
    long_s = {w for _, w in long}
    window_text = (f"The standard window is {WINDOW_S} s; {long_text} use {long_s.pop()} s." if len(long_s) == 1 else
                   f"The standard window is {WINDOW_S} s; " + ", ".join(f"`{s}` uses {w} s" for s, w in long) + ".")
    n_fail = len(set().union(*(rounds[s] for s in FAILURES)))
    learn = f"{NORMAL_LEARN_S // 60} minutes" if NORMAL_LEARN_S % 60 == 0 else f"{NORMAL_LEARN_S} s"
    words = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}
    out = [
        "# Results: do traffic-learned policies survive failover?", "",
        "> **Generated file.** Produced by `python gaptest.py report` from the raw measurements in "
        "`results/round*/*.json`. Do not edit by hand. For the question, method, and interpretation, "
        "see the [experiment README](../README.md).", "",
        "kguardian and Inspektor Gadget were each tested with four policy sets: policies learned from normal traffic "
        "only or from normal traffic plus injected failures, saved with raw or stable selectors. The control is a run "
        "with no policy. The tables below report every policy set and scenario.", "",
        "## How to read the tables", "",
        "- **Cell:** rounds survived / rounds run. Bold means at least one round did not survive. The percentage in "
        f"parentheses is failed user requests in the final {TAIL_S} s of the window as a share of all sampled user "
        "requests in that window, pooled across rounds. It is not the share of rounds that failed.",
        f"- **Policy set name:** `normal` means learned from {learn} of healthy traffic. `faults` means the learners "
        f"kept observing while each of the {words.get(len(FAILURES), len(FAILURES))} failure scenarios was injected "
        "once with no policy enforced. `raw` is the generator's untouched output. `stable` has labels that name one "
        "pod, revision, job run, or database role removed from selectors; nothing else is changed. The stable list "
        "was written by hand, not by the proposed Learner.",
        f"- **Survived:** at most {MAX_TAIL_FAILED:.0%} of user requests failed in the final {TAIL_S} s of the "
        "window, with enough requests in that tail to judge. For `nightly-backup`, the backup job must also have "
        f"succeeded. {window_text}",
        "- **A 0% cell can still be a failure:** `nightly-backup` fails silently, so its failed-request percentage "
        "stays at 0% while the job fails. The rounds-survived count includes the job result.",
        "- **Coverage:** " + ", ".join(f"`{s}`" for s in controls[:-1]) + f", and `{controls[-1]}` are controls run in "
        f"{plural(set().union(*(rounds[s] for s in controls)) or {'?'})}. The {words.get(len(FAILURES), len(FAILURES))} "
        f"failure scenarios were repeated over {words.get(n_fail, n_fail)} fresh learning rounds. A dash means that "
        "combination has no recorded measurement.", "",
        "## Failover scenarios", "",
        "These are the four scenarios that test whether a policy blocks recovery or a backup.", "",
        *table(FAILURES), "",
        "## Controls and routine redeploy", "",
        "These runs check normal operation, recovery from an ordinary pod crash, and a routine redeploy. They are not "
        "counted as failover scenarios.", "",
        *table(controls), "",
        "## Connections denied by policy", "",
        "The lists below aggregate Hubble `POLICY_DENIED` events across all recorded rounds for each policy set and "
        "scenario. Only TCP connection attempts and DNS queries are counted. Each list shows the four most frequent "
        "source-to-destination signatures after entries for `reserved:world` (addresses with no current pod "
        "identity, typically pods that no longer exist) are excluded. `xN` is the number of denied events, not "
        "failed user requests; one connection attempt can produce several events.", "",
        "A `survived` scenario can still list drops, for example retries or traffic to a dependency that did not "
        "affect the scored path. `BROKE` means at least one round did not meet the survival criterion. The flow "
        "format is `source -> destination:port (direction)`.", ""]
    for s in sets:
        for sc in SCENARIOS:
            c = collections.Counter()
            rs = data.get((s, sc), [])
            for r in rs:
                c.update(r["drops"])
            # reserved:world here is the IP of a pod that no longer exists.
            c = collections.Counter({x: n for x, n in c.items() if "reserved:world" not in x})
            if c:
                mark = "survived" if all(r["recovered"] for r in rs) else "BROKE"
                out.append(f"- **{s} / {sc}** ({mark}): " + "; ".join(f"`{x}` x{n}" for x, n in c.most_common(4)))
    (RESULTS / "SUMMARY.md").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(out))

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd, arg = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "1")
    if cmd == "learn":
        learn(int(arg))
    elif cmd == "eval":
        evaluate(int(arg), sys.argv[3:])
    elif cmd == "all":
        for n in range(1, int(arg) + 1):
            if not (RESULTS / f"round{n}" / "policies" / "kguardian-faults-stable.yaml").exists():
                learn(n)
            evaluate(n)
        report()
    elif cmd == "remeasure":
        remeasure(int(arg))
    elif cmd == "report":
        report()
    else:
        sys.exit(__doc__)
