import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import "../i18n";
import { useSession } from "../store/session";
import { client } from "../ws/client";
import { OptionGrid } from "./OptionGrid";

const base = {
  type: "options" as const,
  addressed_to: "p1",
  menu_page: null,
  needs_reply: true,
  source_text: null,
  has_previous: false,
  unclear: false,
};
const four = (texts: string[], extra: Record<string, unknown> = {}) =>
  (["A", "K", "M", "U"] as const).map((key, i) => ({
    key,
    text: texts[i],
    speakable: texts[i],
    pii_hidden: false,
    sensitive: false,
    ...(i === 0 ? extra : {}),
  }));

describe("OptionGrid", () => {
  beforeEach(() => {
    useSession.setState({
      speakers: { p1: { id: "p1", label: "Sam", is_owner: false } },
      options: null,
    });
  });

  it("labels each card with its key for screen readers and names the set", () => {
    useSession.getState().apply({
      ...base,
      set_id: "s1",
      kind: "reply",
      options: four(["It's lost.", "It's stolen.", "Not sure.", "Repeat that."]),
    });
    render(<OptionGrid />);
    expect(screen.getByRole("heading", { name: "Reply to Sam" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "A: It's lost." })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "U: Repeat that." })).toBeInTheDocument();
  });

  it("sends a select message on tap", async () => {
    const send = vi.spyOn(client, "send").mockReturnValue(true);
    vi.spyOn(client, "open", "get").mockReturnValue(true);
    useSession.getState().apply({
      ...base,
      set_id: "s9",
      kind: "reply",
      options: four(["Yes", "No", "Maybe", "Repeat"]),
    });
    render(<OptionGrid />);
    await userEvent.click(screen.getByRole("button", { name: "K: No" }));
    expect(send).toHaveBeenCalledWith({ type: "select", set_id: "s9", key: "K", via: "tap" });
  });

  it("shows menu paging, the hidden-detail note and Show only", () => {
    useSession.getState().apply({
      ...base,
      set_id: "s2",
      kind: "menu",
      menu_page: { page: 1, pages: 3, start: 1, end: 3, total: 7 },
      options: four(["Cards", "Fraud", "Payments", "More choices…"], { pii_hidden: true }),
    });
    const { unmount } = render(<OptionGrid />);
    expect(screen.getByRole("heading", { name: "Menu choices 1–3 of 7" })).toBeInTheDocument();
    expect(screen.getByText("Personal detail hidden until voice is verified")).toBeInTheDocument();
    unmount();
    useSession.getState().apply({
      ...base,
      set_id: "s3",
      kind: "reply",
      has_previous: true,
      options: four(["4821", "No", "Keypad", "Repeat"], { sensitive: true }),
    });
    render(<OptionGrid />);
    expect(
      screen.getByRole("button", { name: "Show “4821” without speaking" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Previous options/ })).toBeInTheDocument();
  });
});
