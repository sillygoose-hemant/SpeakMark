import { useState } from "react";
import { useTranslation } from "react-i18next";
import { expandText, sayText } from "../lib/actions";
import { SparkIcon, SpeakIcon } from "./icons";

export function TextBox() {
  const { t } = useTranslation();
  const [text, setText] = useState("");
  const speak = () => {
    sayText(text, "typed");
    setText("");
  };
  const expand = () => {
    expandText(text);
    setText("");
  };
  return (
    <form
      className="textbox"
      onSubmit={(e) => {
        e.preventDefault();
        speak();
      }}
    >
      <label className="sr-only" htmlFor="say-input">
        {t("textbox.label")}
      </label>
      <input
        id="say-input"
        type="text"
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={t("textbox.placeholder")}
        autoComplete="off"
        enterKeyHint="send"
        maxLength={300}
        data-testid="say-input"
      />
      <button
        type="submit"
        className="btn btn-secondary"
        disabled={!text.trim()}
        aria-label={t("textbox.speak")}
      >
        <SpeakIcon /> <span>{t("textbox.speak")}</span>
      </button>
      <button
        type="button"
        className="btn btn-primary"
        disabled={!text.trim()}
        onClick={expand}
        aria-label={t("textbox.expand")}
        data-testid="expand"
      >
        <SparkIcon /> <span>{t("textbox.expand")}</span>
      </button>
    </form>
  );
}
