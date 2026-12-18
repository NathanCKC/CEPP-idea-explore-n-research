# Do policies learned from normal traffic survive failover?

A test of the claim behind the project (Phase 4 / Gate B of the development plan), using
the real tools on a real cluster.

## Result

**The gap is real, but it is two problems, and injecting failures only solves one of them.**

Rounds survived out of rounds run. Every round learned its policies again from a fresh deployment.

| Policy learned from | Selectors | payment-dr | redis-failover | postgres-failover | nightly-backup |
|---|---|---|---|---|---|
| *no policy (control)* | | 3/3 | 3/3 | 3/3 | 3/3 |
| normal traffic | raw | **0/3** | **0/3** | **0/3** | **0/3** |
| normal traffic | stable | **0/3** | 3/3 | 3/3 | **0/3** |
| normal + injected failures | raw | 3/3 | 3/3 | **0/3** | **0/3** |
| normal + injected failures | stable | 3/3 | 3/3 | 3/3 | 3/3 |

kguardian and Inspektor Gadget gave the same result in every cell, so they share rows here.
Per-tool numbers are in [results/SUMMARY.md](results/SUMMARY.md).

1. **Today's output breaks every failover we tried.** The failover itself worked: Sentinel and
   the PostgreSQL operator promoted the standby every time. The policy then denied the app's
   connection to the new primary, and about 99% of requests failed until the failure ended.
   Without a policy the database failovers recovered in 4 to 5 s (Redis took about 26 s in
   earlier runs), and the payment fallback caused almost no errors.
2. **Cause A, path never seen** (payment-dr, nightly-backup). Cleaning up labels does not help.
   The traffic has to be observed, which is what fault injection provides.
3. **Cause B, identity too specific** (redis, postgres). The rule names one pod or role, such as
   `pod-name: redis-0` or `instanceRole: primary`. Removing those labels fixes it with **no
   fault injection at all**.
4. **Injection alone is not enough.** After watching the backup run, both tools wrote a rule for
   that one job's `controller-uid`, so the next night's backup is still denied. After watching the
   PostgreSQL failover, the rule still named the new primary with its old `replica` role.
5. **The backup fails silently.** No user request fails. Only the job does.

In the failure scenarios the app was healthy under the policy just before the failure in all 90
runs where this was recorded, and an outsider was refused access to the database in every run
with a policy. So the policies were in force, and correct for normal traffic.

### Other findings

- **kguardian's raw policies also break a routine redeploy** (1 round): they pin `pod-template-hash`,
  which changes with every new revision. Inspektor Gadget removes that label and was fine.
- **Stock Cilium ignores many of these labels.** With Cilium's default settings, kguardian's standard
  policies applied without error but were enforced on only 2 of 13 pods, leaving the rest open
  ([evidence](results/side-stock-cilium-labels/endpoint-enforcement.txt)). Inspektor Gadget's
  raw policy, which pins `redis-0`, broke the app with nothing failing. The main results
  therefore use a Cilium configured to honour all labels.
- **kguardian missed a flow that exists in normal operation** (the database operator polling port 8000).
  That blocked the promotion itself in round 1. It is a capture gap, not a failover path, so the
  main results supply that rule for free.
- **PostgreSQL recovery was slower under every policy**, 18 to 21 s against about 4 s without, even
  when it survived. We did not find out why.

### Measurement changes made along the way

The database failovers were first measured with a 45 s window. One slow recovery with zero denied
connections (Inspektor Gadget, faults, stable, Redis) was scored as broken, so the window was raised
to 90 s for every set, and round 1 was measured again. Operator access on port 8000 was added to the
free rules at the same time. The old measurements are kept in `results/round1/*.json` as
`superseded_45s_measurement`.

## What this means for the project

- The motivation holds (Gate B): both baselines block failover paths, and users see errors.
- The pitch needs a second half. "Inject failures while learning" must come with "generalise
  the identity that was seen", or the learned rule will not match next time.
- A reviewer will ask about cause B: it needs no injection, only better selectors. The research
  value of injection is in cause A, so the benchmark should contain plenty of those paths.
- Correct the AutoArmor argument (see below), and compare against a source-analysis approach if possible.

## The system under test

```
clients/loadgen ─> frontend ─> orders ─┬─> redis-0 (primary)      ┄┄ failover ┄┄> redis-1        via Sentinel
                                       ├─> orders-db-1 (primary)  ┄┄ failover ┄┄> orders-db-2    via CloudNativePG
                                       └─> payments               ┄┄ fallback ┄┄> shop-dr/payments-dr
CronJob orders-backup (03:00) ─> orders-db, backup-store (S3)
```

Dotted paths carry no application traffic while everything is healthy. The failover
mechanisms are the real ones (Redis Sentinel, the CloudNativePG operator, a CronJob); only
the small `orders` app in [app/main.go](app/main.go) is ours. It knows nothing about policies.

| Scenario | What is done | What must happen |
|---|---|---|
| normal | nothing (control) | no errors |
| pod-crash | kill one `orders` pod (control) | an identical pod replaces it |
| rollout | redeploy `orders` (routine, not a failure) | new pods take over |
| payment-dr | scale `payments` to 0 | app uses `payments-dr` in another namespace |
| redis-failover | hang the Redis primary | Sentinel promotes redis-1, app follows |
| postgres-failover | kill the PostgreSQL primary | operator promotes orders-db-2, app follows |
| nightly-backup | run the CronJob | dump reaches the object store |

## Method

1. Start both learners, **then** deploy the app, so they also see every start-up connection.
2. Learn from 5 minutes of healthy traffic. Generate policies: the **normal** sets.
3. Keep learning while each of the four failure scenarios is injected once, with no policy
   enforced. Generate again: the **faults** sets.
4. Each set is also saved with unstable labels removed from its selectors (**stable**;
   `raw` is the tool's untouched output). Unstable means a label that names one pod,
   revision, job run or database role: `pod-template-hash`, `statefulset.kubernetes.io/pod-name`,
   `job-name`, `cnpg.io/instanceRole` and similar. The full list is `UNSTABLE` in [gaptest.py](gaptest.py).
5. For every set and scenario: restore the system, enforce the set, confirm the app is
   healthy, trigger the scenario, and record user-visible errors and Hubble's denied connections.

"Survived" means at most 5% failed requests in the last 15 s of the window (45 s; 90 s for
the two database failovers), and for the backup, that the job succeeded.

This gives a 2x2 per tool, which separates two causes that look the same from outside:

| | raw | stable |
|---|---|---|
| **normal** | what the tools give you today | path never seen |
| **faults** | is injecting failures enough? | the project's idea |

### Choices made in the tools' favour

- They see all start-up traffic, and the load is steady and simple.
- Two CloudNativePG infrastructure rules are given to every set for free
  ([platform-allow.yaml](manifests/platform-allow.yaml)), because their absence breaks
  PostgreSQL for reasons unrelated to failover.
- Inspektor Gadget gives both Redis pods' policies the same name, so `kubectl apply` would
  silently overwrite one. The harness renames the duplicate.
- Cilium is configured to honour all pod labels (see "Stock Cilium" below).

## What this does not show

- **AutoArmor was not run.** We found no public release of it. It also does not fit the claim
  as written: it reads source code instead of watching traffic, and its paper reports finding
  100% of the TCP requests in its test apps. It would probably find the `payments-dr` fallback, which
  is in our source. It should not see paths that are not in application code (Redis and
  PostgreSQL replication, the operator). That is reasoning from the paper, not a measurement.
- The rollout, pod-crash and normal columns were run in one round only.
- One small app, one node, one CNI, two tools. The size of the effect in real systems is unknown.
- Failures were chosen by us, so the pass/fail counts are not a probability of an outage.
- Observing for longer would eventually catch the nightly backup. It would not catch a
  failover unless one happened.
- The stable label list was written by hand, by someone who knew the app.
- The novelty check was a few web searches, not a literature review.

## Files

| Path | What |
|---|---|
| [gaptest.py](gaptest.py) | The harness: learn, enforce, inject, measure, report |
| [results/SUMMARY.md](results/SUMMARY.md) | Full result table and denied connections |
| `results/round*/policies/` | Every generated policy set, raw and stable |
| `results/round*/*.json` | Raw measurements per policy set |
| `results/side-stock-cilium-labels/` | Evidence for the stock Cilium finding |
| [manifests/shop.yaml](manifests/shop.yaml) | The system under test |

## Rebuild

Needs Docker Desktop, minikube, kubectl, Python 3.9+ and about 7 GB of RAM. Nothing else is
installed on the host: both policy generators run in a container. Commands are for PowerShell.

```powershell
$env:KUBECONFIG = "$PWD\.state\kubeconfig"
minikube start -p cepp-gap --driver=docker --container-runtime=containerd --kubernetes-version=v1.35.0 --cni="$PWD\manifests\vendor\cilium.yaml" --cpus=6 --memory=7000 --extra-config=kubeadm.skip-phases=addon/kube-proxy
docker build -t shop:gap app
docker build -t cepp-toolbox toolbox
minikube -p cepp-gap image load shop:gap
kubectl create ns kguardian
kubectl apply --server-side -n kguardian -f manifests/vendor/kguardian.yaml
kubectl apply --server-side -f manifests/vendor/cnpg.yaml
(kubectl config view --flatten --minify) -replace 'server: .*', 'server: https://192.168.49.2:8443' | Out-File -Encoding ascii .state\kubeconfig.toolbox
docker run --rm --network cepp-gap -v "$PWD\.state\kubeconfig.toolbox:/root/.kube/config:ro" cepp-toolbox kubectl gadget deploy
kubectl apply -f manifests/shop.yaml -f manifests/clients.yaml
python gaptest.py all 3
```

If pods cannot resolve external names, point CoreDNS at a reachable server
(`forward . 192.168.65.7` was needed here). `192.168.49.2` is the node address; check it with
`minikube -p cepp-gap ip`.

Pinned versions: Kubernetes 1.35.0, Cilium 1.19.1, kguardian chart 1.29.2 and CLI 1.12.0,
Inspektor Gadget 0.59.1, CloudNativePG 1.31.0, Redis 7.4.1, PostgreSQL 17.5.

Remove everything: `minikube delete -p cepp-gap`.
