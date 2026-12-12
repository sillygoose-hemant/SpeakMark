import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useUi } from "../store/ui";
import { CloseIcon, RefreshIcon } from "./icons";

/** Large text for the other person to read; "Show only" content is never spoken. */
export function ShowCard() {
  const { t } = useTranslation();
  const text = useUi((s) => s.showText);
  const spoken = useUi((s) => s.showSpoken);
  const close = useUi((s) => s.close);
  const [flipped, setFlipped] = useState(false);
  return (
    <div
      className="show-card"
      role="dialog"
      aria-modal="true"
      aria-label={t("show.title")}
      data-testid="show-card"
    >
      <div className={`show-inner ${flipped ? "flipped" : ""}`}>
        {!spoken && <p className="show-label">{t("show.notSpoken")}</p>}
        <p className="show-text">{text}</p>
      </div>
      <div className="show-actions">
        <button type="button" className="btn btn-secondary" onClick={() => setFlipped(!flipped)}>
          <RefreshIcon /> {t("show.turn")}
        </button>
        <button type="button" className="btn btn-primary" onClick={close} autoFocus>
          <CloseIcon /> {t("common.close")}
        </button>
      </div>
    </div>
  );
}
