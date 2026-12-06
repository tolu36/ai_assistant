export function briefChunks(parts, split) {
  return parts.flatMap((text, index) => split(text, index === 0 ? 90 : 200));
}

export function audioSchedule(now, previousEnd, lead = 0.025) {
  const at = Math.max(now + lead, previousEnd ?? 0);
  return { at, gapMs: previousEnd === null ? 0 : Math.max(0, at - previousEnd) * 1000 };
}

export function startPlayback({ chunks, context, generate, onStatus, onSuccess, onFailure, rate = 1 }) {
  const launched = performance.now();
  const sources = new Set();
  const metrics = {
    chunks: chunks.length, generated: 0, played: 0, firstSpeechMs: null,
    generationMs: 0, audioSeconds: 0, gaps: 0, gapMs: 0, maximumBuffered: 0,
  };
  let scheduledEnd = null;
  let next = 0;
  let paused = false;
  let running = false;
  let closed = false;
  let failure;

  function close() {
    if (closed) return;
    closed = true;
    for (const source of sources) {
      source.onended = null;
      source.stop();
      source.disconnect();
    }
    sources.clear();
    context.close().catch(() => {});
  }

  function finishIfDrained() {
    if (sources.size || closed || running) return;
    if (failure || metrics.played === chunks.length) {
      const report = { ...metrics, rtf: metrics.audioSeconds ? metrics.generationMs / 1000 / metrics.audioSeconds : null };
      close();
      if (failure) onFailure(failure, chunks.slice(metrics.played), report);
      else onSuccess(report);
    }
  }

  function enqueue({ pcm, rate: sampleRate, generatedMs }) {
    const audio = context.createBuffer(1, pcm.length, sampleRate);
    audio.copyToChannel(pcm, 0);
    const source = context.createBufferSource();
    source.buffer = audio;
    source.playbackRate.value = rate;
    source.connect(context.destination);
    const { at, gapMs } = audioSchedule(context.currentTime, scheduledEnd);
    if (scheduledEnd === null) {
      metrics.firstSpeechMs = Math.round(performance.now() - launched + 1000 * (at - context.currentTime));
      if (!paused) onStatus("playing", "Reading with Cori locally.");
    }
    if (gapMs > 10) {
      metrics.gaps++;
      metrics.gapMs += gapMs;
    }
    scheduledEnd = at + audio.duration / rate;
    metrics.audioSeconds += audio.duration;
    metrics.generationMs += generatedMs;
    metrics.generated++;
    sources.add(source);
    metrics.maximumBuffered = Math.max(metrics.maximumBuffered, sources.size);
    source.onended = () => {
      source.disconnect();
      sources.delete(source);
      metrics.played++;
      finishIfDrained();
      void pump();
    };
    source.start(at);
  }

  async function pump() {
    if (running || closed || failure) return;
    running = true;
    try {
      // One inference in flight, and at most three buffered sources including playback.
      while (!closed && next < chunks.length && sources.size < 3) {
        const result = await generate(chunks[next]);
        if (closed) return;
        enqueue(result);
        next++;
      }
    } catch (error) {
      failure = error;
    } finally {
      running = false;
      finishIfDrained();
    }
  }

  onStatus("loading", "Preparing Cori locally…");
  context.resume().then(pump, (error) => {
    failure = error;
    finishIfDrained();
  });

  return {
    cancel: close,
    async toggle() {
      if (closed || scheduledEnd === null) return;
      try {
        if (paused) {
          await context.resume();
          paused = false;
          if (!closed) onStatus("playing", "Reading with Cori locally.");
        } else {
          await context.suspend();
          paused = true;
          if (!closed) onStatus("paused", "Cori paused.");
        }
      } catch (error) {
        if (!closed) {
          const remaining = chunks.slice(metrics.played);
          close();
          onFailure(error, remaining, metrics);
        }
      }
    },
  };
}
