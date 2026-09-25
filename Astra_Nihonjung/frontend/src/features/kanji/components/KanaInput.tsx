import { useRef } from "react";
import * as wanakana from "wanakana";

import { t, useLang } from "@/shared/i18n";

interface KanaInputProps {
  value: string;
  onChange: (v: string) => void;
  onSubmit: () => void;
  disabled?: boolean;
}

export function KanaInput({ value, onChange, onSubmit, disabled }: KanaInputProps) {
  const composing = useRef(false);
  const lang = useLang();

  const handleChange = (raw: string) => {
    if (composing.current) {
      onChange(raw);
      return;
    }
    onChange(wanakana.toHiragana(raw, { IMEMode: true }));
  };

  return (
    <input
      lang="ja"
      inputMode="text"
      autoComplete="off"
      autoCorrect="off"
      spellCheck={false}
      disabled={disabled}
      value={value}
      placeholder={t(lang, "recall.placeholder")}
      aria-label={t(lang, "recall.prompt")}
      className="jp w-full rounded-[var(--radius-xl)] border border-border bg-surface-2 px-4 py-3 text-center text-xl text-text focus-visible:outline-2 focus-visible:outline-brand"
      onChange={(e) => handleChange(e.target.value)}
      onCompositionStart={() => {
        composing.current = true;
      }}
      onCompositionEnd={(e) => {
        composing.current = false;
        onChange(wanakana.toHiragana(e.currentTarget.value, { IMEMode: true }));
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          onSubmit();
        }
      }}
    />
  );
}
