# Agent instructions

## Mission
Maintain the single-user AI Assistant / Daily Brief: reliable scheduled news and finance briefs and usable narration at low cost. Preserve the existing working architecture; do not turn maintenance into a redesign.

## Working rules (all routine development)
- Deliver the owner's requested outcome with the smallest maintainable change. Reuse existing code and infrastructure. Do not expand scope, introduce speculative abstractions, or open follow-up issues unasked.
- One coding agent owns investigation, implementation and verification end to end. Make routine implementation decisions independently. Plan briefly only for complex work; do not require separate planning, review-target, acceptance, or evidence-recording PRs.
- Match verification to actual risk: reproduce a bug and verify its fix; run relevant tests and existing required CI. Add regression tests for meaningful failures. Do not repeat successful checks without a relevant change or contradictory evidence. A docs-only change needs a content check, not a manual app test campaign.
- Independent review is not routine. Use deeper checks for material security, privacy, financial correctness, data-loss or irreversible changes. Do not block delivery on speculative or cosmetic findings.
- Update existing documentation only when behaviour, setup, architecture or maintenance materially changes. Do not automatically produce session records or ask the owner to relay agent handoffs.
- Work within existing authorization. Ask only for genuine blockers, material scope changes, new spending, access expansion, destructive operations or production actions not already authorized. Never expose secrets or weaken security to avoid approval.
- Done means requested behaviour works, proportionate verification passes, no known material regression remains, and required authorized deployment is complete. Accept ordinary owner usability confirmation unless contradictory evidence exists. Report actual changes, checks and real blockers briefly, then stop. Do not create a new milestone or requalify accepted work.

## Project safeguards
- Preserve scheduled brief delivery, existing deterministic fallback, authenticated private routes and data isolation. Provider failures must not prevent ordinary brief delivery; preserve deduplication and current device preferences.
- Keep existing Cloudflare/Groq text provider configuration and provider-independent audio, including device speech and Cori, unless the owner requests a change. Do not restore Mistral or add a paid provider without approval.
- Preserve the existing seven-day retention policy for saved briefs and cached audio. Do not introduce database backups, new infrastructure, schedules or services without approval.
- Never expose credentials, private watchlists or private account data in public responses, logs or hosted model requests. Test authentication changes and data-retention changes proportionately.
- Preserve existing AWS and hosting permissions. Deployment, new spending and access expansion require owner authorization unless already explicitly covered. Do not create additional staging or acceptance work when a simpler authorized deployment and smoke check suffice.
- When the owner confirms a feature works on their phone, accept ordinary usability verification. Further narration research is a separate task only when requested; assess perceived voice quality, not just technical playback.
