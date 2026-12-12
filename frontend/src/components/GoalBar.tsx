import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useSession } from "../store/session";
import { useUi } from "../store/ui";
import { FlagIcon } from "./icons";

export function GoalBar() {
  const { t } = useTranslation();
  const goal = useSession((s) => s.goal);
  const open = useUi((s) => s.open);
  const fire = useUi((s) => s.set);
  const wasComplete = useRef(false);

  useEffect(() => {
    if (goal.complete && !wasComplete.current) fire({ confetti: Date.now() });
    wasComplete.current = goal.complete;
  }, [goal.complete, fire]);

  if (!goal.text) return null; // "Add a goal" lives in the empty transcript (saves height)
  const done = goal.steps.filter((s) => s.done).length;
  return (
    <div className={`goal-bar ${goal.complete ? "goal-complete" : ""}`}>
      <button type="button" className="goal-text" onClick={() => open("goal")}>
        <FlagIcon />
        <span>
          <span className="sr-only">{t("goal.label")}: </span>
          {goal.text}
        </span>
      </button>
      {goal.steps.length > 0 && (
        <ol
          className="goal-steps"
          aria-label={t("goal.progress", { done, total: goal.steps.length })}
        >
          {goal.steps.map((s, i) => (
            <li key={i} className={s.done ? "done" : i === done ? "current" : ""} title={s.label}>
              <span className="sr-only">
                {s.label}: {s.done ? t("goal.stepDone") : t("goal.stepTodo")}
              </span>
            </li>
          ))}
        </ol>
      )}
      <span className="goal-status" aria-live="polite">
        {goal.complete ? t("goal.complete") : (goal.steps[done]?.label ?? "")}
      </span>
    </div>
  );
}

export function AddGoalButton() {
  const { t } = useTranslation();
  const open = useUi((s) => s.open);
  return (
    <button type="button" className="link-btn" onClick={() => open("goal")} data-testid="add-goal">
      <FlagIcon /> {t("goal.add")}
    </button>
  );
}

/** Confetti burst when a goal completes (skipped under reduced motion). */
export function Confetti() {
  const stamp = useUi((s) => s.confetti);
  if (!stamp) return null;
  const pieces = Array.from({ length: 36 }, (_, i) => i);
  const colours = [
    "var(--key-A)",
    "var(--key-K)",
    "var(--key-M)",
    "var(--key-U)",
    "var(--g1)",
    "var(--g2)",
  ];
  return (
    <div className="confetti" key={stamp} aria-hidden="true">
      {pieces.map((i) => (
        <span
          key={i}
          style={{
            left: `${(i * 137) % 100}%`,
            background: colours[i % colours.length],
            animationDelay: `${(i % 9) * 40}ms`,
            transform: `rotate(${i * 29}deg)`,
          }}
        />
      ))}
    </div>
  );
}
