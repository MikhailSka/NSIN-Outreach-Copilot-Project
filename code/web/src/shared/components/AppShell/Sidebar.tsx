"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ComponentType, SVGProps } from "react";

import {
  AnalyticsIcon,
  ConversationsIcon,
  DashboardIcon,
  SparkIcon,
} from "../icons/NavIcons";
import { MobileNav } from "./MobileNav";
import { ProfileMenu } from "./ProfileMenu";

interface NavLink {
  href: string;
  label: string;
  Icon: ComponentType<SVGProps<SVGSVGElement>>;
}

// Primary destinations only. Setup + Settings live under the profile menu.
const links: NavLink[] = [
  { href: "/", label: "Dashboard", Icon: DashboardIcon },
  { href: "/conversations", label: "Conversations", Icon: ConversationsIcon },
  { href: "/analytics", label: "Analytics", Icon: AnalyticsIcon },
];

function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

/**
 * The top app bar (the UI kit's `.appbar`): a sticky dark frosted-glass bar holding
 * the product mark, the primary pill nav (Dashboard / Conversations / Analytics),
 * and the profile menu. Below `md` the nav collapses into a hamburger + slide-in
 * drawer ({@link MobileNav}); Setup/Settings and page actions (New message, Sync
 * Gmail, Fetch more) live under the profile menu and on the pages, not here.
 */
export function Sidebar() {
  const pathname = usePathname() ?? "/";

  return (
    <header className="sticky top-0 z-40 border-b border-line bg-[rgba(18,15,28,0.72)] backdrop-blur-xl backdrop-saturate-150">
      <div className="mx-auto flex h-[66px] max-w-[1280px] items-center gap-4 px-4 sm:px-6">
        <MobileNav />

        {/* Brand */}
        <Link href="/" className="flex shrink-0 items-center gap-3">
          <span className="accent-grad relative flex h-[38px] w-[38px] items-center justify-center overflow-hidden rounded-[12px] text-white shadow-[var(--shadow-accent)]">
            <SparkIcon width={22} height={22} />
          </span>
          <span className="hidden text-lg font-bold tracking-[-0.3px] text-fg sm:block">
            Outreach Copilot
          </span>
        </Link>

        {/* Primary pill nav (desktop) */}
        <nav
          data-testid="app-nav"
          aria-label="Primary"
          className="ml-1 hidden items-center gap-0.5 md:flex"
        >
          {links.map(({ href, label, Icon }) => {
            const active = isActive(pathname, href);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={`group flex shrink-0 items-center gap-2 rounded-full px-3.5 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "bg-accent-soft text-accent-text shadow-[inset_0_0_0_1px_var(--color-line),0_0_18px_-6px_rgba(124,92,255,0.55)]"
                    : "text-muted hover:bg-inset hover:text-fg-soft"
                }`}
              >
                <Icon
                  width={16}
                  height={16}
                  className={
                    active ? "text-accent-text" : "text-muted-soft group-hover:text-muted"
                  }
                />
                {label}
              </Link>
            );
          })}
        </nav>

        {/* Right cluster: profile menu */}
        <div className="ml-auto flex shrink-0 items-center gap-3">
          <ProfileMenu />
        </div>
      </div>
    </header>
  );
}
