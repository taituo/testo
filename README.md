<p align="center"><img src="assets/logo.png" alt="Testo" width="480"></p>

# Testo

Testo is a self-hosted test platform on Kubernetes. For each product it shows which version was tested, how, and with what result, across Robot Framework, pytest, Locust load tests and agentic (LLM) tests, from one API and one version-matrix UI.

Built only from free, permissively licensed parts. Testo itself is thin glue.

| Layer | Tool | Licence |
| --- | --- | --- |
| Orchestration | Temporal (Python SDK, child workflows per site) | MIT |
| Runners | Robot Framework, pytest + pytest-testmon 2.x, Locust | Apache 2.0 / MIT |
| Results | ReportPortal, Langfuse, Prometheus | Apache 2.0 / MIT core / Apache 2.0 |
| Storage | PostgreSQL, SeaweedFS | PostgreSQL / Apache 2.0 |
| UI | Superset first, then a Backstage plugin | Apache 2.0 |

## Docs

- [MVP design](docs/design.md): architecture, version control, data model, run flow, Temporal design, system model, failure hints and heatmaps, scaling to edge sites, security model, UI, build plan.
- [Agent principles](docs/agent-principles.md): how Testo's agents may and may not act.

## Status

Design stage. Next: step 1 of the build plan (results first: ReportPortal on K3s with one Robot suite and one pytest file reporting into it).

## License

MIT
