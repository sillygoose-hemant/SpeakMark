import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useSession } from "../store/session";
import { useSettings } from "../store/settings";
import { useUi } from "../store/ui";
import { client } from "../ws/client";
import { CloseIcon } from "./icons";

function pct(values: number[], p: number): number {
  if (!values.length) return 0;
  const s = [...values].sort((a, b) => a - b);
  return s[Math.min(s.length - 1, Math.floor((p / 100) * s.length))];
}

export function DevPanel() {
  const { t } = useTranslation();
  const events = useSession((s) => s.pipeline);
  const scripts = useSession((s) => s.scripts);
  const allowed = useSession((s) => s.devAllowed);
  const set = useUi((s) => s.set);
  const [text, setText] = useState("Hello, can you hear me?");
  const [open, setOpen] = useState<number | null>(null);

  const stats = useMemo(() => {
    const by: Record<string, number[]> = {};
    for (const e of events) if (e.ms != null) (by[e.step] ??= []).push(e.ms);
    return Object.entries(by).map(([step, ms]) => ({
      step,
      n: ms.length,
      p50: pct(ms, 50),
      p95: pct(ms, 95),
    }));
  }, [events]);

  const inject = (speaker: "owner" | "stranger" | "p1" | "p2", body: string, short = false) =>
    client.send({ type: "mock_inject", speaker, text: body, short });

  return (
    <aside className="dev-panel" aria-label={t("dev.title")} data-testid="dev-panel">
      <div className="dev-head">
        <h2>{t("dev.title")}</h2>
        <button
          type="button"
          className="icon-btn small"
          onClick={() => {
            set({ devOpen: false });
            useSettings.getState().set({ dev: false });
          }}
          aria-label={t("common.close")}
        >
          <CloseIcon />
        </button>
      </div>
      {allowed && (
        <section>
          <h3>{t("dev.mock")}</h3>
          <div className="dev-row">
            {scripts.map((name) => (
              <button
                key={name}
                type="button"
                className="chip"
                onClick={() => client.send({ type: "mock_script", name })}
                data-testid={`script-${name}`}
              >
                ▶ {t(`dev.script.${name}`, { defaultValue: name })}
              </button>
            ))}
            <button
              type="button"
              className="chip"
              onClick={() => client.send({ type: "mock_next" })}
            >
              {t("dev.next")}
            </button>
          </div>
          <div className="dev-row">
            <button type="button" className="chip" onClick={() => inject("owner", "", true)}>
              {t("dev.ownerShort")}
            </button>
            <button type="button" className="chip" onClick={() => inject("owner", "A", true)}>
              {t("dev.ownerSaysA")}
            </button>
            <button
              type="button"
              className="chip"
              onClick={() => inject("stranger", "Hello?", true)}
            >
              {t("dev.strangerShort")}
            </button>
          </div>
          <div className="dev-row">
            <label className="sr-only" htmlFor="dev-text">
              {t("dev.text")}
            </label>
            <input id="dev-text" value={text} onChange={(e) => setText(e.target.value)} />
          </div>
          <div className="dev-row">
            <button type="button" className="chip" onClick={() => inject("p1", text)}>
              {t("dev.asPerson", { n: 1 })}
            </button>
            <button type="button" className="chip" onClick={() => inject("p2", text)}>
              {t("dev.asPerson", { n: 2 })}
            </button>
            <button type="button" className="chip" onClick={() => inject("owner", text)}>
              {t("dev.asOwnerWords")}
            </button>
          </div>
        </section>
      )}
      <section>
        <h3>{t("dev.latency")}</h3>
        <table className="dev-table">
          <thead>
            <tr>
              <th>{t("dev.step")}</th>
              <th>n</th>
              <th>p50</th>
              <th>p95</th>
            </tr>
          </thead>
          <tbody>
            {stats.map((s) => (
              <tr key={s.step}>
                <td>{s.step}</td>
                <td>{s.n}</td>
                <td>{Math.round(s.p50)}</td>
                <td>{Math.round(s.p95)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section>
        <h3>{t("dev.events")}</h3>
        <ol className="dev-events">
          {events
            .slice(-60)
            .reverse()
            .map((e, i) => (
              <li key={`${e.at}-${i}`}>
                <button
                  type="button"
                  className="dev-event"
                  onClick={() => setOpen(open === e.at ? null : e.at)}
                >
                  <b>{e.step}</b> {e.model ?? ""} {e.ms != null ? `${Math.round(e.ms)} ms` : ""}{" "}
                  <span className="muted">{e.detail ?? ""}</span>
                </button>
                {open === e.at && e.raw && <pre>{e.raw}</pre>}
              </li>
            ))}
        </ol>
      </section>
    </aside>
  );
}
