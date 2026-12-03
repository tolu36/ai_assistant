# Hosted text generation

The default is deterministic. The operator can enable one hosted text provider or explicitly select two in order. Credentials alone do not activate a provider. Review account billing controls, quotas and data handling for **each** selected service before authorizing activation. Application limits cannot guarantee a zero bill. [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) and [Groq data handling](https://console.groq.com/docs/your-data).

| Setting | Cloudflare Workers AI | Groq |
| --- | --- | --- |
| Provider name | `cloudflare` | `groq` |
| Model setting and default | `CLOUDFLARE_TEXT_MODEL=@cf/openai/gpt-oss-20b` | `GROQ_TEXT_MODEL=openai/gpt-oss-20b` |
| Credentials | `CLOUDFLARE_AI_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` | `GROQ_API_KEY` |
| HTTPS endpoint | `api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1/chat/completions` | `api.groq.com/openai/v1/chat/completions` |
| Output token parameter | `max_tokens` | `max_completion_tokens` |

Both adapters send one non-streaming chat with low reasoning effort and read the completed assistant message from `choices[0].message.content`. Truncated completions, empty messages and malformed envelopes fall back. Compatible model substitutions must support this contract. Local endpoint overrides (`CLOUDFLARE_TEXT_URL`, `GROQ_TEXT_URL`) accept only the official HTTPS host and chat path. [Workers AI compatibility](https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/), [Cloudflare model](https://developers.cloudflare.com/workers-ai/models/gpt-oss-20b/), [Groq model](https://console.groq.com/docs/model/openai/gpt-oss-20b) and [Groq API](https://console.groq.com/docs/api-reference).

## Activation and rollback

After approval, select `MODEL_PROVIDER=cloudflare` and `MODEL_FALLBACK_PROVIDER=groq` for that ordering. Selecting only one hosted provider ends in deterministic fallback. Set `MODEL_PROVIDER=fallback` to turn off the chain. Legacy Mistral and local Transformers/llama.cpp configurations remain available. The hosted-primary path accepts only Cloudflare or Groq as its optional secondary.

On AWS, the deployment helper maps the two selectors, the model settings and `HOSTED_TASK_TEXT` to `ModelProvider`, `ModelFallbackProvider`, `CloudflareTextModel`, `GroqTextModel` and `HostedTaskText`. Store the three credential/account values as SecureStrings under the existing SSM prefix with lowercase names. Local development reads them from the environment. Keep real values out of examples and pull requests.

News sends excerpts from the configured feeds' articles. Finance sends only headline titles from the generic public feeds configured in `FINANCE_RSS_FEEDS`. Use non-personalized feeds for this setting. Ticker-specific feed results, watchlists and topic preferences are processed locally for finance cards and deterministic context. The existing ticker queries still go to the RSS service. The Cloudflare and Groq models select indices and the app renders the selected source wording. Source selection can still be incomplete or misleading. Use trusted feeds approved for external processing. Reflections send the brief date and a fixed prompt, then validate the two returned text fields. Each feature keeps its existing off/auto/llm switch and deterministic fallback.

Scheduling keeps task text local with a hosted-primary chain unless `HOSTED_TASK_TEXT=true` is explicitly authorized. Enabling this flag allows both selected services to receive task instructions. Verify account retention settings, including Groq ZDR, before allowing personal text. The recovery edition for missed preparation bypasses all text providers.

## Budgets and observations

Each brief or task shares up to six hosted attempts and a 20-second hosted time allowance. The brief charges elapsed inference time across all attempts, including failures and body reads. Its five-second per-attempt cap gives the daily note, finance snapshot and first news summary time to run even when one provider attempt fails. RSS and article retrieval use their own socket timeouts, so total brief wall time can exceed 20 seconds. The task parser keeps its 20-second wall-clock deadline and six-second per-attempt cap.

The brief attempts the daily note and generic finance snapshot before per-article news summaries. The returned sections still appear as daily note, news, sports and finance. When the hosted chain has no provider or budget for another summary, the remaining news items keep their RSS text and the app skips their article downloads. Provider failures and missing feeds can still leave a section on deterministic fallback.

The prompt is limited to 8,192 UTF-8 bytes, and the output limit is the smaller of `MODEL_MAX_TOKENS` (default 256) and 512. The run reserves at most 20,000 token units, estimating input as one unit per UTF-8 byte plus 128 for formatting and reserving the full output cap. Failed attempts consume their reservation. A larger reported usage raises the charge against the remaining budget.

An HTTP failure (including 401/403, 402, 429 or 5xx), timeout, transport failure or malformed completion opens that provider's circuit for the rest of the run. There are zero same-provider retries. The next explicitly selected provider can use the remaining budget. A fresh run starts with fresh circuits. Short output limits can cause reasoning models to truncate before producing a final answer.

`/llm/status` reports configuration and the last observed transport result for the current model, credentials and endpoint in this process. Before first use, `reachable` is null and `verified` is false. An HTTP rejection demonstrates reachability. A completed, nonempty assistant response verifies the transport contract only. Feature validation still decides whether the text is usable. Neither the default status read nor `check=true` probes these hosted providers. Observations disappear on process restart and may differ across Lambda instances.

Briefs and parsed tasks with hosted attempts include `text_usage.requests` and the sum of provider-reported `usage.total_tokens` when supplied. Unknown usage, including ambiguous timeouts, cannot be reconciled from this counter. News summaries carry `summary_provider`, daily notes and finance snapshots carry `generated_by`, and tasks carry `parser_provider`. The name denotes the accepted result or the feature's fallback. Hosted billing, latency and model quality require separately authorized acceptance.
