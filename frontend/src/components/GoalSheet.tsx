import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { setGoal } from "../lib/actions";
import { api, type GoalTemplate } from "../lib/api";
import { useSession } from "../store/session";
import { useUi } from "../store/ui";
import { Sheet } from "./Sheet";

export function GoalSheet() {
  const { t } = useTranslation();
  const close = useUi((s) => s.close);
  const goal = useSession((s) => s.goal);
  const [text, setText] = useState(goal.text ?? "");
  const [saved, setSaved] = useState<GoalTemplate[]>([]);
  useEffect(() => {
    api
      .get<{ goals: GoalTemplate[] }>("/api/goals")
      .then((r) => setSaved(r.goals))
      .catch(() => setSaved([]));
  }, []);
  const choose = (value: string | null) => {
    setGoal(value);
    close();
  };
  return (
    <Sheet title={t("goal.title")} onClose={close}>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          choose(text.trim() || null);
        }}
      >
        <label htmlFor="goal-input">{t("goal.inputLabel")}</label>
        <input
          id="goal-input"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={t("goal.placeholder")}
          maxLength={80}
        />
        <div className="row">
          <button type="submit" className="btn btn-primary">
            {t("goal.set")}
          </button>
          {goal.text && (
            <button type="button" className="btn btn-secondary" onClick={() => choose(null)}>
              {t("goal.clear")}
            </button>
          )}
        </div>
      </form>
      {saved.length > 0 && (
        <>
          <h3>{t("goal.saved")}</h3>
          <ul className="chip-list">
            {saved.map((g) => (
              <li key={g.text}>
                <button type="button" className="chip" onClick={() => choose(g.text)}>
                  {g.text}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </Sheet>
  );
}
