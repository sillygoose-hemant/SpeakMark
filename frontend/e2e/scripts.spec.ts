/**
 * Phase 1 acceptance (brief §20): both scripted conversations, by tap and by keyboard,
 * on phone, tablet (landscape + portrait) and desktop, in en-GB and de-DE.
 */
import { expect, test, type Page } from "@playwright/test";

type Via = "tap" | "keyboard";

const T = {
  "en-GB": {
    menu1: "Menu choices 1–3 of 7",
    menu2: "Menu choices 4–6 of 7",
    menu3: "Menu choices 7–7 of 7",
    northbank: ["Cards", "It's lost.", "4821", "Yes, please.", "No, that's everything. Thank you."],
    complete: "Goal complete!",
    intro: "Hi, I'm Maria",
    replyP1: "Reply to Person 1",
    replyDoc: "Reply to Dr. Patel",
    renameYes: "Yes, rename",
    gpFirst: "My right knee has been hurting.",
    nurse: "practice nurse",
    floor: "Can I add something?",
    sayTitle: "Say something",
    contribution: "It started about two weeks ago.",
    howAreYou: "I'm feeling okay, thanks.",
    simple: "me good",
    fromSimple: "From ‘me good’",
    expanded: "I'm doing well, thank you.",
    previous: "Previous options",
    xray: "Tuesday morning is fine.",
    last: "No, that's all. Thank you both.",
  },
  "de-DE": {
    menu1: "Menüauswahl 1–3 von 7",
    menu2: "Menüauswahl 4–6 von 7",
    menu3: "Menüauswahl 7–7 von 7",
    northbank: [
      "Karten",
      "Sie ist verloren.",
      "4821",
      "Ja, bitte.",
      "Nein, das ist alles. Vielen Dank.",
    ],
    complete: "Ziel erreicht!",
    intro: "Hallo, ich bin Maria",
    replyP1: "Antwort an Person 1",
    replyDoc: "Antwort an Dr. Patel",
    renameYes: "Ja, umbenennen",
    gpFirst: "Mein rechtes Knie tut weh.",
    nurse: "Praxisschwester",
    floor: "Darf ich etwas ergänzen?",
    sayTitle: "Etwas sagen",
    contribution: "Es hat vor etwa zwei Wochen angefangen.",
    howAreYou: "Mir geht es ganz gut, danke.",
    simple: "ich gut",
    fromSimple: "Aus „ich gut“",
    expanded: "Mir geht es gut, danke.",
    previous: "Vorherige Auswahl",
    xray: "Dienstagvormittag passt gut.",
    last: "Nein, das ist alles. Danke Ihnen beiden.",
  },
} as const;

type Strings = (typeof T)[keyof typeof T];

async function open(page: Page, locale: string, script: "northbank" | "gp") {
  await page.addInitScript((loc) => {
    localStorage.setItem(
      "speakmark.settings",
      JSON.stringify({
        state: { onboarded: true, locale: loc, dev: true, reduceMotion: true },
        version: 1,
      }),
    );
  }, locale);
  await page.goto("/?dev=1");
  await expect(page.getByTestId("options")).toBeVisible();
  await page.getByTestId(`script-${script}`).click();
  // Close the developer panel so it doesn't cover the controls on small screens.
  await page.getByTestId("dev-panel").getByRole("button").first().click();
  await expect(page.getByTestId("dev-panel")).toBeHidden();
}

const title = (page: Page) => page.getByTestId("options-title");

async function choose(page: Page, key: "A" | "K" | "M" | "U", via: Via) {
  if (via === "tap") await page.getByTestId(`option-${key}`).click();
  else {
    await page.locator("body").focus();
    await page.keyboard.press(key.toLowerCase());
  }
}

async function expectA(page: Page, text: string) {
  await expect(page.getByTestId("option-A")).toContainText(text);
  await expect(page.getByTestId("option-A")).toBeEnabled();
}

async function northbank(page: Page, s: Strings, via: Via) {
  await expect(title(page)).toHaveText(s.menu1);
  await expect(page.getByRole("radio", { checked: true })).toHaveAccessibleName(/Automat/);
  const pill = page.getByTestId("speaker-pill");
  expect(await pill.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
  await choose(page, "U", via);
  await expect(title(page)).toHaveText(s.menu2);
  await choose(page, "U", via);
  await expect(title(page)).toHaveText(s.menu3);
  await choose(page, "U", via);
  await expect(title(page)).toHaveText(s.menu1);
  for (const answer of s.northbank) {
    await expectA(page, answer);
    await choose(page, "A", via);
    await expect(page.getByTestId("owner-bubble").last()).toContainText(answer);
  }
  await expect(page.getByText(s.complete)).toBeVisible();
}

async function gp(page: Page, s: Strings, via: Via) {
  if (via === "tap") await page.getByTestId("introduce").click();
  else {
    await page.locator("body").focus();
    await page.keyboard.press("i");
  }
  await expect(page.getByTestId("owner-bubble").first()).toContainText(s.intro);

  await expect(title(page)).toHaveText(s.replyP1);
  const rename = page.getByRole("button", { name: s.renameYes });
  if (via === "tap") await rename.click();
  else {
    await rename.focus();
    await page.keyboard.press("Enter");
  }
  await expect(title(page)).toHaveText(s.replyDoc);
  await expectA(page, s.gpFirst);
  await choose(page, "A", via);

  // The nurse talks to the doctor: not addressed to the owner, so no new options.
  await expect(page.getByTestId("other-bubble").filter({ hasText: s.nurse })).toBeVisible();
  await expect(page.getByTestId("other-bubble")).toHaveCount(3);
  await expect(title(page)).toHaveText(s.replyDoc);
  await expect(page.getByTestId("option-A")).toBeDisabled(); // still the chosen set

  if (via === "tap") await page.getByTestId("join-in").click();
  else {
    await page.locator("body").focus();
    await page.keyboard.press("j");
  }
  await expect(page.getByTestId("owner-bubble").filter({ hasText: s.floor })).toBeVisible();
  await expect(title(page)).toHaveText(s.sayTitle);
  await expect(page.getByTestId("option-K")).toContainText(s.contribution);
  await choose(page, "K", via);

  await expectA(page, s.howAreYou);
  const input = page.getByTestId("say-input");
  await input.fill(s.simple);
  if (via === "tap") await page.getByTestId("expand").click();
  else {
    await input.press("Tab");
    await page.keyboard.press("Tab");
    await expect(page.getByTestId("expand")).toBeFocused();
    await page.keyboard.press("Enter");
  }
  await expect(title(page)).toHaveText(s.fromSimple);
  await expectA(page, s.expanded);
  await page.getByRole("button", { name: s.previous }).click();
  await expect(title(page)).toHaveText(s.replyDoc);
  await page.getByRole("button", { name: s.previous }).click();
  await expect(title(page)).toHaveText(s.fromSimple);
  await choose(page, "A", via);
  await expect(page.getByTestId("owner-bubble").last()).toContainText(s.expanded);

  await expectA(page, s.xray);
  await choose(page, "A", via);
  await expectA(page, s.last);
  await choose(page, "A", via);
  await expect(page.getByTestId("owner-bubble").last()).toContainText(s.last);
}

for (const locale of ["en-GB", "de-DE"] as const) {
  for (const via of ["tap", "keyboard"] as const) {
    test(`Northbank phone menu — ${locale} — ${via}`, async ({ page }) => {
      await open(page, locale, "northbank");
      await northbank(page, T[locale], via);
    });
    test(`GP appointment — ${locale} — ${via}`, async ({ page }) => {
      await open(page, locale, "gp");
      await gp(page, T[locale], via);
    });
  }
}
