import { useEffect, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import i18n, { LOCALES, type Locale } from "../i18n";
import { api, type GoalTemplate, type Intros, type Profile } from "../lib/api";
import { useSession } from "../store/session";
import {
  MAX_QUICK_PHRASES,
  SIZES,
  THEMES,
  useSettings,
  type SettingsState,
} from "../store/settings";
import { useUi } from "../store/ui";
import { client, clientSettings } from "../ws/client";
import { INTRO_VERSIONS, useIntros } from "./IntroSheet";
import { useQuickPhrases } from "./QuickPhrases";
import { Sheet } from "./Sheet";

type Patch = Partial<Omit<SettingsState, "set">>;

function useUpdate() {
  const set = useSettings((s) => s.set);
  return (patch: Patch) => {
    set(patch);
    client.send({ type: "settings", settings: clientSettings() });
  };
}

export function changeLocale(locale: Locale) {
  useSettings.getState().set({ locale });
  void i18n.changeLanguage(locale);
  client.send({ type: "set_locale", locale });
}

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section className="settings-section" aria-labelledby={`set-${id}`}>
      <h3 id={`set-${id}`}>{title}</h3>
      {children}
    </section>
  );
}

function Radio<T extends string>({
  name,
  value,
  options,
  label,
  onChange,
}: {
  name: string;
  value: T;
  options: readonly T[];
  label: (v: T) => ReactNode;
  onChange: (v: T) => void;
}) {
  return (
    <div className="radio-row" role="radiogroup">
      {options.map((o) => (
        <label key={o} className={`radio ${o === value ? "on" : ""}`}>
          <input type="radio" name={name} checked={o === value} onChange={() => onChange(o)} />
          {label(o)}
        </label>
      ))}
    </div>
  );
}

function Toggle({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <label className="toggle">
      <input
        type="checkbox"
        role="switch"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>{label}</span>
    </label>
  );
}

function MicPicker() {
  const { t } = useTranslation();
  const deviceId = useSettings((s) => s.micDeviceId);
  const set = useSettings((s) => s.set);
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  useEffect(() => {
    navigator.mediaDevices
      ?.enumerateDevices()
      .then((d) => setDevices(d.filter((x) => x.kind === "audioinput")))
      .catch(() => setDevices([]));
  }, []);
  return (
    <>
      <label htmlFor="mic-select">{t("settings.mic.label")}</label>
      <select
        id="mic-select"
        value={deviceId ?? ""}
        onChange={(e) => set({ micDeviceId: e.target.value || null })}
      >
        <option value="">{t("settings.mic.default")}</option>
        {devices
          .filter((d) => d.deviceId && d.deviceId !== "default")
          .map((d, i) => (
            <option key={d.deviceId} value={d.deviceId}>
              {d.label || t("settings.mic.unnamed", { n: i + 1 })}
            </option>
          ))}
      </select>
      <p className="muted">{t("settings.mic.bluetooth")}</p>
    </>
  );
}

interface VoiceInfo {
  id: string;
  name: string;
  model: string;
}

function VoicePicker() {
  const { t } = useTranslation();
  const locale = useSettings((s) => s.locale);
  const voice = useSettings((s) => s.voice);
  const verified = useSession((s) => s.status?.status === "verified");
  const update = useUpdate();
  const [voices, setVoices] = useState<VoiceInfo[]>([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api
      .get<{ voices: VoiceInfo[] }>(`/api/voices?locale=${locale}`)
      .then((r) => setVoices(r.voices))
      .catch(() => setVoices([]));
  }, [locale]);
  const preview = async () => {
    setBusy(true);
    try {
      const res = await fetch("/api/tts/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ locale, voice, text: t("settings.voice.sample") }),
      });
      if (res.ok && res.headers.get("content-type")?.includes("audio")) {
        const url = URL.createObjectURL(await res.blob());
        const audio = new Audio(url);
        audio.onended = () => URL.revokeObjectURL(url);
        await audio.play();
      }
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <label htmlFor="voice-select">{t("settings.voice.label")}</label>
      <select
        id="voice-select"
        value={voice ?? ""}
        disabled={!verified}
        onChange={(e) => update({ voice: e.target.value || null })}
      >
        <option value="">{t("settings.voice.auto")}</option>
        {voices.map((v) => (
          <option key={`${v.model}:${v.id}`} value={v.id}>
            {v.name}
          </option>
        ))}
      </select>
      {!verified && <p className="muted">{t("settings.voice.greyNote")}</p>}
      <button type="button" className="btn btn-secondary" onClick={preview} disabled={busy}>
        {t("settings.voice.preview")}
      </button>
    </>
  );
}

function IntroEditor() {
  const { t } = useTranslation();
  const locale = useSettings((s) => s.locale);
  const [intros, setIntros] = useIntros();
  const [saved, setSaved] = useState(false);
  if (!intros) return <p className="muted">{t("common.loading")}</p>;
  const draft = async () => {
    setIntros(await api.post<Intros>("/api/introductions/draft", { locale }));
  };
  const save = async () => {
    await api.put("/api/introductions", { ...intros, locale });
    setSaved(true);
    window.setTimeout(() => setSaved(false), 2000);
  };
  return (
    <div className="stack">
      {INTRO_VERSIONS.map((v) => (
        <div key={v} className="stack">
          <label htmlFor={`intro-${v}`}>{t(`intro.version.${v}`)}</label>
          <textarea
            id={`intro-${v}`}
            rows={3}
            value={intros[v]}
            onChange={(e) => setIntros({ ...intros, [v]: e.target.value })}
          />
        </div>
      ))}
      <div className="row">
        <button type="button" className="btn btn-secondary" onClick={draft}>
          {t("settings.intros.draft")}
        </button>
        <button type="button" className="btn btn-primary" onClick={save}>
          {saved ? t("common.saved") : t("common.save")}
        </button>
      </div>
      <p className="muted">{t("settings.intros.bystander")}</p>
    </div>
  );
}

function PhraseEditor() {
  const { t } = useTranslation();
  const current = useQuickPhrases();
  const set = useSettings((s) => s.set);
  const [text, setText] = useState(current.join("\n"));
  const lines = text
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean);
  return (
    <div className="stack">
      <label htmlFor="phrases-edit">
        {t("settings.phrases.label", { max: MAX_QUICK_PHRASES })}
      </label>
      <textarea id="phrases-edit" rows={6} value={text} onChange={(e) => setText(e.target.value)} />
      {lines.length > MAX_QUICK_PHRASES && (
        <p className="warn">{t("settings.phrases.tooMany", { max: MAX_QUICK_PHRASES })}</p>
      )}
      <div className="row">
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => set({ quickPhrases: lines.slice(0, MAX_QUICK_PHRASES) })}
        >
          {t("common.save")}
        </button>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => {
            set({ quickPhrases: null });
            setText("");
          }}
        >
          {t("settings.phrases.reset")}
        </button>
      </div>
    </div>
  );
}

function GoalEditor() {
  const { t } = useTranslation();
  const [goals, setGoals] = useState<GoalTemplate[]>([]);
  const [text, setText] = useState("");
  const [steps, setSteps] = useState("");
  useEffect(() => {
    api
      .get<{ goals: GoalTemplate[] }>("/api/goals")
      .then((r) => setGoals(r.goals))
      .catch(() => {});
  }, []);
  const save = (next: GoalTemplate[]) => {
    setGoals(next);
    void api.put("/api/goals", { goals: next });
  };
  return (
    <div className="stack">
      <ul className="goal-list">
        {goals.map((g) => (
          <li key={g.text}>
            <span>
              <strong>{g.text}</strong>
              {g.steps.length > 0 && <span className="muted"> — {g.steps.join(" → ")}</span>}
            </span>
            <button
              type="button"
              className="link-btn"
              onClick={() => save(goals.filter((x) => x.text !== g.text))}
            >
              {t("common.remove")}
            </button>
          </li>
        ))}
      </ul>
      <label htmlFor="new-goal">{t("settings.goals.new")}</label>
      <input id="new-goal" value={text} onChange={(e) => setText(e.target.value)} maxLength={80} />
      <label htmlFor="new-goal-steps">{t("settings.goals.steps")}</label>
      <input id="new-goal-steps" value={steps} onChange={(e) => setSteps(e.target.value)} />
      <button
        type="button"
        className="btn btn-secondary"
        disabled={!text.trim()}
        onClick={() => {
          const s = steps
            .split(",")
            .map((x) => x.trim())
            .filter(Boolean)
            .slice(0, 8);
          save([...goals.filter((g) => g.text !== text.trim()), { text: text.trim(), steps: s }]);
          setText("");
          setSteps("");
        }}
      >
        {t("common.add")}
      </button>
    </div>
  );
}

export function ProfileEditor({ onSaved }: { onSaved?: () => void }) {
  const { t } = useTranslation();
  const locale = useSettings((s) => s.locale);
  const [p, setP] = useState<Profile | null>(null);
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    api
      .get<Profile>(`/api/profile?locale=${locale}`)
      .then(setP)
      .catch(() =>
        setP({
          name: "",
          preferred_name: "",
          cause: "",
          facts: [],
          style: { formality: "casual", length: "short" },
          locale,
        }),
      );
  }, [locale]);
  if (!p) return <p className="muted">{t("common.loading")}</p>;
  const field = (key: "name" | "preferred_name" | "cause") => (
    <>
      <label htmlFor={`profile-${key}`}>{t(`profile.${key}`)}</label>
      <input
        id={`profile-${key}`}
        value={p[key]}
        onChange={(e) => setP({ ...p, [key]: e.target.value })}
        maxLength={80}
        autoComplete={key === "name" ? "name" : "off"}
      />
    </>
  );
  return (
    <form
      className="stack"
      onSubmit={async (e) => {
        e.preventDefault();
        await api.put("/api/profile", { ...p, locale });
        setSaved(true);
        onSaved?.();
      }}
    >
      {field("name")}
      {field("preferred_name")}
      {field("cause")}
      <p className="muted">{t("profile.causeHint")}</p>
      <fieldset className="facts-edit">
        <legend>{t("profile.facts")}</legend>
        <p className="muted">{t("profile.factsHint")}</p>
        {p.facts.map((f, i) => (
          <div key={i} className="fact-row">
            <input
              aria-label={t("profile.factLabel")}
              placeholder={t("profile.factLabel")}
              value={f.label}
              onChange={(e) => {
                const facts = [...p.facts];
                facts[i] = { ...f, label: e.target.value };
                setP({ ...p, facts });
              }}
            />
            <input
              aria-label={t("profile.factValue")}
              placeholder={t("profile.factValue")}
              value={f.value}
              onChange={(e) => {
                const facts = [...p.facts];
                facts[i] = { ...f, value: e.target.value };
                setP({ ...p, facts });
              }}
            />
            <label className="toggle small">
              <input
                type="checkbox"
                checked={f.sensitive}
                onChange={(e) => {
                  const facts = [...p.facts];
                  facts[i] = { ...f, sensitive: e.target.checked };
                  setP({ ...p, facts });
                }}
              />
              <span>{t("profile.sensitive")}</span>
            </label>
            <button
              type="button"
              className="link-btn"
              onClick={() => setP({ ...p, facts: p.facts.filter((_, j) => j !== i) })}
            >
              {t("common.remove")}
            </button>
          </div>
        ))}
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() =>
            setP({ ...p, facts: [...p.facts, { label: "", value: "", sensitive: true }] })
          }
        >
          {t("profile.addFact")}
        </button>
      </fieldset>
      <button type="submit" className="btn btn-primary">
        {saved ? t("common.saved") : t("common.save")}
      </button>
    </form>
  );
}

interface ModelsInfo {
  tasks: Record<string, { active: string[]; missing: string[] }>;
  mock: boolean;
  refreshed_at: number | null;
}

function ModelsInfoView() {
  const { t } = useTranslation();
  const [info, setInfo] = useState<ModelsInfo | null>(null);
  const load = () =>
    api
      .get<ModelsInfo>("/api/models")
      .then(setInfo)
      .catch(() => setInfo(null));
  useEffect(() => {
    void load();
  }, []);
  if (!info) return <p className="muted">{t("settings.models.unavailable")}</p>;
  return (
    <div className="stack">
      {info.mock && <p className="muted">{t("settings.models.mock")}</p>}
      <dl className="facts">
        {Object.entries(info.tasks).map(([task, v]) => (
          <div key={task} className="fact-pair">
            <dt>{t(`settings.models.task.${task}`, { defaultValue: task })}</dt>
            <dd>
              {v.active[0] ?? "—"}
              {v.missing.length > 0 && (
                <span className="warn">
                  {" "}
                  {t("settings.models.missing", { list: v.missing.join(", ") })}
                </span>
              )}
            </dd>
          </div>
        ))}
      </dl>
      <button
        type="button"
        className="btn btn-secondary"
        onClick={() =>
          api
            .post<ModelsInfo>("/api/models/refresh")
            .then(setInfo)
            .catch(() => {})
        }
      >
        {t("settings.models.refresh")}
      </button>
    </div>
  );
}

function Privacy() {
  const { t } = useTranslation();
  const s = useSettings();
  const update = useUpdate();
  const [msg, setMsg] = useState<string | null>(null);
  return (
    <div className="stack">
      <Toggle
        label={t("settings.privacy.learn")}
        checked={s.learnPreferences}
        onChange={(v) => update({ learnPreferences: v })}
      />
      <Toggle
        label={t("settings.privacy.adapt")}
        checked={s.adaptTemplates}
        onChange={(v) => update({ adaptTemplates: v })}
      />
      <button
        type="button"
        className="btn btn-primary"
        onClick={() => {
          useUi.getState().close();
          useUi.getState().set({ enrolling: true });
        }}
      >
        {t("settings.privacy.setupVoice")}
      </button>
      <button
        type="button"
        className="btn btn-danger"
        onClick={async () => {
          if (!window.confirm(t("settings.privacy.deleteConfirm"))) return;
          try {
            await api.del("/api/voice");
            setMsg(t("settings.privacy.deleted"));
          } catch {
            setMsg(t("settings.privacy.deleteFailed"));
          }
        }}
        data-testid="delete-voice"
      >
        {t("settings.privacy.deleteVoice")}
      </button>
      <button
        type="button"
        className="btn btn-secondary"
        onClick={async () => {
          await api.del("/api/preferences").catch(() => {});
          setMsg(t("settings.privacy.prefsDeleted"));
        }}
      >
        {t("settings.privacy.deletePrefs")}
      </button>
      {msg && <p role="status">{msg}</p>}
      <p className="muted">{t("settings.privacy.summary")}</p>
    </div>
  );
}

export function SettingsSheet() {
  const { t } = useTranslation();
  const close = useUi((s) => s.close);
  const s = useSettings();
  const update = useUpdate();
  const setUi = useUi((x) => x.set);
  const swatch: Record<string, string> = {
    sunrise: "linear-gradient(135deg,#ff5a3c,#ffa41b)",
    ocean: "linear-gradient(135deg,#0061ff,#00b4d8)",
    berry: "linear-gradient(135deg,#d61f8a,#ff6a5c)",
    lagoon: "linear-gradient(135deg,#0f3b48,#0c8f9c)",
    midnight: "linear-gradient(135deg,#1d2b6b,#1f7a8c)",
    contrast: "linear-gradient(135deg,#000 50%,#ffd400 50%)",
  };
  return (
    <Sheet
      title={t("settings.title")}
      onClose={close}
      className="sheet-wide"
      testId="settings-sheet"
    >
      <Section id="look" title={t("settings.appearance")}>
        <Radio
          name="theme"
          value={s.theme}
          options={THEMES}
          onChange={(theme) => s.set({ theme })}
          label={(v) => (
            <>
              <span className="swatch" style={{ background: swatch[v] }} aria-hidden="true" />
              {t(`settings.theme.${v}`)}
            </>
          )}
        />
        <Radio
          name="size"
          value={s.textSize}
          options={SIZES}
          onChange={(textSize) => s.set({ textSize })}
          label={(v) => t(`settings.size.${v}`)}
        />
        <Toggle
          label={t("settings.reduceMotion")}
          checked={s.reduceMotion}
          onChange={(v) => s.set({ reduceMotion: v })}
        />
      </Section>
      <Section id="lang" title={t("settings.language")}>
        <label htmlFor="locale-select" className="sr-only">
          {t("settings.language")}
        </label>
        <select
          id="locale-select"
          value={s.locale}
          onChange={(e) => changeLocale(e.target.value as Locale)}
          data-testid="locale-select"
        >
          {LOCALES.map((l) => (
            <option key={l} value={l}>
              {t(`locales.${l}`)}
            </option>
          ))}
        </select>
      </Section>
      <Section id="mic" title={t("settings.mic.title")}>
        <MicPicker />
      </Section>
      <Section id="voice" title={t("settings.voice.title")}>
        <VoicePicker />
      </Section>
      <Section id="style" title={t("settings.style.title")}>
        <Radio
          name="formality"
          value={s.formality}
          options={["casual", "formal"] as const}
          onChange={(formality) => update({ formality })}
          label={(v) => t(`settings.style.${v}`)}
        />
        <Radio
          name="length"
          value={s.length}
          options={["short", "fuller"] as const}
          onChange={(length) => update({ length })}
          label={(v) => t(`settings.style.${v}`)}
        />
        <Toggle
          label={t("settings.style.floor")}
          checked={s.floorPhraseFirst}
          onChange={(v) => update({ floorPhraseFirst: v })}
        />
      </Section>
      <Section id="profile" title={t("settings.profile")}>
        <ProfileEditor />
      </Section>
      <Section id="intros" title={t("settings.intros.title")}>
        <IntroEditor />
      </Section>
      <Section id="phrases" title={t("settings.phrases.title")}>
        <PhraseEditor />
      </Section>
      <Section id="goals" title={t("settings.goals.title")}>
        <GoalEditor />
      </Section>
      <Section id="models" title={t("settings.models.title")}>
        <ModelsInfoView />
      </Section>
      <Section id="privacy" title={t("settings.privacy.title")}>
        <Privacy />
      </Section>
      <Section id="about" title={t("settings.about.title")}>
        <p className="notice">{t("safety.emergency")}</p>
        <p className="muted">{t("safety.phoneCalls")}</p>
        <Toggle
          label={t("settings.about.dev")}
          checked={s.dev}
          onChange={(v) => {
            s.set({ dev: v });
            setUi({ devOpen: v });
          }}
        />
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => {
            s.set({ onboarded: false });
            close();
          }}
        >
          {t("settings.about.setupAgain")}
        </button>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={async () => {
            await api.post("/api/auth/logout").catch(() => {});
            location.reload();
          }}
        >
          {t("settings.about.signOut")}
        </button>
      </Section>
    </Sheet>
  );
}
