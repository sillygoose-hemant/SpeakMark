import { create } from "zustand";
import type {
  GoalStep,
  Mode,
  OptionKey,
  Options,
  Pipeline,
  ServerMessage,
  SpeakerRef,
  SpeakerStatus,
} from "../types/ws";

export type MicState = "off" | "listening" | "hearing" | "thinking" | "choosing" | "speaking";
export type Connection = "connecting" | "open" | "closed" | "offline";

export interface Turn {
  id: string;
  speakerId: string;
  text: string;
  via?: string | null;
  utteranceType?: string;
  addressed?: string;
  needsReply?: boolean;
  local?: boolean; // shown only, never spoken
}

export interface OptionSetState extends Options {
  chosen?: OptionKey;
  confirmKey?: OptionKey;
}

export interface SessionState {
  connection: Connection;
  mock: boolean;
  devAllowed: boolean;
  scripts: string[];
  mode: Mode;
  ownerLabel: string;
  speakers: Record<string, SpeakerRef>;
  turns: Turn[];
  options: OptionSetState | null;
  busy: boolean;
  speaking: boolean;
  speakingText: string | null;
  lastSpoken: string | null;
  micOn: boolean;
  hearing: boolean;
  listenOthers: boolean;
  listenMe: boolean;
  status: SpeakerStatus | null;
  goal: { text: string | null; steps: GoalStep[]; complete: boolean };
  renameSuggestions: { speakerId: string; name: string }[];
  heard: { text: string; confidence: number } | null;
  pulseJoin: number;
  pipeline: (Pipeline & { at: number })[];
  error: { code: string; message: string; at: number } | null;
  usageRemaining: number | null;
  reverify: { active: boolean; passed: boolean | null } | null;
  apply: (msg: ServerMessage) => void;
  patch: (p: Partial<SessionState>) => void;
  addLocalTurn: (text: string) => void;
  dismissRename: (speakerId: string) => void;
  resetConversation: () => void;
}

const initialGoal = { text: null, steps: [], complete: false };

export const useSession = create<SessionState>()((set, get) => ({
  connection: "connecting",
  mock: false,
  devAllowed: false,
  scripts: [],
  mode: "people",
  ownerLabel: "",
  speakers: {},
  turns: [],
  options: null,
  busy: false,
  speaking: false,
  speakingText: null,
  lastSpoken: null,
  micOn: false,
  hearing: false,
  listenOthers: true,
  listenMe: true,
  status: null,
  goal: initialGoal,
  renameSuggestions: [],
  heard: null,
  pulseJoin: 0,
  pipeline: [],
  error: null,
  usageRemaining: null,
  reverify: null,

  patch: (p) => set(p),

  addLocalTurn: (text) =>
    set((s) => ({
      turns: [...s.turns, { id: `local-${Date.now()}`, speakerId: "owner", text, local: true }],
    })),

  dismissRename: (speakerId) =>
    set((s) => ({
      renameSuggestions: s.renameSuggestions.filter((r) => r.speakerId !== speakerId),
    })),

  resetConversation: () =>
    set({ turns: [], renameSuggestions: [], heard: null, goal: initialGoal, lastSpoken: null }),

  apply: (msg) => {
    switch (msg.type) {
      case "ready":
        set({
          mock: msg.mock,
          devAllowed: msg.dev || msg.mock,
          scripts: msg.scripts,
          mode: msg.mode,
          ownerLabel: msg.owner_label,
          speakers: { owner: { id: "owner", label: msg.owner_label, is_owner: true } },
        });
        break;
      case "mode":
        set({ mode: msg.mode });
        break;
      case "transcript": {
        const speakers = { ...get().speakers, [msg.speaker.id]: msg.speaker };
        const turn: Turn = {
          id: msg.turn_id,
          speakerId: msg.speaker.id,
          text: msg.text,
          via: msg.via,
        };
        set((s) => ({
          speakers,
          turns: [...s.turns, turn].slice(-200),
          heard: msg.speaker.is_owner ? null : s.heard,
        }));
        break;
      }
      case "turn_info":
        set((s) => ({
          turns: s.turns.map((t) =>
            t.id === msg.turn_id
              ? {
                  ...t,
                  utteranceType: msg.utterance_type,
                  addressed: msg.addressed_to_owner,
                  needsReply: msg.needs_reply,
                }
              : t,
          ),
          pulseJoin: msg.addressed_to_owner === "no" ? s.pulseJoin + 1 : s.pulseJoin,
        }));
        break;
      case "options":
        set({ options: { ...msg } });
        break;
      case "selection":
        set((s) =>
          s.options && s.options.set_id === msg.set_id
            ? { options: { ...s.options, chosen: msg.key, confirmKey: undefined } }
            : {},
        );
        break;
      case "need_confirm":
        set((s) =>
          s.options && s.options.set_id === msg.set_id
            ? { options: { ...s.options, confirmKey: msg.best_key } }
            : {},
        );
        break;
      case "speaker_status":
        set({ status: msg });
        break;
      case "speakers":
        set({ speakers: Object.fromEntries(msg.speakers.map((sp) => [sp.id, sp])) });
        break;
      case "rename_suggestion":
        set((s) => ({
          renameSuggestions: [
            ...s.renameSuggestions.filter((r) => r.speakerId !== msg.speaker_id),
            { speakerId: msg.speaker_id, name: msg.name },
          ],
        }));
        break;
      case "heard_simple_words":
        set({ heard: { text: msg.text, confidence: msg.confidence } });
        break;
      case "tts_start":
        set({ speaking: true, speakingText: msg.text, lastSpoken: msg.text });
        break;
      case "tts_done":
        // The audio player clears `speaking` when playback really ends.
        break;
      case "busy":
        set({ busy: msg.on });
        break;
      case "goal":
        set({ goal: { text: msg.text, steps: msg.steps, complete: msg.complete } });
        break;
      case "pipeline":
        set((s) => ({ pipeline: [...s.pipeline, { ...msg, at: Date.now() }].slice(-300) }));
        break;
      case "reverify_state":
        set({ reverify: { active: msg.active, passed: msg.passed } });
        break;
      case "usage_limit":
        set({ usageRemaining: msg.remaining });
        break;
      case "error":
        set({ error: { code: msg.code, message: msg.message, at: Date.now() } });
        break;
    }
  },
}));

export function micState(s: SessionState): MicState {
  if (s.speaking) return "speaking";
  if (!s.micOn) return "off";
  if (s.busy) return "thinking";
  if (s.hearing) return "hearing";
  if (s.options && !s.options.chosen && s.options.kind !== "starter") return "choosing";
  return "listening";
}
