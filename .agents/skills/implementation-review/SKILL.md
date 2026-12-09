---
name: implementation-review
description: Review an AI Assistant implementation only when explicitly requested or when a change introduces material security, privacy or data-loss risk.
---

# Implementation review

Inspect the proposed or actual change and the relevant callers, data flows and existing safeguards. Focus on the requested review scope or the material risk that triggered the review.

- Trace the relevant paths through normal operation, failure and retry. Check how the change affects authentication, private data, retention and recovery where applicable. Keep secrets and private data out of logs and review evidence.
- Assess whether existing helpers, the standard library or existing dependencies can meet the need. Look for avoidable complexity, unclear error handling and failures that would be hard to diagnose. For AI changes, check relevant input and output validation and the boundary between provider logic, evaluation and side effects.
- Use the smallest check that can confirm each material finding. Respect the task's verification limits and the repository's authorization rules. Give concrete evidence for findings and identify material behavior that remains unverified.

A separate reviewer or repeat pass is optional and should have a concrete purpose.
