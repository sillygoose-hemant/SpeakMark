import { speakLocally, TtsPlayer } from "../audio/player";
import { useSession } from "../store/session";
import { useSettings } from "../store/settings";
import type { ClientMessage, ClientSettings, ServerMessage, Utterance } from "../types/ws";

export function clientSettings(): ClientSettings {
  const s = useSettings.getState();
  return {
    style: { formality: s.formality, length: s.length },
    floor_phrase_first: s.floorPhraseFirst,
    voice: s.voice,
    learn_preferences: s.learnPreferences,
    adapt_templates: s.adaptTemplates,
    dev: s.dev,
  };
}

/** One WebSocket per conversation screen, reconnecting with backoff. */
export class SessionClient {
  private ws: WebSocket | null = null;
  private retry = 0;
  private closedByUs = false;
  private timer: number | undefined;
  readonly player = new TtsPlayer();
  /** Called when the connection drops (the app switches to offline helpers). */
  onDisconnected: () => void = () => {};
  /** Pauses / resumes microphone capture around the app's own speech. */
  onSpeakingChange: (speaking: boolean) => void = () => {};

  constructor() {
    this.player.onEnded = () => {
      useSession.getState().patch({ speaking: false, speakingText: null });
      this.onSpeakingChange(false);
    };
  }

  connect() {
    this.closedByUs = false;
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws/session`);
    ws.binaryType = "arraybuffer";
    this.ws = ws;
    useSession.getState().patch({ connection: "connecting" });
    ws.onopen = () => {
      this.retry = 0;
      useSession.getState().patch({ connection: "open" });
      const s = useSettings.getState();
      this.send({ type: "hello", locale: s.locale, settings: clientSettings() });
    };
    ws.onmessage = (ev) => {
      if (typeof ev.data === "string") this.handle(JSON.parse(ev.data) as ServerMessage);
      else this.player.push(ev.data as ArrayBuffer);
    };
    ws.onclose = () => {
      if (this.ws !== ws) return;
      this.ws = null;
      const state = useSession.getState();
      state.patch({
        connection: navigator.onLine ? "closed" : "offline",
        busy: false,
      });
      this.onDisconnected();
      if (!this.closedByUs) {
        const delay = Math.min(10_000, 500 * 2 ** this.retry++);
        this.timer = window.setTimeout(() => this.connect(), delay);
      }
    };
  }

  close() {
    this.closedByUs = true;
    window.clearTimeout(this.timer);
    this.ws?.close();
    this.ws = null;
  }

  get open() {
    return this.ws?.readyState === WebSocket.OPEN;
  }

  send(msg: ClientMessage): boolean {
    if (!this.open) return false;
    this.ws!.send(JSON.stringify(msg));
    return true;
  }

  sendUtterance(header: Omit<Utterance, "type">, pcm: ArrayBuffer) {
    if (!this.open) return;
    this.ws!.send(JSON.stringify({ type: "utterance", ...header }));
    this.ws!.send(pcm);
  }

  private handle(msg: ServerMessage) {
    useSession.getState().apply(msg);
    if (msg.type === "tts_start") {
      this.player.start(msg.format);
      this.onSpeakingChange(true);
    }
    if (msg.type === "tts_done") {
      if (msg.local) {
        // No server audio (limit reached or TTS failed): use the device's own voice.
        const locale = useSettings.getState().locale;
        void speakLocally(msg.speakable ?? msg.text, locale).then(() => this.player.stop());
      } else {
        this.player.end();
      }
    }
  }
}

export const client = new SessionClient();
