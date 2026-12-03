# Daily Brief Mistral exit release preflight

**Decision on December 3, 2026 — hold the controlled AWS release.** The combined application passed offline integration and the Python 3.11 Lambda package smoke check. A mocked SSM denial exposed a hosted authentication failure mode that needs lead triage before any release. The final merged main revision, production settings, provider accounts, real notification delivery and Samsung acceptance remain open. This record is for [issue #6](https://github.com/tolu36/ai_assistant/issues/6), following the [lead's approved-head update](https://github.com/tolu36/ai_assistant/issues/6#issuecomment-7392326247).

## Candidate and evidence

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
| Auth failure injection | With `APP_ACCESS_TOKEN` absent from the environment, mocked SSM `AccessDeniedException` on `app_access_token` left the configured token empty. Unauthenticated `GET /preferences` returned **200**. This is inherited from main and independent of provider selection. |
| SAM CLI 1.174.1 and Lambda package | `sam validate --lint` and `sam build` succeeded. The representative ZIP measured 39,082,706 bytes (37.27 MiB) and its 5,269 files totaled 85,501,858 bytes (81.54 MiB) uncompressed, below the 50 MiB direct ZIP and 250 MiB uncompressed Lambda limits. Native imports and credential-free recovery passed in the Python 3.11 x86_64 Lambda image with networking disabled. The image reported glibc 2.26, the ELF files required glibc symbols up to 2.17, and the package dependency check passed. |
| Physical device, live AWS and hosted providers | Pending separate authorization. Provider HTTP and notification results above were simulated. Cache route tests use local and mocked R2 fixtures. |

## Reproduce the offline preflight

Start in a clean clone. Compare the fetched refs with the table before using them. The candidate is disposable. When the four PRs land, use the reviewed **merged main** revision for the release build and repeat every check.

```bash
git ls-remote origin refs/heads/main refs/pull/9/head refs/pull/10/head refs/pull/11/head refs/pull/12/head
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main \
  refs/pull/9/head:refs/preflight/pr-9 refs/pull/10/head:refs/preflight/pr-10 \
  refs/pull/11/head:refs/preflight/pr-11 refs/pull/12/head:refs/preflight/pr-12
git worktree add --detach ../mistral-integration 7271b70b79ab98c6e819a8bd95582dc1a8675b03
cd ../mistral-integration
git merge --no-edit ccd92958dcfc1510c61e2521dbef68edc6f591f5
git merge --no-edit 1c22747d5c133154ab9d0f10346ca9d669b851b7
git merge --no-edit 747bbec2835b12af63e561faaa66616e338b754a
git merge --no-edit b31752d903970c6096953f226db79b7bbac4921f
for sha in ccd92958dcfc1510c61e2521dbef68edc6f591f5 1c22747d5c133154ab9d0f10346ca9d669b851b7 \
  747bbec2835b12af63e561faaa66616e338b754a b31752d903970c6096953f226db79b7bbac4921f; do
  git merge-base --is-ancestor "$sha" HEAD || exit 1
done
git log -1 --format='%H %T %P'

python3.11 -m venv ../preflight-311
../preflight-311/bin/python -m pip install -r requirements-aws.txt pytest pytest-socket pywebpush uvicorn
env -u MISTRAL_API_KEY AWS_EC2_METADATA_DISABLED=true MISTRAL_TTS_ENABLED=false \
  MORNING_BRIEF_PREGENERATE_AUDIO=false ../preflight-311/bin/python -m pytest -q \
  --disable-socket --allow-unix-socket
node --test tests/frontend/*.test.cjs
git ls-files -z 'app/static/*.js' 'tests/frontend/*.cjs' | xargs -0 -n 1 node --check
git diff --check origin/main HEAD
git diff --check
```

Use a separate SAM CLI installation and a clean build directory. The actual host commands used a workspace Python 3.11 venv and SAM CLI 1.174.1 in the tooling venv. Initial SAM commands succeeded but warned about a read-only metadata directory. The approved-head rerun used the workspace metadata directory below. Validation denied outbound HTTP via a loopback proxy. Build network use was limited to package downloads. Docker pulled the public Lambda image and ran it with networking disabled.

```bash
(
  unset AWS_PROFILE AWS_DEFAULT_PROFILE AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
  export AWS_CONFIG_FILE=/dev/null AWS_SHARED_CREDENTIALS_FILE=/dev/null
  export AWS_EC2_METADATA_DISABLED=true AWS_DEFAULT_REGION=us-east-2 SAM_CLI_TELEMETRY=0
  mkdir -p ../sam-cli-metadata
  export __SAM_CLI_APP_DIR="$(cd ../sam-cli-metadata && pwd)"
  env HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 \
    ALL_PROXY=http://127.0.0.1:9 NO_PROXY= sam validate --lint --template-file deploy/aws/template.yaml
  PATH="$(cd ../preflight-311/bin && pwd):$PATH" sam build --template-file deploy/aws/template.yaml \
    --build-dir ../preflight-sam-approved
)
artifact_dir="$(cd ../preflight-sam-approved/AssistantFunction && pwd)"
(cd "$artifact_dir" && zip -qr ../../preflight-approved.zip .)
du -sb --apparent-size "$artifact_dir"
stat -c '%s %n' ../preflight-approved.zip
unzip -tq ../preflight-approved.zip
sha256sum ../preflight-approved.zip
python3.11 -m venv ../preflight-package-check
PYTHONPATH="$artifact_dir" ../preflight-package-check/bin/python -m pip check
find "$artifact_dir" -name '*.so' -exec readelf --version-info '{}' + | rg -o 'GLIBC_[0-9.]+' | sort -Vu | tail -1

docker pull --platform linux/amd64 public.ecr.aws/lambda/python:3.11@sha256:a0a032933158567110dd21d59f3260cbf634f84ef672780a421f7effd2455056
docker run --rm --pull=never --platform linux/amd64 --network none --read-only --tmpfs /tmp \
  --mount "type=bind,src=$artifact_dir,dst=/var/task,readonly" -w /var/task \
  -e PYTHONPATH=/var/task -e PYTHONDONTWRITEBYTECODE=1 -e AWS_EC2_METADATA_DISABLED=true \
  -e SECRETS_PROVIDER=env -e STORAGE_PROVIDER=sqlite -e MODEL_PROVIDER=fallback \
  -e MISTRAL_TTS_ENABLED=false -e MORNING_BRIEF_PREGENERATE_AUDIO=false \
  -e PUSH_NOTIFICATIONS_ENABLED=false -e BRIEF_HISTORY_DB_PATH=/tmp/history.db \
  -e PREFERENCES_DB_PATH=/tmp/preferences.db -e NOTIFICATION_DB_PATH=/tmp/push.db \
  -e BRIEF_AUDIO_DIR=/tmp/audio --entrypoint /var/lang/bin/python3.11 \
  public.ecr.aws/lambda/python:3.11@sha256:a0a032933158567110dd21d59f3260cbf634f84ef672780a421f7effd2455056 \
  -c 'import platform, sys, aiohttp, cryptography, pywebpush, pydantic_core; from app.aws_lambda import handler; print(sys.version.split()[0], platform.machine(), platform.libc_ver()); r = handler({"source": "aws.scheduler", "detail": {"action": "send_morning_brief"}}, None); assert r["statusCode"] == 200 and r["body"]["status"] == "skipped" and r["body"]["history_id"]'
```

The approved-head ZIP SHA-256 was `0a4ab4604e1396aa2e66ef58f3373feca0af60c19eb2056d9cd8395acf8b4b6c`. Archive timestamps and generated bytecode can change when rebuilding. The ZIP inspection excluded application data, tests, benchmark assets, credentials and `.env`. The package contains the certifi and botocore public CA bundles. SAM's Makefile targets manylinux2014 x86_64 for the native dependencies and installs Web Push packages separately with `--no-deps`. Dependency requirements float, so retain the exact tested artifact, dependency versions, checksum and packaged template, and repeat import, dependency and push checks for each rebuilt artifact. #10's benchmark is evidence against deploying Kokoro on the current 512 MiB / 300-second Lambda.

## AWS readiness and lead triage

| Area | Finding and release gate |
| --- | --- |
| **Hosted authentication — release blocker** | The Function URL uses `AuthType: NONE`, so the application token is the private-route gate. `config.py` treats the SSM read as optional and `app/main.py` permits private routes when the expected token is empty. Before release, require a lead-approved resolution and test missing, empty and inaccessible hosted token states. In the release smoke, verify anonymous and incorrect-token requests return 401, correct-token reads return 200, and the public shell remains reachable. |
| State and IAM | The function has DynamoDB CRUD on the existing table and SSM read under the configured prefix. KMS decrypt allows any key through regional SSM. Check the effective role, prefix, and key before release. The Scheduler role can invoke the specific function. R2 uses separate S3-compatible credentials, with cache reads plus existing list/delete cleanup access. Confirm no table, function URL, schedules or role replacement. The template has no explicit table retention or deletion protection, so preserve the existing stack and verify a recoverable state backup before updating. |
| Default text and audio | SAM defaults `ModelProvider=fallback`, `ModelFallbackProvider=fallback`, `HostedTaskText=false`, news `off`, finance and daily note `auto`, and the daily quote `true`. This is deterministic, even though the finance and note feature modes are `auto`. SAM pins `MORNING_BRIEF_PREGENERATE_AUDIO=false`. `MISTRAL_TTS_ENABLED` is absent from the template and defaults false in code. Local `.env.example` is explicitly off for both audio flags. Cache reads and device playback remain available. |
| Secrets and health | Env values take precedence over SSM. Selected Cloudflare/Groq credentials are read from SSM on startup and successful reads are cached per process. Mistral is still looked up as an optional secret, and `/status` aggregates Mistral and SMTP into `ssm_secrets_configured`. That aggregate can be false in an intentional Mistral-free, push-only release. Check individual capabilities and verify actual behavior. Treat missing auth or VAPID configuration as a stop. |
| Deploy helper | `scripts/deploy_aws_app.py` maps text params and existing schedules, uses automatic S3 resolution, executes without confirmation, and requires SMTP and R2 fields even with scheduled email and synthesis off. It prints the app URL. For this guarded release use a review-only change set and an existing approved artifact bucket. Preserve nonsecret parameter values. |
| Shared guidance to reconcile | README still describes pre-generation as default-on and the old client as gating cache on live TTS. The AWS guide still lists a Mistral key among setup secrets, shows Mistral activation overrides, and describes the old cache gate. Reconcile those sections with the merged audio checklist, hosted-text doc and default-off settings before operator handoff. |
| Scheduling and cache | SAM schedules 08:45 preparation and 09:00 send in America/Toronto by default. Scheduler's three retries within an hour cover event delivery to Lambda. Handler failures and Lambda asynchronous retry policy are a separate check. Receipts suppress repeated completed recipient sends on sequential retry. Overlap, ambiguous provider outcomes and a failure before recording a receipt can duplicate delivery. R2 lifecycle, expiry and network errors are separate from the device speech path. |

## Controlled release runbook

**Authorization boundary.** Offline validation above is complete. Lead review and explicit user authorization are required before reading the live AWS account or provider dashboards, changing secrets or settings, uploading artifacts, creating/executing a change set, making any live provider call, exercising production push, or revoking Mistral. Device acceptance against the live PWA also requires authorization. Use the already deployed stack and existing services. If the prerequisites are missing, stop and bring the decision to the lead.

### 1. Release preparation and secure configuration

1. Resolve the auth gate. Record the reviewed merged-main SHA, rerun the offline preflight on a clean checkout at that SHA, and retain the tested ZIP and its SHA-256 in the private release record. Capture the **previous deployed** SHA or Lambda code digest, original packaged template with its exact artifact references, complete prior parameter values, schedule states/time zone and existing DynamoDB, R2 and SSM identities. Keep the record under private operator access. Confirm the previous artifact remains retrievable and its configuration is compatible with retired Mistral credentials. A Git checkout alone cannot restore floating dependencies.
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
- **Restore the previous known-good release.** For a failed stack update, inspect CloudFormation's rollback state and verify the resulting settings. For a completed release, use the saved **packaged** prior template and matching prior parameter manifest. Preserve the stack, table, schedules, VAPID and auth credentials, and R2 resources. Never delete and recreate them as a rollback. Review for replacements, then execute the approved rollback change set. These commands assume the saved packaged template fits the inline CloudFormation template limit. For a larger template, use its approved existing S3 template URL.

  ```bash
  aws cloudformation create-change-set --stack-name "$STACK" --change-set-name "$ROLLBACK_SET" \
    --change-set-type UPDATE --template-body "file://$PREVIOUS_PACKAGED_TEMPLATE" \
    --parameters "file://$PREVIOUS_PARAMETERS" --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND \
    --profile "$AWS_PROFILE" --region "$AWS_REGION"
  aws cloudformation wait change-set-create-complete --stack-name "$STACK" --change-set-name "$ROLLBACK_SET" \
    --profile "$AWS_PROFILE" --region "$AWS_REGION"
  aws cloudformation describe-change-set --stack-name "$STACK" --change-set-name "$ROLLBACK_SET" \
    --profile "$AWS_PROFILE" --region "$AWS_REGION"
  aws cloudformation execute-change-set --stack-name "$STACK" --change-set-name "$ROLLBACK_SET" \
    --profile "$AWS_PROFILE" --region "$AWS_REGION"
  aws cloudformation wait stack-update-complete --stack-name "$STACK" \
    --profile "$AWS_PROFILE" --region "$AWS_REGION"
  ```

  The pre-project main code calls synthesis on scheduled send and can block delivery when audio is absent. It is an unsafe text-only rollback after Mistral retirement unless its relevant behavior has been separately verified. Prefer a tested Mistral-free rollback artifact with #9 delivery protection. After rollback verify auth, history, preferences, cached playback, PWA shell refresh and the next scheduled delivery.
- **Retire Mistral after acceptance.** Obtain explicit approval after the observation window, at least one successful actual morning delivery, and validation of a Mistral-free rollback. Confirm no other approved workload uses the old credential. Keep both TTS flags off and all active text selectors on authorized providers or fallback. Revoke the Mistral key and remove the associated `mistral_api_key` SSM entry and any environment override under the separate authorized change. Recheck on a fresh Lambda execution environment because the process caches secrets. Verify disabled live synthesis, saved history and cached audio, a working device fallback, stable schedules, and no Mistral usage during the agreed monitoring window. Keep R2 cached MP3s under their existing expiry policy.

## Additional local smoke commands

Run from the integration worktree with the same test venv. Both checks disable external sockets before application imports.

<details>
<summary>Both hosted providers fail, and the saved brief still delivers</summary>

```bash
AWS_EC2_METADATA_DISABLED=true PYTHONPATH=. ../preflight-311/bin/python - <<'PY'
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import httpx
import pywebpush
from fastapi.testclient import TestClient
from pytest_socket import disable_socket

disable_socket(allow_unix_socket=True)
with TemporaryDirectory() as tmp:
    os.environ.update(
        SECRETS_PROVIDER="env", STORAGE_PROVIDER="sqlite", TIMEZONE="America/Toronto",
        MODEL_PROVIDER="cloudflare", MODEL_FALLBACK_PROVIDER="groq", HOSTED_TASK_TEXT="false",
        CLOUDFLARE_ACCOUNT_ID="a" * 32, CLOUDFLARE_AI_TOKEN="synthetic", GROQ_API_KEY="synthetic",
        NEWS_SUMMARY_PROVIDER="llm", FINANCE_INTELLIGENCE_PROVIDER="llm", DAILY_NOTE_PROVIDER="llm",
        DAILY_QUOTE_ENABLED="true", MISTRAL_TTS_ENABLED="false",
        MORNING_BRIEF_PREGENERATE_AUDIO="false", MORNING_BRIEF_EMAIL_ENABLED="false",
        APP_ACCESS_TOKEN="synthetic", PUSH_NOTIFICATIONS_ENABLED="true",
        PUSH_VAPID_PUBLIC_KEY="synthetic", PUSH_VAPID_PRIVATE_KEY="synthetic",
        PREFERENCES_DB_PATH=str(Path(tmp) / "preferences.db"),
        BRIEF_HISTORY_DB_PATH=str(Path(tmp) / "history.db"),
        NOTIFICATION_DB_PATH=str(Path(tmp) / "notifications.db"),
        BRIEF_AUDIO_DIR=str(Path(tmp) / "audio"),
    )
    os.environ.pop("MISTRAL_API_KEY", None)

    import config
    from app.aws_lambda import handler
    from app.main import app
    from app.services import brief_generator as brief
    from app.services import push_notifications

    assert config.MISTRAL_API_KEY == ""
    attempts = []
    client_factory = httpx.AsyncClient

    def reject(request):
        host = request.url.host
        attempts.append(host)
        return httpx.Response({"api.cloudflare.com": 503, "api.groq.com": 429}[host])

    client = TestClient(app)
    headers = {"X-App-Token": "synthetic"}
    push_notifications.save_push_subscription({
        "endpoint": "https://example.invalid/device", "keys": {"auth": "x", "p256dh": "y"},
    })
    off = Mock(side_effect=AssertionError("unexpected optional request"))
    with (
        patch.object(httpx, "AsyncClient", side_effect=lambda **kw: client_factory(
            transport=httpx.MockTransport(reject), **kw)),
        patch.object(brief, "fetch_rss_headlines",
                     return_value=[{"title": "Test story", "summary": "RSS text."}]),
        patch.object(brief, "fetch_rss_items", return_value=[{"title": "Rates held."}]),
        patch.object(brief, "_open_url", off),
        patch.object(brief, "fetch_article_text", off),
        patch("app.services.brief_audio.generate_mistral_speech", off),
        patch.object(pywebpush, "webpush") as push,
    ):
        assert client.get("/brief/history").status_code == 401
        assert client.get("/preferences").status_code == 401
        prefs = {"finance_watchlist": ["TEST"]}
        assert client.post("/preferences", json=prefs, headers=headers).status_code == 200
        response = client.get("/brief/morning?audio=false", headers=headers)
        response.raise_for_status()
        edition = response.json()
        assert edition["daily_quote"][0]["generated_by"] == "fallback"
        assert edition["finance"][0]["generated_by"] == "fallback"
        assert edition["news"][0]["summary"] == "RSS text."
        assert edition["text_usage"] == {"requests": 2, "reported_tokens": 0}

        event = {"source": "aws.scheduler", "detail": {"action": "send_morning_brief"}}
        sent = handler(event, None)["body"]
        assert sent["status"] == "sent" and sent["history_id"] == edition["history_id"]
        assert handler(event, None)["body"]["status"] == "already_sent"
        push.assert_called_once()
        history = f"/brief/history/{edition['history_id']}?include_audio_status=false"
        assert client.get(history, headers=headers).json()["brief"]["news"] == edition["news"]
        assert len(client.get("/brief/history", headers=headers).json()) == 1
        assert client.get("/preferences", headers=headers).json()["finance_watchlist"] == ["TEST"]
        assert client.get("/tts/status", headers=headers).json()["state"] == "disabled"
    assert attempts == ["api.cloudflare.com", "api.groq.com"]
    off.assert_not_called()
    print("PASS: both hosted failures, deterministic text, auth/preferences/history, one scheduled push")
PY
```

</details>

<details>
<summary>Mocked hosted SSM access denial reproduces the authentication blocker</summary>

```bash
fixture_dir="$(mktemp -d)"
env -u APP_ACCESS_TOKEN SECRETS_PROVIDER=ssm AWS_EC2_METADATA_DISABLED=true \
  STORAGE_PROVIDER=sqlite PREFERENCES_DB_PATH="$fixture_dir/preferences.db" \
  ../preflight-311/bin/python - <<'PY'
import os
from unittest.mock import Mock, patch

from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from pytest_socket import disable_socket

disable_socket(allow_unix_socket=True)
ssm = Mock()
ssm.get_parameter.side_effect = ClientError({"Error": {"Code": "AccessDeniedException"}}, "GetParameter")
with patch("boto3.client", return_value=ssm):
    import config
    from app.main import app

    assert "APP_ACCESS_TOKEN" not in os.environ and config.APP_ACCESS_TOKEN == ""
    ssm.get_parameter.assert_any_call(
        Name=config.SSM_PARAMETER_PREFIX + "/app_access_token", WithDecryption=True,
    )
    response = TestClient(app).get("/preferences")
    assert response.status_code == 200
    print("Mocked SSM access denied for app_access_token; unauthenticated preferences returned 200")
PY
```

The assertion records the observed defect. Release acceptance requires rejecting the unauthenticated request when hosted auth configuration fails.

</details>
