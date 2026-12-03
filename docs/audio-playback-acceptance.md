# Audio playback acceptance on Samsung Android

Use synthetic briefs on an authorized test instance. Have one saved brief with legacy MP3 audio, a brief without audio, and a long multi-section brief. Keep server synthesis disabled and leave the Mistral key unset for the playback checks.

| Check | Expected result |
| --- | --- |
| Open the legacy brief from History in Chrome, then in the installed PWA. Play a cached section and try All. | Saved chunks play in order. An uncached section uses the selected device voice. Pause, Resume, Stop and speed work. The browser sends authenticated cache GETs and makes no synthesis POSTs. |
| Download an English (United Kingdom) voice in Android's text-to-speech settings, then reopen Chrome/PWA and check Device voice. | Select an `en-GB` entry marked Local if Chrome exposes it. Network entries are labeled and require selection. Automatic chooses a local voice. The chosen voice persists in the same browser storage. |
| Load the uncached brief online, select the downloaded local voice, then enable airplane mode without reloading. Press Play on the already visible text. | Speech remains audible and uses the chosen local voice. If Chrome exposes no working local voice, the status directs the reader to the brief text. Brief fetching and cached MP3 retrieval while offline are separate from synthesis of already loaded text. |
| Read the long brief at two speeds. Pause/resume mid-chunk, tap Stop during loading and speech, then switch sections or open a different history entry and press Play again. | Chunks complete in order with a single active stream. Speed applies to the next device chunk or when speech resumes. Resume may repeat the current word or short chunk depending on engine boundary events. Old work never resumes after Stop or a switch. |
| Try a missing cached chunk and then a browser without a usable local voice. | Device speech can restart the affected section because the existing manifest has no text offsets. If speech is unavailable, the rendered text remains readable and the status directs the reader to it. |

Cache availability reflects the saved manifest. Playback checks each file when fetched. The browser never requests live Mistral synthesis as a fallback. A server operator can explicitly enable the existing manual synthesis endpoints with `MISTRAL_TTS_ENABLED=true` and a configured key. Pre-generation also requires `MORNING_BRIEF_PREGENERATE_AUDIO=true`. Both default to disabled, and the existing expiry policy still runs during brief preparation.

Run `python -m pytest -q` and `node --test tests/frontend/read-aloud.test.cjs` locally. The frontend suite uses synthetic browser media and speech APIs. Physical Samsung listening, voice exposure, airplane-mode speech and installed-PWA behavior require device acceptance.
