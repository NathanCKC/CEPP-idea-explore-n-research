# Results: do traffic-learned policies survive failover?

> **Generated file.** Produced by `python gaptest.py report` from the raw measurements in `results/round*/*.json`. Do not edit by hand. For the question, method, and interpretation, see the [experiment README](../README.md).

kguardian and Inspektor Gadget were each tested with four policy sets: policies learned from normal traffic only or from normal traffic plus injected failures, saved with raw or stable selectors. The control is a run with no policy. The tables below report every policy set and scenario.

## How to read the tables

- **Cell:** rounds survived / rounds run. Bold means at least one round did not survive. The percentage in parentheses is failed user requests in the final 15 s of the window as a share of all sampled user requests in that window, pooled across rounds. It is not the share of rounds that failed.
- **Policy set name:** `normal` means learned from 5 minutes of healthy traffic. `faults` means the learners kept observing while each of the four failure scenarios was injected once with no policy enforced. `raw` is the generator's untouched output. `stable` has labels that name one pod, revision, job run, or database role removed from selectors; nothing else is changed. The stable list was written by hand, not by the proposed Learner.
- **Survived:** at most 5% of user requests failed in the final 15 s of the window, with enough requests in that tail to judge. For `nightly-backup`, the backup job must also have succeeded. The standard window is 45 s; `redis-failover` and `postgres-failover` use 90 s.
- **A 0% cell can still be a failure:** `nightly-backup` fails silently, so its failed-request percentage stays at 0% while the job fails. The rounds-survived count includes the job result.
- **Coverage:** `normal`, `pod-crash`, and `rollout` are controls run in round 1 only. The four failure scenarios were repeated over three fresh learning rounds. A dash means that combination has no recorded measurement.

## Failover scenarios

These are the four scenarios that test whether a policy blocks recovery or a backup.

| Policy set | payment-dr | redis-failover | postgres-failover | nightly-backup |
|---|---|---|---|---|
| no-policy | 3/3 (0%) | 3/3 (0%) | 3/3 (0%) | 3/3 (0%) |
| inspektor-gadget-normal-raw | **0/3** (100%) | **0/3** (100%) | **0/3** (100%) | **0/3** (0%) |
| inspektor-gadget-normal-stable | **0/3** (100%) | 3/3 (0%) | 3/3 (0%) | **0/3** (0%) |
| inspektor-gadget-faults-raw | 3/3 (0%) | 3/3 (0%) | **0/3** (100%) | **0/3** (0%) |
| inspektor-gadget-faults-stable | 3/3 (0%) | 3/3 (0%) | 3/3 (0%) | 3/3 (0%) |
| kguardian-normal-raw | **0/3** (100%) | **0/3** (100%) | **0/3** (100%) | **0/3** (0%) |
| kguardian-normal-stable | **0/3** (100%) | 3/3 (0%) | 3/3 (0%) | **0/3** (0%) |
| kguardian-faults-raw | 3/3 (0%) | 3/3 (0%) | **0/3** (100%) | **0/3** (0%) |
| kguardian-faults-stable | 3/3 (0%) | 3/3 (0%) | 3/3 (0%) | 3/3 (0%) |

## Controls and routine redeploy

These runs check normal operation, recovery from an ordinary pod crash, and a routine redeploy. They are not counted as failover scenarios.

| Policy set | normal | pod-crash | rollout |
|---|---|---|---|
| no-policy | 1/1 (0%) | 1/1 (0%) | 1/1 (0%) |
| inspektor-gadget-normal-raw | 1/1 (0%) | 1/1 (0%) | 1/1 (0%) |
| inspektor-gadget-normal-stable | 1/1 (0%) | 1/1 (0%) | 1/1 (0%) |
| inspektor-gadget-faults-raw | 1/1 (0%) | 1/1 (0%) | 1/1 (0%) |
| inspektor-gadget-faults-stable | 1/1 (0%) | 1/1 (0%) | 1/1 (0%) |
| kguardian-normal-raw | 1/1 (0%) | 1/1 (0%) | **0/1** (100%) |
| kguardian-normal-stable | 1/1 (0%) | 1/1 (0%) | 1/1 (0%) |
| kguardian-faults-raw | 1/1 (0%) | 1/1 (0%) | **0/1** (100%) |
| kguardian-faults-stable | 1/1 (0%) | 1/1 (0%) | 1/1 (0%) |

## Connections denied by policy

The lists below aggregate Hubble `POLICY_DENIED` events across all recorded rounds for each policy set and scenario. Only TCP connection attempts and DNS queries are counted. Each list shows the four most frequent source-to-destination signatures after entries for `reserved:world` (addresses with no current pod identity, typically pods that no longer exist) are excluded. `xN` is the number of denied events, not failed user requests; one connection attempt can produce several events.

A `survived` scenario can still list drops, for example retries or traffic to a dependency that did not affect the scored path. `BROKE` means at least one round did not meet the survival criterion. The flow format is `source -> destination:port (direction)`.

- **inspektor-gadget-normal-raw / payment-dr** (BROKE): `shop/orders -> shop-dr/payments-dr:8080 (egress)` x9080
- **inspektor-gadget-normal-raw / redis-failover** (BROKE): `shop/orders -> shop/redis-1:6379 (egress)` x5576; `shop/orders -> shop-dr/payments-dr:8080 (egress)` x58
- **inspektor-gadget-normal-raw / postgres-failover** (BROKE): `shop/orders -> shop/orders-db-2:5432 (egress)` x1706; `shop/orders-db-1 -> kube-system/coredns:53 (egress)` x156; `shop/orders-db-2 -> shop/orders-db-1:5432 (egress)` x8
- **inspektor-gadget-normal-raw / nightly-backup** (BROKE): `shop/orders-backup -> shop/orders-db-1:5432 (ingress)` x28
- **inspektor-gadget-normal-stable / payment-dr** (BROKE): `shop/orders -> shop-dr/payments-dr:8080 (egress)` x9007
- **inspektor-gadget-normal-stable / redis-failover** (survived): `shop/orders -> shop-dr/payments-dr:8080 (egress)` x68
- **inspektor-gadget-normal-stable / postgres-failover** (survived): `shop/orders-db-2 -> shop/orders-db-1:5432 (egress)` x4
- **inspektor-gadget-normal-stable / nightly-backup** (BROKE): `shop/orders-backup -> shop/orders-db-1:5432 (ingress)` x24
- **inspektor-gadget-faults-raw / postgres-failover** (BROKE): `shop/orders -> shop/orders-db-2:5432 (egress)` x1562; `shop/orders-db-1 -> shop/orders-db-2:5432 (egress)` x180; `shop/orders-db-1 -> shop/orders-db-2:5432 (ingress)` x30; `shop/orders-db-2 -> shop/orders-db-1:5432 (egress)` x12
- **inspektor-gadget-faults-raw / nightly-backup** (BROKE): `shop/orders-backup -> shop/orders-db-1:5432 (ingress)` x26
- **inspektor-gadget-faults-stable / postgres-failover** (survived): `shop/orders-db-2 -> shop/orders-db-1:5432 (egress)` x4
- **kguardian-normal-raw / rollout** (BROKE): `shop/frontend -> shop/orders:8080 (egress)` x2847; `shop/orders -> shop/orders-db-1:5432 (ingress)` x60
- **kguardian-normal-raw / payment-dr** (BROKE): `shop/orders -> shop-dr/payments-dr:8080 (egress)` x8936; `shop/redis-1 -> shop/redis-0:6379 (ingress)` x14
- **kguardian-normal-raw / redis-failover** (BROKE): `shop/orders -> shop/redis-1:6379 (egress)` x5662; `shop/orders -> shop-dr/payments-dr:8080 (egress)` x60
- **kguardian-normal-raw / postgres-failover** (BROKE): `shop/orders -> shop/orders-db-2:5432 (egress)` x1724; `shop/orders-db-1 -> shop/orders-db-2:5432 (ingress)` x62; `shop/redis-1 -> shop/redis-0:6379 (ingress)` x20; `shop/orders-db-2 -> shop/orders-db-1:5432 (egress)` x10
- **kguardian-normal-raw / nightly-backup** (BROKE): `shop/orders-backup -> shop/orders-db-1:5432 (ingress)` x30; `shop/redis-1 -> shop/redis-0:6379 (ingress)` x14
- **kguardian-normal-stable / payment-dr** (BROKE): `shop/orders -> shop-dr/payments-dr:8080 (egress)` x8909; `shop/redis-1 -> shop/redis-0:6379 (ingress)` x14
- **kguardian-normal-stable / redis-failover** (survived): `shop/orders -> shop-dr/payments-dr:8080 (egress)` x64
- **kguardian-normal-stable / postgres-failover** (survived): `shop/redis-1 -> shop/redis-0:6379 (ingress)` x20; `shop/orders-db-2 -> shop/orders-db-1:5432 (egress)` x6
- **kguardian-normal-stable / nightly-backup** (BROKE): `shop/orders-backup -> shop/orders-db-1:5432 (ingress)` x28; `shop/redis-1 -> shop/redis-0:6379 (ingress)` x12
- **kguardian-faults-raw / rollout** (BROKE): `shop/frontend -> shop/orders:8080 (egress)` x2823; `shop/orders -> shop/orders-db-1:5432 (ingress)` x62
- **kguardian-faults-raw / postgres-failover** (BROKE): `shop/orders -> shop/orders-db-2:5432 (egress)` x1513; `shop/orders-db-1 -> shop/orders-db-2:5432 (ingress)` x34; `shop/orders-db-2 -> shop/orders-db-1:5432 (egress)` x4
- **kguardian-faults-raw / nightly-backup** (BROKE): `shop/orders-backup -> shop/orders-db-1:5432 (ingress)` x28
- **kguardian-faults-stable / postgres-failover** (survived): `shop/orders -> shop/orders-db-1:5432 (egress)` x8; `shop/orders-db-2 -> shop/orders-db-1:5432 (egress)` x6
