/**
 * Microphone capture: getUserMedia → Silero VAD (vad-web, AudioWorklet, 16 kHz mono) →
 * one PCM16 utterance per speech segment, sent over the WebSocket (brief §6, §9.1).
 * Listening pauses while the app speaks and for 300 ms afterwards.
 */
import type { MicVAD } from "@ricky0123/vad-web";
import { useSession } from "../store/session";
import { useSettings } from "../store/settings";
import { client } from "../ws/client";
import { levels } from "./levels";

const RESUME_AFTER_SPEAKING_MS = 300;

export function floatToPcm16(audio: Float32Array): ArrayBuffer {
  const out = new Int16Array(audio.length);
  for (let i = 0; i < audio.length; i++) {
    const s = Math.max(-1, Math.min(1, audio[i]));
    out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return out.buffer;
}

export function rms(frame: Float32Array): number {
  let sum = 0;
  for (let i = 0; i < frame.length; i++) sum += frame[i] * frame[i];
  return Math.sqrt(sum / Math.max(1, frame.length));
}

class Capture {
  private vad: MicVAD | null = null;
  private starting: Promise<void> | null = null;
  private paused = false;
  private resumeTimer: number | undefined;
  private n = 0;
  /** When set (enrollment), utterances go here instead of the conversation. */
  sink: ((audio: Float32Array) => void) | null = null;

  async start(): Promise<void> {
    if (this.vad) {
      await this.vad.start();
      return;
    }
    if (this.starting) return this.starting;
    this.starting = this.create().finally(() => (this.starting = null));
    return this.starting;
  }

  private async create() {
    const { MicVAD } = await import("@ricky0123/vad-web");
    const deviceId = useSettings.getState().micDeviceId;
    this.vad = await MicVAD.new({
      model: "v5",
      baseAssetPath: "/vad/",
      onnxWASMBasePath: "/vad/",
      positiveSpeechThreshold: 0.5,
      negativeSpeechThreshold: 0.35,
      redemptionMs: 600,
      preSpeechPadMs: 250,
      minSpeechMs: 200, // trigger sounds are short (0.25 s)
      getStream: () =>
        navigator.mediaDevices.getUserMedia({
          audio: {
            deviceId: deviceId ? { exact: deviceId } : undefined,
            channelCount: 1,
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        }),
      onSpeechStart: () => {
        if (!this.paused) useSession.getState().patch({ hearing: true });
      },
      onVADMisfire: () => useSession.getState().patch({ hearing: false }),
      onSpeechEnd: (audio: Float32Array) => {
        useSession.getState().patch({ hearing: false });
        if (this.paused) return;
        if (this.sink) {
          this.sink(audio);
          return;
        }
        client.sendUtterance(
          {
            id: `u${++this.n}`,
            duration_ms: Math.round((audio.length / 16000) * 1000),
            sample_rate: 16000,
            format: "pcm16",
          },
          floatToPcm16(audio),
        );
      },
      onFrameProcessed: (_p, frame) => {
        levels.value = Math.min(1, rms(frame) * 12);
      },
    });
    levels.live = true;
    await this.vad.start();
  }

  async stop() {
    window.clearTimeout(this.resumeTimer);
    levels.live = false;
    levels.value = 0;
    if (this.vad) {
      await this.vad.destroy();
      this.vad = null;
    }
  }

  /** Called when the app starts / stops speaking. */
  setSpeaking(speaking: boolean) {
    window.clearTimeout(this.resumeTimer);
    if (speaking) {
      this.paused = true;
      void this.vad?.pause();
      useSession.getState().patch({ hearing: false });
    } else {
      this.resumeTimer = window.setTimeout(() => {
        this.paused = false;
        if (useSession.getState().micOn) void this.vad?.start();
      }, RESUME_AFTER_SPEAKING_MS);
    }
  }
}

export const capture = new Capture();
