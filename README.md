# AgentHPhysical — PLE Agent Harness Submission

Open-source autonomous engineering agent harness for **[Google - Agent Harness on Physical-Engineering's Last Exam (PLE)](https://www.kaggle.com/competitions/physical-engineerings-last-exam)**.

> **Scaffold Status:** Initial repository structure ready for Sprint 1 harness implementation (copying `taskbridge.py` and chosen starter loop from `google-research/ple/sample_submissions/`).

## Layout

- `submission.yaml` — PLE entry configuration (`model_api`, `install`, `serve`, `env`)
- `serve.py` — WebSocket server entrypoint (PLE serve protocol v1)
- `harness/` — Modular agent components (recon, requirements ledger, solver, EOR verifier, compaction)
- `requirements.txt` — Pinned Python dependencies installed into `/opt/harness/venv`
- `tests/` — Fast unit tests for protocol/budget/verifier logic
- `artifacts/` — Exported automatically by `eval/run.py` (do not edit manually)

## License

Apache 2.0 — see [LICENSE](LICENSE).
