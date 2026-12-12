import { beforeEach, describe, expect, it } from "vitest";
import { micState, useSession } from "./session";

const opts = (set_id: string, kind = "reply") => ({
  type: "options" as const,
  set_id,
  kind: kind as "reply",
  addressed_to: "p1",
  options: (["A", "K", "M", "U"] as const).map((key) => ({
    key,
    text: `${key} text`,
    speakable: `${key} text`,
    pii_hidden: false,
    sensitive: false,
  })),
  menu_page: null,
  needs_reply: true,
  source_text: null,
  has_previous: false,
  unclear: false,
});

describe("session store", () => {
  beforeEach(() => {
    useSession.setState({
      options: null,
      turns: [],
      micOn: false,
      busy: false,
      speaking: false,
      pulseJoin: 0,
    });
  });

  it("marks the chosen option only for the current set", () => {
    const s = useSession.getState();
    s.apply(opts("s1"));
    s.apply({ type: "selection", set_id: "old", key: "K", confidence: 1, via: "tap" });
    expect(useSession.getState().options?.chosen).toBeUndefined();
    s.apply({ type: "selection", set_id: "s1", key: "K", confidence: 1, via: "tap" });
    expect(useSession.getState().options?.chosen).toBe("K");
  });

  it("pulses join-in when a turn is not addressed to the owner", () => {
    const s = useSession.getState();
    s.apply({
      type: "transcript",
      turn_id: "t1",
      speaker: { id: "p1", label: "Person 1", is_owner: false },
      text: "Shall I get the cuff?",
      via: null,
    });
    s.apply({
      type: "turn_info",
      turn_id: "t1",
      utterance_type: "question",
      addressed_to_owner: "no",
      intent: "nurse asks doctor",
      needs_reply: true,
    });
    const st = useSession.getState();
    expect(st.pulseJoin).toBe(1);
    expect(st.turns[0].addressed).toBe("no");
  });

  it("derives the mic state", () => {
    const s = useSession.getState();
    expect(micState(s)).toBe("off");
    s.patch({ micOn: true });
    expect(micState(useSession.getState())).toBe("listening");
    s.apply(opts("s2"));
    expect(micState(useSession.getState())).toBe("choosing");
    s.patch({ busy: true });
    expect(micState(useSession.getState())).toBe("thinking");
    s.patch({ speaking: true });
    expect(micState(useSession.getState())).toBe("speaking");
  });
});
