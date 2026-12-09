# AI Assistant development instructions

Maintain the single-user AI Assistant / Daily Brief. Keep scheduled news and finance briefs reliable, narration usable, and operating costs low. Reuse the existing architecture and keep changes within the owner's requested scope.

## Development

- One coding agent owns investigation, implementation and verification. Make routine decisions independently. Use external documentation or tools when they resolve a concrete uncertainty.
- Match verification to the change. Run relevant tests and applicable required CI checks for code changes. Add regression coverage for meaningful defects. For instruction-only edits, verify the instructions themselves.
- Use the [implementation review skill](.agents/skills/implementation-review/SKILL.md) only when explicitly requested or when a change introduces material security, privacy or data-loss risk.
- Accept ordinary owner confirmation that a feature works on their phone. Evaluate perceived voice quality when the task involves narration quality.
- Update documentation when behavior, setup or maintenance materially changes. Briefly report what changed, what was verified and any blocker, then stop.

## Project safeguards

- Preserve the scheduled delivery time, brief deduplication, device preferences and deterministic fallback. Provider failures must leave ordinary brief delivery working.
- Preserve the existing Cloudflare and Groq text configuration and provider-independent narration, including device speech and Cori where available. Get owner approval before restoring Mistral, adding a paid provider, or expanding distribution of voice assets. Respect redistribution terms.
- Preserve authenticated private routes, data isolation and the seven-day retention policy for saved briefs and cached audio. Never expose credentials, private watchlists or private account data in public output, logs or hosted model requests. Keep secrets, brokerage data and other private user data out of third-party MCP tools unless explicitly approved.
- Preserve existing AWS and hosting permissions. Get owner authorization before production actions, new spending, access expansion, destructive operations, or adding database backups, infrastructure, schedules or services, unless the action is already explicitly authorized.
