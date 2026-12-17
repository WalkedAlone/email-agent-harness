"""Provider profiles for domestic enterprise mailboxes.

Hosts and ports are configuration data (and can be overridden per account);
business logic never hardcodes provider hosts. Values should be re-verified
against each provider during real account integration.
"""

from __future__ import annotations

from typing import Any

IMAP_PROFILES: dict[str, dict[str, Any]] = {
    "alibaba": {
        "display_name": "阿里企业邮箱",
        "imap_host": "imap.qiye.aliyun.com",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtp.qiye.aliyun.com",
        "smtp_port": 465,
        "smtp_ssl": True,
        "auth_mode": "password",
        "encodings": ["utf-8", "gb18030", "gbk"],
    },
    "tencent": {
        "display_name": "腾讯企业邮",
        "imap_host": "imap.exmail.qq.com",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtp.exmail.qq.com",
        "smtp_port": 465,
        "smtp_ssl": True,
        "auth_mode": "password",
        "encodings": ["utf-8", "gb18030", "gbk"],
    },
    "netease": {
        "display_name": "网易企业邮",
        "imap_host": "imap.ym.163.com",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtp.ym.163.com",
        "smtp_port": 465,
        "smtp_ssl": True,
        "auth_mode": "password",
        "encodings": ["utf-8", "gb18030", "gbk"],
    },
    "feishu": {
        "display_name": "飞书邮箱",
        "imap_host": "imap.feishu.cn",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtp.feishu.cn",
        "smtp_port": 465,
        "smtp_ssl": True,
        "auth_mode": "password",
        "encodings": ["utf-8", "gb18030", "gbk"],
    },
    "gmail": {
        "display_name": "Gmail（应用专用密码）",
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 465,
        "smtp_ssl": True,
        "auth_mode": "password",
        "encodings": ["utf-8", "gb18030", "gbk"],
    },
    "qq_personal": {
        "display_name": "QQ 邮箱（个人）",
        "imap_host": "imap.qq.com",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtp.qq.com",
        "smtp_port": 465,
        "smtp_ssl": True,
        "auth_mode": "password",
        "encodings": ["utf-8", "gb18030", "gbk"],
    },
    "netease_163_personal": {
        "display_name": "网易 163 邮箱（个人）",
        "imap_host": "imap.163.com",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtp.163.com",
        "smtp_port": 465,
        "smtp_ssl": True,
        "auth_mode": "password",
        "encodings": ["utf-8", "gb18030", "gbk"],
    },
    "netease_126_personal": {
        "display_name": "网易 126 邮箱（个人）",
        "imap_host": "imap.126.com",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtp.126.com",
        "smtp_port": 465,
        "smtp_ssl": True,
        "auth_mode": "password",
        "encodings": ["utf-8", "gb18030", "gbk"],
    },
}

PROVIDER_META: dict[str, dict[str, Any]] = {
    "mock": {
        "display_name": "本地演示邮箱",
        "auth_type": "mock",
        "capabilities": {"sync": True, "send": False, "search": False},
    },
    "gmail": {
        "display_name": "Gmail",
        "auth_type": "oauth2",
        "capabilities": {"sync": True, "send": False, "search": True},
    },
    "imap": {
        "display_name": "IMAP / SMTP 邮箱（企业 / 私人）",
        "auth_type": "password",
        "capabilities": {"sync": True, "send": False, "search": False},
    },
}


def resolve_imap_config(profile_name: str | None, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    config: dict[str, Any] = {}
    if profile_name:
        key = profile_name.strip().lower()
        if key not in IMAP_PROFILES:
            raise ValueError(f"Unknown email provider profile: {profile_name!r}")
        config.update(IMAP_PROFILES[key])
        config["profile"] = key
    if overrides:
        for key, value in overrides.items():
            if value is not None:
                config[key] = value
    return config
