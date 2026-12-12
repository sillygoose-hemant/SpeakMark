/**
 * Offline fallback (brief §20 Phase 5): no server, so no AI. The owner can still use cached
 * starters, quick phrases, typed sentences and generic replies, spoken with the device's
 * own voice. Where the browser offers SpeechRecognition, other people's speech is shown.
 */
import { speakLocally } from "../audio/player";
import i18n from "../i18n";
import { useSession } from "../store/session";
import { useSettings } from "../store/settings";
import type { OptionKey, OptionOut } from "../types/ws";
import { client } from "../ws/client";

const KEYS: OptionKey[] = ["A", "K", "M", "U"];
let n = 0;

export function isOffline(): boolean {
  return !client.open;
}

function options(texts: string[]): OptionOut[] {
  return KEYS.map((key, i) => ({
    key,
    text: texts[i],
    speakable: texts[i],
    pii_hidden: false,
    sensitive: false,
  }));
}

function showSet(kind: "starter" | "reply", texts: string[], addressedTo: string | null = null) {
  useSession.getState().apply({
    type: "options",
    set_id: `local-${++n}`,
    kind,
    addressed_to: addressedTo,
    options: options(texts),
    menu_page: null,
    needs_reply: true,
    source_text: null,
    has_previous: false,
    unclear: false,
  });
}

export function showOfflineStarters() {
  const mode = useSession.getState().mode;
  showSet("starter", i18n.t(`offline.starters.${mode}`, { returnObjects: true }) as string[]);
}

export async function speakOffline(text: string) {
  const s = useSession.getState();
  s.apply({
    type: "transcript",
    turn_id: `local-t${++n}`,
    speaker: { id: "owner", label: s.ownerLabel, is_owner: true },
    text,
    via: "typed",
  });
  s.patch({ speaking: true, speakingText: text, lastSpoken: text });
  await speakLocally(text, useSettings.getState().locale);
  useSession.getState().patch({ speaking: false, speakingText: null });
}

export function selectOffline(key: OptionKey) {
  const opts = useSession.getState().options;
  const opt = opts?.options.find((o) => o.key === key);
  if (!opts || !opt || opts.chosen) return;
  useSession
    .getState()
    .apply({ type: "selection", set_id: opts.set_id, key, confidence: 1, via: "tap" });
  void speakOffline(opt.text);
}

type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult:
    | ((e: {
        results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }>;
      }) => void)
    | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

let recognition: Recognition | null = null;

/** Others' speech via the browser's own recogniser (Chrome, Safari), when available. */
export function startOfflineListening(): boolean {
  const w = window as unknown as {
    SpeechRecognition?: new () => Recognition;
    webkitSpeechRecognition?: new () => Recognition;
  };
  const Ctor = w.SpeechRecognition ?? w.webkitSpeechRecognition;
  if (!Ctor) return false;
  recognition = new Ctor();
  recognition.lang = useSettings.getState().locale;
  recognition.continuous = true;
  recognition.interimResults = false;
  recognition.onresult = (e) => {
    const last = e.results[e.results.length - 1];
    if (!last?.isFinal || useSession.getState().speaking) return;
    const text = last[0].transcript.trim();
    if (!text) return;
    const s = useSession.getState();
    s.apply({
      type: "transcript",
      turn_id: `local-t${++n}`,
      speaker: { id: "p1", label: i18n.t("offline.someone"), is_owner: false },
      text,
      via: null,
    });
    const generic = i18n.t(
      text.endsWith("?") ? "offline.replyQuestion" : "offline.replyStatement",
      {
        returnObjects: true,
      },
    ) as string[];
    showSet("reply", generic, "p1");
  };
  recognition.onend = () => {
    if (useSession.getState().micOn && isOffline()) recognition?.start();
  };
  recognition.start();
  return true;
}

export function stopOfflineListening() {
  if (recognition) {
    recognition.onend = null;
    recognition.stop();
    recognition = null;
  }
}
