"use client";

import { createApiClient, type NotificationItem } from "@harness/api-client";
import {
  Avatar,
  Button,
  Icon,
  ThemeToggle,
  cn,
  formatDateTime,
  useToast,
  type IconName,
} from "@harness/ui";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";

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
      { href: "/contacts", labelKey: "navContacts", icon: "users" },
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
      { href: "/analytics", labelKey: "navAnalytics", icon: "sparkles" },
    ],
  },
];

const ROUTE_TITLES: Array<[string, string]> = [
  ["/inbox/thread", "线程详情"],
  ["/inbox", "统一收件箱"],
  ["/accounts", "邮箱账号"],
  ["/search", "搜索与问答"],
  ["/drafts", "草稿与发件"],
  ["/contacts", "联系人与分组"],
  ["/rules", "自动规则"],
  ["/tasks", "待办与日程"],
  ["/models", "模型设置"],
  ["/trash", "回收站"],
  ["/usage", "用量统计"],
  ["/analytics", "评测看板"],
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

function notificationHref(item: NotificationItem): string {
  if (item.resource_type === "email_thread" && item.resource_id) {
    return `/inbox/thread/${item.resource_id}`;
  }
  if (item.resource_type === "email_message" && item.resource_id) {
    return "/inbox";
  }
  return "/";
}

export function Nav({ children }: { children: React.ReactNode }) {
  const { locale, toggleLocale, t } = useI18n();
  const toast = useToast();
  const router = useRouter();
  const pathname = usePathname() ?? "/";
  const [open, setOpen] = useState(false);
  const [hasToken, setHasToken] = useState(false);
  const [me, setMe] = useState<MeInfo | null>(null);
  const [quickQuery, setQuickQuery] = useState("");
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [notificationOpen, setNotificationOpen] = useState(false);
  const [browserNotifications, setBrowserNotifications] = useState(false);
  const seenNotificationIds = useRef<Set<string> | null>(null);
  const isAuthRoute = AUTH_ROUTES.some(
    (route) => pathname === route || pathname.startsWith(`${route}/`),
  );

  useEffect(() => {
    setOpen(false);
    setNotificationOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    setBrowserNotifications(window.localStorage.getItem("harness_browser_notifications") === "1");
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {
        // PWA service worker is optional; browser notifications still work in-page.
      });
    }
  }, []);

  useEffect(() => {
    const token = getAccessToken();
    if (!token || isAuthRoute) {
      setNotifications([]);
      seenNotificationIds.current = null;
      return;
    }
    let cancelled = false;

    async function showBrowserNotification(item: NotificationItem) {
      if (typeof window === "undefined" || !("Notification" in window)) return;
      if (window.Notification.permission !== "granted") return;
      const href = notificationHref(item);
      try {
        if ("serviceWorker" in navigator) {
          const registration = await navigator.serviceWorker.ready;
          if (registration && "showNotification" in registration) {
            await registration.showNotification(item.title, {
              body: item.body,
              tag: item.id,
              data: { url: href },
            });
            return;
          }
        }
        new window.Notification(item.title, { body: item.body, tag: item.id });
      } catch {
        // Notification display is best-effort.
      }
    }

    async function loadNotifications() {
      const activeToken = getAccessToken();
      if (!activeToken) return;
      try {
        const client = createApiClient();
        const list = await client.notifications(activeToken, 30);
        if (cancelled) return;
        setNotifications(list);
        if (seenNotificationIds.current === null) {
          seenNotificationIds.current = new Set(list.map((item) => item.id));
          return;
        }
        const seen = seenNotificationIds.current;
        for (const item of list) {
          if (seen.has(item.id)) continue;
          seen.add(item.id);
          if (
            browserNotifications &&
            !item.read_at &&
            (item.title.startsWith("新邮件") || item.title.startsWith("紧急邮件"))
          ) {
            void showBrowserNotification(item);
          }
        }
      } catch {
        // Keep the last notification snapshot on transient errors.
      }
    }

    void loadNotifications();
    const timer = window.setInterval(() => {
      void loadNotifications();
    }, 15000);
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        void loadNotifications();
      }
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [pathname, isAuthRoute, browserNotifications, hasToken]);

  async function toggleBrowserNotifications() {
    if (typeof window === "undefined") return;
    if (browserNotifications) {
      window.localStorage.removeItem("harness_browser_notifications");
      setBrowserNotifications(false);
      toast.success("已关闭浏览器通知");
      return;
    }
    if (!("Notification" in window)) {
      toast.warning("当前浏览器不支持系统通知", "可继续使用站内通知中心。");
      return;
    }
    let permission = window.Notification.permission;
    if (permission === "default") {
      permission = await window.Notification.requestPermission();
    }
    if (permission !== "granted") {
      toast.error("浏览器通知未授权", "请在浏览器权限设置中允许通知后重试。");
      return;
    }
    window.localStorage.setItem("harness_browser_notifications", "1");
    setBrowserNotifications(true);
    toast.success("新邮件浏览器通知已开启", "紧急与新邮件到达时会提醒你。");
  }

  async function markNotificationRead(item: NotificationItem) {
    if (item.read_at) return;
    const token = getAccessToken();
    if (!token) return;
    try {
      const updated = await createApiClient().markNotificationRead(token, item.id);
      setNotifications((items) => items.map((entry) => (entry.id === item.id ? updated : entry)));
    } catch {
      // Ignore individual mark-read failures.
    }
  }

  async function markAllNotificationsRead() {
    const token = getAccessToken();
    if (!token) return;
    const unread = notifications.filter((item) => !item.read_at);
    if (unread.length === 0) return;
    const client = createApiClient();
    await Promise.all(unread.map((item) => client.markNotificationRead(token, item.id).catch(() => item)));
    setNotifications((items) =>
      items.map((item) => (item.read_at ? item : { ...item, read_at: new Date().toISOString() })),
    );
  }

  const unreadNotificationCount = notifications.filter((item) => !item.read_at).length;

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
          <div className="topbar-notify">
            <Button
              variant="ghost"
              className="btn-icon notify-trigger"
              onClick={() => setNotificationOpen((value) => !value)}
              aria-label="通知"
              title="通知"
            >
              <Icon name="bell" size={17} />
              {unreadNotificationCount > 0 ? (
                <span className="notify-badge">
                  {unreadNotificationCount > 99 ? "99+" : unreadNotificationCount}
                </span>
              ) : null}
            </Button>
            {notificationOpen ? (
              <div className="notify-panel" role="dialog" aria-label="通知中心">
                <div className="notify-head">
                  <strong>通知</strong>
                  <span className="text-xs text-faint">{unreadNotificationCount} 条未读</span>
                  <span className="grow" />
                  <button
                    type="button"
                    className="chat-link-btn"
                    onClick={() => void markAllNotificationsRead()}
                  >
                    全部已读
                  </button>
                </div>
                <div className="notify-settings">
                  <span className="text-xs text-muted">新邮件 / 紧急邮件浏览器通知</span>
                  <span className="grow" />
                  <Button
                    size="sm"
                    variant={browserNotifications ? "secondary" : "primary"}
                    onClick={() => void toggleBrowserNotifications()}
                  >
                    {browserNotifications ? "已开启" : "开启通知"}
                  </Button>
                </div>
                <div className="notify-list">
                  {notifications.length === 0 ? (
                    <p className="text-sm text-muted">暂无通知。</p>
                  ) : (
                    notifications.slice(0, 12).map((item) => (
                      <div
                        key={item.id}
                        className={cn("notify-item", !item.read_at && "unread")}
                      >
                        <Link
                          href={notificationHref(item)}
                          className="notify-link"
                          onClick={() => {
                            setNotificationOpen(false);
                            void markNotificationRead(item);
                          }}
                        >
                          <div className="notify-title">{item.title}</div>
                          <div className="notify-body">{item.body}</div>
                          <div className="notify-time">{formatDateTime(item.created_at)}</div>
                        </Link>
                        {!item.read_at ? (
                          <button
                            type="button"
                            className="chat-link-btn"
                            onClick={() => void markNotificationRead(item)}
                          >
                            标为已读
                          </button>
                        ) : null}
                      </div>
                    ))
                  )}
                </div>
              </div>
            ) : null}
          </div>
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
