"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

import {
  AnalyticsIcon,
  ConversationsIcon,
  DashboardIcon,
  SettingsIcon,
  SetupIcon,
} from "../icons/NavIcons";

const links = [
  { href: "/", label: "Dashboard", Icon: DashboardIcon },
  { href: "/conversations", label: "Conversations", Icon: ConversationsIcon },
  { href: "/analytics", label: "Analytics", Icon: AnalyticsIcon },
  { href: "/setup", label: "Setup", Icon: SetupIcon },
  { href: "/settings", label: "Settings", Icon: SettingsIcon },
];

function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

/**
 * The small-screen navigation: a hamburger button (hidden from `md` up) that opens
 * a slide-in drawer with every destination — primary nav plus Setup/Settings. The
 * drawer is rendered in a portal on `document.body` so its `position: fixed`
 * resolves against the viewport, not the app bar (whose `backdrop-filter` would
 * otherwise make it the containing block and collapse the overlay into the bar).
 */
export function MobileNav() {
  const pathname = usePathname() ?? "/";
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("keydown", onKeyDown);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = "";
    };
  }, [open]);

  return (
    <>
      <button
        type="button"
        data-testid="mobile-nav-trigger"
        aria-label="Open menu"
        aria-expanded={open}
        onClick={() => setOpen(true)}
        className="flex h-9 w-9 items-center justify-center rounded-[10px] text-fg-soft transition-colors hover:bg-inset focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent md:hidden"
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
          className="h-5 w-5"
        >
          <path d="M3 6h18M3 12h18M3 18h18" />
        </svg>
      </button>

      {open
        ? createPortal(
            <div className="fixed inset-0 z-[70] md:hidden" data-testid="mobile-nav">
              <div
                data-testid="mobile-nav-backdrop"
                aria-hidden="true"
                onClick={() => setOpen(false)}
                className="absolute inset-0 bg-[rgba(8,6,14,0.72)] backdrop-blur-sm"
              />
              <nav
                aria-label="Primary"
                className="absolute left-0 top-0 flex h-full w-72 max-w-[80vw] flex-col gap-1 border-r border-line-strong bg-surface p-4 shadow-pop"
              >
                <div className="mb-3 flex items-center justify-between px-1">
                  <span className="text-sm font-bold text-fg">Menu</span>
                  <button
                    type="button"
                    aria-label="Close menu"
                    onClick={() => setOpen(false)}
                    className="flex h-8 w-8 items-center justify-center rounded-[10px] text-muted transition-colors hover:bg-inset hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                  >
                    <span aria-hidden="true" className="text-xl leading-none">
                      &times;
                    </span>
                  </button>
                </div>
                {links.map(({ href, label, Icon }) => {
                  const active = isActive(pathname, href);
                  return (
                    <Link
                      key={href}
                      href={href}
                      onClick={() => setOpen(false)}
                      aria-current={active ? "page" : undefined}
                      className={`flex items-center gap-3 rounded-[12px] px-3.5 py-2.5 text-sm font-semibold transition-colors ${
                        active ? "bg-accent-soft text-accent-text" : "text-fg-soft hover:bg-inset"
                      }`}
                    >
                      <Icon width={18} height={18} />
                      {label}
                    </Link>
                  );
                })}
              </nav>
            </div>,
            document.body,
          )
        : null}
    </>
  );
}
