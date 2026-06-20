"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { SettingsIcon, SetupIcon } from "../icons/NavIcons";

const menuItems = [
  { href: "/setup", label: "Setup", Icon: SetupIcon },
  { href: "/settings", label: "Settings", Icon: SettingsIcon },
];

/**
 * The account/profile control in the app bar: the avatar opens a dropdown holding
 * the secondary destinations (Setup, Settings) plus the workspace identity. This
 * app is local-first with no real account system, so the menu is just the user's
 * name + those links — not auth.
 */
export function ProfileMenu() {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onDocMouseDown(event: MouseEvent) {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) setOpen(false);
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onDocMouseDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocMouseDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        data-testid="profile-menu-trigger"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Account menu"
        title="Mikhail S."
        onClick={() => setOpen((current) => !current)}
        className="flex h-[38px] w-[38px] items-center justify-center rounded-full text-[13px] font-bold tracking-[0.2px] text-white shadow-[0_0_0_3px_rgba(171,159,242,0.10)] ring-1 ring-[rgba(171,159,242,0.45)] transition-transform hover:scale-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent [background:linear-gradient(140deg,#5B4DBE,#8E7BE8)]"
      >
        MS
      </button>

      {open ? (
        <div
          role="menu"
          data-testid="profile-menu"
          className="absolute right-0 z-50 mt-2 w-56 overflow-hidden rounded-[14px] border border-line-strong bg-surface-2 shadow-pop"
        >
          <div className="border-b border-line px-4 py-3">
            <p className="text-sm font-semibold text-fg">Mikhail S.</p>
            <p className="text-xs text-muted">Local workspace · no account</p>
          </div>
          <div className="p-1.5">
            {menuItems.map(({ href, label, Icon }) => (
              <Link
                key={href}
                href={href}
                role="menuitem"
                data-testid={`profile-menu-${label.toLowerCase()}`}
                onClick={() => setOpen(false)}
                className="flex items-center gap-2.5 rounded-[10px] px-3 py-2 text-sm font-medium text-fg-soft transition-colors hover:bg-accent-soft hover:text-accent-text"
              >
                <Icon width={16} height={16} className="text-muted-soft" />
                {label}
              </Link>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
