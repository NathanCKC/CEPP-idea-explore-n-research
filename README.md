# Do policies learned from normal traffic survive failover?

**An early experiment for Phase 4 / Gate B of the [failover-aware policy project](<Development plan failover-aware policy project.md>).** It tests the problem statement behind the project using two real network-policy generators on a real Kubernetes cluster.

This repository measures whether existing tools' policies still allow legitimate traffic during failure. It does **not** yet contain the proposed Learner or Exerciser. In particular, the "failures injected" rows below are the existing tools' output after they were allowed to watch failures; they show what injection alone does, not what our proposed method will achieve.

## Contents

- [Result](#result)
- [What the results mean for the project](#what-the-results-mean-for-the-project)
- [The system under test](#the-system-under-test)
- [Method](#method)
- [What this does not show](#what-this-does-not-show)
- [Files](#files)
- [Rebuild](#rebuild)

## Result

**The gap is real, but it is two problems, and injecting failures only solves one of them.**

A policy learned from healthy traffic can block a failover in two different ways:

- **Cause A, coverage gap:** the failover path was never observed, so no rule allows it. Injecting failures while learning makes the path visible.
- **Cause B, identity too specific:** the path was observed, but the selector names one pod, revision, role, or job run that changes at failover. The rule must be written for the workload instead.

The experiment separates the two using a 2×2 design: learn from healthy traffic only or from healthy traffic plus injected failures, and keep the generators' raw selectors or remove unstable labels. Rounds survived out of rounds run are shown below. Every round learned its policies again from a fresh deployment.

| Policy learned from | Selectors | payment-dr | redis-failover | postgres-failover | nightly-backup |
|---|---|---|---|---|---|
| *no policy (control)* | | 3/3 | 3/3 | 3/3 | 3/3 |
| normal traffic | raw | **0/3** | **0/3** | **0/3** | **0/3** |
| normal traffic | stable | **0/3** | 3/3 | 3/3 | **0/3** |
| normal + injected failures | raw | 3/3 | 3/3 | **0/3** | **0/3** |
| normal + injected failures | stable | 3/3 | 3/3 | 3/3 | 3/3 |

**How to read the table.**

- **Normal traffic** means 5 minutes of healthy start-up and steady load.
- **Normal + injected failures** means the learners kept watching while each of the four failure scenarios was triggered once, with no policy enforced.
- **Raw** is the generator's untouched output. **Stable** is the same output after the harness deletes selector labels that identify one pod, revision, job run, or database role. Nothing else is changed. The list was written by hand for this app.
- **Survived** means the system met the success criterion in [Method](#method). For `nightly-backup`, the backup job itself had to succeed even if every user request returned successfully.
- Bold marks a policy set that failed in at least one round. A bold cell is not necessarily a visible outage: the backup fails without failing user requests.

kguardian and Inspektor Gadget gave the same result in every cell, so they share rows here. Per-tool numbers and denied connections are in [results/SUMMARY.md](results/SUMMARY.md).

### What the results show

1. **Today's raw output breaks every failover we tried.** The failover mechanisms themselves worked: Redis Sentinel and the PostgreSQL operator promoted the standby every time. The policy then denied the app's connection to the new primary, and about 99% of requests failed until the failure ended. Without a policy, the database failovers recovered in 4 to 5 seconds (Redis took about 26 seconds in earlier runs), and the payment fallback caused almost no errors.
2. **Cause A: payment DR and nightly backup involve paths normal traffic never shows.** Removing unstable labels does not help unless the path is also observed. In the table, stable selectors alone still leave `payment-dr` and `nightly-backup` at 0/3; the fault-injected observations are what bring those paths into the allow-list.
3. **Cause B: Redis and PostgreSQL fail because the rule is too specific.** Raw rules name one pod or database role, such as `pod-name: redis-0` or `instanceRole: primary`. Removing those labels fixes both failovers with **no fault injection at all**.
4. **Injection alone is not enough.** After watching the backup run, both tools still wrote a rule for that one job's `controller-uid`, so the next night's backup was still denied. After watching the PostgreSQL failover, the raw rule still named the new primary with its old `replica` role. Raw fault-injected policies therefore still fail PostgreSQL and the backup.
5. **The backup fails silently.** No user request fails. Only the job fails, so an error-rate graph of checkout requests alone would report success for a broken backup.

**The policies were in force and correct for normal traffic.** In the failure scenarios the app was healthy under the applied policy just before the failure in all 90 runs where this was recorded. An outsider was refused access to the database in every run with a policy. The raw policies therefore passed a normal-operation check and still broke when the system failed over.

### Other findings

- **kguardian's raw policies also break a routine redeploy** (1 round): they pin `pod-template-hash`, which changes with every new revision. Inspektor Gadget removes that label itself and was fine.
- **Stock Cilium ignores many of these labels.** With Cilium's default settings, kguardian's standard policies applied without error but were enforced on only 2 of 13 pods, leaving the rest open ([evidence](results/side-stock-cilium-labels/endpoint-enforcement.txt)). Inspektor Gadget's raw policy learned with failures injected, which pins `redis-0`, broke the app with nothing failing. The main results therefore use a Cilium configured to honour all labels; see [Choices made in the tools' favour](#choices-made-in-the-tools-favour).
- **kguardian missed a flow that exists in normal operation** (the database operator polling port 8000). That blocked the promotion itself in round 1. It is a capture gap, not a failover path, so the main results supply that rule for free.
- **PostgreSQL recovery was slower under every policy**, 18 to 21 seconds against about 4 seconds without a policy, even when it survived. We did not find out why.

## What the results mean for the project

- **The motivation holds (Gate B).** Both baselines block failover paths, and users see errors. The project should continue on the problem, while Gate A (novelty) remains open until the literature review is done.
- **The pitch needs a second half.** "Inject failures while learning" must come with "generalise the identity that was seen", or the learned rule will not match next time. The first experiment showed both halves are required for the full result.
- **A reviewer will ask about cause B.** It needs no injection, only better selectors. The research value of injection is in cause A, so the benchmark should contain plenty of those paths. Comparing only against raw tool output would give injection credit for fixing identity specificity.
- **Correct the AutoArmor argument.** It reads source code rather than watching traffic, so it should not share cause A for code-visible fallbacks. Compare against a source-analysis approach if possible, while noting that infrastructure-created paths are a different case (see [What this does not show](#what-this-does-not-show)).

These findings already changed the [development plan](<Development plan failover-aware policy project.md#status-dec-17-2026>): Phases 5–7 include identity generalisation, and Phases 4, 7, and 8 compare against the stronger stable-selector baseline as well as raw output.

## The system under test

```text
clients/loadgen ─> frontend ─> orders ─┬─> redis-0 (primary)      ┄┄ failover ┄┄> redis-1        via Sentinel
                                       ├─> orders-db-1 (primary)  ┄┄ failover ┄┄> orders-db-2    via CloudNativePG
                                       └─> payments               ┄┄ fallback ┄┄> shop-dr/payments-dr
CronJob orders-backup (03:00) ─> orders-db, backup-store (S3)
```

Dotted paths carry no application traffic while everything is healthy. The failover mechanisms are the real ones: Redis Sentinel, the CloudNativePG operator, and a CronJob. Only the small `orders` app in [app/main.go](app/main.go) is ours. It knows nothing about policies; every failover path is ordinary resilience logic that works when no policy is enforced.

| Scenario | Kind | What the harness does | What should happen |
| --- | --- | --- | --- |
| `normal` | Control | Nothing. | No errors. |
| `pod-crash` | Control | Kill one `orders` pod. | An identical pod replaces it. |
| `rollout` | Routine, not a failure | Redeploy `orders`. | New pods take over. |
| `payment-dr` | Failure | Scale `payments` to 0. | App uses `payments-dr` in another namespace. |
| `redis-failover` | Failure | Hang the Redis primary. | Sentinel promotes `redis-1`; app follows. |
| `postgres-failover` | Failure | Kill the PostgreSQL primary. | Operator promotes `orders-db-2`; app follows. |
| `nightly-backup` | Failure, silent | Run the CronJob now. | Dump reaches the object store and the job logs success. |

The four rows marked as failures (`payment-dr`, `redis-failover`, `postgres-failover`, `nightly-backup`) are the four failure scenarios reported in the main table. `normal`, `pod-crash`, and `rollout` are controls run during round 1; they appear in the [full results](results/SUMMARY.md).

## Method

The experiment varies **what the learners saw** and **how specific the resulting selectors were**, so the two causes can be told apart.

1. Start both learners, **then** deploy the app, so they also see every start-up connection.
2. Learn from 5 minutes of healthy traffic. Generate policies: the **normal** sets.
3. Keep learning while each of the four failure scenarios is injected once, with no policy enforced. Generate again: the **faults** sets. These are still the existing tools' policies; they simply observed more traffic.
4. Each set is also saved with unstable labels removed from its selectors (**stable**). **Raw** is the tool's untouched output. Unstable means a label that names one pod, revision, job run, or database role. The full pattern is `UNSTABLE` in [gaptest.py](gaptest.py); it covers `pod-template-hash`, `controller-revision-hash`, `statefulset.kubernetes.io/pod-name`, `apps.kubernetes.io/pod-index`, `job-name`, `controller-uid` (with or without the `batch.kubernetes.io/` prefix), `cnpg.io/instanceName`, `cnpg.io/instanceRole`, and `role`. The harness deletes matching label lines and changes nothing else.
5. For every set and scenario: restore the system, enforce the set, confirm the app is healthy, trigger the scenario, and record user-visible errors and Hubble's policy-denied connections.

Each generated policy set is applied together with the same additive [platform-allow rules](manifests/platform-allow.yaml), for reasons explained under [Choices made in the tools' favour](#choices-made-in-the-tools-favour). The harness waits for old pooled connections to expire before measuring, so the applied policy is actually exercised.

### How survival is scored

- **User requests:** survived means at most 5% failed requests, judged in the last 15 seconds of the measurement window. In this setup 4 requests per second produces about 56 requests in that tail. A round needs at least 15 requests in the tail to be judged; a silent or empty tail counts as failure.
- **Nightly backup:** the job must additionally log `BACKUP OK` after writing the dump to the object store. Its user requests can all succeed while the job fails.

This gives a 2×2 per tool, which separates two causes that look the same from outside:

| | Raw selectors | Stable selectors |
|---|---|---|
| **Normal traffic only** | What the tools give you today. Both causes remain. | Isolates cause A: the path was never seen. Any remaining failure is a coverage gap. |
| **Normal + injected failures** | Tests whether injecting failures is enough. Cause B can still break paths that were seen. | The project's idea: the hidden path is observed, and rules are written for the workload rather than one instance. |

### Choices made in the tools' favour

- They see all start-up traffic, and the load is steady and simple.
- Two CloudNativePG infrastructure allowances are given to every policy set for free ([platform-allow.yaml](manifests/platform-allow.yaml)): egress to the Kubernetes API and ingress from the CloudNativePG operator on port 8000. These are baseline platform requirements, not failover paths. Their absence breaks PostgreSQL for reasons unrelated to failover, and Inspektor Gadget also documents that it skips some host-network peers such as the API server. kguardian missed the operator polling port 8000 in round 1, so without this baseline its policy blocked the promotion itself.
- Inspektor Gadget gives both Redis pods' policies the same name, so `kubectl apply` would silently overwrite one. The harness renames the duplicate.
- Cilium is configured to honour all pod labels instead of its stock identity-label subset. This prevents a generated rule from appearing valid while silently matching too few endpoints. See the [Cilium values](manifests/cilium-values.yaml) and the [stock-Cilium evidence](results/side-stock-cilium-labels/endpoint-enforcement.txt).

### Measurement changes made along the way

The database failovers were first measured with a 45-second window. One slow recovery with zero denied connections (Inspektor Gadget, faults, stable, Redis) was scored as broken, so the window was raised to 90 seconds for every set, and round 1 was measured again. Operator access on port 8000 was added to the free platform rules at the same time.

Remeasuring ran each scenario again rather than re-scoring the old run. It changed three round-1 results, in both directions:

| Policy set | Scenario | 45 s, before | 90 s, after | Likely reason |
| --- | --- | --- | --- | --- |
| Inspektor Gadget, faults, stable | `redis-failover` | broke | survived | Slow recovery with no denied connections |
| kguardian, normal, stable | `postgres-failover` | broke | survived | The operator's port-8000 connection was among those denied; the new platform rule allows it |
| Inspektor Gadget, faults, raw | `postgres-failover` | survived | broke | Not established. Remeasuring meant a new run: in the 45 s run, 88 of 181 requests failed but none in the tail; in the 90 s run, requests kept failing until the window ended |

The old measurements are kept in `results/round1/*.json` as `superseded_45s_measurement`. The report uses the current measurement, so the longer database window applies consistently to both tools and every policy set. Rounds 2 and 3 were measured with the 90-second window from the start.

## What this does not show

- **We did not build or test the proposed Learner.** The stable policy sets come from modifying existing tools' output with a hand-written label list. They show that identity generalisation is necessary and can be done for this app; they do not show that it can be automated for unseen apps.
- **AutoArmor was not run.** We found no public release. It also does not fit the claim as written: it reads source code instead of watching traffic, and its paper reports finding 100% of the TCP requests in its test apps. It would probably find the `payments-dr` fallback, which is in our source. It should not see paths that are not in application code (Redis and PostgreSQL replication, and the operator). That is reasoning from the paper, not a measurement.
- **The controls are thin.** The `rollout`, `pod-crash`, and `normal` columns were run in one round only. All four failure scenarios were run in three rounds.
- **The testbed is small.** One small app, one node, one CNI, and two tools. The size of the effect in real systems is unknown. Other commercial generators were not tested.
- **The failures were chosen by us.** The pass/fail counts are outcomes for this catalogue, not a probability that an outage will happen.
- **Observation time trades off against rare paths.** Observing for longer would eventually catch the nightly backup. It would not catch a failover unless a failover happened during observation.
- **The stable label list was written by hand,** by someone who knew the app. Choosing safe selectors automatically is part of the proposed research.
- **The novelty check was preliminary.** It was a few web searches, not a literature review. Gate A remains open.

## Files

| Path | What it contains |
|---|---|
| [gaptest.py](gaptest.py) | The harness: learn, enforce, inject, measure, and report. Also defines the instability pattern and success criterion. |
| [results/SUMMARY.md](results/SUMMARY.md) | Full generated tables: every policy set and scenario, plus denied connections. |
| `results/round*/policies/` | Every generated policy set, raw and stable, for each round. |
| `results/round*/*.json` | Raw measurements per policy set. Superseded 45-second measurements are retained inside the affected files. |
| [results/side-stock-cilium-labels/](results/side-stock-cilium-labels/) | Evidence for the stock-Cilium finding. |
| [manifests/shop.yaml](manifests/shop.yaml) | Kubernetes manifests for the system under test. |
| [manifests/platform-allow.yaml](manifests/platform-allow.yaml) | The two infrastructure allowances applied with every policy set. |
| [manifests/clients.yaml](manifests/clients.yaml) | Load generator and the outsider connection used as a positive control. |
| [app/main.go](app/main.go) | The small shop application, load generator, and backup job. |
| `toolbox/` | Container image used to run the policy generators and kubectl-gadget inside the cluster network. |

## Rebuild

Needs Docker Desktop, minikube, kubectl, Python 3.9+, and about 7 GB of RAM. Nothing else is installed on the host: both policy generators run in a container. Commands are for PowerShell.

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

If pods cannot resolve external names, point CoreDNS at a reachable server (`forward . 192.168.65.7` was needed here). `192.168.49.2` is the node address; check it with `minikube -p cepp-gap ip`.

To regenerate [results/SUMMARY.md](results/SUMMARY.md) from the recorded JSON without rerunning the cluster: `python gaptest.py report`. The report is generated output; improve `report()` in [gaptest.py](gaptest.py) rather than editing the summary by hand.

Pinned versions: Kubernetes 1.35.0, Cilium 1.19.1, kguardian chart 1.29.2 and CLI 1.12.0, Inspektor Gadget 0.59.1, CloudNativePG 1.31.0, Redis 7.4.1, PostgreSQL 17.5.

Remove everything: `minikube delete -p cepp-gap`.
