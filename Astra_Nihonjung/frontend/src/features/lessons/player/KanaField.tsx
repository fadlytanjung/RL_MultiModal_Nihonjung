import { useRef } from "react";
import * as wanakana from "wanakana";

/**
 * Romaji→kana text input (IME-style): typing "hon" yields ほん, "gakusei" → がくせい, so a learner
 * without a Japanese keyboard can answer fill_blank/transform/translate/speak items. Same wanakana
 * IME approach as the kanji recall input (`features/kanji/components/KanaInput`).
 */
const FULL =
  "w-full rounded-2xl border-2 border-border bg-surface-2 px-5 py-4 text-xl text-text outline-none transition-colors placeholder:text-text-muted focus:border-primary focus:bg-surface disabled:opacity-60";

export function KanaField({
  value,
  onChange,
  onSubmit,
  disabled,
  placeholder,
  className,
  autoFocus,
}: {
  value: string;
  onChange: (v: string) => void;
  onSubmit?: () => void;
  disabled?: boolean;
  placeholder?: string;
  className?: string;
  autoFocus?: boolean;
}) {
  const composing = useRef(false);
  return (
    <input
      lang="ja"
      inputMode="text"
      autoComplete="off"
      autoCorrect="off"
      autoCapitalize="off"
      spellCheck={false}
      autoFocus={autoFocus}
      disabled={disabled}
      value={value}
      placeholder={placeholder}
      onChange={(e) => {
        const raw = e.target.value;
        onChange(composing.current ? raw : wanakana.toHiragana(raw, { IMEMode: true }));
      }}
      onCompositionStart={() => {
        composing.current = true;
      }}
      onCompositionEnd={(e) => {
        composing.current = false;
        onChange(wanakana.toHiragana(e.currentTarget.value, { IMEMode: true }));
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter" && onSubmit) {
          e.preventDefault();
          onSubmit();
        }
      }}
      className={className ?? FULL}
    />
  );
}
