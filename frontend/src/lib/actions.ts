/** User actions. Components call these; they talk to the server over the WebSocket. */
import { useSession } from "../store/session";
import { useSettings } from "../store/settings";
import { useUi } from "../store/ui";
import type { IntroVersion, Mode, OptionKey } from "../types/ws";
import { capture } from "../audio/capture";
import {
  isOffline,
  selectOffline,
  showOfflineStarters,
  speakOffline,
  startOfflineListening,
  stopOfflineListening,
} from "./offline";
import { client } from "../ws/client";

const session = () => useSession.getState();

export function selectOption(key: OptionKey, via: "tap" | "key" | "voice" = "tap") {
  const opts = session().options;
  if (!opts || opts.chosen) return;
  if (isOffline() || opts.set_id.startsWith("local-")) return selectOffline(key);
  client.player.unlock();
  client.send({ type: "select", set_id: opts.set_id, key, via });
}

export function showOnly(text: string) {
  session().addLocalTurn(text);
  useUi.getState().show(text, false);
}

export function moreChoices() {
  const opts = session().options;
  if (opts) client.send({ type: "more_choices", set_id: opts.set_id });
}

export function previousOptions() {
  client.send({ type: "previous_options" });
}

export function refreshStarters() {
  if (isOffline()) return showOfflineStarters();
  client.send({ type: "request_starters" });
}

export function joinIn() {
  client.player.unlock();
  client.send({ type: "join_in" });
}

export function introduce(version?: IntroVersion) {
  client.player.unlock();
  const v = version ?? useSettings.getState().introVersion;
  client.send({ type: "introduce", version: v });
}

export function sayText(text: string, via: "quick" | "typed" | "intro" | "starter" = "typed") {
  if (!text.trim()) return;
  if (isOffline()) return void speakOffline(text.trim());
  client.player.unlock();
  client.send({ type: "say_text", text: text.trim(), via });
}

export function expandText(text: string) {
  if (!text.trim()) return;
  if (isOffline()) {
    session().patch({
      error: { code: "offline_expand", message: "offline", at: Date.now() },
    });
    return;
  }
  client.send({ type: "expand_text", text: text.trim() });
}

export function setMode(mode: Mode) {
  session().patch({ mode });
  client.send({ type: "set_mode", mode });
}

export function setGoal(text: string | null) {
  client.send({ type: "set_goal", text });
}

export function toggleMic(on?: boolean) {
  const next = on ?? !session().micOn;
  client.player.unlock();
  session().patch({ micOn: next });
  if (isOffline()) {
    if (next && !startOfflineListening()) session().patch({ micOn: false });
    if (!next) stopOfflineListening();
    return;
  }
  client.send({ type: "mic", on: next });
  if (session().mock) return; // demo mode has no audio pipeline
  if (next) {
    capture.start().catch((err: unknown) => {
      console.warn("microphone unavailable", err);
      session().patch({
        micOn: false,
        error: { code: "mic_denied", message: String(err), at: Date.now() },
      });
      client.send({ type: "mic", on: false });
    });
  } else {
    void capture.stop();
  }
}

export function setListen(others: boolean, me: boolean) {
  session().patch({ listenOthers: others, listenMe: me });
  client.send({ type: "listen", others, me });
}

export function renameSpeaker(speakerId: string, name: string) {
  client.send({ type: "rename_speaker", speaker_id: speakerId, name });
  session().dismissRename(speakerId);
}

export function endConversation() {
  client.player.stop();
  session().resetConversation();
  client.send({ type: "end_conversation" });
}

export function reverify() {
  client.send({ type: "reverify" });
}

export function stopSpeaking() {
  client.player.stop();
}
