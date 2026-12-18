# Final year project: idea exploration

**Dec 11, 2026 · @Nathanol · Evidence updated Dec 17, 2026**

> **Purpose.** This document records how we chose our project direction, why we set aside six alternatives, and how the surviving idea would work. It is a team decision document and an early feasibility study, not a completed literature review.

## Contents

- [Summary](#summary)
- [Discarded ideas](#discarded-ideas)
- [Candidate idea: failover-aware least-privilege policy](#candidate-idea-failover-aware-least-privilege-policy)
- [How the system works](#how-the-system-works)
- [Tools we will likely use](#tools-we-will-likely-use)
- [Subject areas and what to study](#subject-areas-and-what-to-study)
- [Open questions and next steps](#open-questions-and-next-steps)
- [Sources](#sources)

## Summary

Our candidate core project is **failover-aware least-privilege network policy**: a tool that learns which services may talk to each other, deliberately injects failures while it learns, and writes rules for the workload rather than for one particular pod. The aim is a security policy that does not block legitimate backup paths during an outage.

We compared six directions against existing products and academic papers. Five are already well covered by industry or research, so we set them aside. The sixth was mostly integration work with little that was new. This candidate survived because security-policy research and fault-injection research exist separately and, as far as our search shows, no one has combined them.

We have since tested the core problem (Dec 17, 2026). In a small Kubernetes testbed, policies that kguardian and Inspektor Gadget learned from normal traffic broke all four failure scenarios we tried, in 3 of 3 rounds. The experiment also showed that injecting failures is only half of the fix. Section [What our first experiment showed](#what-our-first-experiment-showed) explains the results and their limits.

This document is for the team to decide on. It covers the discarded ideas and why we dropped them, the problem the candidate solves, how the system would work, the tools we would use, and the subject areas we need to study. The companion [development plan](<Development plan failover-aware policy project.md>) turns the idea into phases; the [experiment README](README.md) contains the method, evidence, and reproduction steps.

**Novelty caveat.** The searches behind this document were web searches, not a full literature review. The novelty of the candidate still needs a proper check on Google Scholar, IEEE Xplore, and the ACM Digital Library before we commit.

## Discarded ideas

We considered six other directions and dropped them: five because strong existing work already covers them, and one because it was mostly integration work with little that was new. The table gives the short reason for each; the sections below give the fuller comparison.

| Discarded idea | Area | Main reason dropped |
| --- | --- | --- |
| Network as code with digital-twin validation | Networking, automation | Sold as products (Nokia EDA, Cisco Network as Code) and available for free in Batfish |
| Resilience-tested network changes | Networking, verification | Covered by Batfish, QARC, Jingubang, YU, Velo, and Chaos-Netlab |
| Intent mining for legacy networks | Networking, research | Six years of research (Config2Spec, Anime, NetMiner, Diffy) |
| Self-healing infrastructure (AIOps) | Cloud, DevOps | Many tools already exist: HolmesGPT, Kubernaut, Komodor, and OpsGentic |
| Cross-layer root cause: is it the network or the app? | Networking, observability | Covered by 007, DeepFlow, Isovalent, and Kentik Kube |
| Internal developer platform (GitOps) | DevOps, cloud | Mostly gluing existing tools; Backstage, Port, and Humanitec already exist |

### 1. Network as code with digital-twin validation

- **What it is:** A network change (a VLAN, ACL, or routing tweak) is written as code, like software.
- **What it does:** Before the change reaches real devices, the system builds a copy of the network and checks that the change does not break anything. Only changes that pass are pushed.
- **How it is done:** Configs live in Git. A pipeline spins up a virtual copy of the network in Containerlab, checks it with Batfish, and pushes the change with Ansible or Nornir.
- **Why we dropped it:** This exists as commercial products. [Nokia EDA](https://www.nokia.com/data-center-networks/data-center-fabric/event-driven-automation/) ships an integrated digital twin for simulating changes and planning rollbacks before production. Cisco Network as Code does the same job, and open-source [Batfish](https://github.com/batfish/batfish) already does pre-deployment validation for free.

### 2. Resilience-tested network changes

- **What it is:** An upgrade of idea 1: instead of only asking "does the change work?", ask "does it still work when things fail?"
- **What it does:** The digital twin breaks links, kills nodes, and floods traffic on purpose. A change that works normally but makes the network fragile is rejected.
- **How it is done:** Failure scenarios run against the emulated network, or formal tools compute link load under every combination of failures.
- **Why we dropped it:** This is the most researched of all our ideas. Batfish already checks reachability after any single link or device failure. A line of papers verifies link overload under failures: [QARC](https://dl.acm.org/doi/abs/10.1145/3385412.3385976) (PLDI 2020), Jingubang, [YU](https://dl.acm.org/doi/10.1145/3651890.3672246) (SIGCOMM 2024, used daily on Alibaba's WAN), and [Velo](https://nsg.ee.ethz.ch/files/public/slides/2025-04-30-velo-nsdi_1.pdf) (NSDI 2025). On the emulation side, [Chaos-Netlab](https://github.com/angelol2003l-glitch/chaos-netlab) does chaos testing in Containerlab with CI/CD, and [Aether](https://arxiv.org/html/2604.18233v1) uses AI agents on a digital twin to validate changes.

### 3. Intent mining for legacy networks

- **What it is:** Most real networks have no written description of what they are supposed to do, just years of accumulated config.
- **What it does:** The tool reads configs and traffic and proposes intents in plain language, such as "VLAN 30 never reaches VLAN 10". A human confirms them, and they become regression tests.
- **How it is done:** Simulate or verify the network from its configs, then search for properties that always hold.
- **Why we dropped it:** [Config2Spec](https://www.usenix.org/conference/nsdi20/presentation/birkner) (ETH Zürich, NSDI 2020) already mines a network's formal specification from its configs, including under link failures, at more than 150 routers. [Anime](https://arxiv.org/pdf/2002.02423) mines intents from forwarding behaviour. [NetMiner](https://xjtu-netverify.github.io/papers/NetMiner/NetMiner_ICNP.pdf) and Microsoft's [Diffy](https://www.microsoft.com/en-us/research/uploads/prodnew/2024/04/diffy_pldi_2024.pdf) followed, and LLM-based intent recovery was presented at IETF in 2026. These are formal-methods teams with years of head start.

### 4. Self-healing infrastructure (AIOps)

- **What it is:** A system that detects problems in a cluster and fixes them automatically.
- **What it does:** An alert fires, the system finds the root cause, and it restarts, scales, rolls back, or reroutes.
- **How it is done:** Collect metrics, logs, and traces (Prometheus, OpenTelemetry), detect anomalies, and run remediation through Kubernetes or GitOps.
- **Why we dropped it:** It is crowded in both open source and industry. [HolmesGPT](https://brainupgrade-in.github.io/blog/posts/aiops-kubernetes-observability-2026.html) (CNCF Sandbox), [Kubernaut](https://jordigilh.github.io/kubernaut-docs/v1.4/), [OpsGentic](https://awesome.ecosyste.ms/projects/github.com%2Flehuannhatrang%2Fopsgentic), and [Komodor](https://www.helpnetsecurity.com/2025/11/05/komodor-platform-self-healing-and-cost-optimization-capabilities/) all go from alert to root cause to fix, and Datadog and Dynatrace sell the same.

### 5. Cross-layer root cause: is it the network or the app?

- **What it is:** When a service slows down, decide whether the code or the physical network is at fault.
- **What it does:** It joins application signals with network-device signals and points at the guilty layer with evidence.
- **How it is done:** eBPF on each node collects per-connection TCP signals (retransmits, RTT). Switches report telemetry over gNMI or SNMP. Each flow is mapped onto its physical path.
- **Why we dropped it:** Microsoft's [007](https://www.usenix.org/conference/nsdi18/presentation/arzani) (NSDI 2018) already blames links using TCP retransmissions, from the end hosts alone. [DeepFlow](https://mmlab.snu.ac.kr/wp-content/uploads/2025/06/5BSIGCOMM27235D20Network-Centric20Distributed20Tracing20with20DeepFlow20Troubleshooting20Your20Microservices20in20Zero20Code-20250609-073054.pdf) (SIGCOMM 2023, open source) removes network blind spots in microservice tracing. [Cross-Layer Telemetry](https://orbi.uliege.be/bitstream/2268/261480/1/paper.pdf) (2021) merges in-band network telemetry with application traces. [Isovalent with Splunk](https://www.splunk.com/en_us/blog/observability/advanced-network-traffic-analysis-with-splunk-and-isovalent.html) and [Kentik Kube](https://kentik.com/blog/kentik-kube-extends-network-observability-to-kubernetes-deployments) sell it. A small version can still serve as a support module (see [Runtime guard](#4-runtime-guard-after-deployment)).

### 6. Internal developer platform (GitOps)

- **What it is:** A self-service layer on top of Git and Kubernetes for developers.
- **What it does:** A developer asks for "a Go service with Postgres and a public URL" and gets the repo, CI, database, secrets, DNS, and dashboards created for them, with the organisation's rules enforced.
- **How it is done:** A Backstage-style portal, ArgoCD or Flux for GitOps, Terraform for infrastructure, and OPA or Kyverno for policy. GitOps differs from plain GitHub Actions: Actions runs a script once when something happens, while a GitOps controller keeps comparing the live cluster with the repo and puts it back if they drift.
- **Why we dropped it:** Backstage, Port, Humanitec, and Kratix already exist, and the work would be mostly connecting existing tools. It is good job training but weak as something new.

### Not shortlisted

Three early ideas were not taken further: DDoS detection in the switch data plane with P4 or SDN, a LoRaWAN sensor network with an edge Kubernetes cluster, and an LLM network-troubleshooting assistant. They were not checked against existing work.

## Candidate idea: failover-aware least-privilege policy

**The problem.** Security policies learned from traffic block legitimate backup paths, so they break systems at the exact moment those systems are failing over.

**Pitch:** *Traffic-learned policies are blind to failover paths, and tie the paths they do see to pods that will be replaced. We find the hidden paths with fault injection and write rules that still match after a failover, so least-privilege policies don't cause the next outage.*

### Background: least privilege and microsegmentation

Zero-trust security says every service may talk only to the services it needs, and everything else is blocked (default deny). In Kubernetes this is done with NetworkPolicy or CiliumNetworkPolicy; on a physical network, with firewall rules and ACLs between segments. This is called microsegmentation. If an attacker takes over one service, they cannot move sideways to the rest.

Writing these rules by hand is slow and error-prone: even a small application produces hundreds of flows. So tools now **learn** the policy. They watch real traffic for a while, usually with eBPF, and write an allow-list of every flow they saw. Examples are [kguardian](https://github.com/kguardian-dev/kguardian), [ARMO](https://hub.armosec.io/docs/network-policy), [Sysdig](https://docs.sysdig.com/en/sysdig-secure/network-policy-generation/), and [Inspektor Gadget](https://kccncna2022.sched.com/event/182GW/using-the-ebpf-superpowers-to-generate-kubernetes-security-policies-mauricio-vasquez-bernal-alban-crequy-microsoft).

For this document, a **flow** is an observed communication from a source to a destination on a port and protocol. A **workload** is the application unit, such as a Deployment, StatefulSet, or CronJob, rather than one particular pod. A policy rule usually consists of a **selector**, which decides which workloads the rule matches, and the ports and protocols it allows. A rule can be correct about the port and still fail if its selector matches only a pod that no longer exists.

### The flaw: two ways a learned policy blocks failover

A traffic-learned policy allows only what matches its rules. Two independent problems can make a legitimate failover flow fail to match:

**Cause A: the path was never seen.** A learned policy allows only flows that appeared during the observation window. Some legitimate flows are rare and almost never appear:

- **Failover:** the app switches to the standby database only when the primary dies.
- **Disaster recovery:** traffic moves to another zone or site only during an outage.
- **Scheduled jobs:** a backup or batch job that runs weekly or monthly.
- **Recovery logic:** retries to a fallback service, leader election after a node crash.

**Cause B: the path was seen, but the rule is too specific.** The tools copy the labels of the pods they saw, including labels that name one pod, role, or job run, such as `pod-name: redis-0`, `instanceRole: primary`, or a job's `controller-uid`. After a failover a different pod does the same job, and the rule no longer matches. Our experiment found this cause; it was not in the first version of this document.

| Cause | What goes wrong | Examples from our testbed | What fixes it |
| --- | --- | --- | --- |
| **A: Coverage gap** | The flow never occurred while the learner was watching, so no rule allows it | Payment disaster recovery; the nightly backup job | Observe the system while the relevant path is active, for example during an injected failure |
| **B: Identity too specific** | The flow was observed, but the selector names one pod, revision, role, or job run that changes at failover | Redis failover (`pod-name` and similar); PostgreSQL failover (`instanceRole` and similar) | Use workload-stable selectors; removing unstable labels fixed both database cases without injection |

Either way the flow is not allowed, so it gets blocked. Nobody notices until a real failure happens. Then the failover path is denied, and a partial outage turns into a full one, caused by the security tool.

The problem is acknowledged in research and industry. A [2026 paper on IoT policy generation](https://arxiv.org/pdf/2609.31594) notes that traffic-based tools only see communications that occur during observation. One vendor guide calls policies that break legitimate flows the [top reason microsegmentation projects fail](https://www.netpilot.io/blog/zero-trust-microsegmentation-guide), and a hospital group only trusted its segmentation after [forcing outages across five hospitals](https://nhimg.org/articles/hospital-microsegmentation-is-only-real-when-tested-under-outage).

### What our first experiment showed

We built a small shop app with real failover: Redis Sentinel; PostgreSQL with the CloudNativePG operator; a payment service with a disaster-recovery copy; and a nightly backup CronJob. Both tools learned from 5 minutes of healthy traffic. We then enforced their policies and triggered each failure. Each of the 3 rounds learned again from scratch. Both tools gave the same result in every cell, shown as rounds survived:

| Policy learned from | Payment DR | Redis failover | PostgreSQL failover | Nightly backup |
| --- | --- | --- | --- | --- |
| No policy (control) | 3/3 | 3/3 | 3/3 | 3/3 |
| Normal traffic, tool output as is | **0/3** | **0/3** | **0/3** | **0/3** |
| Normal traffic, unstable labels removed | **0/3** | 3/3 | 3/3 | **0/3** |
| Failures injected, tool output as is | 3/3 | 3/3 | **0/3** | **0/3** |
| Failures injected, unstable labels removed | 3/3 | 3/3 | 3/3 | 3/3 |

**How to read the rows.** "Tool output as is" is the generators' untouched output, called **raw** in the experiment. "Unstable labels removed" is a **stable** variant in which the test harness deletes labels naming one pod, revision, job run, or database role, and changes nothing else. "Failures injected" means the tools kept watching while each failure was triggered once with no policy enforced. A surviving round met the user-error threshold in the final part of the measurement window; for the backup, the job also had to succeed. The [README](README.md#method) gives the exact definitions.

- **The core claim holds.** Redis and PostgreSQL promoted their standby correctly, and then the policy blocked the app from reaching it. About 99% of requests failed until the failure ended.
- **Payment DR and the backup are cause A.** Only observing the path fixes them. Removing unstable labels alone did not help, and injection had to be combined with stable selectors to make the backup survive.
- **Redis and PostgreSQL are cause B.** Removing the unstable labels fixes them with no fault injection.
- **Injection alone is not enough.** Even after seeing the backup run, both tools wrote a rule for that one job, so the next night's backup was still blocked. After observing the PostgreSQL failover, the raw rule still named the new primary with its old `replica` role, so that scenario also stayed broken.
- **The backup fails silently.** Its failure did not produce failed user requests: the requests succeeded, but the backup job did not. A user-facing error metric alone would miss it.

**Limits.** The experiment used one small app, one node, two tools, and failures we chose ourselves. It shows that the problem happens, not how common it is. The unstable labels were removed using a list written by hand for this app. Code, raw data, method, and the full results are in the `CEPP_testing` repository; start with its [experiment README](README.md) and then the [generated results summary](results/SUMMARY.md).

### What exists, and the gap

| Area | Existing work | What it lacks |
| --- | --- | --- |
| Policy from observed traffic | kguardian, ARMO, Sysdig, Inspektor Gadget | Misses flows that did not occur while watching, and ties rules to labels that change at failover. We tested this limitation for kguardian and Inspektor Gadget only |
| Policy from code or config | [AutoArmor](https://www.usenix.org/conference/usenixsecurity21/presentation/li-xing) (USENIX Security 2021), [AutoSeg](https://www.sciencedirect.com/science/article/abs/pii/S0167404825002809), [KubeGuard](https://arxiv.org/pdf/2509.04191) | Can find fallback paths written in the code or config, so it does not share cause A for those paths. It should miss paths created by infrastructure, such as database replication and operators; this is our reasoning, not a tested result |
| Fault injection to find hidden paths | [Filibuster](https://christophermeiklejohn.com/publications/filibuster-socc-2021.pdf), [Reynard](https://dl.acm.org/doi/10.1145/3744916.3773193), chaos engineering | Built for resilience testing, not for building security policy |

**A correction on AutoArmor.** It reads source code and never watches traffic, so "it did not see the failover" is not a fair criticism. Its paper reports identifying 100% of the TCP requests in its test apps. It would probably find our payment fallback, because that is in the app's code. We found no public release, so we could not test it. Its authors already point out that history-based methods need sufficient historical data to be complete. The observation problem itself is therefore known; what we claim as new is the solution that combines failure injection with identity generalisation.

**The gap is the combination:** **inject failures on purpose while the policy is being learned, and generalise the identities seen**, so failover flows end up in the allow-list and still match next time. We found no paper that does this. It sits where security and reliability conflict: security wants fewer paths, while failover needs extra ones.

### Research question

> How can we discover the most hidden failover paths with the fewest and least disruptive fault injections, turn them into rules that still match after a failover without allowing too much, and how much does that reduce legitimate traffic blocked during failures compared with existing tools?

This makes the project half research and half engineering: a new method we can measure, delivered as a tool other people can install. The question has three parts:

1. **Discovery:** choose failures that reveal hidden paths while limiting the number of injections and the disruption they cause.
2. **Policy quality:** turn what was observed into rules that match the next failover without over-permitting unrelated traffic.
3. **Outcome:** measure how much legitimate traffic is blocked during failures compared with existing tools.

## How the system works

The system runs as one loop: learn the traffic, exercise failures, validate the policy, enforce it, watch for mistakes, and relearn. Two modules are the research core; the rest make it safe to use and prove that it works.

| Step | What happens | Main module |
| --- | --- | --- |
| 1. Learn | Observe normal traffic and record legitimate flows. | Learner |
| 2. Exercise | Trigger failures that expose paths normal traffic does not use, so the Learner can observe them. | Exerciser |
| 3. Write the policy | Turn observed flows into a least-privilege policy whose rules match the workload, not one instance. | Learner |
| 4. Validate before deployment | Replay failures in staging or audit mode and report what the proposed policy would block. | Safety gate |
| 5. Enforce and operate | Apply the reviewed policy through GitOps and run it in the cluster. | Safety gate and operator |
| 6. Watch and feed back | Correlate policy drops with failures, alert, and send missed paths back to the Learner. | Runtime guard |

Steps 1 to 3 are the repeating research loop; it continues until injections stop revealing new flows. The remaining steps make the result safe to deploy and feed paths missed in production back to the start.

### Core modules

#### 1. Learner

eBPF agents on every node record each flow between services: who, to whom, and on which port. From these flows the Learner writes the smallest policy that still allows all of them, as Kubernetes NetworkPolicy or CiliumNetworkPolicy. Rules must name the workload, not one pod, revision, role, or job run. Deciding which labels are safe to keep, for apps we have never seen, is part of the research. Every rule keeps its reason, for example "seen in normal traffic" or "seen only when the primary database failed".

#### 2. Exerciser (the research heart)

The Exerciser decides which failures to inject so that hidden paths appear while the Learner watches. It works as follows:

1. Read the cluster for hints of hidden paths: replica counts, standby services, CronJobs, PodDisruptionBudgets, leader election.
2. Plan injections: kill the primary database, cut a zone off, run a CronJob early, or make a dependency time out.
3. Run them one at a time, safely, and record the new flows the Learner sees.
4. Stop when new injections no longer reveal new flows.

The open question we defend in the thesis is which injections to choose, and in what order, to find the most paths with the least disruption.

### Support modules

#### 3. Safety gate (before deployment)

Before a policy goes live, the gate replays the failure scenarios in staging, or runs the policy in audit mode, where Cilium logs what would be dropped without blocking it. It reports, for example, "this policy would block 2 flows during scenario X". Each policy change arrives as a GitOps pull request with a readable diff and a risk report.

#### 4. Runtime guard (after deployment)

The guard watches for dropped packets in production (Hubble or eBPF drop events) and checks whether a drop happened during a failure event. If a failover path was blocked anyway, it alerts with evidence, can open a time-limited emergency allow rule with an audit trail, and sends the missed path back to the Learner. This is a narrow version of the discarded cross-layer idea, limited to one question: was this drop caused by our policy during a failover?

#### 5. Benchmark and evaluation harness

The benchmark provides demo applications with real failover configured, such as [Online Boutique](https://github.com/GoogleCloudPlatform/microservices-demo), Sock Shop, and possibly DeathStarBench, plus a catalogue of failure scenarios and scripts that score each policy. We found no public benchmark for "does a generated policy survive failover", so releasing one is a small contribution in itself.

#### 6. Explainability dashboard

The dashboard is a service graph that draws normal flows and failover-only flows differently. Clicking a rule shows the scenario that justified it. It is cheap to build and carries the demo.

#### 7. Underlay extension (stretch)

The same method applied to the physical network: check or generate firewall and switch ACLs so that when HSRP or VRRP moves traffic to a backup firewall, or to a disaster-recovery site, the rules still allow it. This sets us apart from pure Kubernetes projects and suits a networking-focused team member.

**Minimum scope.** If we must cut scope, modules 1, 2, 3, and 5 are the minimum. Modules 4, 6, and 7 strengthen the project but can be dropped. The [development plan](<Development plan failover-aware policy project.md#minimum-viable-project>) expresses the same priority in phases.

### How we measure success

| Metric | What it shows | Compared against |
| --- | --- | --- |
| Legitimate flows blocked during injected failures | The main claim: fewer outages caused by policy | kguardian and Inspektor Gadget policies, both as generated and with unstable labels removed |
| Over-permission (allowed flows never used) | That we did not just open everything, including by generalising labels too far | The same baselines |
| Injections needed and learning time | How efficient the Exerciser is | Random or exhaustive injection |
| Disruption during learning | Whether it is safe to run | Error rate with no injection |

The baseline with unstable labels removed matters most. It fixed Redis and PostgreSQL with no injection, so comparing only against raw tool output would give injection credit it did not earn. The benchmark therefore needs plenty of cause A paths.

### Possible team split

| Person | Owns | Skills it builds |
| --- | --- | --- |
| 1 | Exerciser (2) and benchmark scenarios (5) | Chaos engineering, experiment design, and research writing |
| 2 | Learner (1) and dashboard (6) | eBPF, Go, policy synthesis, and front end |
| 3 | Safety gate (3) and runtime guard (4) | GitOps, CI/CD, and observability |

Everyone shares the evaluation. Module 7 goes to whoever finishes early.

## Tools we will likely use

The intended setup is a local Kubernetes cluster on a laptop or a few VMs. No physical lab hardware is needed unless we take on module 7. The [development plan](<Development plan failover-aware policy project.md>) checks laptop memory early and allows a shared lab server, spare PC, or cloud credits if the full cluster does not fit.

| Category | Tool | What we use it for | Module |
| --- | --- | --- | --- |
| Cluster | Kubernetes with kind, k3s, or minikube | The environment every module runs in | All |
| Cluster | Helm, kubectl | Install and inspect workloads | All |
| Networking (CNI) | Cilium | Enforces policies; provides audit mode and an eBPF data plane. In stock configuration it ignores labels such as `pod-template-hash` and `pod-name`, so some generated policies silently do nothing. Our experiment testbed configures Cilium to keep all labels so the policy comparison is fair | 1, 3, 4 |
| Observation | Hubble (Cilium) | Flow logs and drop events | 1, 4 |
| Observation | eBPF with bpftrace, libbpf, or cilium/ebpf (Go) | Custom flow capture if Hubble is not enough | 1 |
| Policy baselines | kguardian (needs Linux kernel 6.2+), Inspektor Gadget | Existing policy generators we compare against | 5 |
| Fault injection | Chaos Mesh or LitmusChaos | Kill pods, partition networks, add delay | 2 |
| Fault injection | Toxiproxy | Make one dependency time out or fail | 2 |
| GitOps | Git, GitHub Actions, ArgoCD or Flux | Policy changes as pull requests, applied automatically | 3 |
| Policy checks | Kyverno or OPA Gatekeeper, kube-linter | Validate generated policies before merge | 3 |
| Monitoring | Prometheus, Grafana, OpenTelemetry | Error rates and latency during experiments | 4, 5 |
| Demo apps | Online Boutique, Sock Shop, DeathStarBench | Benchmark targets with failover configured | 5 |
| Load | k6 or Locust | Generate realistic user traffic | 5 |
| Languages | Go (agents, controllers), Python (analysis, plots) | Writing the modules and the evaluation | All |
| Front end | React with a graph library (Cytoscape.js or D3) | Explainability dashboard | 6 |
| Physical network (stretch) | Containerlab, FRR, Batfish, Ansible or Nornir | Emulate firewalls, HSRP/VRRP failover, and check ACLs | 7 |

Cilium, Hubble, and Chaos Mesh are the three tools to learn first: they cover observing, enforcing, and breaking.

## Subject areas and what to study

The project is mainly **network security in cloud-native systems**, with reliability engineering as its second half. It touches networking, cloud, and DevOps, which fits a System and Network Infrastructure track.

| Subject | How much of the project | Key topics to study |
| --- | --- | --- |
| Network security | Core | Zero trust, least privilege, microsegmentation, firewall rules and ACLs, default deny |
| Cloud-native networking | Core | Kubernetes networking model, Services and DNS, CNI plugins, NetworkPolicy semantics, Cilium |
| Reliability engineering (SRE) | Core | Failover patterns (primary/standby, leader election, multi-zone), chaos engineering, blast radius |
| Linux and eBPF | High | How packets move through the kernel, eBPF hooks, flow tracing |
| DevOps and GitOps | Medium | CI/CD pipelines, pull-request workflows, ArgoCD or Flux, policy as code |
| Observability | Medium | Metrics, logs and traces; Prometheus, Grafana, OpenTelemetry |
| Research methods | Medium | Experiment design, baselines, measuring fairly, reading and citing papers |
| Classic networking | Stretch (module 7) | Firewall high availability, HSRP/VRRP, routing failover, data-centre and campus design |

### Suggested reading to start

- Kubernetes documentation on NetworkPolicy, then the Cilium getting-started guide with Hubble.
- Chaos Mesh documentation, and the principles of chaos engineering (Netflix's Chaos Monkey is the classic example).
- [AutoArmor](https://www.usenix.org/conference/usenixsecurity21/presentation/li-xing): the closest related paper on generating microservice policies.
- [Filibuster](https://christophermeiklejohn.com/publications/filibuster-socc-2021.pdf): the closest related paper on systematically injecting faults between microservices.
- The [kguardian](https://github.com/kguardian-dev/kguardian) repository: the kind of tool we want to beat.

## Open questions and next steps

### Evidence so far

- [x] Test whether the problem really happens. Yes, with kguardian and Inspektor Gadget (Dec 17, 2026). See [the experiment](README.md).

### Decisions for the team and advisor

- [ ] Decide whether generalising identities (cause B) is part of our contribution or only a requirement for the tool. The development plan now schedules identity generalisation in Phases 5, 6, and 7; what remains open is how we frame and evaluate it.
- [ ] Confirm the idea is new. A few web searches found no match, which is not enough. Search Google Scholar, IEEE Xplore, and the ACM Digital Library for "fault injection" with "network policy generation", "failover" with "microsegmentation", and "chaos engineering" with "zero trust". Check papers that cite AutoArmor and Filibuster.
- [ ] Decide the framing: a research project (a method and a measured result), an engineering project (a usable tool), or both as described above.
- [ ] Decide scope: the core idea alone, or the core with which support modules. Is module 7 (physical network) in or out?
- [ ] Find an advisor at KMITL who works on network security, cloud, or distributed systems, and test the pitch on them.
- [ ] Agree on the team split and who owns which module.

### Next actions

- [ ] Each member builds a small hands-on prototype: a kind cluster with Cilium and Hubble, Online Boutique deployed, one Chaos Mesh experiment, and one generated policy.
- [ ] Discuss other ideas in the same space if this one does not hold up: an IDS that mistakes a failover traffic surge for an attack, or firewall rules that break when traffic shifts to a backup path.

## Sources

### Related to the candidate idea

- [AutoArmor: Automatic Policy Generation for Inter-Service Access Control of Microservices](https://www.usenix.org/conference/usenixsecurity21/presentation/li-xing) (USENIX Security 2021)
- [AutoSeg: Automatic micro-segmentation policy generation via configuration analysis](https://www.sciencedirect.com/science/article/abs/pii/S0167404825002809)
- [KubeGuard: LLM-Assisted Kubernetes Hardening](https://arxiv.org/pdf/2509.04191)
- [kguardian](https://github.com/kguardian-dev/kguardian)
- [Filibuster: Service-Level Fault Injection Testing](https://christophermeiklejohn.com/publications/filibuster-socc-2021.pdf) (SoCC 2021)
- [Reynard: Automated Network-Level Fault Injection Testing of Microservice Architectures](https://dl.acm.org/doi/10.1145/3744916.3773193)
- [From Source Code to Network Profile: MUD profile generation](https://arxiv.org/pdf/2609.31594) (2026)

### Behind the discarded ideas

- [Config2Spec](https://www.usenix.org/conference/nsdi20/presentation/birkner) (NSDI 2020) and [Anime](https://arxiv.org/pdf/2002.02423)
- [YU: Verifying Traffic Load Properties under Arbitrary k Failures](https://dl.acm.org/doi/10.1145/3651890.3672246) (SIGCOMM 2024) and [QARC](https://dl.acm.org/doi/abs/10.1145/3385412.3385976) (PLDI 2020)
- [007: Democratically Finding the Cause of Packet Drops](https://www.usenix.org/conference/nsdi18/presentation/arzani) (NSDI 2018)
- [DeepFlow: Network-Centric Distributed Tracing](https://mmlab.snu.ac.kr/wp-content/uploads/2025/06/5BSIGCOMM27235D20Network-Centric20Distributed20Tracing20with20DeepFlow20Troubleshooting20Your20Microservices20in20Zero20Code-20250609-073054.pdf) (SIGCOMM 2023)
- [Nokia Event-Driven Automation](https://www.nokia.com/data-center-networks/data-center-fabric/event-driven-automation/)
- [Batfish](https://github.com/batfish/batfish)
