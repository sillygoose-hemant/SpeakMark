import { useTranslation } from "react-i18next";
import {
  moreChoices,
  previousOptions,
  refreshStarters,
  selectOption,
  showOnly,
} from "../lib/actions";
import { useSession, type OptionSetState } from "../store/session";
import type { OptionOut } from "../types/ws";
import { BackIcon, EyeIcon, RefreshIcon } from "./icons";

function useSetTitle(set: OptionSetState): string {
  const { t } = useTranslation();
  const speakers = useSession((s) => s.speakers);
  switch (set.kind) {
    case "starter":
      return t("options.title.starter");
    case "contribution":
      return t("options.title.contribution");
    case "expansion":
      return t("options.title.expansion", { text: set.source_text ?? "" });
    case "menu":
      return set.menu_page
        ? t("options.title.menuPage", {
            start: set.menu_page.start,
            end: set.menu_page.end,
            total: set.menu_page.total,
          })
        : t("options.title.menu");
    default: {
      const who = set.addressed_to ? speakers[set.addressed_to]?.label : null;
      return who ? t("options.title.replyTo", { name: who }) : t("options.title.reply");
    }
  }
}

function OptionCard({ option, set }: { option: OptionOut; set: OptionSetState }) {
  const { t } = useTranslation();
  const chosen = set.chosen === option.key;
  const confirm = set.confirmKey === option.key;
  const cls = [
    "option",
    `option-${option.key}`,
    chosen ? "option-chosen" : "",
    set.chosen && !chosen ? "option-dim" : "",
    confirm ? "option-confirm" : "",
  ].join(" ");
  return (
    <div className="option-cell">
      <button
        type="button"
        className={cls}
        onClick={() => selectOption(option.key)}
        disabled={!!set.chosen}
        aria-label={t("options.aria", { key: option.key, text: option.text })}
        aria-keyshortcuts={option.key.toLowerCase()}
        data-testid={`option-${option.key}`}
      >
        <span className="option-key" aria-hidden="true">
          {option.key}
        </span>
        <span className="option-text">{option.text}</span>
        {option.pii_hidden && <span className="option-note">{t("options.piiHidden")}</span>}
      </button>
      {option.sensitive && !option.pii_hidden && !set.chosen && (
        <button
          type="button"
          className="show-only"
          onClick={() => showOnly(option.text)}
          aria-label={t("options.showOnlyAria", { text: option.text })}
        >
          <EyeIcon /> {t("options.showOnly")}
        </button>
      )}
    </div>
  );
}

export function HeardBar() {
  const { t } = useTranslation();
  const heard = useSession((s) => s.heard);
  const patch = useSession((s) => s.patch);
  if (!heard) return null;
  return (
    <div className="heard" role="status">
      <span>
        {heard.text ? (
          <>
            {t("options.heard")} <em>{heard.text}</em>
          </>
        ) : (
          t("options.heardNothing")
        )}
      </span>
      <button type="button" className="chip" onClick={() => patch({ heard: null })}>
        {t("options.tryAgain")}
      </button>
    </div>
  );
}

export function OptionGrid() {
  const { t } = useTranslation();
  const set = useSession((s) => s.options);
  const title = useSetTitle(set ?? ({ kind: "starter" } as OptionSetState));

  if (!set || set.options.length === 0) {
    return (
      <section className="options" aria-label={t("options.label")}>
        <p className="options-empty">{t("options.empty")}</p>
      </section>
    );
  }
  const faded = !set.needs_reply && set.kind === "reply";
  return (
    <section
      className={`options ${faded ? "options-faded" : ""}`}
      aria-label={t("options.label")}
      data-kind={set.kind}
      data-testid="options"
    >
      <div className="options-head">
        <h2 className="options-title" data-testid="options-title">
          {title}
        </h2>
        {faded && <span className="tag">{t("options.noReply")}</span>}
        <div className="options-actions">
          {set.has_previous && (
            <button type="button" className="link-btn" onClick={previousOptions}>
              <BackIcon /> {t("options.previous")}
            </button>
          )}
          {set.kind === "starter" && (
            <button
              type="button"
              className="icon-btn small"
              onClick={refreshStarters}
              aria-label={t("options.refresh")}
            >
              <RefreshIcon />
            </button>
          )}
          {set.menu_page && set.menu_page.pages > 1 && (
            <button type="button" className="link-btn" onClick={moreChoices}>
              {t("options.moreChoices")}
            </button>
          )}
        </div>
      </div>
      {set.confirmKey && !set.chosen && (
        <p className="confirm-hint" role="status">
          {t("options.confirm", { key: set.confirmKey })}
        </p>
      )}
      <div className="option-grid" key={set.set_id}>
        {set.options.map((o) => (
          <OptionCard key={o.key} option={o} set={set} />
        ))}
      </div>
    </section>
  );
}
