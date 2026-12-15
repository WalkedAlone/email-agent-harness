import type { ButtonHTMLAttributes, PropsWithChildren } from "react";

export function Button({
  children,
  className,
  ...props
}: PropsWithChildren<ButtonHTMLAttributes<HTMLButtonElement>>) {
  return (
    <button className={`harness-button ${className ?? ""}`.trim()} {...props}>
      {children}
    </button>
  );
}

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
    devNotice: "P0 基础骨架已就绪，邮箱接入与只读 AI 将在 P1 提供。",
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
    devNotice: "P0 skeleton is ready. Mailbox connectors and read-only AI arrive in P1.",
  },
};

export function t(locale: string, key: string): string {
  const table = dictionaries[locale] ?? dictionaries["zh-CN"];
  return table[key] ?? key;
}

export const SUPPORTED_LOCALES = ["zh-CN", "en"] as const;
