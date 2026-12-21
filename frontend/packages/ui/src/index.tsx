"use client";

import type {
  ButtonHTMLAttributes,
  CSSProperties,
  PropsWithChildren,
  ReactNode,
} from "react";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

/* --------------------------------------------------------------------------
   Helpers
   -------------------------------------------------------------------------- */

export function cn(...values: Array<string | false | null | undefined>): string {
  return values.filter(Boolean).join(" ");
}

const pad2 = (value: number) => String(value).padStart(2, "0");

export function formatDateTime(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())} ${pad2(
    date.getHours(),
  )}:${pad2(date.getMinutes())}`;
}

export function formatTime(value?: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const now = new Date();
  const sameDay = date.toDateString() === now.toDateString();
  if (sameDay) return `今天 ${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (date.toDateString() === yesterday.toDateString()) {
    return `昨天 ${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
  }
  if (date.getFullYear() === now.getFullYear()) {
    return `${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
  }
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
}

export function formatBytes(value?: number | null): string {
  if (value === null || value === undefined) return "—";
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  if (value < 1024 * 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(1)} MB`;
  return `${(value / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export function formatNumber(value?: number | null): string {
  return (value ?? 0).toLocaleString("zh-CN");
}

export function formatCompact(value?: number | null): string {
  if (value === null || value === undefined) return "0";
  if (Math.abs(value) >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`;
  if (Math.abs(value) >= 10_000) return `${(value / 1000).toFixed(1)}K`;
  return value.toLocaleString("zh-CN");
}

export function initialsOf(value?: string | null): string {
  const text = (value ?? "").trim().replace(/<[^>]+>/g, "").trim();
  if (!text) return "?";
  if (/[\u4e00-\u9fff]/.test(text)) {
    return text.slice(0, 1);
  }
  const local = text.split("@")[0];
  const parts = local.split(/[\s._-]+/).filter(Boolean);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }
  return local.slice(0, 2).toUpperCase() || "?";
}

/* --------------------------------------------------------------------------
   Icons (lucide-style, zero dependency)
   -------------------------------------------------------------------------- */

const ICON_PATHS = {
  home: (
    <>
      <path d="M3 10.5 12 3l9 7.5" />
      <path d="M5 9.5V21h5v-6h4v6h5V9.5" />
    </>
  ),
  inbox: (
    <>
      <polyline points="22 12 16 12 14 15 10 15 8 12 2 12" />
      <path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" />
    </>
  ),
  mail: (
    <>
      <rect x="2" y="4" width="20" height="16" rx="2" />
      <path d="m22 7-10 6L2 7" />
    </>
  ),
  search: (
    <>
      <circle cx="11" cy="11" r="7" />
      <line x1="21" y1="21" x2="16.65" y2="16.65" />
    </>
  ),
  pen: (
    <>
      <path d="M12 20h9" />
      <path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z" />
    </>
  ),
  zap: <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />,
  "check-square": (
    <>
      <polyline points="9 11 12 14 22 4" />
      <path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" />
    </>
  ),
  cpu: (
    <>
      <rect x="4" y="4" width="16" height="16" rx="2" />
      <rect x="9" y="9" width="6" height="6" />
      <path d="M9 1v3M15 1v3M9 20v3M15 20v3M1 9h3M1 15h3M20 9h3M20 15h3" />
    </>
  ),
  trash: (
    <>
      <polyline points="3 6 5 6 21 6" />
      <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
      <line x1="10" y1="11" x2="10" y2="17" />
      <line x1="14" y1="11" x2="14" y2="17" />
    </>
  ),
  "bar-chart": (
    <>
      <line x1="18" y1="20" x2="18" y2="10" />
      <line x1="12" y1="20" x2="12" y2="4" />
      <line x1="6" y1="20" x2="6" y2="14" />
    </>
  ),
  settings: (
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </>
  ),
  "log-out": (
    <>
      <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
      <polyline points="16 17 21 12 16 7" />
      <line x1="21" y1="12" x2="9" y2="12" />
    </>
  ),
  menu: (
    <>
      <line x1="3" y1="6" x2="21" y2="6" />
      <line x1="3" y1="12" x2="21" y2="12" />
      <line x1="3" y1="18" x2="21" y2="18" />
    </>
  ),
  x: (
    <>
      <line x1="18" y1="6" x2="6" y2="18" />
      <line x1="6" y1="6" x2="18" y2="18" />
    </>
  ),
  sun: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />
    </>
  ),
  moon: <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />,
  globe: (
    <>
      <circle cx="12" cy="12" r="10" />
      <line x1="2" y1="12" x2="22" y2="12" />
      <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
    </>
  ),
  user: (
    <>
      <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
      <circle cx="12" cy="7" r="4" />
    </>
  ),
  users: (
    <>
      <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
    </>
  ),
  shield: <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />,
  lock: (
    <>
      <rect x="3" y="11" width="18" height="11" rx="2" />
      <path d="M7 11V7a5 5 0 0 1 10 0v4" />
    </>
  ),
  key: (
    <path d="M21 2l-2 2m-7.61 7.61a5.5 5.5 0 1 1-7.778 7.778 5.5 5.5 0 0 1 7.777-7.777zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4" />
  ),
  refresh: (
    <>
      <polyline points="23 4 23 10 17 10" />
      <polyline points="1 20 1 14 7 14" />
      <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
    </>
  ),
  plus: (
    <>
      <line x1="12" y1="5" x2="12" y2="19" />
      <line x1="5" y1="12" x2="19" y2="12" />
    </>
  ),
  send: (
    <>
      <line x1="22" y1="2" x2="11" y2="13" />
      <polygon points="22 2 15 22 11 13 2 9 22 2" />
    </>
  ),
  paperclip: (
    <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
  ),
  "file-text": (
    <>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="16" y1="13" x2="8" y2="13" />
      <line x1="16" y1="17" x2="8" y2="17" />
    </>
  ),
  calendar: (
    <>
      <rect x="3" y="4" width="18" height="18" rx="2" />
      <line x1="16" y1="2" x2="16" y2="6" />
      <line x1="8" y1="2" x2="8" y2="6" />
      <line x1="3" y1="10" x2="21" y2="10" />
    </>
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="10" />
      <polyline points="12 6 12 12 16 14" />
    </>
  ),
  check: <polyline points="20 6 9 17 4 12" />,
  "check-circle": (
    <>
      <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
      <polyline points="22 4 12 14.01 9 11.01" />
    </>
  ),
  "alert-triangle": (
    <>
      <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
      <line x1="12" y1="9" x2="12" y2="13" />
      <line x1="12" y1="17" x2="12.01" y2="17" />
    </>
  ),
  "alert-circle": (
    <>
      <circle cx="12" cy="12" r="10" />
      <line x1="12" y1="8" x2="12" y2="12" />
      <line x1="12" y1="16" x2="12.01" y2="16" />
    </>
  ),
  info: (
    <>
      <circle cx="12" cy="12" r="10" />
      <line x1="12" y1="16" x2="12" y2="12" />
      <line x1="12" y1="8" x2="12.01" y2="8" />
    </>
  ),
  "help-circle": (
    <>
      <circle cx="12" cy="12" r="10" />
      <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" />
      <line x1="12" y1="17" x2="12.01" y2="17" />
    </>
  ),
  "chevron-down": <polyline points="6 9 12 15 18 9" />,
  "chevron-right": <polyline points="9 18 15 12 9 6" />,
  "arrow-left": (
    <>
      <line x1="19" y1="12" x2="5" y2="12" />
      <polyline points="12 19 5 12 12 5" />
    </>
  ),
  "arrow-right": (
    <>
      <line x1="5" y1="12" x2="19" y2="12" />
      <polyline points="12 5 19 12 12 19" />
    </>
  ),
  "external-link": (
    <>
      <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
      <polyline points="15 3 21 3 21 9" />
      <line x1="10" y1="14" x2="21" y2="3" />
    </>
  ),
  download: (
    <>
      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
      <polyline points="7 10 12 15 17 10" />
      <line x1="12" y1="15" x2="12" y2="3" />
    </>
  ),
  upload: (
    <>
      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
      <polyline points="17 8 12 3 7 8" />
      <line x1="12" y1="3" x2="12" y2="15" />
    </>
  ),
  eye: (
    <>
      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
      <circle cx="12" cy="12" r="3" />
    </>
  ),
  "eye-off": (
    <>
      <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24" />
      <line x1="1" y1="1" x2="23" y2="23" />
    </>
  ),
  "rotate-ccw": (
    <>
      <polyline points="1 4 1 10 7 10" />
      <path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10" />
    </>
  ),
  copy: (
    <>
      <rect x="9" y="9" width="13" height="13" rx="2" />
      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
    </>
  ),
  folder: (
    <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
  ),
  tag: (
    <>
      <path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z" />
      <line x1="7" y1="7" x2="7.01" y2="7" />
    </>
  ),
  bell: (
    <>
      <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
      <path d="M13.73 21a2 2 0 0 1-3.46 0" />
    </>
  ),
  layers: (
    <>
      <polygon points="12 2 2 7 12 12 22 7 12 2" />
      <polyline points="2 17 12 22 22 17" />
      <polyline points="2 12 12 17 22 12" />
    </>
  ),
  database: (
    <>
      <ellipse cx="12" cy="5" rx="9" ry="3" />
      <path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3" />
      <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5" />
    </>
  ),
  server: (
    <>
      <rect x="2" y="2" width="20" height="8" rx="2" />
      <rect x="2" y="14" width="20" height="8" rx="2" />
      <line x1="6" y1="6" x2="6.01" y2="6" />
      <line x1="6" y1="18" x2="6.01" y2="18" />
    </>
  ),
  "message-square": (
    <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
  ),
  sparkles: (
    <>
      <path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z" />
      <path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15z" />
    </>
  ),
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof ICON_PATHS;

export function Icon({
  name,
  size = 18,
  strokeWidth = 1.8,
  className,
}: {
  name: IconName;
  size?: number;
  strokeWidth?: number;
  className?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
    >
      {ICON_PATHS[name]}
    </svg>
  );
}

/* --------------------------------------------------------------------------
   Core components
   -------------------------------------------------------------------------- */

export type ButtonVariant =
  | "primary"
  | "secondary"
  | "ghost"
  | "danger"
  | "danger-soft"
  | "success";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: "sm" | "md" | "lg";
  loading?: boolean;
  icon?: IconName;
  iconRight?: IconName;
  block?: boolean;
  children?: ReactNode;
}

export function Button({
  children,
  className,
  variant = "primary",
  size = "md",
  loading = false,
  icon,
  iconRight,
  block,
  type,
  disabled,
  ...props
}: ButtonProps) {
  return (
    <button
      type={type ?? "button"}
      className={cn(
        "btn",
        `btn-${variant}`,
        size !== "md" && `btn-${size}`,
        block && "btn-block",
        !children && "btn-icon",
        className,
      )}
      disabled={disabled || loading}
      {...props}
    >
      {loading ? (
        <span className="spinner" aria-hidden="true" />
      ) : icon ? (
        <Icon name={icon} size={size === "sm" ? 14 : size === "lg" ? 18 : 15} />
      ) : null}
      {children}
      {!loading && iconRight ? (
        <Icon name={iconRight} size={size === "sm" ? 14 : size === "lg" ? 18 : 15} />
      ) : null}
    </button>
  );
}

export function Spinner({ large }: { large?: boolean }) {
  return <span className={cn("spinner", large && "spinner-lg")} aria-label="加载中" />;
}

export function Badge({
  children,
  tone = "neutral",
  dot,
  className,
}: PropsWithChildren<{
  tone?: "neutral" | "primary" | "success" | "warning" | "danger" | "info";
  dot?: boolean;
  className?: string;
}>) {
  return (
    <span className={cn("badge", `badge-${tone}`, dot && "badge-dot", className)}>
      {children}
    </span>
  );
}

export function Card({
  children,
  className,
  ...props
}: PropsWithChildren<React.HTMLAttributes<HTMLDivElement>>) {
  return (
    <div className={cn("card", className)} {...props}>
      {children}
    </div>
  );
}

export function PageHeader({
  title,
  description,
  icon,
  actions,
}: {
  title: ReactNode;
  description?: ReactNode;
  icon?: IconName;
  actions?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div className="page-heading">
        {icon ? (
          <div className="page-icon">
            <Icon name={icon} size={20} />
          </div>
        ) : null}
        <div className="grow">
          <h1 className="page-title">{title}</h1>
          {description ? <p className="page-subtitle">{description}</p> : null}
        </div>
      </div>
      {actions ? <div className="page-actions">{actions}</div> : null}
    </div>
  );
}

export function Field({
  label,
  htmlFor,
  hint,
  optional,
  error,
  children,
  className,
}: PropsWithChildren<{
  label?: ReactNode;
  htmlFor?: string;
  hint?: ReactNode;
  optional?: boolean;
  error?: string;
  className?: string;
}>) {
  return (
    <div className={cn("field", className)}>
      {label ? (
        <label className="field-label" htmlFor={htmlFor}>
          {label}
          {optional ? <span className="optional">可选</span> : null}
        </label>
      ) : null}
      {children}
      {error ? <span className="field-error">{error}</span> : null}
      {!error && hint ? <span className="field-hint">{hint}</span> : null}
    </div>
  );
}

export function Callout({
  tone = "info",
  title,
  children,
  icon,
}: PropsWithChildren<{
  tone?: "info" | "warning" | "danger" | "success" | "neutral";
  title?: ReactNode;
  icon?: IconName;
}>) {
  const fallback: IconName =
    tone === "warning"
      ? "alert-triangle"
      : tone === "danger"
        ? "alert-circle"
        : tone === "success"
          ? "check-circle"
          : "info";
  return (
    <div className={cn("callout", tone !== "neutral" && `callout-${tone}`)}>
      <span className="callout-icon">
        <Icon name={icon ?? fallback} size={16} />
      </span>
      <div className="grow">
        {title ? <div className="callout-title">{title}</div> : null}
        {children}
      </div>
    </div>
  );
}

export function EmptyState({
  icon = "inbox",
  title,
  description,
  action,
}: {
  icon?: IconName;
  title: string;
  description?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <Icon name={icon} size={22} />
      </div>
      <div className="empty-title">{title}</div>
      {description ? <div className="empty-desc">{description}</div> : null}
      {action ? <div className="empty-action">{action}</div> : null}
    </div>
  );
}

export function Skeleton({
  className,
  style,
}: {
  className?: string;
  style?: CSSProperties;
}) {
  return <div className={cn("skeleton", className)} style={style} aria-hidden="true" />;
}

const AVATAR_GRADIENTS = [
  "linear-gradient(135deg,#6366f1,#8b5cf6)",
  "linear-gradient(135deg,#0ea5e9,#2563eb)",
  "linear-gradient(135deg,#10b981,#059669)",
  "linear-gradient(135deg,#f59e0b,#ea580c)",
  "linear-gradient(135deg,#ec4899,#db2777)",
  "linear-gradient(135deg,#14b8a6,#0891b2)",
  "linear-gradient(135deg,#8b5cf6,#d946ef)",
  "linear-gradient(135deg,#ef4444,#dc2626)",
];

function hashString(value: string): number {
  let hash = 0;
  for (let index = 0; index < value.length; index += 1) {
    hash = (hash * 31 + value.charCodeAt(index)) | 0;
  }
  return Math.abs(hash);
}

export function Avatar({
  name,
  size = "md",
  circle,
  className,
}: {
  name?: string | null;
  size?: "sm" | "md" | "lg";
  circle?: boolean;
  className?: string;
}) {
  const seed = name || "?";
  const gradient = AVATAR_GRADIENTS[hashString(seed) % AVATAR_GRADIENTS.length];
  return (
    <span
      className={cn(
        "avatar",
        size === "sm" && "avatar-sm",
        size === "lg" && "avatar-lg",
        circle && "avatar-circle",
        className,
      )}
      style={{ background: gradient }}
      title={name ?? undefined}
      aria-hidden="true"
    >
      {initialsOf(seed)}
    </span>
  );
}

/* --------------------------------------------------------------------------
   Toast + Confirm (UiProvider)
   -------------------------------------------------------------------------- */

type ToastTone = "success" | "error" | "info" | "warning";

interface ToastItem {
  id: number;
  title: string;
  description?: string;
  tone: ToastTone;
}

export interface ConfirmOptions {
  title: string;
  description?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
}

interface UiContextValue {
  pushToast: (options: {
    title: string;
    description?: string;
    tone?: ToastTone;
    duration?: number;
  }) => void;
  confirm: (options: ConfirmOptions) => Promise<boolean>;
}

const UiContext = createContext<UiContextValue | null>(null);

let toastSeq = 0;

export function UiProvider({ children }: PropsWithChildren) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [confirmState, setConfirmState] = useState<
    (ConfirmOptions & { resolve: (value: boolean) => void }) | null
  >(null);

  const dismiss = useCallback((id: number) => {
    setToasts((current) => current.filter((item) => item.id !== id));
  }, []);

  const pushToast = useCallback(
    (options: {
      title: string;
      description?: string;
      tone?: ToastTone;
      duration?: number;
    }) => {
      toastSeq += 1;
      const id = toastSeq;
      const tone = options.tone ?? "info";
      setToasts((current) => [
        ...current.slice(-3),
        { id, title: options.title, description: options.description, tone },
      ]);
      const duration = options.duration ?? (tone === "error" ? 6000 : 4200);
      window.setTimeout(() => dismiss(id), duration);
    },
    [dismiss],
  );

  const confirm = useCallback(
    (options: ConfirmOptions) =>
      new Promise<boolean>((resolve) => {
        setConfirmState({ ...options, resolve });
      }),
    [],
  );

  const settle = useCallback((value: boolean) => {
    setConfirmState((current) => {
      current?.resolve(value);
      return null;
    });
  }, []);

  useEffect(() => {
    if (!confirmState) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") settle(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [confirmState, settle]);

  const value = useMemo(() => ({ pushToast, confirm }), [pushToast, confirm]);

  return (
    <UiContext.Provider value={value}>
      {children}
      <div className="toast-viewport" aria-live="polite">
        {toasts.map((item) => (
          <div key={item.id} className={cn("toast", `toast-${item.tone}`)} role="status">
            <span className="toast-icon">
              <Icon
                name={
                  item.tone === "success"
                    ? "check-circle"
                    : item.tone === "error"
                      ? "alert-circle"
                      : item.tone === "warning"
                        ? "alert-triangle"
                        : "sparkles"
                }
                size={17}
              />
            </span>
            <div className="toast-body">
              <div className="toast-title">{item.title}</div>
              {item.description ? <div className="toast-desc">{item.description}</div> : null}
            </div>
            <button
              type="button"
              className="toast-close"
              onClick={() => dismiss(item.id)}
              aria-label="关闭通知"
            >
              <Icon name="x" size={14} />
            </button>
          </div>
        ))}
      </div>
      {confirmState ? (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label={confirmState.title}
          onClick={() => settle(false)}
        >
          <div className="modal-card" onClick={(event) => event.stopPropagation()}>
            <div
              className={cn(
                "modal-icon",
                confirmState.danger ? "modal-icon-danger" : "modal-icon-primary",
              )}
            >
              <Icon name={confirmState.danger ? "alert-triangle" : "help-circle"} size={20} />
            </div>
            <div className="modal-title">{confirmState.title}</div>
            {confirmState.description ? (
              <div className="modal-desc">{confirmState.description}</div>
            ) : null}
            <div className="modal-actions">
              <Button variant="secondary" onClick={() => settle(false)}>
                {confirmState.cancelLabel ?? "取消"}
              </Button>
              <Button
                variant={confirmState.danger ? "danger" : "primary"}
                onClick={() => settle(true)}
              >
                {confirmState.confirmLabel ?? "确认"}
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </UiContext.Provider>
  );
}

export function useToast() {
  const context = useContext(UiContext);
  const push = useCallback(
    (options: {
      title: string;
      description?: string;
      tone?: ToastTone;
      duration?: number;
    }) => {
      if (context) {
        context.pushToast(options);
      } else {
        console.info(`[toast:${options.tone ?? "info"}] ${options.title}`, options.description ?? "");
      }
    },
    [context],
  );

  const success = useCallback(
    (title: string, description?: string) => push({ title, description, tone: "success" }),
    [push],
  );
  const error = useCallback(
    (title: string, description?: string) => push({ title, description, tone: "error" }),
    [push],
  );
  const info = useCallback(
    (title: string, description?: string) => push({ title, description, tone: "info" }),
    [push],
  );
  const warning = useCallback(
    (title: string, description?: string) => push({ title, description, tone: "warning" }),
    [push],
  );

  return useMemo(
    () => ({ success, error, info, warning, show: push }),
    [success, error, info, warning, push],
  );
}

export function useConfirm() {
  const context = useContext(UiContext);
  return useCallback(
    (options: ConfirmOptions): Promise<boolean> => {
      if (context) return context.confirm(options);
      if (typeof window !== "undefined") {
        return Promise.resolve(window.confirm(`${options.title}\n\n${options.description ?? ""}`));
      }
      return Promise.resolve(false);
    },
    [context],
  );
}

/* --------------------------------------------------------------------------
   Theme toggle
   -------------------------------------------------------------------------- */

export function ThemeToggle() {
  const [theme, setTheme] = useState<"light" | "dark">("light");

  useEffect(() => {
    setTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
  }, []);

  function toggle() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    try {
      window.localStorage.setItem("harness_theme", next);
    } catch {
      // Ignore storage failures (private mode).
    }
  }

  return (
    <Button
      variant="ghost"
      className="btn-icon"
      onClick={toggle}
      aria-label="切换深浅色主题"
      title={theme === "dark" ? "切换到浅色模式" : "切换到深色模式"}
    >
      <Icon name={theme === "dark" ? "sun" : "moon"} size={16} />
    </Button>
  );
}

/* --------------------------------------------------------------------------
   i18n
   -------------------------------------------------------------------------- */

const dictionaries: Record<string, Record<string, string>> = {
  "zh-CN": {
    appName: "企业邮件智能体",
    adminAppName: "企业邮件智能体管理后台",
    login: "登录",
    logout: "退出登录",
    email: "邮箱",
    password: "密码",
    language: "语言",
    welcome: "欢迎使用企业内部邮件智能体",
    adminWelcome: "企业管理后台",
    devNotice: "多邮箱接入、统一收件箱、跨账号搜索、可溯源 AI 问答、安全发件与合规治理。",
    navHome: "工作台",
    navGroupWork: "工作",
    navGroupAutomation: "智能处理",
    navGroupSystem: "系统",
    navInbox: "统一收件箱",
    navAccounts: "邮箱账号",
    navSearch: "搜索与问答",
    navDrafts: "草稿与发件",
    navContacts: "联系人与分组",
    navRules: "自动规则",
    navTasks: "待办与日程",
    navModels: "模型设置",
    navTrash: "回收站",
    navUsage: "用量统计",
    navAnalytics: "评测看板",
    home: "首页",
    sync: "同步",
    syncing: "同步中...",
    unbind: "解绑",
    addMailbox: "添加邮箱",
    bindDemo: "绑定演示邮箱",
    emailAddress: "邮箱地址",
    displayName: "显示名称",
    providerProfile: "邮箱服务商",
    authCode: "授权码 / 应用密码",
    username: "用户名（可选）",
    verifyConnection: "绑定前验证连接",
    primary: "主要邮箱",
    defaultSend: "默认发件",
    setPrimary: "设为主要邮箱",
    setDefaultSend: "设为默认发件",
    status: "状态",
    lastSync: "上次同步",
    accounts: "邮箱账号",
    inbox: "统一收件箱",
    search: "搜索",
    searchTitle: "搜索与 AI 问答",
    question: "问题 / 搜索内容",
    askAI: "AI 问答",
    ask: "搜索邮件",
    scopePrimary: "主要邮箱",
    scopeSelected: "指定邮箱",
    scopeAll: "全部已绑定邮箱",
    searchResults: "搜索结果",
    aiAnswer: "AI 回答",
    citations: "引用来源",
    noResults: "没有找到匹配的邮件。",
    triage: "AI 分诊",
    triaging: "分析中...",
    summarize: "生成线程摘要",
    summarizing: "生成中...",
    summary: "线程摘要",
    messages: "邮件",
    attachments: "附件",
    backInbox: "返回收件箱",
    changePassword: "修改密码",
    currentPassword: "当前密码",
    newPassword: "新密码",
    mfaSetup: "绑定 TOTP MFA",
    mfaSecret: "密钥（仅显示一次）",
    otpauth: "验证器 URI",
    mfaCode: "6 位验证码",
    enableMfa: "启用 MFA",
    mfaRequired: "需要验证器动态验证码",
    unread: "仅未读",
    allAccounts: "全部邮箱",
    loadFailed: "加载失败",
    operationSuccess: "操作成功",
    noAccounts: "还没有绑定邮箱，请先前往“邮箱账号”添加。",
    digest: "每日摘要",
    generateDigest: "生成今日摘要",
    usageTitle: "本月用量",
    calls: "调用次数",
    inputTokens: "输入 Token",
    outputTokens: "输出 Token",
    totalTokens: "总 Token",
  },
  en: {
    appName: "Enterprise Email Agent",
    adminAppName: "Enterprise Email Agent Admin",
    login: "Sign in",
    logout: "Sign out",
    email: "Email",
    password: "Password",
    language: "Language",
    welcome: "Welcome to the internal email agent",
    adminWelcome: "Enterprise Admin Console",
    devNotice:
      "Multi-mailbox access, unified inbox, cross-account search, cited AI answers, safe sending and governance.",
    navHome: "Workspace",
    navGroupWork: "Work",
    navGroupAutomation: "Automation",
    navGroupSystem: "System",
    navInbox: "Unified Inbox",
    navAccounts: "Mailbox Accounts",
    navSearch: "Search & Ask",
    navDrafts: "Drafts & Outbox",
    navContacts: "Contacts & Groups",
    navRules: "Rules",
    navTasks: "Tasks & Calendar",
    navModels: "Model Settings",
    navTrash: "Trash",
    navUsage: "Usage",
    navAnalytics: "Analytics",
    home: "Home",
    sync: "Sync",
    syncing: "Syncing...",
    unbind: "Unbind",
    addMailbox: "Add mailbox",
    bindDemo: "Bind demo mailbox",
    emailAddress: "Email address",
    displayName: "Display name",
    providerProfile: "Provider profile",
    authCode: "Authorization code / app password",
    username: "Username (optional)",
    verifyConnection: "Verify connection before binding",
    primary: "Primary",
    defaultSend: "Default sender",
    setPrimary: "Set primary",
    setDefaultSend: "Set default sender",
    status: "Status",
    lastSync: "Last sync",
    accounts: "Mailbox Accounts",
    inbox: "Unified Inbox",
    search: "Search",
    searchTitle: "Search & AI Ask",
    question: "Question / search text",
    askAI: "Ask AI",
    ask: "Search emails",
    scopePrimary: "Primary mailbox",
    scopeSelected: "Selected mailboxes",
    scopeAll: "All bound mailboxes",
    searchResults: "Search results",
    aiAnswer: "AI answer",
    citations: "Citations",
    noResults: "No matching emails found.",
    triage: "AI triage",
    triaging: "Analyzing...",
    summarize: "Summarize thread",
    summarizing: "Summarizing...",
    summary: "Thread summary",
    messages: "Messages",
    attachments: "Attachments",
    backInbox: "Back to inbox",
    changePassword: "Change password",
    currentPassword: "Current password",
    newPassword: "New password",
    mfaSetup: "Bind TOTP MFA",
    mfaSecret: "Secret (shown once)",
    otpauth: "Authenticator URI",
    mfaCode: "6-digit code",
    enableMfa: "Enable MFA",
    mfaRequired: "Authenticator code required",
    unread: "Unread only",
    allAccounts: "All accounts",
    loadFailed: "Failed to load",
    operationSuccess: "Success",
    noAccounts: "No mailbox bound yet. Add one on the Mailbox Accounts page.",
    digest: "Daily digest",
    generateDigest: "Generate today's digest",
    usageTitle: "Monthly usage",
    calls: "Calls",
    inputTokens: "Input tokens",
    outputTokens: "Output tokens",
    totalTokens: "Total tokens",
  },
};

export function t(locale: string, key: string): string {
  const table = dictionaries[locale] ?? dictionaries["zh-CN"];
  return table[key] ?? key;
}

export const SUPPORTED_LOCALES = ["zh-CN", "en"] as const;
