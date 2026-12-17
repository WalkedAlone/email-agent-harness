"use client";

import { createApiClient } from "@harness/api-client";
import {
  Avatar,
  Badge,
  Button,
  Callout,
  Card,
  Icon,
  ThemeToggle,
  cn,
  type IconName,
} from "@harness/ui";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { API_BASE_URL, USER_WEB_URL } from "@/lib/config";
import { clearTokens, getAccessToken } from "@/lib/session";

interface AdminMe {
  full_name?: string;
  email?: string;
  username?: string;
  role?: string;
}

interface NavItem {
  href: string;
  label: string;
  icon: IconName;
}

const NAV_GROUPS: Array<{ title: string; items: NavItem[] }> = [
  {
    title: "概览",
    items: [{ href: "/", label: "控制台首页", icon: "home" }],
  },
  {
    title: "组织管理",
    items: [
      { href: "/users", label: "用户管理", icon: "users" },
      { href: "/invites", label: "邀请管理", icon: "key" },
    ],
  },
  {
    title: "策略与治理",
    items: [
      { href: "/rules", label: "规则审批", icon: "zap" },
      { href: "/models", label: "模型策略", icon: "cpu" },
      { href: "/usage", label: "用量与配额", icon: "bar-chart" },
      { href: "/audit", label: "审计日志", icon: "file-text" },
      { href: "/governance", label: "合规与保留", icon: "shield" },
    ],
  },
];

const ROUTE_TITLES: Array<[string, string]> = [
  ["/users", "用户管理"],
  ["/invites", "邀请管理"],
  ["/rules", "规则审批"],
  ["/models", "模型策略"],
  ["/usage", "用量与配额"],
  ["/audit", "审计日志"],
  ["/governance", "合规与保留"],
];

function resolvePageTitle(pathname: string): string {
  if (pathname === "/") return "控制台首页";
  for (const [prefix, title] of ROUTE_TITLES) {
    if (pathname === prefix || pathname.startsWith(`${prefix}/`)) return title;
  }
  return "控制台首页";
}

function roleLabel(role?: string): string {
  switch (role) {
    case "admin":
      return "管理员 (admin)";
    case "employee":
      return "员工 (employee)";
    case "compliance_officer":
      return "合规官 (compliance_officer)";
    case "legal_officer":
      return "法务官 (legal_officer)";
    case "system_admin":
      return "系统管理员 (system_admin)";
    default:
      return role || "未知角色";
  }
}

export function AdminShell({ children }: { children: ReactNode }) {
  const pathname = usePathname() ?? "/";
  const router = useRouter();
  const isLoginRoute = pathname === "/login";
  const [status, setStatus] = useState<"checking" | "ready" | "forbidden" | "error">("checking");
  const [me, setMe] = useState<AdminMe | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [open, setOpen] = useState(false);

  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  const verify = useCallback(async () => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    setStatus("checking");
    setErrorMessage("");
    try {
      const data = await createApiClient().me(token);
      const role = typeof data.role === "string" ? data.role : "";
      setMe({
        full_name: typeof data.full_name === "string" ? data.full_name : undefined,
        email: typeof data.email === "string" ? data.email : undefined,
        username: typeof data.username === "string" ? data.username : undefined,
        role,
      });
      setStatus(role === "admin" ? "ready" : "forbidden");
    } catch (caught) {
      const error = caught as Error & { status?: number };
      if (error.status === 401 || error.status === 403) {
        clearTokens();
        router.replace("/login");
        return;
      }
      setErrorMessage(error.message || "无法验证管理员会话，请检查后端服务是否可用。");
      setStatus("error");
    }
  }, [router]);

  useEffect(() => {
    if (isLoginRoute) return;
    void verify();
  }, [isLoginRoute, verify]);

  function logout() {
    clearTokens();
    setMe(null);
    router.replace("/login");
  }

  if (isLoginRoute) {
    return <>{children}</>;
  }

  if (status === "checking") {
    return (
      <div className="auth-panel" style={{ minHeight: "100vh" }}>
        <div className="loading-panel">
          <span className="spinner spinner-lg" />
          <span>正在验证管理员会话…</span>
        </div>
      </div>
    );
  }

  if (status === "error") {
    return (
      <div className="auth-panel" style={{ minHeight: "100vh" }}>
        <div className="auth-card">
          <Card className="card-pad">
            <div className="modal-icon modal-icon-danger">
              <Icon name="alert-circle" size={20} />
            </div>
            <h1 className="auth-card-title" style={{ fontSize: 20 }}>
              无法连接管理服务
            </h1>
            <p className="auth-card-subtitle">{errorMessage}</p>
            <div className="auth-form">
              <Button block icon="refresh" onClick={() => void verify()}>
                重试
              </Button>
              <Button variant="secondary" block onClick={logout}>
                退出登录
              </Button>
            </div>
          </Card>
        </div>
      </div>
    );
  }

  if (status === "forbidden") {
    return (
      <div className="auth-panel" style={{ minHeight: "100vh" }}>
        <div className="auth-card">
          <Card className="card-pad">
            <div className="modal-icon modal-icon-danger">
              <Icon name="shield" size={20} />
            </div>
            <h1 className="auth-card-title" style={{ fontSize: 20 }}>
              需要管理员权限
            </h1>
            <p className="auth-card-subtitle">
              当前账号 {me?.email ? `${me.email} ` : ""}的角色为 {roleLabel(me?.role)}，
              管理控制台仅限 admin 角色访问。
            </p>
            <div className="mt-4">
              <Callout tone="warning" title="其他治理角色">
                合规官、法务官等审批接口可通过 API 文档调用，或由管理员在该账号下完成相应配置。
              </Callout>
            </div>
            <div className="auth-form">
              <Button block icon="log-out" onClick={logout}>
                退出并切换账号
              </Button>
              <a
                className="btn btn-secondary btn-block"
                href={USER_WEB_URL}
                style={{ textDecoration: "none" }}
              >
                <Icon name="mail" size={15} />
                前往用户端工作台
              </a>
            </div>
          </Card>
        </div>
      </div>
    );
  }

  function isActive(href: string): boolean {
    if (href === "/") return pathname === "/";
    return pathname === href || pathname.startsWith(`${href}/`);
  }

  const displayName = me?.full_name || me?.username || "管理员";
  const pageTitle = resolvePageTitle(pathname);

  return (
    <div className="app-shell">
      {open ? <div className="sidebar-backdrop" onClick={() => setOpen(false)} /> : null}
      <aside className={cn("sidebar", open && "open")}>
        <Link href="/" className="sidebar-brand" onClick={() => setOpen(false)}>
          <span className="brand-mark">
            <Icon name="shield" size={18} />
          </span>
          <span className="brand-text">
            <span className="brand-name" style={{ display: "block" }}>
              Harness Admin
            </span>
            <span className="brand-sub">企业管理控制台</span>
          </span>
        </Link>

        <nav className="sidebar-nav" aria-label="管理导航">
          {NAV_GROUPS.map((group) => (
            <div key={group.title}>
              <div className="nav-section-title">{group.title}</div>
              {group.items.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn("nav-item", isActive(item.href) && "active")}
                  onClick={() => setOpen(false)}
                >
                  <Icon name={item.icon} size={17} className="nav-icon" />
                  {item.label}
                </Link>
              ))}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="user-chip">
            <Avatar name={displayName} size="sm" circle />
            <div className="user-chip-text">
              <div className="user-chip-name">{displayName}</div>
              <div className="user-chip-mail">{me?.email || "admin"}</div>
            </div>
          </div>
          <div className="sidebar-tools">
            <ThemeToggle />
            <a
              className="btn btn-ghost btn-icon"
              href={`${API_BASE_URL}/docs`}
              target="_blank"
              rel="noreferrer"
              title="API 文档"
              aria-label="API 文档"
            >
              <Icon name="file-text" size={16} />
            </a>
            <a
              className="btn btn-ghost btn-icon"
              href={USER_WEB_URL}
              title="用户端工作台"
              aria-label="用户端工作台"
            >
              <Icon name="mail" size={16} />
            </a>
            <span className="grow" />
            <Button
              variant="ghost"
              className="btn-icon"
              onClick={logout}
              title="退出登录"
              aria-label="退出登录"
            >
              <Icon name="log-out" size={16} />
            </Button>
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
            <span>Harness Admin</span>
            <Icon name="chevron-right" size={13} />
            <strong>{pageTitle}</strong>
          </div>
          <div className="topbar-spacer" />
          <a
            className="btn btn-ghost btn-sm hide-mobile"
            href={`${API_BASE_URL}/docs`}
            target="_blank"
            rel="noreferrer"
          >
            <Icon name="file-text" size={14} />
            API 文档
          </a>
          <Badge tone="primary" className="hide-mobile">
            管理员
          </Badge>
        </header>
        {children}
      </div>
    </div>
  );
}
