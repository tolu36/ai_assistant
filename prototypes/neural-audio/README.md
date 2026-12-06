# Cori Medium in the Daily Brief PWA

This loopback-only development prototype serves the existing PWA shell and reuses its Read aloud controls and device voice. It adds a Cori opt-in and two pinned fictional briefs. All inference runs in a desktop or phone browser worker. The server serves only the public voice assets, app shell and synthetic test briefs. The deployment build packages `app/`, so it does not ship the prototype.

## Test on a Samsung S25

1. On the computer, use Python 3.9 or newer from this checkout. Fetch the pinned PR #19 fixture revision and prepare the downloads.

   ```sh
   git fetch origin 5161fa3ce76c83f25be75af5419b9fe814be2f04
   python prototypes/neural-audio/serve.py --prepare
   python prototypes/neural-audio/serve.py
   ```

2. Connect the S25 by USB. Enable USB debugging in Developer options, approve this computer on the phone, and run `adb reverse tcp:8765 tcp:8765` with [Android Platform Tools](https://developer.android.com/tools/releases/platform-tools). In **Chrome on the phone**, open `http://localhost:8765/`. This uses the same PWA code on a local test origin. Chrome’s **Install app** or **Add to Home screen** is optional for a standalone-window test.
3. Under **Cori Medium**, tap **Download voice and samples**. The browser verifies the 93.4 MB download. When ready, select the **8,031 characters** brief and **All**, leave speed at **1.00×**, and tap the existing **Play** button. This starts Cori because downloading selects the opt-in. Try Pause, Resume and Stop. To compare, clear **Use Cori for read aloud**, select a downloaded local British English device voice if available, and play the same brief.
4. Turn on airplane mode and turn Wi-Fi off. Disconnect USB, reopen the saved page or installed local PWA, and enable **Use Cori for read aloud** again. Play the entire first fixture, then switch to the **8,668 characters** fixture and play it. Neither the computer nor an Internet connection is needed after the verified download. If Chrome evicts part of the bundle, reconnect and use the download button to repair it. A retained test brief can still use device speech if the corresponding device voice works offline.
5. After testing, **Remove downloads** clears the model and fixtures. To remove the USB port mapping, reconnect and run `adb reverse --remove tcp:8765`.

## Acceptance to record on the phone

| Check | Pass condition |
| --- | --- |
| Cold and warm start | In airplane mode, reopen the page for cold timing and replay within 75 seconds for warm timing. Use **Daily Note** for a quick precheck, then confirm **All** on both fixtures. First speech is at most 8 s cold and 3 s warm. The panel measures the first scheduled audio buffer, including local startup and excluding download time. |
| Complete narration | Both full fixtures finish in section order. The panel reports every chunk played, synthesis RTF below 1 at normal speed, and zero playback underruns. Listen for missing or repeated words, joins, pauses, names, and numbers. |
| Controls and fallback | Pause stops speech, Resume continues in order, and Stop immediately silences playback. Switching brief or section cancels the previous audio. With Cori disabled, the original device voice still reads the complete fixture. Rate changes take effect on the next Cori playback. |
| Phone resources | Record device/Chrome version, storage used, rough battery drop and warmth over two full runs, and any app reload or Android memory warning. Record best-effort Chrome memory if available. |
| Screen lock and background | Test locking the screen and switching apps, and report whether speech stops, resumes or continues. Foreground playback is the prototype’s supported test target. |
| Listening preference | Compare Cori and the installed device voice on the same text. Record the preferred voice and specific pronunciation or pacing issues. |

The prototype keeps one inference request in flight and at most three PCM buffers scheduled in Web Audio. It releases finished buffers, terminates the worker on Stop, and keeps a successful session warm for up to 75 seconds. After a synthesis error it drains already scheduled audio and tries the device voice on the remaining text. It stores no generated audio. Test briefs are unusable after their seven-day expiry and are purged when the prototype next runs. The reusable voice can stay downloaded until removal or browser eviction. The existing PWA app, notification schedules, production audio cache and server-side history are outside the prototype.

## Desktop verification

```sh
node --test tests/frontend/read-aloud.test.cjs prototypes/neural-audio/player.test.mjs
# In another terminal, start serve.py as shown above.
# Set PLAYWRIGHT_CORE to a local playwright-core installation, or make it available on NODE_PATH.
node prototypes/neural-audio/browser-check.cjs --fixtures
```

The browser check uses installed desktop Chrome. It tests actual Web Audio playback, an offline reload, pause/resume, cancellation, missing runtime files with a simulated device voice, expiry, removal and no external requests. It also synthesizes both complete fixtures and compares the ordered input with the source. The full-fixture test checks every PCM response and projects underruns from the measured per-chunk speed and the three-buffer limit. The projection is not a full-length speaker playback measurement. Samsung timings, naturalness, memory, battery, and lock/background behavior require the phone check.

Desktop Chrome 158 on Windows, WASM with two threads. The Daily Note played two chunks offline with no detected underruns. First scheduled speech on the final browser precheck was 1.80 s cold and 0.97 s warm. Browser storage was about 93.6 MB after download, including the PWA shell.

| Full offline synthesis | Chunks | PCM duration | Synthesis RTF | Projected underruns at 1× |
| --- | ---: | ---: | ---: | ---: |
| 8,031-character fixture | 48 | 530 s | 0.151 | 0 |
| 8,668-character fixture | 52 | 569 s | 0.154 | 0 |

## Assets and licensing

The repository distributes only the prototype source. The preparation script downloads pinned, SHA-256-checked assets from their original publishers into an ignored local directory. It serves them only over the test computer’s loopback interface and USB forwarding for the same user’s evaluation. Do not host or redistribute the prepared bundle. Public distribution of the embedded eSpeak NG binaries would require verified corresponding source, exact build inputs and the applicable license notices. The published browser bundle provides a build recipe, and exact dependency revisions for its embedded binary were not established here.

- **Cori Medium** uses Piper voice files pinned to `a6a610ca99eea18a5730d7db5b46ad129b80d5ac`. Credit Cori Samuel, the Hi-Fi TTS/NVIDIA dataset contributors, and the Piper voice maintainers. The voice card and its hifi_tts_92 base card identify Hi-Fi TTS audio as CC BY 4.0. The prototype uses the unmodified model and config. [Cori voice card](https://huggingface.co/rhasspy/piper-voices/blob/a6a610ca99eea18a5730d7db5b46ad129b80d5ac/en/en_GB/cori/medium/MODEL_CARD) · [Base voice card](https://huggingface.co/rhasspy/piper-voices/blob/a6a610ca99eea18a5730d7db5b46ad129b80d5ac/en/en_US/hifi_tts_92/medium/MODEL_CARD) · [Hi-Fi TTS dataset and attribution](https://www.openslr.org/109/)
- **ONNX Runtime Web 1.22.0** is the MIT-licensed browser inference runtime. Its package supplies the SIMD WASM and loader. [License and source](https://github.com/microsoft/onnxruntime/tree/v1.22.0)
- **Piper phonemizer browser runtime** uses `@diffusionstudio/piper-wasm@1.0.0`. The package wrapper and Piper phonemizer use MIT licensing, and the bundled eSpeak NG component is GPL-3.0-or-later. [Bundle and build recipe](https://github.com/diffusionstudio/piper-wasm) · [Piper phonemizer source](https://github.com/rhasspy/piper-phonemize) · [eSpeak NG license and source](https://github.com/espeak-ng/espeak-ng)
