# Development plan: failover-aware policy project

**Dec 11, 2026 · @Nathanol · Status updated Dec 17, 2026**

> **What this plan is.** A staged research-and-engineering plan for a tool that learns least-privilege network policy, deliberately exercises failover paths while learning, and writes rules that still match after the workload moves. It is ordered so the riskiest assumptions are tested first: prove the problem exists before building anything large, then prove the core method works before building tools around it.

## Contents

- [Overview](#overview)
- [Status (Dec 17, 2026)](#status-dec-17-2026)
- [Decision gates](#decision-gates)
- [How to read each phase](#how-to-read-each-phase)
- [Roadmap](#roadmap)
- [Stage 1: Foundations](#stage-1-foundations)
- [Stage 2: Prove the problem](#stage-2-prove-the-problem)
- [Stage 3: Build the core](#stage-3-build-the-core)
- [Stage 4: Make it a product](#stage-4-make-it-a-product)
- [Stage 5: Finish](#stage-5-finish)
- [Risks](#risks)
- [Minimum viable project](#minimum-viable-project)
- [Learning map](#learning-map)

## Overview

The plan has **17 phases (0–16) in 5 stages, with 3 decision gates**. It is deliberately front-loaded with problem validation. Phase 4 checks whether today's tools actually break failover; Phase 7 checks whether the proposed method fixes it. Only after those questions are answered do we invest heavily in the final research evaluation and product features.

| Stage | Phases | Purpose | Milestone |
| --- | --- | --- | --- |
| 1. Foundations | 0–2 | Set up the team, learn the tools, confirm the idea is new | Gate A after Phase 2 |
| 2. Prove the problem | 3–5 | Build a test system with failover, show existing tools break it, write the design | Gate B after Phase 4 |
| 3. Build the core | 6–9 | Learner, Exerciser, and evaluation: the research result | Gate C after Phase 7 |
| 4. Make it a product | 10–13 | Safety gate, runtime guard, operator, dashboard | Runs alongside Phase 9 after Gate C |
| 5. Finish | 14–16 | Stretch module, final evaluation, thesis, demo, release | Submission, defence, public release |

**Related documents.** The [idea exploration](<Final year project idea exploration.md>) explains the problem, alternatives, and design rationale. The [experiment README](README.md) and [generated results](results/SUMMARY.md) hold the current evidence behind Gate B.

## Status (Dec 17, 2026)

We ran an early version of Phases 3 and 4 to test the main claim before committing.

**Gate B's condition is met.** Policies that kguardian and Inspektor Gadget learned from normal traffic blocked all four failure scenarios in 3 of 3 rounds. Users saw errors in three of them: payment disaster recovery, Redis failover, and PostgreSQL failover. The fourth, the nightly backup, fails silently: user requests still succeed while the backup job fails. **Gate A is still open**, because the literature review has not been done.

### Early result

Both tools gave the same result in every cell. Each cell is rounds survived / rounds run; lower is worse.

- **Raw** means the tool's output unchanged.
- **Stable** means the harness removed labels naming one pod, revision, job run, or database role. It changed nothing else. This removal used a hand-written list specific to this app; it is not the proposed Learner.
- **Failures injected** means the tools kept observing while each failure was triggered once, with no policy enforced.
- For the nightly backup, "survived" requires the backup job to succeed as well as the user-error threshold to pass.

| Policy learned from | Payment DR | Redis failover | PostgreSQL failover | Nightly backup |
| --- | --- | --- | --- | --- |
| No policy (control) | 3/3 | 3/3 | 3/3 | 3/3 |
| Normal traffic, raw tool output | **0/3** | **0/3** | **0/3** | **0/3** |
| Normal traffic, unstable labels removed (stable) | **0/3** | 3/3 | 3/3 | **0/3** |
| Normal + injected failures, raw tool output | 3/3 | 3/3 | **0/3** | **0/3** |
| Normal + injected failures, unstable labels removed (stable) | 3/3 | 3/3 | 3/3 | 3/3 |

The pattern separates two causes. **Cause A, a path never seen:** payment DR and the backup fail even after removing unstable labels, because normal traffic never exercises those paths. **Cause B, an identity too specific:** Redis and PostgreSQL recover when unstable labels are removed without any injection, because the raw rules named one pod or database role. Injection alone fixes payment DR and Redis but not PostgreSQL or the backup. Only injection combined with stable selectors survives all four.

The [experiment README](README.md) gives the method, per-finding detail, and limits. The [generated results summary](results/SUMMARY.md) gives per-tool tables and the policy-denied connections.

### How the experiment changed the plan

- **Injection is only half of the fix.** The tools also tie rules to one pod, role, or job run, so a path can still be blocked after it was seen. Phases 5, 6, and 7 now include identity generalisation.
- **We need a stronger baseline.** Removing unstable labels from the tools' output fixed Redis and PostgreSQL with no injection. Phases 4, 7, and 8 now compare against that version as well as against raw tool output.
- **AutoArmor needs a different argument.** It reads source code instead of watching traffic, so Phase 2 must treat it as a separate approach, not a weaker traffic learner.

## Decision gates

Three gates stop us from building on a broken foundation. At each one the whole team, ideally with the advisor, decides whether to continue, adjust, or pivot.

| Gate | When | Question | If the gate is not met | Current status |
| --- | --- | --- | --- | --- |
| **A: Is the idea still new?** | After Phase 2 | Has someone already done this? | Pivot to a neighbouring idea before writing project code. Record what was found in the decision log. | **Open.** Literature review not yet done. Initial searches were web searches only. |
| **B: Does the problem really happen?** | After Phase 4 | Do existing tools block legitimate failover paths in our testbed? | If no baseline ever blocks a failover path, the project's motivation is gone; stop and rethink before Phase 5. This is better learned cheaply now. | **Condition met Dec 17, 2026.** Raw policies from both tools blocked all four failures in 3/3 rounds. See [Status](#status-dec-17-2026). |
| **C: Does the core idea work?** | After Phase 7 | Does injecting failures during learning put failover flows into the policy in a form that still matches at the next failover? | Fix the method here before building product features. Do not proceed to Stage 4 on a broken core. | **Not yet assessed.** The early experiment suggests the result is achievable, but it removed unstable labels using a hand-written list. |

## How to read each phase

Every phase has four common parts, and most also include a learning step:

- **Goal:** one sentence on why the phase exists.
- **Learn first:** skills or topics to pick up before or during the phase. Phase 1 covers the broad foundations; later phases name just-in-time skills.
- **Tasks:** what we actually do, usually in order.
- **Deliverables:** what exists at the end (code, document, result).
- **Done when:** a check anyone can run to confirm the phase is finished, including the relevant gate where one applies.

Durations are rough estimates in weeks for a team of three studying part-time. Adjust them to the KMITL semester calendar and project-course deadlines once the official dates are known. Several phases overlap: Phase 1 learning continues in the background, Phase 8 evaluation starts as soon as Phase 7 works, and Stage 4 product work runs alongside Phase 9 research.

## Roadmap

The critical path runs from Phase 0 through the research core: **Phase 0 → Phase 1 and Phase 2 (in parallel) → Gate A → Phase 3 → Phase 4 → Gate B → Phase 5 → Phase 6 → Phase 7 → Gate C.** The gates follow Phases 2, 4, and 7; not every stage boundary is a gate.

After Gate C, work splits into two tracks that run alongside each other. The research track completes Phases 8 and 9 (the evaluation harness starts as soon as Phase 7 works). The product track runs Phases 10–13 while Phase 9 is in progress. Both feed Stage 5, which freezes features, produces the final numbers, writes the thesis, and releases the result. Phase 14 is optional and only for a team that is ahead of schedule.

## Stage 1: Foundations

**Purpose:** make sure the team can work together, everyone can run the tools, and the idea survives a proper literature check. This stage produces no product code.

### Phase 0: Team setup and ways of working (about 1 week)

**Goal:** agree how we work before there is anything to argue about.

**Learn first:** Git branching and pull requests; Markdown.

**Tasks:**

1. Create one GitHub organisation or shared repository. Agree on a structure, for example `docs/`, `cli/`, `operator/`, `testbed/`, `experiments/`, and `paper/`.
2. Agree on a Git workflow: `main` is always working; every change goes through a branch and a pull request reviewed by one teammate.
3. Set up a shared task board (GitHub Projects is enough) with the phases of this plan as milestones.
4. Start three living documents: a **decision log** (what we decided, why, and when), an **experiment log** (every run: setup, result, and raw-data location), and a **glossary** of terms.
5. Fix a weekly rhythm: one meeting where each person shows something running, not just reports progress.
6. Check every laptop: OS, CPU, RAM, and free disk. A local cluster with Cilium, a demo app, Chaos Mesh, and Prometheus needs a lot of memory. Find out now whether we need a lab server, a spare PC, or cloud credits (see [Risks](#risks)).
7. Pick a working name for the tool.

**Deliverables:** repository, task board, the three living documents, and a hardware inventory.

**Done when:** everyone can clone the repo, open a pull request, and get it reviewed and merged.

### Phase 1: Learning foundations (about 4–6 weeks, continues in the background)

**Goal:** every member can build and break a small Kubernetes system by hand.

The topics build on each other, so learn them in this order. Each step ends with a small exercise everyone completes on their own machine.

1. **Linux and networking basics:** processes, namespaces, `ip`, `ss`, `tcpdump`, iptables concepts, DNS, TCP handshake and retransmission. *Exercise:* capture and explain a TCP connection with `tcpdump`.
2. **Containers:** Docker images, containers, and container networking. *Exercise:* run two containers that talk over a user-defined network.
3. **Kubernetes basics:** Pods, Deployments, StatefulSets, Services, ConfigMaps, CronJobs, namespaces, labels and selectors, kubectl, and Helm. *Exercise:* deploy a 3-tier app on kind and scale it.
4. **Kubernetes networking:** the pod network, Services and kube-proxy, CoreDNS, what a CNI does, and NetworkPolicy semantics (default deny, ingress and egress, selectors). *Exercise:* write a NetworkPolicy that lets only the frontend reach the backend, and prove it.
5. **Cilium and Hubble:** install Cilium on kind, CiliumNetworkPolicy, policy audit mode, Hubble CLI and UI, and reading flows and drop events. *Exercise:* show a dropped flow in Hubble and explain which rule dropped it.
6. **Chaos engineering:** principles (steady state, hypothesis, blast radius) and Chaos Mesh experiments (PodChaos, NetworkChaos, StressChaos). *Exercise:* kill a pod and partition a service, and watch the effect in Hubble.
7. **Go:** language basics, modules, error handling, goroutines, and the Kubernetes Go client (`client-go`). *Exercise:* a small Go program that lists pods and their labels.
8. **Observability:** Prometheus metrics, Grafana dashboards, and basic PromQL. *Exercise:* graph the request error rate of the demo app during a chaos experiment.
9. **eBPF concepts (read, not build yet):** what eBPF is, hooks, maps, and why Cilium uses it. Building our own eBPF code is only needed if Hubble turns out not to be enough.

**Deliverables:** each member's exercise solutions in the repo under `learning/<name>/`; a short shared cheat sheet per topic.

**Done when:** every member, alone, can create a kind cluster with Cilium, deploy a multi-service app, apply a NetworkPolicy, run a Chaos Mesh experiment, and read the result in Hubble.

### Phase 2: Literature review and novelty check (about 2–3 weeks, in parallel with Phase 1)

**Goal:** confirm that nobody has already combined fault injection with policy generation, and position our work against what exists.

**Learn first:** how to read a paper (abstract, contribution, evaluation, limitations); searching Google Scholar, IEEE Xplore, and the ACM Digital Library; using a reference manager such as Zotero.

**Tasks:**

1. Search systematically with combinations such as "fault injection" + "network policy generation", "failover" + "microsegmentation", "chaos engineering" + "zero trust", and "policy inference" + "incomplete observation". Record every query and the number of results.
2. Snowball: read the papers citing and cited by AutoArmor, AutoSeg, KubeGuard, and Filibuster. Treat AutoArmor as a different approach, not a weaker version of ours: it analyses source code, so it may find fallbacks written in the code. Work out which failover paths it cannot see, and ask the authors for the code, since we found no public release.
3. Check tools too: kguardian, Inspektor Gadget, ARMO, Sysdig, Cilium's own policy tooling, and Otterize. Read their docs for anything that injects failures.
4. Build a related-work table: paper or tool, what it does, how it collects data, whether it handles rare or failover flows, and how it is evaluated.
5. Write the research question and the claimed contribution in two or three sentences.
6. Meet a potential advisor with the table and the claim.

**Deliverables:** related-work table (20 or more entries), a one-page novelty statement, and an advisor.

**Done when (Gate A):** the team and advisor agree the gap is real. If not, record what was found in the decision log and pivot to a neighbouring "security that doesn't break resilience" idea before Phase 3.

## Stage 2: Prove the problem

**Purpose:** turn a claim from a blog post into our own measured result. This stage also produces the design every later phase builds on.

### Phase 3: Testbed with real failover (about 3–4 weeks)

**Goal:** a reproducible test system where failover paths actually exist, and an exact list of every legitimate flow in it.

**Learn first:** StatefulSets, Helm values, Redis Sentinel or PostgreSQL replication, kind multi-node clusters, and k6 or Locust.

Demo apps such as Online Boutique do not fail over by themselves: we must add failover on purpose. This is the most underestimated part of the project.

**Tasks:**

1. Script the cluster: a multi-node kind (or k3s) cluster with Cilium and Hubble, created from scratch by one command (`make testbed`). Label worker nodes as pretend zones, for example `zone-a` and `zone-b`.
2. Deploy Online Boutique as the first app.
3. Add failover mechanisms, each one a hidden path to discover:
   - **Database failover:** replace the cart's single Redis with a primary and replica managed by Redis Sentinel, or add a PostgreSQL cluster with a standby (CloudNativePG).
   - **Zone failover:** spread replicas across the two pretend zones so that losing a zone moves traffic.
   - **Scheduled job:** a CronJob that backs up data to an object store once a day. (MinIO no longer offers public images; the early testbed uses Versity S3 Gateway.)
   - **Fallback service:** a service that calls a backup or cache when its main dependency times out.
4. Add load (Online Boutique's built-in load generator, or k6) and monitoring (Prometheus and Grafana) so we can see user-visible errors.
5. Write the **ground truth**: a file listing every legitimate flow (source, destination, and port) and, for each failover-only flow, which failure triggers it. Build it by reading the manifests and triggering each failover by hand while watching Hubble.
6. Make every failover triggerable by a script, so experiments are repeatable.

**Already done in `CEPP_testing` (Dec 17, 2026):** a one-node minikube cluster with Cilium and Hubble, Redis Sentinel, CloudNativePG, a payment fallback, and a backup CronJob, all triggered by a script. It uses a small app of our own instead of Online Boutique.

**Still to do:** zone failover on a multi-node cluster, Online Boutique, Prometheus and Grafana, `ground-truth.yaml`, the one-command setup, and a teammate recreating it from scratch.

**Deliverables:** `testbed/` with setup scripts, manifests, and Helm values; `ground-truth.yaml`; a short testbed README.

**Done when:** a teammate who did not build it can recreate the testbed from scratch and trigger each failover with one command, and each failover produces the flows listed in the ground truth.

### Phase 4: Reproduce the problem (about 2 weeks)

**Goal:** show with our own numbers that existing policy generators block failover paths.

**Learn first:** kguardian and Inspektor Gadget installation and usage; Cilium enforcement versus audit mode.

**Tasks:**

1. Generate policies with the baselines: kguardian, Inspektor Gadget's network-policy advisor, and a simple "allow everything Hubble saw" script of our own. Test each tool's output twice: as generated (`raw`), and with unstable labels removed (`stable`: pod name, revision hash, job ID, database role).
2. Observe normal traffic for a fixed window with the load generator running. Keep the window length the same for every baseline and record it.
3. Apply each generated policy in enforce mode. Before any failure, check that the app still works and that every pod is really enforced. Stock Cilium ignores some labels, and kguardian's policies were then active on only 2 of 13 pods with no error shown.
4. Trigger each failover scenario. Record which ground-truth flows were dropped (Hubble) and what users saw (error rate and latency in Grafana).
5. Repeat each run at least three times, because cluster behaviour varies between runs.
6. Summarise: for each baseline and scenario, the failover flows blocked and the user impact.

**Early result (Dec 17, 2026):** both tools gave the result table in [Status](#status-dec-17-2026). Raw policies learned from normal traffic broke all four scenarios in 3 of 3 rounds. Removing unstable labels fixed Redis and PostgreSQL with no injection, showing that a stronger baseline is needed. Only injected failures combined with stable selectors survived all four. About 99% of requests failed during the three user-visible outages; the backup failed without user-visible errors.

**Still to do:** the Hubble script baseline, user impact in Grafana, a chart for the proposal, and a repeat run by the team.

**Deliverables:** an experiment log entry per run, a results table, and one clear chart for the proposal.

**Done when (Gate B):** we can show, reproducibly, that at least one baseline blocks at least one failover path and that users see errors because of it. If no baseline ever blocks anything, stop and rethink the project before Phase 5. *Early evidence meets this condition; see [Status](#status-dec-17-2026).*

### Phase 5: Proposal and system design (about 2–3 weeks)

**Goal:** a written design that lets three people build in parallel without stepping on each other, and an approved project proposal.

**Learn first:** writing a design document; Kubernetes API conventions; how the course's proposal is graded.

**Tasks:**

1. Write the architecture: the modules, what each one owns, and how they talk to each other.
2. Define the shared data formats, the contracts between teammates:
   - **Flow record:** source and destination workload labels, port, protocol, time, and the scenario active at that time (if any).
   - **Scenario:** what to break, how, for how long, how to verify recovery, and how to abort.
   - **Rule with provenance:** the policy rule plus the reason it exists and the evidence, including which labels were dropped from the selector and why.
3. Define the safety model: one injection at a time, excluded namespaces, an abort condition (for example error rate above a threshold), and a check that the system recovered before the next injection.
4. Write the evaluation plan: apps, scenarios, baselines, metrics with exact definitions, number of repetitions, and hardware used.
5. Decide the CLI commands and their outputs before writing code.
6. Write and submit the course proposal, using Phase 4's result as the motivation.

**Deliverables:** `docs/design.md`, `docs/evaluation-plan.md`, and the course proposal.

**Done when:** the advisor approves the proposal, and each teammate can explain the data formats without reading the document.

## Stage 3: Build the core

**Purpose:** this is the heart of the project. Phases 6 and 7 prove the idea works end to end with the simplest possible version. Phase 9 turns it into the research contribution and gets the most time.

### Phase 6: Learner v0 as a CLI (about 3–4 weeks)

**Goal:** a command-line tool that turns observed traffic into a correct, working policy.

**Learn first:** Go CLI structure (Cobra), Hubble's gRPC observer API (through Hubble Relay), CiliumNetworkPolicy and NetworkPolicy YAML in depth, and Go unit testing.

**Tasks:**

1. Build the CLI skeleton, for example `tool learn`, `tool generate`, and `tool report`.
2. Stream flows from Hubble Relay and store them as flow records (the Phase 5 format), in a file or SQLite.
3. Map pods to stable identities using labels, because pod IPs change on every restart. Labels are not all stable either: leave out those that name one pod, revision, job run, or role. Prefer the selector of the owning Deployment, StatefulSet, or CronJob over copying the pod's labels. Operators such as CloudNativePG own pods directly and need their own handling.
4. Aggregate flows into the smallest rule set that allows all of them.
5. Handle the traffic every policy needs: DNS to CoreDNS, health checks, and the Kubernetes API where pods call it.
6. Write each rule with a provenance annotation (why and when it was seen).
7. Output CiliumNetworkPolicy, and standard NetworkPolicy if time allows.
8. Test: unit tests for aggregation, and an integration test that compares output with the ground truth's normal-traffic flows.

**Deliverables:** `cli/` with the Learner, tests, and a README with usage.

**Done when:** with only normal traffic learned, the generated policy is accepted by the cluster (`kubectl apply --dry-run=server`), the app runs under load in enforce mode with no new errors, and the output matches the ground truth's normal flows. The app must also survive a routine redeploy. kguardian's raw policies did not survive that test in the one round we tried.

### Phase 7: Manual Exerciser, end to end (about 3–4 weeks)

**Goal:** prove the core idea: injecting failures while learning puts failover flows into the policy, and that policy survives real failovers.

**Learn first:** Chaos Mesh custom resources from Go or YAML; Kubernetes events and watches.

**Tasks:**

1. Write scenario files by hand, one per failover in the testbed, in the Phase 5 format.
2. Build the executor. For each scenario:
   1. Check the system is healthy (steady state).
   2. Mark the scenario as active.
   3. Inject the failure (Chaos Mesh resource or script).
   4. Hold it for a set time.
   5. Remove it.
   6. Wait until the system is healthy again, including failback.
   7. Mark the scenario as finished.
3. Tag every flow the Learner sees with the active scenario, so failover-only rules carry their evidence.
4. Implement the safety model: one scenario at a time, abort if the error rate passes the threshold, and never touch excluded namespaces.
5. Generate the policy, enforce it, and trigger each failover again.
6. Watch for timing traps: flows that happen just after a failure ends, such as failback, re-sync, and reconnection storms.
7. Test the *next* occurrence, not the one that was observed: a new backup job has a new ID, and a promoted database has a new role.

**Deliverables:** `tool exercise` command, scenario files, and a first end-to-end demo video.

**Done when (Gate C):** with our policy enforced, triggering each testbed failover blocks no ground-truth flow, while the Phase 4 baselines, including the version with unstable labels removed, still block at least one. The early experiment suggests this is achievable, but it removed labels using a list written by hand. If the condition is not met, fix the method here before going further.

### Phase 8: Evaluation harness v1 (about 2–3 weeks, starts as soon as Phase 7 works)

**Goal:** one command runs a full, fair comparison and produces results, so every later change is measured, not guessed.

**Learn first:** Python for data (pandas, matplotlib), shell scripting, and making experiments reproducible.

**Tasks:**

1. Automate a full run: fresh testbed → learn (our tool or a baseline) → apply policy → trigger every scenario → collect metrics → tear down.
2. Compute the metrics from the Phase 5 evaluation plan automatically, using Hubble data and the ground truth.
3. Save every run's raw data and results with the Git commit, configuration, and date, so any number in the thesis can be traced to a run.
4. Write plotting scripts that produce the final-style tables and charts.
5. Run all baselines and our tool, at least three repetitions each. Report results with and without injection, and with and without identity generalisation, so the effect of each is visible.

**Deliverables:** `experiments/` with the harness, the results of the first full comparison, and its charts.

**Done when:** one command runs the whole comparison unattended (for example overnight) and produces the results table and charts without manual steps.

### Phase 9: Smart Exerciser, the research (about 8–12 weeks)

**Goal:** find the most failover paths with the fewest and least disruptive injections, automatically, on apps the tool has never seen.

**Learn first:** client-go informers, Kubernetes operators for databases (Sentinel, CloudNativePG), basic search and ranking strategies, and experiment design.

Work in small loops: implement one idea, run the Phase 8 harness, record the result in the experiment log, and decide the next step.

**Tasks:**

1. **Hint extraction:** read the cluster for signs of hidden paths: replica counts, StatefulSet roles, Services with several backends, database operators, CronJobs, PodDisruptionBudgets, Lease objects for leader election, zone labels, and ConfigMaps and environment variables that name other hosts.
2. **Scenario generation:** map each kind of hint to candidate scenarios. A primary and replica suggests killing the primary; a CronJob suggests running it now; a zone label suggests cutting off that zone.
3. **Prioritisation strategies:** implement several and compare them: random order and exhaustive (baselines), hint-based ranking, coverage-guided (prefer scenarios likely to reveal new flows), and disruption-aware (prefer gentle failures first).
4. **Stopping rule:** decide when to stop, for example when several scenarios in a row reveal no new flows, or the disruption budget is spent.
5. **Generalisation:** add a second and a third app (Sock Shop, DeathStarBench, or an app we write) with their own failover and ground truth, so the method is not tuned to one app.
6. **Write as we go:** draft the method and results sections of the thesis from the experiment log.

**Deliverables:** the smart Exerciser in the CLI, results comparing strategies across at least three apps, and draft method and results chapters.

**Done when:** the results meet the targets written in the Phase 5 evaluation plan, for example finding as many failover flows as exhaustive injection with clearly fewer injections, and the result holds on every app.

## Stage 4: Make it a product

**Purpose:** make the tool safe and pleasant for other people to use. These phases start after Gate C and run **in parallel with Phase 9**: while one member drives the research, the other two build these. They depend on the Phase 5 data formats, not on the research being finished.

### Phase 10: Safety gate (about 3 weeks)

**Goal:** no generated policy reaches a cluster without being checked and reviewed.

**Learn first:** GitHub Actions, GitOps with ArgoCD or Flux, Kyverno or OPA policies, and Cilium policy audit mode.

**Tasks:**

1. `tool diff`: compare a new policy with the current one in plain language (rules added, removed, or widened).
2. Audit-mode replay: apply the policy in audit mode in a staging copy, replay the failure scenarios, and list flows that would have been dropped.
3. Static checks: run Kyverno or kube-linter rules on generated policies, for example no rule allows all traffic and DNS is always allowed.
4. Pull-request flow: `tool propose` commits the policy to a Git repository and opens a pull request with the diff and a risk report as its description.
5. Connect ArgoCD or Flux so a merged pull request is applied to the cluster automatically.

**Deliverables:** the commands above, a GitHub Actions workflow, and an example policy repository.

**Done when:** a policy that would block a failover path is flagged in its pull request before merge, and a safe one is applied automatically after merge.

### Phase 11: Runtime guard (about 3 weeks)

**Goal:** if a failover path is blocked in production anyway, we notice within seconds and can recover.

**Learn first:** Hubble drop events, Kubernetes event watching, Prometheus alerting rules, and Alertmanager.

**Tasks:**

1. Watch Hubble for flows dropped by policy.
2. Correlate each drop with failure signals in the same time window: pod restarts, node or zone loss, database role changes, and Chaos Mesh events.
3. Classify drops: "dropped during a failure" (likely a missed failover path) or "dropped in normal operation" (likely an attack or a misconfiguration).
4. Alert with evidence: the flow, the rule that dropped it, and the failure it coincided with.
5. Optional emergency allow: a temporary rule that expires automatically and is written to an audit log.
6. Send missed paths back to the Learner, so the next policy includes them.

**Deliverables:** `tool guard` (later part of the operator), alert rules, and an example Grafana panel.

**Done when:** in a test where we deliberately delete one failover rule and trigger that failover, the guard raises a correctly classified alert, and the missed path appears in the next generated policy.

### Phase 12: Operator (about 4–5 weeks)

**Goal:** the tool runs inside the cluster and is configured the Kubernetes way, with YAML resources instead of commands.

**Learn first:** the Kubebuilder book, custom resource definitions, the reconcile loop, controller-runtime, and Helm chart writing.

**Tasks:**

1. Scaffold the operator with Kubebuilder.
2. Define custom resources, for example `LearningSession` (what to learn, for how long, and injection settings) and `FailoverScenario` (a scenario written by a user).
3. Move the Learner, Exerciser, and guard logic from the CLI into shared Go packages used by both the CLI and the operator.
4. Implement reconcile: start a session, track its progress in the resource's status, and write the output policy or open the pull request.
5. Package everything as a Helm chart: operator, permissions (RBAC), and default settings.
6. Write install and usage documentation.

**Deliverables:** `operator/`, the Helm chart, and documentation.

**Done when:** on a fresh cluster, `helm install` plus one `LearningSession` resource produces a policy for a demo app without using the CLI.

### Phase 13: Explainability dashboard (about 2–3 weeks)

**Goal:** anyone can see at a glance which paths exist, which only appear during failures, and why each rule exists.

**Learn first:** React basics, a graph library (Cytoscape.js or D3), and a small Go HTTP API.

**Tasks:**

1. Add a small API in the tool that serves flows, rules, and scenarios.
2. Build a service-graph page: normal flows and failover-only flows are drawn differently.
3. Let the user click a rule or edge to see its provenance: the scenario and the flows that justified it.
4. Add a session page: scenarios run, new flows found per scenario, and progress of a learning session.

**Deliverables:** `dashboard/` and screenshots for the thesis.

**Done when:** someone outside the team can answer "why is this connection allowed?" for any rule using only the dashboard.

## Stage 5: Finish

**Purpose:** the last stage freezes features, produces the final numbers, and turns everything into a thesis, a demo, and a public release. Leave real time for it: writing always takes longer than planned.

### Phase 14: Underlay extension, stretch (about 4–6 weeks, only if ahead of schedule)

**Goal:** show the same method works on the physical network, not just inside Kubernetes.

**Learn first:** Containerlab, FRR routing, Linux firewalls (nftables), keepalived for VRRP, Batfish, and Ansible or Nornir.

**Tasks:**

1. Build a small emulated campus or data-centre topology in Containerlab: two firewalls in an active/standby pair with VRRP, routers running FRR, and the Kubernetes cluster behind them.
2. Define failover scenarios for the underlay: kill the active firewall, cut an uplink, and fail over to a second site.
3. Collect flows at the firewalls (nftables logs or flow export) during learning, with the same Exerciser driving the failures.
4. Generate firewall rules or ACLs with provenance, and check them with Batfish.
5. Show that a firewall rule set learned without injection breaks after firewall failover, and ours does not.

**Deliverables:** `underlay/` topology and scripts, plus one extra results table.

**Done when:** the before-and-after comparison holds on the emulated topology. If time runs short, drop this phase without affecting the rest.

### Phase 15: Final evaluation and feature freeze (about 3–4 weeks)

**Goal:** final, trustworthy numbers on a frozen version of the tool.

**Tasks:**

1. Declare a feature freeze: from now on, only bug fixes. Tag the release candidate in Git.
2. Run the full evaluation plan on all apps, baselines, and strategies, with enough repetitions to report averages and spread.
3. Measure overhead: CPU and memory of the agents, time to learn, and disruption caused during learning.
4. Run the end-to-end scenarios across all modules: learn, exercise, gate, enforce, guard, relearn.
5. Write "threats to validity": where the results might not hold, such as emulated zones, small apps, or one CNI only.
6. Ask someone outside the team to install the tool from the documentation alone, and fix whatever confuses them.

**Deliverables:** final results with charts, the release-candidate tag, and an installation test report.

**Done when:** every number planned for the thesis comes from a recorded run on the frozen version.

### Phase 16: Thesis, demo and release (about 4–6 weeks, writing starts earlier)

**Goal:** a finished thesis, a convincing demo, and a public open-source release.

**Tasks:**

1. Finish the thesis: introduction and motivation (Phase 4 result), related work (Phase 2 table), design (Phase 5), implementation, evaluation (Phases 9 and 15), limitations and future work.
2. Prepare a live demo with a recorded backup video: install, learn with injections, kill the primary database live, show that the failover still works, then show a baseline policy failing the same test.
3. Prepare slides and rehearse the defence, including hard questions about novelty and threats to validity.
4. Release the project: clean the repository, write the README, add a licence, tag version 1.0, and publish the Helm chart.
5. If results are strong, ask the advisor about a workshop paper or a student research competition.

**Deliverables:** thesis, slides, demo video, and a public repository with release 1.0.

**Done when:** the thesis is submitted, the defence is done, and the release is public.

## Risks

These are the problems most likely to surprise us deep into development. Review this table at every gate and add new risks as they appear.

| Risk | Early sign | What we do | Phase it bites |
| --- | --- | --- | --- |
| Laptops too weak for the full testbed | Cluster pods stuck in Pending; machine freezes during experiments | Check RAM in Phase 0; use one shared lab PC or server, or cloud credits; keep the testbed minimal | 1, 3 |
| Better labels alone solve most cases | The baseline with unstable labels removed survives most scenarios | Include many paths that normal traffic never shows; count identity generalisation as part of the contribution; report both effects separately | 4, 7, 9 |
| A policy silently enforces nothing | No errors and no drops, but an outsider can still connect | Check enforcement on every pod before each run; configure which labels Cilium uses | 4, 6, 8 |
| Someone already published the idea | A close match in the Phase 2 search | Gate A: pivot to a neighbouring idea before coding, or narrow the claim to what is still new | 2 |
| The problem does not reproduce (not seen in the early test; recheck on larger apps) | Baselines happen to allow failover flows | Gate B: try more realistic failovers and shorter learning windows; if it still never happens, rethink | 4 |
| Demo apps have no real failover | Only pod restarts, no new paths | Budget Phase 3 for adding failover on purpose; write one small app of our own if needed | 3 |
| Ground truth is wrong or incomplete | Unexplained flows in Hubble | Build ground truth from manifests and manual triggering; review it as a team; version it in Git | 3, 8 |
| Hubble misses or mislabels flows | Flows to IPs with no labels; missing short-lived connections | Test Hubble coverage early in Phase 6; fall back to our own eBPF capture only if needed | 6 |
| Results vary between runs | Same experiment, different numbers | At least three repetitions; fixed versions of every tool; record configuration per run | 4, 8, 15 |
| Timing traps around failures | Flows after recovery (failback, re-sync) not captured | Wait for full recovery before ending a scenario; observe a cool-down window | 7 |
| Fault injection breaks the testbed permanently | Cluster does not recover after a scenario | Recovery check before the next scenario; recreate the testbed from scripts in minutes | 7, 9 |
| Overfitting to one app | Smart Exerciser only works on Online Boutique | Add a second and third app in Phase 9; never tune on the final evaluation apps | 9 |
| Tool versions change mid-project | An upgrade breaks Cilium, Chaos Mesh, or kind | Pin every version in the testbed scripts; upgrade only deliberately | All |
| Scope creep | Dashboard or operator work delaying research | Minimum scope is Phases 0–9, the static checks and diff from Phase 10, and Phases 15–16; everything else is optional | 10–14 |
| Uneven learning across the team | One member blocked waiting for another's skill | Phase 1 exercises for everyone; pair programming on unfamiliar parts; share cheat sheets | 1, 6–13 |
| Writing left too late | No draft text by Phase 15 | Draft each thesis chapter at the end of the phase that produces it | 9, 16 |
| Course deadlines differ from this plan | Proposal or progress report due earlier | Map phases onto the official KMITL calendar in Phase 0 and adjust durations | 0 |

## Minimum viable project

If time or energy runs short, this is the smallest version that is still a complete project: **Phases 0 to 9, the static checks and diff from Phase 10, and Phases 15 and 16.** Phases 11 to 14 strengthen the project but can be cut without breaking the story.

## Learning map

Learn each skill just before the phase that needs it, not all at once. "Everyone" skills are covered in Phase 1; the rest belong to the module owner, following the team split in the idea-exploration document (person 1: Exerciser and benchmark; person 2: Learner and dashboard; person 3: safety gate and runtime guard).

| Skill | First needed | Who learns it | Start here |
| --- | --- | --- | --- |
| Git and pull requests | Phase 0 | Everyone | [GitHub Docs](https://docs.github.com/) |
| Linux networking basics | Phase 1 | Everyone | Course notes, `man ip`, `man tcpdump` |
| Docker | Phase 1 | Everyone | [Docker docs](https://docs.docker.com/) |
| Kubernetes basics and Helm | Phase 1 | Everyone | [Kubernetes docs](https://kubernetes.io/docs/home/), [kind](https://kind.sigs.k8s.io/), [Helm docs](https://helm.sh/docs/) |
| Kubernetes NetworkPolicy | Phase 1 | Everyone | [Network Policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/) |
| Cilium and Hubble | Phase 1 | Everyone, deeply: person 2 | [Cilium docs](https://docs.cilium.io/) |
| Chaos engineering and Chaos Mesh | Phase 1 | Everyone, deeply: person 1 | [Principles of Chaos](https://principlesofchaos.org/), [Chaos Mesh docs](https://chaos-mesh.org/docs/) |
| Go | Phase 1 | Everyone | [A Tour of Go](https://go.dev/tour/) |
| Prometheus and Grafana | Phase 1 | Everyone, deeply: person 3 | [Prometheus docs](https://prometheus.io/docs/introduction/overview/) |
| eBPF concepts | Phase 1 (reading) | Person 2 | [ebpf.io](https://ebpf.io/what-is-ebpf/) |
| Reading papers, Zotero | Phase 2 | Everyone | Advisor's guidance; [Zotero](https://www.zotero.org/) |
| Database replication (Redis Sentinel, PostgreSQL) | Phase 3 | Person 1 | [Redis Sentinel](https://redis.io/docs/latest/operate/oss_and_stack/management/sentinel/), [CloudNativePG](https://cloudnative-pg.io/) |
| Load testing (k6 or Locust) | Phase 3 | Person 1 | [k6 docs](https://grafana.com/docs/k6/latest/) |
| client-go and the Hubble API | Phase 6 | Person 2 | [client-go](https://github.com/kubernetes/client-go) |
| Python for data analysis | Phase 8 | Person 1 | pandas and matplotlib documentation |
| GitHub Actions, ArgoCD or Flux | Phase 10 | Person 3 | [Argo CD docs](https://argo-cd.readthedocs.io/) |
| Kyverno or OPA | Phase 10 | Person 3 | [Kyverno docs](https://kyverno.io/docs/) |
| Kubebuilder and operators | Phase 12 | Persons 2 and 3 | [The Kubebuilder Book](https://book.kubebuilder.io/) |
| React and a graph library | Phase 13 | Person 2 | React documentation, Cytoscape.js |
| Containerlab, FRR, keepalived, Batfish | Phase 14 | Whoever takes the stretch | [Containerlab](https://containerlab.dev/), [Batfish](https://github.com/batfish/batfish) |

A good habit: when you learn something, add a short cheat sheet to the repository under `learning/`. Teammates then learn it in an hour instead of a week.
