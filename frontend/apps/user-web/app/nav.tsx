"use client";

import { createApiClient } from "@harness/api-client";
import { Avatar, Button, Icon, ThemeToggle, cn, type IconName } from "@harness/ui";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { useI18n } from "@/lib/i18n";
import { clearTokens, getAccessToken } from "@/lib/session";

interface NavItem {
  href: string;
  labelKey: string;
  icon: IconName;
}

const NAV_GROUPS: Array<{ titleKey: string; items: NavItem[] }> = [
  {
    titleKey: "navGroupWork",
    items: [
      { href: "/", labelKey: "navHome", icon: "home" },
      { href: "/inbox", labelKey: "navInbox", icon: "inbox" },
      { href: "/search", labelKey: "navSearch", icon: "search" },
      { href: "/drafts", labelKey: "navDrafts", icon: "pen" },
    ],
  },
  {
    titleKey: "navGroupAutomation",
    items: [
      { href: "/rules", labelKey: "navRules", icon: "zap" },
      { href: "/tasks", labelKey: "navTasks", icon: "check-square" },
    ],
  },
  {
    titleKey: "navGroupSystem",
    items: [
      { href: "/accounts", labelKey: "navAccounts", icon: "mail" },
      { href: "/models", labelKey: "navModels", icon: "cpu" },
      { href: "/trash", labelKey: "navTrash", icon: "trash" },
      { href: "/usage", labelKey: "navUsage", icon: "bar-chart" },
    ],
  },
];

const ROUTE_TITLES: Array<[string, string]> = [
  ["/inbox/thread", "线程详情"],
  ["/inbox", "统一收件箱"],
  ["/accounts", "邮箱账号"],
  ["/search", "搜索与问答"],
  ["/drafts", "草稿与发件"],
  ["/rules", "自动规则"],
  ["/tasks", "待办与日程"],
  ["/models", "模型设置"],
  ["/trash", "回收站"],
  ["/usage", "用量统计"],
];

const AUTH_ROUTES = ["/login", "/onboarding", "/accept-invite"];

function resolvePageTitle(pathname: string): string {
  if (pathname === "/") return "工作台";
  for (const [prefix, title] of ROUTE_TITLES) {
    if (pathname === prefix || pathname.startsWith(`${prefix}/`)) return title;
  }
  return "工作台";
}

interface MeInfo {
  full_name?: string;
  email?: string;
  username?: string;
  role?: string;
}

export function Nav({ children }: { children: React.ReactNode }) {
  const { locale, toggleLocale, t } = useI18n();
  const router = useRouter();
  const pathname = usePathname() ?? "/";
  const [open, setOpen] = useState(false);
  const [hasToken, setHasToken] = useState(false);
  const [me, setMe] = useState<MeInfo | null>(null);
  const [quickQuery, setQuickQuery] = useState("");
  const isAuthRoute = AUTH_ROUTES.some(
    (route) => pathname === route || pathname.startsWith(`${route}/`),
  );

  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  useEffect(() => {
    const token = getAccessToken();
    setHasToken(Boolean(token));
    if (!token) {
      setMe(null);
      return;
    }
    let cancelled = false;
    createApiClient()
      .me(token)
      .then((data) => {
        if (cancelled) return;
        setMe({
          full_name: typeof data.full_name === "string" ? data.full_name : undefined,
          email: typeof data.email === "string" ? data.email : undefined,
          username: typeof data.username === "string" ? data.username : undefined,
          role: typeof data.role === "string" ? data.role : undefined,
        });
      })
      .catch(() => {
        // Token can be expired; the page-level guard handles redirects.
      });
    return () => {
      cancelled = true;
    };
  }, [pathname]);

  if (isAuthRoute) {
    return <>{children}</>;
  }

  function isActive(href: string): boolean {
    if (href === "/") return pathname === "/";
    return pathname === href || pathname.startsWith(`${href}/`);
  }

  function logout() {
    clearTokens();
    setHasToken(false);
    router.push("/login");
  }

  function handleQuickSearch(event: FormEvent) {
    event.preventDefault();
    const query = quickQuery.trim();
    router.push(query ? `/search?q=${encodeURIComponent(query)}` : "/search");
    setQuickQuery("");
  }

  const pageTitle = resolvePageTitle(pathname);
  const displayName = me?.full_name || me?.username || "已登录用户";

  return (
    <div className="app-shell">
      {open ? <div className="sidebar-backdrop" onClick={() => setOpen(false)} /> : null}
      <aside className={cn("sidebar", open && "open")}>
        <Link href="/" className="sidebar-brand" onClick={() => setOpen(false)}>
          <span className="brand-mark">
            <Icon name="sparkles" size={18} />
          </span>
          <span className="brand-text">
            <span className="brand-name" style={{ display: "block" }}>
              {t("appName")}
            </span>
            <span className="brand-sub">Harness Workspace</span>
          </span>
        </Link>

        <nav className="sidebar-nav" aria-label="主导航">
          {NAV_GROUPS.map((group) => (
            <div key={group.titleKey}>
              <div className="nav-section-title">{t(group.titleKey)}</div>
              {group.items.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn("nav-item", isActive(item.href) && "active")}
                  onClick={() => setOpen(false)}
                >
                  <Icon name={item.icon} size={17} className="nav-icon" />
                  {t(item.labelKey)}
                </Link>
              ))}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          {hasToken ? (
            <div className="user-chip">
              <Avatar name={displayName} size="sm" circle />
              <div className="user-chip-text">
                <div className="user-chip-name">{displayName}</div>
                <div className="user-chip-mail">
                  {me?.email || (me?.role ? `角色：${me.role}` : "")}
                </div>
              </div>
            </div>
          ) : (
            <Link href="/login" className="btn btn-primary btn-block">
              <Icon name="log-out" size={15} />
              {t("login")}
            </Link>
          )}
          <div className="sidebar-tools">
            <ThemeToggle />
            <Button
              variant="ghost"
              className="btn-icon"
              onClick={toggleLocale}
              title="切换语言"
              aria-label="切换语言"
            >
              <Icon name="globe" size={16} />
            </Button>
            <span className="text-xs text-faint">{locale === "zh-CN" ? "中文" : "EN"}</span>
            <span className="grow" />
            {hasToken ? (
              <Button
                variant="ghost"
                className="btn-icon"
                onClick={logout}
                title={t("logout")}
                aria-label={t("logout")}
              >
                <Icon name="log-out" size={16} />
              </Button>
            ) : null}
          </div>
        </div>
      </aside>

      <div className="app-main">
        <header className="topbar">
          <Button
            variant="ghost"
            className="btn-icon mobile-only"
            onClick={() => setOpen(true)}
            aria-label="打开导航"
          >
            <Icon name="menu" size={18} />
          </Button>
          <div className="topbar-crumb">
            <span>Harness</span>
            <Icon name="chevron-right" size={13} />
            <strong>{pageTitle}</strong>
          </div>
          <div className="topbar-spacer" />
          <form className="topbar-search" onSubmit={handleQuickSearch}>
            <Icon name="search" size={15} />
            <input
              value={quickQuery}
              onChange={(event) => setQuickQuery(event.target.value)}
              placeholder="搜索邮件或提问…"
              aria-label="快速搜索"
            />
          </form>
        </header>
        {children}
      </div>
    </div>
  );
}
