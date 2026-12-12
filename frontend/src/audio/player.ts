/**
 * Plays TTS audio sent by the server: `tts_start` → binary mp3 frames → `tts_done`.
 * Streams through MediaSource where `audio/mpeg` is supported (Chrome, Edge, Firefox,
 * Safari 17+ via ManagedMediaSource); otherwise plays the whole clip at `tts_done`.
 */

type MS = typeof MediaSource;

function mediaSourceCtor(): MS | null {
  const w = window as unknown as { ManagedMediaSource?: MS; MediaSource?: MS };
  const ctor = w.MediaSource ?? w.ManagedMediaSource ?? null;
  return ctor && ctor.isTypeSupported?.("audio/mpeg") ? ctor : null;
}

export class TtsPlayer {
  private audio: HTMLAudioElement | null = null;
  private chunks: Uint8Array[] = [];
  private format: "mp3" | "none" = "none";
  private source: MediaSource | null = null;
  private buffer: SourceBuffer | null = null;
  private queue: Uint8Array[] = [];
  private done = false;
  private url: string | null = null;
  onEnded: () => void = () => {};

  private el(): HTMLAudioElement {
    if (!this.audio) {
      this.audio = new Audio();
      this.audio.addEventListener("ended", () => this.finish());
      this.audio.addEventListener("error", () => this.finish());
    }
    return this.audio;
  }

  /** Call from a user gesture once so iOS allows later playback. */
  unlock() {
    try {
      const a = this.el();
      a.muted = true;
      void a.play()?.catch(() => {});
      a.pause();
      a.muted = false;
    } catch {
      /* not supported (e.g. tests) */
    }
  }

  start(format: "mp3" | "none") {
    this.reset();
    this.format = format;
    this.done = false;
    if (format !== "mp3") return;
    const Ctor = mediaSourceCtor();
    if (!Ctor) return;
    const ms = new Ctor();
    this.source = ms;
    const a = this.el();
    a.disableRemotePlayback = true;
    this.url = URL.createObjectURL(ms);
    a.src = this.url;
    ms.addEventListener("sourceopen", () => {
      try {
        this.buffer = ms.addSourceBuffer("audio/mpeg");
        this.buffer.addEventListener("updateend", () => this.pump());
        this.pump();
      } catch {
        this.source = null;
      }
    });
    void a.play()?.catch(() => {});
  }

  push(data: ArrayBuffer) {
    const chunk = new Uint8Array(data);
    this.chunks.push(chunk);
    if (this.source) {
      this.queue.push(chunk);
      this.pump();
    }
  }

  private pump() {
    const b = this.buffer;
    if (!b || b.updating) return;
    const next = this.queue.shift();
    if (next) {
      b.appendBuffer(next as unknown as BufferSource);
    } else if (this.done && this.source?.readyState === "open") {
      try {
        this.source.endOfStream();
      } catch {
        /* already ended */
      }
    }
  }

  end() {
    this.done = true;
    if (this.format !== "mp3" || this.chunks.length === 0) {
      this.finish();
      return;
    }
    if (this.source) {
      this.pump();
      return;
    }
    const blob = new Blob(this.chunks as unknown as BlobPart[], { type: "audio/mpeg" });
    this.url = URL.createObjectURL(blob);
    const a = this.el();
    a.src = this.url;
    const played = a.play();
    if (played) played.catch(() => this.finish());
  }

  stop() {
    this.audio?.pause();
    this.finish();
  }

  private finish() {
    this.reset();
    this.onEnded();
  }

  private reset() {
    this.chunks = [];
    this.queue = [];
    this.buffer = null;
    this.source = null;
    if (this.url) URL.revokeObjectURL(this.url);
    this.url = null;
  }
}

/** Offline fallback: the browser's own voice. */
export function speakLocally(text: string, locale: string): Promise<void> {
  return new Promise((resolve) => {
    if (!("speechSynthesis" in window)) return resolve();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = locale;
    const voice = speechSynthesis.getVoices().find((v) => v.lang === locale);
    if (voice) u.voice = voice;
    const timer = window.setTimeout(resolve, 2000 + text.length * 120);
    u.onend = u.onerror = () => {
      window.clearTimeout(timer);
      resolve();
    };
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
  });
}
