import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../lib/api";
import { Logo } from "./icons";

export function SignIn({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation();
  const [email, setEmail] = useState("");
  const [passcode, setPasscode] = useState("");
  const [invite, setInvite] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <main className="onboarding">
      <form
        className="onboarding-card stack"
        onSubmit={async (e) => {
          e.preventDefault();
          setError(null);
          try {
            await api.post("/api/auth/login", {
              email,
              passcode,
              invite_code: invite.trim() || null,
            });
            onDone();
          } catch (err) {
            setError(
              err instanceof ApiError && err.status === 401
                ? t("signin.failed")
                : t("errors.generic"),
            );
          }
        }}
      >
        <div className="onboarding-brand">
          <Logo size={44} />
          <span>{t("app.name")}</span>
        </div>
        <h1>{t("signin.title")}</h1>
        <label htmlFor="si-email">{t("signin.email")}</label>
        <input
          id="si-email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <label htmlFor="si-pass">{t("signin.passcode")}</label>
        <input
          id="si-pass"
          type="password"
          autoComplete="current-password"
          minLength={6}
          required
          value={passcode}
          onChange={(e) => setPasscode(e.target.value)}
        />
        <label htmlFor="si-invite">{t("signin.invite")}</label>
        <input
          id="si-invite"
          autoComplete="off"
          value={invite}
          onChange={(e) => setInvite(e.target.value)}
        />
        <p className="muted">{t("signin.inviteHint")}</p>
        {error && (
          <p className="warn" role="alert">
            {error}
          </p>
        )}
        <button type="submit" className="btn btn-primary btn-big">
          {t("signin.submit")}
        </button>
      </form>
    </main>
  );
}
