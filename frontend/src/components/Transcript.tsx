import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { renameSpeaker } from "../lib/actions";
import { useSession, type Turn } from "../store/session";
import { useUi } from "../store/ui";
import { AddGoalButton } from "./GoalBar";
import { EyeIcon } from "./icons";

const TAG: Record<string, string> = {
  question: "transcript.tag.question",
  statement: "transcript.tag.statement",
  prompt: "transcript.tag.prompt",
};

function tintFor(id: string): string {
  const n = parseInt(id.replace(/\D/g, ""), 10) || 1;
  return `var(--tint-${((n - 1) % 6) + 1})`;
}

function Bubble({ turn }: { turn: Turn }) {
  const { t } = useTranslation();
  const speaker = useSession((s) => s.speakers[turn.speakerId]);
  const mode = useSession((s) => s.mode);
  const show = useUi((s) => s.show);
  const owner = turn.speakerId === "owner";
  const label = speaker?.label ?? turn.speakerId;
  const tag =
    turn.utteranceType && TAG[turn.utteranceType]
      ? mode === "automated_system" && turn.utteranceType === "prompt"
        ? t("transcript.tag.menu")
        : t(TAG[turn.utteranceType])
      : null;
  return (
    <li
      className={`bubble ${owner ? "bubble-owner" : "bubble-other"} ${turn.local ? "bubble-local" : ""}`}
      style={owner ? undefined : { background: tintFor(turn.speakerId) }}
      data-testid={owner ? "owner-bubble" : "other-bubble"}
    >
      <div className="bubble-head">
        <span className="bubble-speaker">{owner ? label || t("pill.you") : label}</span>
        {tag && <span className="tag">{tag}</span>}
        {turn.addressed === "yes" && (
          <span className="tag tag-you">{t("transcript.addressedToYou")}</span>
        )}
        {turn.local && <span className="tag">{t("transcript.shownOnly")}</span>}
      </div>
      <p className="bubble-text">{turn.text}</p>
      {owner && (
        <button
          type="button"
          className="bubble-action"
          onClick={() => show(turn.text, !turn.local)}
        >
          <EyeIcon /> {t("transcript.showToPerson")}
        </button>
      )}
    </li>
  );
}

export function Transcript() {
  const { t } = useTranslation();
  const turns = useSession((s) => s.turns);
  const busy = useSession((s) => s.busy);
  const renames = useSession((s) => s.renameSuggestions);
  const speakers = useSession((s) => s.speakers);
  const dismiss = useSession((s) => s.dismissRename);
  const goal = useSession((s) => s.goal.text);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [turns.length, busy, renames.length]);

  return (
    <section className="transcript" aria-label={t("transcript.label")}>
      {turns.length === 0 && (
        <div className="transcript-empty">
          <p>{t("transcript.empty")}</p>
          {!goal && <AddGoalButton />}
        </div>
      )}
      <ol className="bubbles" aria-live="polite" aria-relevant="additions">
        {turns.map((turn) => (
          <Bubble key={turn.id} turn={turn} />
        ))}
      </ol>
      {renames.map((r) => (
        <div
          className="rename"
          key={r.speakerId}
          role="group"
          aria-label={t("transcript.renameLabel")}
        >
          <span>
            {t("transcript.rename", {
              label: speakers[r.speakerId]?.label ?? r.speakerId,
              name: r.name,
            })}
          </span>
          <button
            type="button"
            className="chip chip-strong"
            onClick={() => renameSpeaker(r.speakerId, r.name)}
          >
            {t("transcript.renameYes")}
          </button>
          <button type="button" className="chip" onClick={() => dismiss(r.speakerId)}>
            {t("transcript.renameNo")}
          </button>
        </div>
      ))}
      {busy && (
        <div className="typing" role="status">
          <span className="sr-only">{t("transcript.thinking")}</span>
          <i />
          <i />
          <i />
        </div>
      )}
      <div ref={end} />
    </section>
  );
}
