import { BookOpen, Languages, MessagesSquare, PenLine, User } from "lucide-react";
import { NavLink } from "react-router-dom";

import { t, useLang, type StringKey } from "@/shared/i18n";
import { cn } from "@/shared/lib/cn";

const TABS = [
  { to: "/tutor", icon: MessagesSquare, labelKey: "nav.speak", end: false },
  { to: "/translator", icon: Languages, labelKey: "nav.translate", end: false },
  { to: "/kanji", icon: PenLine, labelKey: "nav.kanji", end: false },
  { to: "/learn", icon: BookOpen, labelKey: "nav.learn", end: false },
  { to: "/", icon: User, labelKey: "nav.you", end: true },
] as const satisfies readonly { to: string; icon: unknown; labelKey: StringKey; end: boolean }[];

export function TabBar() {
  const lang = useLang();
  return (
    <nav
      className="absolute inset-x-0 bottom-0 flex justify-around border-t border-border
                 bg-surface pb-[env(safe-area-inset-bottom)]"
      aria-label="Primary directory navigation"
    >
      {TABS.map(({ to, icon: Icon, labelKey, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          className={({ isActive }) =>
            cn(
              "flex min-w-0 flex-1 flex-col items-center gap-0.5 py-2 text-[0.6875rem] font-semibold",
              "transition-colors duration-[var(--dur-fast)]",
              isActive ? "text-primary" : "text-text-muted hover:text-text",
            )
          }
        >
          <Icon className="size-6 shrink-0" aria-hidden />
          <span className="max-w-[4.5rem] truncate">{t(lang, labelKey)}</span>
        </NavLink>
      ))}
    </nav>
  );
}
