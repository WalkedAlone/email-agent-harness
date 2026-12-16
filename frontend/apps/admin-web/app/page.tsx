"use client";

import {
  Badge,
  Button,
  Callout,
  Card,
  Icon,
  PageHeader,
  ThemeToggle,
  useToast,
  type IconName,
} from "@harness/ui";
import { useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const USER_WEB = process.env.NEXT_PUBLIC_USER_WEB_URL ?? "http://localhost:3000";

const CAPABILITIES: Array<{ icon: IconName; title: string; description: string }> = [
  {
    icon: "users",
    title: "用户与邀请",
    description: "邀请成员加入企业、分配角色与部门、重置密码，并查看用户登录与 MFA 状态。",
  },
  {
    icon: "cpu",
    title: "模型策略",
    description: "配置企业默认任务路由、BYOK 开关、外部模型访问、PII 脱敏与用户/企业配额。",
  },
  {
    icon: "zap",
    title: "规则审批",
    description: "审批员工提交的自动化规则，查看规则执行记录与命中情况。",
  },
  {
    icon: "file-text",
    title: "审计日志",
    description: "按操作者、动作与请求 ID 检索审计事件，支持导出 JSONL / CSV。",
  },
  {
    icon: "database",
    title: "保留与数据治理",
    description: "配置邮件保留策略、执行清理任务、管理数据墓碑与用户数据导出请求。",
  },
  {
    icon: "shield",
    title: "法律保全",
    description: "创建、审批与解除法律保全（Legal Hold），阻止相关邮件被删除或清理。",
  },
];

interface HealthState {
  loading: boolean;
  ok: boolean | null;
  latency?: number;
  detail?: string;
  checkedAt?: string;
}

export default function AdminHomePage() {
  const toast = useToast();
  const [health, setHealth] = useState<HealthState | null>(null);

  async function checkHealth() {
    setHealth({ loading: true, ok: null });
    const started = typeof performance !== "undefined" ? performance.now() : Date.now();
    try {
      const response = await fetch(`${API_BASE}/healthz`, { headers: { Accept: "application/json" } });
      const elapsed = (typeof performance !== "undefined" ? performance.now() : Date.now()) - started;
      const latency = Math.max(1, Math.round(elapsed));
      const text = await response.text();
      if (response.ok) {
        setHealth({
          loading: false,
          ok: true,
          latency,
          detail: text || "ok",
          checkedAt: new Date().toLocaleTimeString("zh-CN"),
        });
        toast.success("后端连接正常", `${API_BASE} · ${latency}ms`);
      } else {
        setHealth({ loading: false, ok: false, detail: `HTTP ${response.status}` });
        toast.error("后端返回异常状态", `HTTP ${response.status}`);
      }
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : "网络错误";
      setHealth({ loading: false, ok: false, detail });
      toast.error("无法连接后端", `${API_BASE} · ${detail}`);
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <span className="brand-mark">
            <Icon name="shield" size={18} />
          </span>
          <span className="brand-text">
            <span className="brand-name" style={{ display: "block" }}>
              Harness Admin
            </span>
            <span className="brand-sub">企业管理控制台</span>
          </span>
        </div>
        <nav className="sidebar-nav" aria-label="管理导航">
          <div className="nav-section-title">管理</div>
          <a className="nav-item active" href="#overview">
            <Icon name="home" size={17} className="nav-icon" />
            概览
          </a>
          <div className="nav-section-title">快捷入口</div>
          <a className="nav-item" href={`${API_BASE}/docs`} target="_blank" rel="noreferrer">
            <Icon name="file-text" size={17} className="nav-icon" />
            API 文档
          </a>
          <a className="nav-item" href={USER_WEB}>
            <Icon name="mail" size={17} className="nav-icon" />
            用户端工作台
          </a>
        </nav>
        <div className="sidebar-footer">
          <div className="sidebar-tools">
            <ThemeToggle />
            <span className="text-xs text-faint">Harness Admin</span>
          </div>
        </div>
      </aside>

      <div className="app-main">
        <header className="topbar">
          <div className="topbar-crumb">
            <span>Harness Admin</span>
            <Icon name="chevron-right" size={13} />
            <strong>概览</strong>
          </div>
          <div className="topbar-spacer" />
          <Badge tone="primary">企业管理后台</Badge>
        </header>

        <main className="page" id="overview">
          <PageHeader
            icon="shield"
            title="管理控制台"
            description="用户与邀请、模型策略、审计日志、合规保留的统一管理入口。"
            actions={
              <Button
                variant="secondary"
                icon="refresh"
                loading={Boolean(health?.loading)}
                onClick={() => void checkHealth()}
              >
                检查后端连接
              </Button>
            }
          />

          <div className="ai-panel mb-4">
            <div className="ai-panel-head">
              <span className="ai-panel-badge">
                <Icon name="sparkles" size={15} />
                欢迎使用企业管理后台
              </span>
            </div>
            <div className="ai-panel-body">
              企业邮件智能体已覆盖安全认证、模型网关与配额、自动化规则审批、审计日志、
              保留策略与法律保全等治理能力。管理接口受角色权限与 MFA 保护，可通过后端
              OpenAPI 文档查看并调用。
            </div>
          </div>

          <div className="grid grid-2 mb-4" style={{ alignItems: "start" }}>
            <Card className="card-pad">
              <h2 className="card-title mb-3">
                <Icon name="server" size={16} className="card-title-icon" />
                后端服务状态
              </h2>
              <div className="stack-sm">
                <div className="flex gap-2 items-center wrap">
                  <span className="text-sm text-muted">API 地址</span>
                  <span className="chip mono">{API_BASE}</span>
                </div>
                {health ? (
                  health.loading ? (
                    <div className="loading-panel" style={{ padding: 16 }}>
                      <span className="spinner" />
                      正在检查…
                    </div>
                  ) : (
                    <Callout
                      tone={health.ok ? "success" : "danger"}
                      title={health.ok ? "连接正常" : "连接失败"}
                    >
                      {health.ok
                        ? `响应耗时 ${health.latency}ms · 检查于 ${health.checkedAt}`
                        : health.detail}
                    </Callout>
                  )
                ) : (
                  <Callout tone="neutral" icon="info">
                    点击右上角“检查后端连接”测试后端服务可达性。
                  </Callout>
                )}
                {health?.ok && health.detail ? (
                  <pre className="attachment-text" style={{ maxHeight: 120 }}>
                    {health.detail}
                  </pre>
                ) : null}
              </div>
            </Card>

            <Card className="card-pad">
              <h2 className="card-title mb-3">
                <Icon name="file-text" size={16} className="card-title-icon" />
                API 文档与接入
              </h2>
              <p className="text-sm text-muted" style={{ lineHeight: 1.65 }}>
                所有管理能力均通过 REST API 提供，并受角色权限与 MFA 保护。打开接口文档可查看
                请求参数、响应结构与在线调试。
              </p>
              <div className="form-actions mt-4">
                <a
                  className="btn btn-primary"
                  href={`${API_BASE}/docs`}
                  target="_blank"
                  rel="noreferrer"
                >
                  <Icon name="external-link" size={15} />
                  打开 API 文档
                </a>
                <a className="btn btn-secondary" href={USER_WEB}>
                  <Icon name="mail" size={15} />
                  返回用户端
                </a>
              </div>
            </Card>
          </div>

          <div className="section-label">管理能力</div>
          <div className="grid grid-auto">
            {CAPABILITIES.map((capability) => (
              <Card
                key={capability.title}
                className="card-pad card-hover"
                style={{ display: "grid", gap: 8 }}
              >
                <div className="flex gap-3 items-center">
                  <span className="stat-icon">
                    <Icon name={capability.icon} size={16} />
                  </span>
                  <span style={{ fontWeight: 650, fontSize: 14 }}>{capability.title}</span>
                </div>
                <p className="text-sm text-muted" style={{ lineHeight: 1.6 }}>
                  {capability.description}
                </p>
                <a
                  className="stat-link inline-flex items-center gap-1"
                  href={`${API_BASE}/docs`}
                  target="_blank"
                  rel="noreferrer"
                >
                  查看接口
                  <Icon name="arrow-right" size={13} />
                </a>
              </Card>
            ))}
          </div>
        </main>
      </div>
    </div>
  );
}
