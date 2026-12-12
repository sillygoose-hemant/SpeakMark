import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { capture, floatToPcm16 } from "../audio/capture";
import { api, ApiError } from "../lib/api";
import { useSettings } from "../store/settings";
import { Logo } from "./icons";

interface Step {
  kind: "trigger" | "phrase" | "word";
  label: string;
  n: number;
}
interface Start {
  enroll_id: string;
  steps: Step[];
}
interface ClipResult {
  ok: boolean;
  quality: { too_short: boolean; too_long: boolean; too_quiet: boolean };
  count: number;
}

const KEY_COLOUR: Record<string, string> = {
  A: "var(--key-A)",
  K: "var(--key-K)",
  M: "var(--key-M)",
  U: "var(--key-U)",
};

/** Voice enrollment wizard (brief §4.2): A, K, M, U × 5, 3 phrases, 5 words. ~3 minutes. */
export function Enrollment({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation();
  const locale = useSettings((s) => s.locale);
  const [phase, setPhase] = useState<"consent" | "record" | "saving" | "done" | "error">("consent");
  const [agreed, setAgreed] = useState(false);
  const [session, setSession] = useState<Start | null>(null);
  const [idx, setIdx] = useState(0);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [result, setResult] = useState<{ threshold: number } | null>(null);
  const busy = useRef(false);
  const idxRef = useRef(0);
  idxRef.current = idx;

  const steps = session?.steps ?? [];
  const step = steps[idx];

  useEffect(() => {
    if (phase !== "record" || !session) return;
    capture.sink = async (audio) => {
      if (busy.current) return;
      const s = session.steps[idxRef.current];
      if (!s) return;
      busy.current = true;
      try {
        const res = await fetch(
          `/api/voice/enroll/clip?enroll_id=${session.enroll_id}&kind=${s.kind}&label=${encodeURIComponent(s.label)}`,
          { method: "POST", body: floatToPcm16(audio), credentials: "same-origin" },
        );
        const r = (await res.json()) as ClipResult;
        if (r.ok) {
          setFeedback(null);
          setIdx((i) => i + 1);
        } else {
          setFeedback(
            r.quality.too_quiet
              ? t("enroll.tooQuiet")
              : r.quality.too_short
                ? t("enroll.tooShort")
                : t("enroll.tooLong"),
          );
        }
      } finally {
        busy.current = false;
      }
    };
    capture.start().catch(() => {
      setFeedback(t("errors.code.mic_denied"));
    });
    return () => {
      capture.sink = null;
      void capture.stop();
    };
  }, [phase, session, t]);

  useEffect(() => {
    if (phase === "record" && session && idx >= session.steps.length) {
      setPhase("saving");
      api
        .post<{ threshold: number }>("/api/voice/enroll/finish", { enroll_id: session.enroll_id })
        .then((r) => {
          setResult(r);
          setPhase("done");
        })
        .catch(() => setPhase("error"));
    }
  }, [idx, phase, session]);

  const begin = async () => {
    try {
      const s = await api.post<Start>("/api/voice/enroll/start", { locale, consent: true });
      setSession(s);
      setIdx(0);
      setPhase("record");
    } catch (e) {
      setFeedback(e instanceof ApiError ? e.message : t("errors.generic"));
    }
  };

  const undo = async () => {
    if (!session || idx === 0) return;
    await api.post(`/api/voice/enroll/undo?enroll_id=${session.enroll_id}`).catch(() => {});
    setIdx((i) => Math.max(0, i - 1));
  };

  const prompt = (s: Step) => {
    if (s.kind === "trigger")
      return t("enroll.sayLetter", { letter: t(`enroll.letterSound.${s.label}`) });
    if (s.kind === "phrase")
      return (t("enroll.phrases", { returnObjects: true }) as string[])[Number(s.label) - 1];
    return t("enroll.sayWord", { word: t(`enroll.words.${s.label}`) });
  };

  return (
    <main className="onboarding" data-testid="enrollment">
      <div className="onboarding-card stack">
        <div className="onboarding-brand">
          <Logo size={44} />
          <span>{t("enroll.title")}</span>
        </div>

        {phase === "consent" && (
          <>
            <h1>{t("enroll.consentTitle")}</h1>
            <ul className="consent-list">
              {(t("enroll.consentPoints", { returnObjects: true }) as string[]).map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
            <label className="toggle">
              <input
                type="checkbox"
                checked={agreed}
                onChange={(e) => setAgreed(e.target.checked)}
              />
              <span>{t("enroll.consentAgree")}</span>
            </label>
            {feedback && <p className="warn">{feedback}</p>}
            <button
              type="button"
              className="btn btn-primary btn-big"
              disabled={!agreed}
              onClick={begin}
            >
              {t("enroll.start")}
            </button>
            <button type="button" className="btn btn-secondary" onClick={onDone}>
              {t("common.cancel")}
            </button>
          </>
        )}

        {phase === "record" && step && (
          <>
            <p className="muted" aria-live="polite">
              {t("enroll.progress", { n: idx + 1, total: steps.length })}
            </p>
            <progress max={steps.length} value={idx} className="enroll-progress" />
            {step.kind === "trigger" && (
              <div
                className="enroll-letter"
                style={{ background: KEY_COLOUR[step.label] }}
                aria-hidden="true"
              >
                {step.label}
              </div>
            )}
            <p className="enroll-prompt" aria-live="assertive" data-testid="enroll-prompt">
              {prompt(step)}
            </p>
            {step.kind === "trigger" && (
              <p className="muted">{t("enroll.repeat", { n: step.n, total: 5 })}</p>
            )}
            <p className="muted">{t("enroll.listening")}</p>
            {feedback && (
              <p className="warn" role="status">
                {feedback}
              </p>
            )}
            <div className="row">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={undo}
                disabled={idx === 0}
              >
                {t("enroll.redo")}
              </button>
              <button type="button" className="btn btn-secondary" onClick={onDone}>
                {t("common.cancel")}
              </button>
            </div>
          </>
        )}

        {phase === "saving" && <p role="status">{t("enroll.saving")}</p>}
        {phase === "done" && (
          <>
            <h1>{t("enroll.doneTitle")}</h1>
            <p>{t("enroll.doneBody")}</p>
            {result && (
              <p className="muted">
                {t("enroll.threshold", { value: result.threshold.toFixed(2) })}
              </p>
            )}
            <button type="button" className="btn btn-primary btn-big" onClick={onDone}>
              {t("common.done")}
            </button>
          </>
        )}
        {phase === "error" && (
          <>
            <p className="warn">{t("enroll.failed")}</p>
            <button type="button" className="btn btn-primary" onClick={() => setPhase("consent")}>
              {t("enroll.tryAgain")}
            </button>
          </>
        )}
      </div>
    </main>
  );
}
