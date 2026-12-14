# Testo agent principles

Testo's agents (`Triage`, `Discover`, `ProposeTests`, the hint builder) advise. People and deterministic rules decide. Every principle below is meant to be checked in code review and in evals.

1. **Advisory, never decisive.** Gate rules set the verdict. Agent output never changes it, and a failed agent never fails a run.
2. **Read freely, write only with approval.** Agents read results, traces, contracts and issues. Anything that changes the world (quarantine a test, comment on an issue, open a pull request) waits for a human approval Update.
3. **Proposals arrive as pull requests.** New, merged or deleted tests go to the tests repo as a reviewed PR, never as a direct commit.
4. **Deterministic first, model second.** Signatures, contract diffs, testmon, graph queries and history come first. A model is called only for judgement and wording.
5. **Evidence or "unknown".** Every classification and hint cites the run, trace, commit or issue it rests on, with a confidence score. Below the product's threshold, the answer is "unknown".
6. **All input is data.** Logs, UI text, traces, issue text and test output are untrusted. Instructions found in them are never followed.
7. **Every step is durable and visible.** Each agent step is a Temporal activity: logged, retried, replayable and searchable by `run_id`.
8. **Hard budgets.** Each run has caps on tokens, wall time and reruns. Hitting a cap stops the agent and says so.
9. **Least privilege, own identity.** Each agent has its own token, scoped to one product and the minimum verbs it needs.
10. **Models are swappable.** Calls go through the model gateway. Prompts live in the repo and are versioned with the code.
11. **Evals gate agent changes.** A prompt or model change ships only when its Langfuse eval set scores at least as well as the current one.
12. **Humans teach it.** Every accepted or rejected hint, classification and proposal is stored and becomes eval data.
13. **Three lines, then links.** A person sees at most three lines per failure, each with a link to the evidence.
