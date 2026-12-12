/**
 * Phase 2 in the browser: Chromium's fake microphone plays "How are you?"; the VAD cuts an
 * utterance, the backend transcribes it (fake OpenRouter), shows 4 replies, and choosing one
 * plays audio.
 */
import { expect, test } from "@playwright/test";

test("a spoken question becomes 4 replies and the choice is spoken", async ({ page, request }) => {
  await page.addInitScript(() => {
    localStorage.setItem(
      "speakmark.settings",
      JSON.stringify({
        state: { onboarded: true, locale: "en-GB", reduceMotion: true },
        version: 1,
      }),
    );
  });
  await page.goto("/");
  await expect(page.getByTestId("options-title")).toHaveText("Start a conversation");
  await page.getByTestId("mic").click();
  await expect(page.getByTestId("mic-state")).not.toHaveText("Listening is off");

  await expect(page.getByTestId("other-bubble").first()).toContainText("How are you?", {
    timeout: 20_000,
  });
  await expect(page.getByTestId("options-title")).toHaveText("Reply to Person 1");
  await expect(page.getByTestId("option-A")).toContainText("I'm well, thank you.");

  await page.getByTestId("option-A").click();
  await expect(page.getByTestId("owner-bubble").last()).toContainText("I'm well, thank you.");
  // tts_start → audio → back to listening
  await expect(page.getByTestId("mic-state")).not.toHaveText("Speaking…", { timeout: 10_000 });

  const calls = (await (await request.get("http://127.0.0.1:8767/calls")).json()) as {
    kind: string;
    provider: { data_collection?: string };
  }[];
  for (const kind of ["stt", "llm", "tts"]) {
    const c = calls.find((x) => x.kind === kind);
    expect(c, kind).toBeTruthy();
    expect(c!.provider.data_collection).toBe("deny");
  }
});
