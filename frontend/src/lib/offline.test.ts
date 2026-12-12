import { beforeEach, describe, expect, it, vi } from "vitest";
import "../i18n";
import { useSession } from "../store/session";
import { selectOption, sayText } from "./actions";
import { showOfflineStarters } from "./offline";

vi.mock("../audio/player", async (orig) => ({
  ...(await orig<typeof import("../audio/player")>()),
  speakLocally: vi.fn(() => Promise.resolve()),
}));

describe("offline fallback", () => {
  beforeEach(() =>
    useSession.setState({ options: null, turns: [], mode: "people", ownerLabel: "Maria" }),
  );

  it("shows cached starters and speaks a choice with the device voice", async () => {
    const { speakLocally } = await import("../audio/player");
    showOfflineStarters();
    const set = useSession.getState().options!;
    expect(set.kind).toBe("starter");
    expect(set.options[0].text).toBe("Hello, how are you?");
    selectOption("A");
    await Promise.resolve();
    expect(useSession.getState().options?.chosen).toBe("A");
    expect(speakLocally).toHaveBeenCalledWith("Hello, how are you?", expect.any(String));
    expect(useSession.getState().turns.at(-1)?.text).toBe("Hello, how are you?");
  });

  it("speaks typed text without a server", async () => {
    sayText("Please wait for me.");
    await Promise.resolve();
    expect(useSession.getState().turns.at(-1)?.text).toBe("Please wait for me.");
  });
});
