# Daily Brief Mistral exit release preflight

**Release HOLD — December 3, 2026.** The approved auth fix is included in the local candidate, and offline integration and deterministic rollback checks passed for the exact tested ZIP. Final merged-head validation, authorized hosted acceptance and private artifact staging remain release gates. [Issue #6](https://github.com/tolu36/ai_assistant/issues/6), [independent #14 review](https://github.com/tolu36/ai_assistant/pull/15#pullrequestreview-6178822559).

## Reviewed local candidate and rollback evidence

| Input | Exact revision |
| --- | --- |
| Main base | `7271b70b79ab98c6e819a8bd95582dc1a8675b03` |
| #9 delivery protection | `ccd92958dcfc1510c61e2521dbef68edc6f591f5` |
| #10 audio benchmark | `1c22747d5c133154ab9d0f10346ca9d669b851b7` |
| #11 hosted text | `747bbec2835b12af63e561faaa66616e338b754a` |
| #12 provider-independent audio | `b31752d903970c6096953f226db79b7bbac4921f` |
| #14 authentication fix, reviewed PR #15 | `3e8a3a48ec6e21e815b2e2e227965bb65a7c805f` |
| #13 reconciled documentation input | `a1c3ed934244f61c97d4affe0beadf3f58e13fb7` |
| Local integration commit and tree | `78a8f9145f27ef0f6b230f08ea4d2880054bf943` · `bec584d23d06ae43c56b29824206a20990afa41a` |

The local merge of the reviewed auth fix completed without conflicts. The two
documentation overlaps were resolved with the reconciled README and AWS guide
from #13. They retain #11's provider and retry guidance and #14's hosted token
requirement. The documentation merge changed only the three documents. All
integration commits remain local. This evidence addendum has no runtime
changes.

| Check | Result on the exact candidate |
| --- | --- |
| Complete backend | **169 passed** on CPython 3.11.18 with sockets blocked and no provider credentials. One TestClient deprecation warning and three blocked DNS warnings from existing RSS tests. |
| Complete frontend | **11 passed** on Node v24.22.3. Static JavaScript, test syntax and Git whitespace checks passed. Headless Chromium exercised real synthetic MP3 playback and simulated device speech. |
| SAM | CLI 1.174.1 passed `sam validate --lint` and `sam build` with the staged wheelhouse, no package index access and no AWS credentials. |
| Package | **38,604,555 bytes ZIP**, **85,214,648 bytes unpacked**, 5,243 files. ZIP integrity and packaged dependency checks passed. Native binaries referenced glibc symbols through 2.17. |
| Package smoke | Ran from the extracted ZIP in a network-disabled Python 3.11.18 x86_64 Lambda image with glibc 2.26. Native imports, defensive hosted-auth acceptance, authenticated preference read/write and saved-text/cache reads passed. |
| Deterministic rollback smoke | With both text selectors on fallback and provider credentials absent, missed preparation saved one recovery brief, sent one mocked push despite cache failure, and suppressed a repeated completed send using receipts. The same history ID opened with auth, and an existing synthetic cached chunk remained readable. |
| Hosted fallback smoke | Two synthetic provider failures fell back in two attempts inside the same packaged image. |

**Offline-qualified deterministic rollback ZIP SHA-256**
`bc4cbfda8a8bae948ccd06e733712b887f329f1e643af947949a2e5bfe428ec3`.
The locally retained ZIP is the same one extracted for the package checks.
The retained built SAM template SHA-256 is
`d1975903a3090a68f12c9633fc61c3f0b79ec8a6c0caa8dbef0cdc5e3085f960`.
The template is a local build input. The immutable hosted artifact reference,
matching packaged rollback template and production state inventory require a
separately authorized private handoff.

**Remaining release gates.** Rerun offline acceptance on reviewed merged
main and qualify the final release artifact. Privately verify the deployed
artifact and stack inventory, stage and verify the rollback object and
packaged template, and review the live change set, effective auth/IAM,
state preservation, schedule and retry configuration. AWS and provider
account quotas, billing and privacy, live Function URL behavior, physical
Samsung Chrome/PWA and airplane-mode speech, and a real 9 AM scheduled
delivery are unverified. Keep the deployment and Mistral retirement on hold
until those gates and lead authorization are satisfied.

## Historical preflight before the authentication fix

| Input | Verified remote revision |
| --- | --- |
| main | `7271b70b79ab98c6e819a8bd95582dc1a8675b03` |
| #9 delivery protection | `ccd92958dcfc1510c61e2521dbef68edc6f591f5` |
| #10 audio benchmark | `1c22747d5c133154ab9d0f10346ca9d669b851b7` |
| #11 hosted text | `747bbec2835b12af63e561faaa66616e338b754a` |
| #12 provider-independent audio | `b31752d903970c6096953f226db79b7bbac4921f`, [independently approved in Pass B](https://github.com/tolu36/ai_assistant/pull/12#pullrequestreview-6178571688) |

The earlier provisional #12 revision `c7f4051a34c577305e44d060bad661c0873bcfbc` was superseded before the candidate was assembled. Local merge order was #9, #10, #11, #12. Git auto-merged `.env.example`, `config.py` and `deploy/aws/template.yaml` with zero conflicts or manual edits. The detached candidate was `96aaa81f8f91f4629f8bce1a8e62083b451e21fb` with tree `1f1027f3d7ab62ddb10cf11a53e2d67dd3d2f11a`. The merge commit is local. Compare trees when reproducing because commit metadata can differ. After Pass B approval, the remote refs were checked again and the suites and build checks were rerun on the same tree.

| Check | Local result |
| --- | --- |
| Python 3.11.18, complete pytest suite, Mistral key unset and external sockets blocked | **153 passed**. One Starlette TestClient deprecation and three blocked DNS warnings from existing RSS tests. |
| Node v24.22.3, complete frontend suite | **11 passed**. Covers cache-to-device handoff, history and notification text during a cache failure, voice selection, chunking and stale playback operations. |
| JavaScript syntax and Git whitespace | Passed for all tracked static JS and frontend CJS, and for the candidate and working-tree diffs. |
| Additional synthetic integration smoke | Cloudflare HTTP 503 and Groq HTTP 429 gave two attempts total. Daily note and finance fell back, news kept RSS text, there were zero article downloads or TTS calls, and the scheduled handler sent one mocked push using the saved history ID. A sequential retry returned `already_sent`. Unauthenticated history and preferences returned 401 with the token configured. Authenticated preference and history reads preserved saved content. |
| Hosted authentication | This historical candidate predates the independently approved fix and is ineligible for deployment or rollback. [Issue #14](https://github.com/tolu36/ai_assistant/issues/14). |
| SAM CLI 1.174.1 and Lambda package | `sam validate --lint` and `sam build` succeeded. The representative ZIP measured 39,082,706 bytes (37.27 MiB) and its 5,269 files totaled 85,501,858 bytes (81.54 MiB) uncompressed, below the 50 MiB direct ZIP and 250 MiB uncompressed Lambda limits. Native imports and credential-free recovery passed in the Python 3.11 x86_64 Lambda image with networking disabled. The image reported glibc 2.26, the ELF files required glibc symbols up to 2.17, and the package dependency check passed. |
| Physical device, live AWS and hosted providers | Pending separate authorization. Provider HTTP and notification results above were simulated. Cache route tests use local and mocked R2 fixtures. |

## Offline preflight procedure

Use a disposable local worktree. Verify the exact reviewed source commits and
record the integrated commit and tree. Repeat the procedure on the reviewed
merged main before releasing. Keep auth fault fixtures and confidential
operational records under private access. Public evidence reports only
defensive acceptance results.

Stage trusted package wheels and the pinned public Python 3.11 x86_64 Lambda
image before disconnecting. Run the full Python suite with no Mistral key and
outbound sockets blocked, all Node frontend tests, and syntax and whitespace
checks. Use a separate workspace SAM CLI installation and fresh output
directory. Validate and build with AWS credentials and config unavailable,
metadata access and telemetry disabled, the staged wheelhouse, and PyPI
index access off.

```bash
unset MISTRAL_API_KEY CLOUDFLARE_AI_TOKEN CLOUDFLARE_ACCOUNT_ID GROQ_API_KEY
export PYTHONDONTWRITEBYTECODE=1 AWS_EC2_METADATA_DISABLED=true
python3.11 -m pytest -q --disable-socket --allow-unix-socket
node --test tests/frontend/*.test.cjs
git ls-files -z 'app/static/*.js' 'tests/frontend/*.cjs' | xargs -0 -n 1 node --check
git diff --check origin/main HEAD
git diff --check

unset AWS_PROFILE AWS_DEFAULT_PROFILE AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
export AWS_CONFIG_FILE=/dev/null AWS_SHARED_CREDENTIALS_FILE=/dev/null
export AWS_EC2_METADATA_DISABLED=true AWS_DEFAULT_REGION=us-east-2 SAM_CLI_TELEMETRY=0
export PIP_NO_INDEX=1 PIP_FIND_LINKS="$WHEELHOUSE"
sam validate --lint --template-file deploy/aws/template.yaml
sam build --template-file deploy/aws/template.yaml --build-dir "$BUILD_DIR"
(cd "$BUILD_DIR/AssistantFunction" && zip -qr "$ARTIFACT_ZIP" .)
unzip -tq "$ARTIFACT_ZIP"
sha256sum "$ARTIFACT_ZIP"
```

Use absolute paths for the staged wheelhouse, build directory and ZIP. Start
the packaged smoke from the **extracted ZIP** in the public Lambda image
pinned to `sha256:a0a032933158567110dd21d59f3260cbf634f84ef672780a421f7effd2455056`,
using `--pull=never --network none --read-only` and scratch storage for
synthetic state. Confirm the runtime and native imports, authenticated saved
history and preferences, generic hosted auth regression acceptance, and
Mistral-free deterministic scheduled delivery and sequential receipt
suppression. Retain the checksum, exact ZIP, dependency versions and built
template. [Public AWS Lambda Python base image](https://gallery.ecr.aws/lambda/python).

The historical ZIP in the preceding evidence had SHA-256
`0a4ab4604e1396aa2e66ef58f3373feca0af60c19eb2056d9cd8395acf8b4b6c`.
That build is ineligible for rollback. Rebuilding from a checkout can change
the contents and hash because dependencies float and packaging may add
timestamps or bytecode.

## AWS readiness and lead triage

| Area | Finding and release gate |
| --- | --- |
| **Hosted authentication** | Require the independently reviewed #14 revision, repeat the offline authentication suite on the integrated package, and verify public-shell access and authenticated private access during separately authorized hosted acceptance. [Issue #14](https://github.com/tolu36/ai_assistant/issues/14). |
| State and IAM | The function has DynamoDB CRUD on the existing table and SSM read under the configured prefix. KMS decrypt allows any key through regional SSM. Check the effective role, prefix, and key before release. The Scheduler role can invoke the specific function. R2 uses separate S3-compatible credentials, with cache reads plus existing list/delete cleanup access. Confirm no table, function URL, schedules or role replacement. The template has no explicit table retention or deletion protection, so preserve the existing stack and verify a recoverable state backup before updating. |
| Default text and audio | SAM defaults `ModelProvider=fallback`, `ModelFallbackProvider=fallback`, `HostedTaskText=false`, news `off`, finance and daily note `auto`, and the daily quote `true`. This is deterministic, even though the finance and note feature modes are `auto`. SAM pins `MORNING_BRIEF_PREGENERATE_AUDIO=false`. `MISTRAL_TTS_ENABLED` is absent from the template and defaults false in code. Local `.env.example` is explicitly off for both audio flags. Cache reads and device playback remain available. |
| Secrets and health | Env values take precedence over SSM. Selected Cloudflare/Groq credentials are read from SSM on startup and successful reads are cached per process. Mistral is still looked up as an optional secret, and `/status` aggregates Mistral and SMTP into `ssm_secrets_configured`. That aggregate can be false in an intentional Mistral-free, push-only release. Check individual capabilities and verify actual behavior. Treat missing auth or VAPID configuration as a stop. |
| Deploy helper | `scripts/deploy_aws_app.py` maps text params and existing schedules, uses automatic S3 resolution, executes without confirmation, and requires SMTP and R2 fields even with scheduled email and synthesis off. It prints the app URL. For this guarded release use a review-only change set and an existing approved artifact bucket. Preserve nonsecret parameter values. |
| Operations guidance | README and the AWS guide describe deterministic defaults, approved hosted provider opt-in, independent cache playback and the state-preserving rollback workflow. Retain PR #11’s provider contracts, delivery guidance and configuration when integrating these documentation edits. |
| Scheduling and cache | SAM schedules 08:45 preparation and 09:00 send in America/Toronto by default. Scheduler's three retries within an hour cover event delivery to Lambda. Handler failures and Lambda asynchronous retry policy are a separate check. Receipts suppress repeated completed recipient sends on sequential retry. Overlap, ambiguous provider outcomes and a failure before recording a receipt can duplicate delivery. R2 lifecycle, expiry and network errors are separate from the device speech path. |

## Controlled release runbook

**Authorization boundary.** Local validation leaves the hosted release gates open. Lead review and explicit user authorization are required before reading the live AWS account or provider dashboards, changing secrets or settings, uploading artifacts, creating/executing a change set, making any live provider call, exercising production push, or revoking Mistral. Device acceptance against the live PWA also requires authorization. Use the already deployed stack and existing services. If the prerequisites are missing, stop and bring the decision to the lead.

### 1. Release preparation and secure configuration

1. Confirm the reviewed auth fix is included and repeat offline acceptance on reviewed merged main. Retain the tested ZIP and SHA-256 in the private release record. Qualify and stage the rollback bundle described below before any release. Capture the current deployed identifier for audit and comparison, and record the stack’s nonsecret parameters and resources privately.
2. After authorized account access, independently verify the expected account, region and stack. Check the existing artifact bucket, DynamoDB backups and rollback access. Record the existing table/user namespace, history count, synthetic preference marker or other safe continuity check, push subscription, R2 prefix/lifecycle and app token configuration. Preserve the current app token, VAPID keys, storage identities, and schedule configuration. Pick a window away from 08:45–09:00 Toronto time.
3. Create or update **Standard SecureString** values only under the stack's existing SSM prefix, using authorized console input or the approved secret-store procedure. No value belongs in SAM parameters, CLI arguments, shell history, git or output. For opt-in hosted text the names are `cloudflare_account_id`, `cloudflare_ai_token`, and `groq_api_key`. Use the least-privilege account-scoped tokens. Retain `app_access_token`, `push_vapid_public_key`, `push_vapid_private_key`, `brief_audio_object_access_key_id` and `brief_audio_object_secret_access_key` as applicable. Keep `smtp_password` only where the existing approved manual email path needs it. Retain the previous Mistral secret securely during the observation and rollback window if it remains valid. Confirm its presence alone cannot enable the new deployment.
4. First deploy with both model selectors `fallback`, task forwarding `false`, server audio disabled and both schedules retained. Compare effective defaults against prior overrides. To enable a hosted stage, require a second approval and set `ModelProvider=cloudflare`, `ModelFallbackProvider=groq` only when both providers are authorized. Keep `HostedTaskText=false` and turn on only the approved brief sections via their switches. Preserve configured non-personalized public feeds and confirm source-processing rights. Existing ticker RSS requests still reach the RSS provider.

### 2. Free-tier and billing approval

Record the plan for **each** provider, actual quota and reset times, consumed budget, payment or overage behavior, cost ceiling, retention and logging policy, and an operator who can disable provider traffic. For Cloudflare check Workers AI neurons and what happens at the allocation boundary. For Groq check RPM, TPM, RPD and TPD for the chosen model and confirm retention/ZDR settings. Verify this account's Lambda requests and GB-seconds, DynamoDB provisioned capacity, SSM/KMS, Scheduler, CloudWatch Logs, artifact S3 and R2 usage against current allowances and the agreed cost ceiling. The app's six attempts, 20 seconds of hosted inference, 20,000 reserved token units per run and breaker are local controls. Account-wide usage, concurrent runs, reasoning usage and billing are separate. Stop if any limit, overage behavior, retention policy or data approval is unknown or unacceptable. [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) · [Groq rate limits](https://console.groq.com/docs/rate-limits) · [Groq data handling](https://console.groq.com/docs/your-data)

### 3. Review and apply a change set

The following commands are for an authorized operator and were not run in this preflight. Use private shell variables for `AWS_PROFILE`, `AWS_REGION`, `STACK`, `APPROVED_ARTIFACT_BUCKET` and the reviewed `BUILT_TEMPLATE`. Fill `STACK_OVERRIDES` as a Bash array from saved nonsecret parameter values, with each `Key=Value` as one array element and with the four values for this stage checked explicitly. For the deterministic stage use `ModelProvider=fallback`, `ModelFallbackProvider=fallback`, `HostedTaskText=false`, and `NewsSummaryProvider=off`. Verify the built template's server audio settings from the preceding table. Use a new reviewed change set for each activation.

```bash
aws sts get-caller-identity --profile "$AWS_PROFILE" --region "$AWS_REGION"
aws cloudformation describe-stacks --stack-name "$STACK" --profile "$AWS_PROFILE" --region "$AWS_REGION"
sam deploy --template-file "$BUILT_TEMPLATE" --stack-name "$STACK" \
  --profile "$AWS_PROFILE" --region "$AWS_REGION" --s3-bucket "$APPROVED_ARTIFACT_BUCKET" \
  --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND --no-execute-changeset \
  --parameter-overrides "${STACK_OVERRIDES[@]}"
aws cloudformation describe-change-set --stack-name "$STACK" --change-set-name "$CHANGE_SET" \
  --profile "$AWS_PROFILE" --region "$AWS_REGION"
```

Save the exact change-set identifier from SAM as `CHANGE_SET`. Review secret references, parameters, and every affected resource. Stop on unexpected additions, removals, replacements, schedule changes, auth changes, or identity changes. After explicit approval to execute that change set:

```bash
aws cloudformation execute-change-set --stack-name "$STACK" --change-set-name "$CHANGE_SET" \
  --profile "$AWS_PROFILE" --region "$AWS_REGION"
aws cloudformation wait stack-update-complete --stack-name "$STACK" \
  --profile "$AWS_PROFILE" --region "$AWS_REGION"
```

### 4. Acceptance after the deterministic deployment

- **Auth and continuity.** Open `/` without a token. Verify private `/preferences`, `/brief/history`, and saved `/tts/brief/{id}` routes reject missing and incorrect tokens. With the existing token, fetch preferences, history and a pre-existing brief by ID using `/brief/history/{id}?include_audio_status=false`. Separately fetch the audio manifest and a cached chunk. Verify an existing subscription still appears and the brief's previous content remains intact. Check authenticated `/llm/status` and `/tts/status` for fallback and disabled live synthesis. Provisioning the token into the browser or test client must use approved private inputs.
- **Synthetic provider smoke.** After provider authorization, use an isolated shell with `SECRETS_PROVIDER=env` and credentials injected securely. Run this once for each approved provider, substituting `cloudflare` or `groq` for `$PROVIDER`. This sends only the fixed daily-note prompt and a synthetic date, makes one approved hosted attempt at most, and prints only the accepted provider. A fallback or invalid response blocks activation. The status route is non-probing. Both-provider failure was exercised offline with synthetic HTTP responses. Keep failure injection offline and avoid inducing a real outage.

  ```bash
  env SECRETS_PROVIDER=env MODEL_PROVIDER="$PROVIDER" MODEL_FALLBACK_PROVIDER=fallback \
    HOSTED_TASK_TEXT=false DAILY_NOTE_PROVIDER=llm DAILY_QUOTE_ENABLED=true MISTRAL_TTS_ENABLED=false \
    python -c 'import os; from datetime import date; from app.services.brief_generator import build_daily_quote_section; x = build_daily_quote_section(date(2026,1,1))[0]; assert x["generated_by"] == os.environ["MODEL_PROVIDER"]; print(x["generated_by"])'
  ```

  If the separately authorized hosted stage is applied, verify the configured chain via `/llm/status`. Outside the scheduled window, make one approved authenticated `GET /brief/morning?save=false&audio=false` with only approved feeds and inspect provider attribution, safe fallback and bounded usage. Record redacted timings, usage and output quality. Stop on unexpected routing, costs, source content, repeated failures or unacceptable quality.
- **Samsung Android and installed PWA.** Record phone model, Android/Chrome version, install state and speech engine. Open an existing cached brief in Chrome and the installed PWA, play a cached section and then All. Verify authenticated chunk GETs, then device speech for uncached or failed chunks. Verify no synthesis POSTs. Select a downloaded local English (UK) voice if exposed by Chrome, reopen and verify persistence. Load an uncached brief online, switch to airplane mode without reloading, and play the already visible text. Record whether audio is audible and verify a readable fallback when the engine cannot speak. Check long sections, rate, pause/resume, Stop and section switching. Keep output free of real brief contents and device identifiers.
- **Scheduled notification.** Use the actual scheduled window and one consented Samsung subscription. At 08:45 Toronto time confirm preparation creates or reuses a saved brief and no live TTS is called. The app reuses a same-day saved brief, so avoid making a saved manual brief beforehand. At 09:00 confirm the scheduled target invokes Lambda, the phone receives the notification, and tapping it opens the same saved history ID in the authenticated PWA. Verify durable history, readable text if cache lookup fails, and no duplicate in the ordinary run. Check Scheduler target delivery and Lambda async outcomes separately. The template keeps scheduled email off. The missing-preparation path and retry behavior already have offline coverage. Require a real scheduled success and account/device sign-off before Mistral retirement.

### 5. Rollback and retirement

- **Stop and contain.** Trigger rollback or the approved containment path on lost auth, unreadable saved history, failed notification, material device/cache regression, unapproved data exposure, or unexpected spend. If only hosted text is failing, use a reviewed change set on the current tested artifact to set both model selectors to `fallback` while retaining delivery protection, audio disablement and state. Leave task forwarding off.
- **Qualify the deterministic rollback bundle before release.** Use a verified ZIP that contains the approved hosted auth fix, #9 delivery protection and #12 provider-independent audio. Both text selectors must be `fallback`, `HostedTaskText=false`, and live synthesis and pre-generation off. Exercise it offline with synthetic state and no Mistral, Cloudflare-AI or Groq credentials. The integration ZIP can serve as the rollback ZIP if this exact configuration and bytes pass. Any earlier release, automatic stack rollback result or alternate artifact is eligible only if it has passed these same gates.
- **Retain exact bytes and the restoration manifest.** Privately record the source revision/tree, runtime and architecture, ZIP and SHA-256, dependency inventory, template checksum and nonsecret deterministic parameter overlay. After separate authorization, stage that ZIP in the existing approved artifact store with an immutable object reference and record the tested packaged template that points to it. Capture the deployed artifact and stack inventory privately for audit. A code checkout, mutable artifact reference or previous stack version without acceptance evidence cannot serve as a rollback bundle.
- **Restore in place after explicit authorization.** Verify the recorded checksum against the exact referenced object. Build a review-only change set for the existing stack from the approved rollback packaged template and deterministic parameter overlay. Preserve current nonsecret parameters other than the approved selectors, the app token and SSM identities, DynamoDB and its history, preferences and receipts, the R2 bucket/prefix/expiry, VAPID and subscriptions, schedules and time zone. Reject any unintended replacement, deletion or permission change. Review with the lead before execution. If the platform rolls back automatically, confirm the resulting artifact and effective configuration meet these gates and escalate any mismatch to the lead's approved containment procedure.
- **Verify restoration.** Verify public-shell and private authentication behavior, saved history and preferences, cached audio and device speech, disabled live synthesis, and same-day notification delivery with receipts. Confirm both schedules and resource identities, then observe the next actual scheduled delivery before closing rollback. Stop if an eligible release bundle or its private restoration details are unavailable.
- **Retire Mistral after acceptance.** Obtain explicit approval after the observation window, at least one successful actual morning delivery, and validation of a Mistral-free rollback. Confirm no other approved workload uses the old credential. Keep both TTS flags off and all active text selectors on authorized providers or fallback. Revoke the Mistral key and remove the associated `mistral_api_key` SSM entry and any environment override under the separate authorized change. Recheck on a fresh Lambda execution environment because the process caches secrets. Verify disabled live synthesis, saved history and cached audio, a working device fallback, stable schedules, and no Mistral usage during the agreed monitoring window. Keep R2 cached MP3s under their existing expiry policy.
