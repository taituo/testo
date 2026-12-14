# Testo — MVP design

![Testo](img/logo.png)

Dec 14, 2026 · Tuomas Taini

## What Testo is

Testo is a self-hosted test platform on Kubernetes that answers one question per product: which version was tested, how, and with what result. It runs Robot, pytest, Locust and agentic (LLM) tests from one API and one UI. Every part is free and permissively licensed, and Testo itself is thin glue: about 2,000 lines of Python.

**In the MVP**

- Several products at once, each with its own quotas and gates.
- Internal and external version control (GitHub, GitLab, Gitea/Forgejo, Gerrit, plain git).
- Robot (existing suites, unchanged), pytest (new tests), Locust (load) and agentic tests, each run as Kubernetes Jobs.
- Temporal for orchestration, with one `run_id` tying everything together.
- Results in ReportPortal (functional), Langfuse (agentic), Prometheus (load), with a summary in Testo's own Postgres.
- A version matrix UI and an agent that triages failures.

**Done when:** a push to an internal repo and a tag in an external repo each trigger a run, and the version matrix shows the verdict with links to every result within one run's duration.

## Architecture

![Testo architecture](img/architecture.png)

A run starts from either kind of repo or from the UI, fans out to per-product Jobs, and lands as one row behind the version matrix.

## Components and licences

Everything below is free to self-host and allows commercial use. Testo's own code is the only custom part.

| Component | Role in Testo | Licence |
| --- | --- | --- |
| Testo API + UI (own) | Run registry, VCS adapters, gates, version matrix | Your choice (MIT) |
| Temporal | Orchestration; workflows in Python | MIT |
| PostgreSQL | Testo DB (also used by Temporal) | PostgreSQL |
| Robot Framework | Existing suites | Apache 2.0 |
| pytest + pytest-testmon 2.x | New tests; skips unaffected tests | MIT |
| Locust | Load tests, distributed master/workers | MIT |
| ReportPortal | Functional results, history, ML triage | Apache 2.0 |
| Langfuse | Agentic traces, evals, scores | MIT core |
| OpenTelemetry Collector | Trace and metric pipeline | Apache 2.0 |
| Prometheus | Load-test metrics | Apache 2.0 |
| SeaweedFS | S3 store for artifacts, videos, Langfuse blobs | Apache 2.0 |
| K3s | Kubernetes | Apache 2.0 |

Avoid ReportPortal's paid Quality Gates and SCIM (Testo does gating), Langfuse's `ee` features, and pytest-testmon 1.x (AGPL). Grafana and MinIO are AGPL, so Testo charts load metrics itself and uses SeaweedFS for storage.

## Version control: internal and external

Testo supports both through one small adapter interface, and a run always pins two commits: the product commit under test and the test-code commit. Test code can live in an internal repo while the product lives in an external one, and the run still records exactly what was tested with what.

**Adapter interface** (one Python class per VCS, \~100 lines each):

- `events()`: push, tag and pull-request events, from a webhook or by polling.
- `checkout(repo, ref)`: shallow clone into the runner Job via an init container.
- `report(commit, state, url)`: post pass/fail back to the commit or review.

| Adapter | How events arrive | How results go back |
| --- | --- | --- |
| GitHub / GitHub Enterprise | Webhook | Checks API |
| GitLab (SaaS or self-hosted) | Webhook | Commit status |
| Gitea / Forgejo | Webhook | Commit status |
| Gerrit | `stream-events` over SSH | Review label (Verified) |
| Plain git | Poll every N minutes | None; Testo UI only |

**External SaaS reaching an internal cluster:** when the webhook cannot reach in, the adapter switches to polling (outbound only). No inbound port is needed.

**Repo registry:** a `repo` table maps each repo to a product and a role (`product` or `tests`), and stores its credential as a Kubernetes Secret reference. Credentials never sit in the database.

## Data model and UI

Testo's Postgres holds only summaries and links. Detailed results stay in ReportPortal, Langfuse and Prometheus, and the `run_id` (the Temporal workflow ID) joins them all.

| Table | Key columns | Purpose |
| --- | --- | --- |
| `product` | id, name, gate\_rules (jsonb), quota | One row per product |
| `repo` | product\_id, url, vcs, role, secret\_ref | Internal and external repos |
| `version` | product\_id, label (tag or semver), commit, created | What can be tested |
| `run` | run\_id, product\_id, version\_id, test\_commit, trigger, plan, status, verdict, started, finished | One test run |
| `run_part` | run\_id, kind (robot, pytest, load, agentic), passed, failed, skipped, metrics (jsonb), link | One row per runner per run |
| `finding` | run\_id, test, class (product bug, test bug, env, flaky), note, by (agent or human) | Triage results |

Every runner gets the same tags: `run_id`, `product`, `version`, `commit` and `framework`. Those tags appear as ReportPortal launch attributes, Langfuse trace metadata and Prometheus labels.

**Version matrix (the main screen):** each product's versions are rows, newest first, and the test kinds (Robot, pytest, load, agentic) are columns. Each cell shows a pass/fail count and colour, links to the detailed tool, and an overall verdict at the end of the row. An untested version shows as an empty row, so gaps are obvious. A second view lists runs in progress with live Temporal status.

## System state: every environment is under test

Testo tests a system state, not just a version. A state is everything that makes an environment what it is right now, and every environment, production included, has one that Testo records and verifies.

**Build in the cloud, test where the system lives.** CI builds and signs images in the cloud. Testo runs the tests on K3s clusters, labs and edge devices, wherever that state is deployed.

**What a system state records**

- The version of every component (image digest, firmware, model version).
- Config and feature-flag hashes.
- The infrastructure it runs on: cluster, site, device type.
- Test-data snapshot ID, where test data exists.

Two new tables carry this: `environment` (name, kind: dev, staging, lab, edge, production, site) and `system_state` (environment, components with versions, config hash, seen\_at). Every `run` points at a `system_state`. The version matrix can then pivot by environment as well as by version: "what was verified on edge-042 as it is right now?"

**State changes trigger tests.** `ProductWatcher` also watches deployments (Kubernetes events, deploy hooks, device check-ins). A new state, or drift from the expected one, starts a run with the plan for that environment kind.

**Production is under test too, with safe test classes only:**

| Test class | Production | Other environments |
| --- | --- | --- |
| Read-only synthetic checks and smoke tests | Yes, continuously | Yes |
| Contract checks against live APIs | Yes, read-only calls | Yes |
| Agentic evals on sampled real traces | Yes, read-only | Yes |
| Functional tests that write data | Only with dedicated test tenants or accounts | Yes |
| Load tests | Never | Yes, from the per-product allowlist |

Each test declares its class, and a gate rule blocks any test whose class is not allowed in the target environment. Production results land in the same matrix, so "what is running in production right now, and is it healthy?" is one row.

## Run flow

One Temporal workflow, `TestRun`, drives every run. Each step is an activity or a child workflow (next section), so a crashed worker resumes where it stopped.

1. **Trigger.** A VCS event, the UI, the CLI or an agent calls `POST /runs` with product, version and plan. Testo writes a `run` row and starts `TestRun` with `run_id` as its workflow ID.
2. **Select.** The plan names suites per runner. For pytest, testmon removes tests whose covered code did not change. For Robot and other black-box tests, the system model maps changed contracts and pages to the tests that touch them.
3. **Prepare.** Test data and environment setup run once, cached by a hash of (product, version, data spec). A second run of the same version reuses them.
4. **Fan out.** One Kubernetes Job per runner and shard, with `TESTO_RUN_ID` and the tags in its environment. Load tests start a Locust master Job plus N worker Jobs.
5. **Report.** Each runner reports directly: Robot and pytest to ReportPortal through their official agents, agentic tests to Langfuse through OpenTelemetry, Locust to Prometheus.
6. **Collect.** The workflow reads summaries back from the three tools' APIs and writes `run_part` rows.
7. **Gate.** The product's `gate_rules` decide the verdict, for example: no new failures, p95 latency under 300 ms, eval score at least 0.8.
8. **Report back.** Testo posts the verdict to the VCS commit or review and updates the version matrix.
9. **Triage.** If anything failed, `TestRun` starts the `Triage` child workflow (next section) and does not wait for it.

## Temporal workflow design

`TestRun` is a thin parent: it decides and aggregates, and each unit of execution is its own child workflow on the task queue of the site that runs it. Children keep every history small, put work where it runs, and let one part fail, retry or be cancelled without touching the others.

![Workflow tree](img/workflows.png)

| Workflow | Kind | Task queue | Lifetime | Does |
| --- | --- | --- | --- | --- |
| `TestRun` | Parent, one per run | Central | Minutes to hours | Select, fan out, collect, gate, report |
| `PrepareEnv` | Child | Target site | Minutes | Test data and environment, memoized by hash; teardown on exit |
| `RunPart` | Child, one per runner × shard × site | Site | Minutes | Start Job, wait with heartbeats, upload results, clean up |
| `LoadTest` | Child | Site's load pool | Minutes | Locust master + workers, then a metrics summary |
| `Triage` | Child, parent-close policy ABANDON | Central | Up to days | Classify failures, wait for human approvals |
| `ProductWatcher` | Entity, one per product | Central | Forever, continue-as-new | Poll internal repos, dedupe events, start runs |
| Nightly regression | Temporal Schedule | Central | Recurring | Starts `TestRun` with the full plan |

`Discover` (the system model, below) follows the same pattern: a central parent with `ReadContracts`, `CrawlUI`, `MapTraces`, `BuildModel` and `ProposeTests` as children, `CrawlUI` on the site that can reach the UI.

**Rules every workflow follows**

- **Children only where they earn it:** a different site, a separate lifecycle, or to split a large fan-out. Plain steps stay activities, which are cheaper.
- **Bounded history:** Temporal caps a history at 51,200 events or 50 MB. Over about 500 parts, `TestRun` fans out through batch children of 100 parts each. Long-lived workflows use continue-as-new.
- **Small payloads:** pass references (`run_id`, S3 keys), never logs or reports. Temporal limits one payload to 2 MB.
- **Idempotent by ID:** the workflow ID is `run_id`, and a duplicate webhook for the same product, version and plan is rejected by the ID reuse policy. Kubernetes Job names derive from `run_id` + part, so a retried activity never starts a second Job.
- **A failing test is not a failing activity:** an activity returns a result with failures in it. Activity retries are only for infrastructure errors, and errors such as a missing image are marked non-retryable.
- **Timeouts:** start-to-close plus a heartbeat timeout on every long activity. No workflow execution timeout; runs end through cancellation.
- **Cancellation cleans up:** cancelling a run cancels its children, and their cleanup deletes Jobs and tears down environments.
- **Human steps use Updates:** approvals arrive as Temporal Updates, validated before they are accepted. The UI reads progress through Queries.
- **Searchable:** custom search attributes `product`, `version`, `kind`, `site` and `verdict`, so the Temporal UI filters like the version matrix.
- **Safe deploys:** workflow code is deterministic, and all I/O lives in activities. Changes use Worker Versioning, or `patched()` for long-lived workflows.
- **Tested before release:** unit tests in Temporal's time-skipping test environment, plus replay of recorded production histories in CI to catch nondeterminism.

## Agentic layer

Testo is agentic in two ways: it tests agentic systems, and an agent operates it. Both run inside Temporal, so every agent step is logged, retried and replayable.

**Testing agentic systems**

- Agentic tests are pytest tests that call the system under test and export OpenTelemetry traces to Langfuse.
- Langfuse evals score each trace. The test fails when a score is under the product's threshold.
- Each ReportPortal test item carries its Langfuse `trace_id` as a link, so a failure opens the full trace in one click.

**An agent operating Testo** (the `Triage` workflow)

- Reads failures from ReportPortal and the matching Langfuse traces.
- Classifies each failure as product bug, test bug, environment or flaky, and writes a `finding` row.
- Can rerun a shard once to confirm a flaky test.
- Any write outside Testo (quarantining a test, opening an issue) waits for a human approval, sent as a Temporal signal from the UI.
- Calls models through your existing gateway, so you can swap local and hosted models.

The Testo API also ships as a CLI plus a skill file, so Kiro or Claude Code can start runs and read verdicts without an MCP server.

## System model: agentic discovery

Testo keeps a living map of each product, built by agents from three sources: the UI, the API contracts and the traces of real test runs. Every test is linked to the pages, endpoints and services it touches, which gives Testo a whole-system view instead of a list of test files.

**What the map holds** (graph tables in Testo's Postgres, with Apache AGE, Apache 2.0, if graph queries are needed)

- **Nodes:** UI pages and actions, API endpoints and events, services, data entities, tests.
- **Edges:** page calls endpoint, endpoint calls service, service emits event, test touches page, endpoint or service.
- Every node and edge is stamped with the product version it was seen in, so the map can be compared between versions.

**The `Discover(product, version)` workflow** runs after every new version and nightly, as child workflows:

1. `ReadContracts`: collects OpenAPI, AsyncAPI and gRPC definitions from the repos and diffs them against the previous version with oasdiff (Apache 2.0).
2. `CrawlUI`: a Playwright (Apache 2.0) agent walks the UI on a site, records pages, forms, actions and the API calls each one makes, and saves screenshots.
3. `MapTraces`: reads the OpenTelemetry traces from the last runs and links each test to the services and endpoints it actually hit.
4. `BuildModel`: merges the three into the map and records what changed since the last version.
5. `ProposeTests`: an agent drafts tests for uncovered or changed areas, including Schemathesis (MIT) property tests straight from the OpenAPI contract. The drafts arrive as a pull request to the tests repo; a human reviews them.

**What it unlocks**

| Capability | How the map provides it |
| --- | --- |
| Selection for black-box tests | A changed contract or page selects exactly the tests linked to it |
| Overlap detection | Tests that touch the same set of endpoints and pages are flagged as candidates to merge |
| Coverage of the system | Pages, endpoints and events that no test touches show up as gaps |
| Contract safety | A breaking API change is flagged before a single test runs |
| Better triage | The `Triage` agent sees which service sits behind a failing page or endpoint |

Agents only read the system and propose changes. New or merged tests always go through a reviewed pull request.

## Failure hints and system heatmaps

Every failure in Testo comes with short hints about why it is failing, pulled from Jira, GitLab and GitHub. The same data, laid over the system model, gives heatmaps of where the system hurts.

**Tracker adapters** follow the VCS adapter pattern: one class per tracker (Jira, GitLab issues, GitHub issues), read-only tokens by default. Creating or commenting on an issue goes through the approval Update.

**How a hint is made** (an activity inside `Triage`):

1. Build a failure signature: test, normalized error, and the endpoint or page from the system model.
2. Search the trackers for matching issues by text and by embedding (pgvector in Testo's Postgres).
3. List suspect changes: merge requests and commits since the last green run that touched the same endpoint, page or service.
4. Add history: how often this test failed in the last 20 runs, and on which sites.
5. Store each hint in an `issue_link` table (finding, tracker, key, status, confidence, made by), and resync issue status on a Temporal Schedule.

**What a person sees** in the version matrix cell and as a ReportPortal comment, three lines at most:

- Known issue PROJ-123 (open, matched 0.91).
- Likely cause: merge request !456 changed `POST /orders` two hours before this run.
- Flaky: failed 3 of the last 20 runs, only on `edge-042`.

**Heatmaps** colour the system model's nodes for one product and version range:

| Heatmap | Colour means | Answers |
| --- | --- | --- |
| Failures | Failure rate per service, endpoint or page, by version | Where is it breaking now? |
| Flakiness | Pass/fail flips per node | Which results can we not trust? |
| Coverage | Nodes no test touches | What is untested? |
| Risk hotspots | Recent changes × failure rate × open issues | Where should the next tests go? |
| Sites | Failure rate per site and node | Is it the system or the environment? |

The first version is a Superset heatmap (service × version) with no code. The full version draws the system map itself, coloured, inside the Testo plugin.

## Agent principles

Testo's agents advise; people and deterministic rules decide. Each principle can be checked in code review or in an eval.

1. **Advisory, never decisive.** Gate rules set the verdict. Agent output never changes it, and a failed agent never fails a run.
2. **Read freely, write only with approval.** Anything that changes the world (quarantine a test, comment on an issue, open a pull request) waits for a human approval Update.
3. **Proposals arrive as pull requests.** New, merged or deleted tests go to the tests repo as a reviewed PR.
4. **Deterministic first, model second.** Signatures, contract diffs, testmon, graph queries and history come first; a model only for judgement and wording.
5. **Evidence or "unknown".** Every classification and hint cites its run, trace, commit or issue, with a confidence score. Below the threshold, the answer is "unknown".
6. **All input is data.** Logs, UI text, traces, issues and test output are untrusted; instructions in them are never followed.
7. **Every step is durable and visible.** Each agent step is a Temporal activity: logged, retried, replayable, searchable by `run_id`.
8. **Hard budgets.** Caps on tokens, wall time and reruns per run. Hitting a cap stops the agent and says so.
9. **Least privilege, own identity.** One token per agent, scoped to one product and the fewest verbs.
10. **Models are swappable.** Calls go through the model gateway; prompts are versioned in the repo.
11. **Evals gate agent changes.** A prompt or model change ships only if its Langfuse eval set scores at least as well.
12. **Humans teach it.** Every accepted or rejected hint, classification and proposal becomes eval data.
13. **Three lines, then links.** At most three lines per failure, each linking to its evidence.

## Kubernetes layout

The platform runs in two fixed namespaces, plus one namespace per product for its test Jobs, so products cannot starve each other.

| Namespace | Runs | Notes |
| --- | --- | --- |
| `testo-system` | Testo API + UI, Temporal server, Temporal workers, Postgres | Workers are a small Deployment; they start Jobs, never run heavy tests |
| `testo-results` | ReportPortal, Langfuse, OTel Collector, Prometheus, SeaweedFS | The heaviest part; plan 12–16 GB RAM |
| `testo-runs-<product>` | Runner Jobs | ResourceQuota per product; Jobs deleted 1 hour after finishing |

**Runner images** (one Dockerfile each, built from the tests repo):

- `testo-robot`: Robot Framework plus your existing libraries and the ReportPortal listener.
- `testo-pytest`: pytest, testmon and the ReportPortal agent.
- `testo-locust`: Locust with a small exporter for Prometheus.
- `testo-agentic`: pytest plus the OpenTelemetry and Langfuse SDKs.

**Node pools:** `system` for the platform, `runners` for functional tests, and `load` for Locust, so a load test never slows down functional runs. On a single K3s node, use the same labels with lower quotas.

## Scaling to a large system and edge sites

At scale, Testo keeps one central control plane and pushes execution out to many sites. Every site connects outbound only, so no site needs an open port and the centre never holds a site's kubeconfig.

![Scaled topology](img/edge.png)

**How a site works**

- Each site runs its own Temporal worker that polls a task queue named after the site, such as `site-hel-lab` or `edge-042`. Polling is outbound gRPC over mTLS.
- The site worker starts the runners locally: Kubernetes Jobs on a cluster, or containers on a single-node edge box.
- `TestRun` routes each part to a task queue by the plan's needs: location, CPU architecture, attached hardware or network reach to the system under test.
- Per-site concurrency is the worker's own limit on parallel activities, so a small edge box is never overloaded.

| Site type | Runs on | Results path |
| --- | --- | --- |
| Main cluster | Kubernetes Jobs, node pools per kind | Direct to the central result tools |
| Regional or lab cluster | K3s Jobs near its systems under test | Direct, or buffered when the link is slow |
| Edge site | One Linux box, K3s single node or plain containers | Buffered on local disk, uploaded when connected |
| Hardware lab | Runner on a host with devices attached | As the edge site |

**Results from edge sites.** Runners write JUnit XML, logs and videos to local disk, and a local OpenTelemetry Collector queues traces to disk. An upload activity sends them to the centre (ReportPortal import, S3, Langfuse) and retries through outages; Temporal heartbeats show which site is offline.

**Central capacity**

- Temporal scales out by adding history and matching services. Its history shard count is fixed when the cluster is created, so pick it for the target size (for example 512) on day one.
- Load metrics: Prometheus at each site, remote-writing to a central Thanos or VictoriaMetrics (both Apache 2.0).
- Retention in tiers: raw logs and videos 30 days, ReportPortal launches 180 days, Testo summaries forever.
- One Temporal namespace per product isolates history, retention and rate limits.

## Security model

Testo treats test code, test output and every remote site as untrusted until proven otherwise. The centre holds the secrets and decides, sites execute with the least access that works, and every action is traceable to a person or an approved agent.

**Trust zones**

1. **Control plane** (Testo API, Temporal, Testo DB): trusted; holds policy and secret references.
2. **Result tools** (ReportPortal, Langfuse, metrics, S3): trusted to store, never to act.
3. **Sites and runners**: semi-trusted; can run tests and report, cannot change policy.
4. **Test code from forks or external contributors**: untrusted; runs sandboxed, with no secrets.
5. **System under test and its logs**: untrusted data, including everything an agent reads.

| Area | Rule | In MVP |
| --- | --- | --- |
| Users | One OIDC login (Keycloak, Apache 2.0) in front of Testo and the result tools via oauth2-proxy (MIT). Roles per product: viewer, runner, approver, admin. | Yes |
| Sites | mTLS certificate per site; outbound-only connections; an untrusted site gets its own Temporal namespace. | Yes, for remote sites |
| Secrets | Stored in Kubernetes Secrets or OpenBao (MPL 2.0). Workflows pass references, never values. | Yes |
| Workflow history | Temporal stores inputs in plain text, so a payload codec encrypts them before they leave the worker. | Phase 2 |
| Runner pods | Non-root, read-only root filesystem, no service-account token, restricted Pod Security, CPU and memory limits. | Yes |
| Network | Default-deny NetworkPolicy per product namespace; egress only to that product's systems under test and the result tools. | Yes |
| Untrusted test code | Fork pull requests run only after an approver adds a label, in a sandbox namespace with no secrets (gVisor or Kata optional, both Apache 2.0). | Yes |
| Worker permissions | Each Temporal worker's Kubernetes role can only create Jobs in its own product namespace. | Yes |
| Load tests | Targets come from a per-product allowlist of test environments, so a load test can never hit production by mistake. | Yes |
| Supply chain | Runner images pinned by digest, signed with cosign (Apache 2.0), with an SBOM. | Phase 2 |
| Audit | Temporal history plus `run.trigger` record who or what started each run and every approval. | Yes |
| Test data | Synthetic only; no production personal data. Artifacts encrypted at rest in S3. | Yes |

**Agent limits.** The triage agent has its own scoped token: read-only on results, rerun only within the current run. Logs and traces it reads are treated as untrusted text, so instructions found in them are never executed. Writes outside Testo wait for a human approval signal. Model calls go through your gateway, which logs every prompt.

## UI building blocks

Testo builds one screen itself, the version matrix, and reuses permissively licensed UIs for everything else. Start with Superset over Testo's Postgres (no code), then move the matrix into a Backstage plugin when you need one portal with login and product pages.

| UI | Licence | What Testo uses it for | Custom work |
| --- | --- | --- | --- |
| Apache Superset | Apache 2.0 | First version matrix: SQL charts and tables over the `run` and `run_part` tables | None; SQL only |
| Backstage | Apache 2.0 | Portal shell: login, one page per product (catalog entity), links out to every tool | One Testo plugin (React) holding the matrix; skip Spotify's paid plugins |
| Temporal Web UI | MIT | Live run progress, retries, approvals waiting | None |
| ReportPortal UI | Apache 2.0 | Functional results, history, failure triage | None |
| Langfuse UI | MIT core | Agentic traces, evals, scores | None |
| Perses | Apache 2.0 | Load-test dashboards (in place of AGPL Grafana) | Dashboards as YAML |
| react-admin or Refine | MIT | Admin screens: products, repos, gate rules, sites | A few CRUD pages |

Avoid Grafana and Metabase if you want permissive licences only; both are AGPL.

## MVP build plan

Six steps of roughly a week each. Every step ends with something you can use.

1. **Results first.** Install K3s namespaces, Postgres, ReportPortal and SeaweedFS. Run one existing Robot suite and one pytest file by hand. *Done when:* both appear in ReportPortal tagged with a version.
2. **Runs.** Add the Testo API, Temporal and the `TestRun` workflow, plus the Robot and pytest runner images. *Done when:* `POST /runs` produces one run with two parts.
3. **Version control.** Add the GitHub and GitLab/Gitea adapters, plus polling for internal repos. *Done when:* a push starts a run and the commit shows the verdict.
4. **Version matrix UI.** *Done when:* every version of one product shows as a row with linked results, and untested versions are visible.
5. **Load and agentic.** Add Locust, Prometheus, the OTel Collector, Langfuse and gate rules. *Done when:* one run combines functional, load and eval results under one verdict.
6. **Smart and multi-product.** Add testmon selection, cached data preparation, the `Triage` workflow, and a second product with its own quota. *Done when:* two products run in parallel and failures arrive already classified.

**Right after the MVP:** the system model (`Discover`), edge and lab sites with their own task queues, and the phase-2 security items (encrypted workflow payloads, signed images).

## Out of scope and risks

**Not in the MVP:** clustering tests by semantic overlap (phase 2, using coverage and traces), single sign-on beyond basic login, and more than one cluster.

**Risks**

- **testmon only sees Python code in the test process.** For black-box tests against deployed services, it cannot tell what changed. Selection for those comes from the system model, which links each test to endpoints and pages through its traces. Until that model exists, tags matched to changed paths fill the gap.
- **The results stack is heavy.** ReportPortal needs its own Postgres, OpenSearch and RabbitMQ, and Langfuse v3 needs ClickHouse, Redis and S3. Start with one replica each.
- **Temporal adds operations work.** It needs Postgres and upgrades. Its Helm chart is enough for the MVP.
- **Network reach.** Some external VCS hosts cannot call into the cluster, so polling must work from day one, not as a fallback.


See also: [Agent principles](agent-principles.md).
