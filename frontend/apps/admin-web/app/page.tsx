"use client";

import { Button, t } from "@harness/ui";
import { useState } from "react";

export default function AdminHomePage() {
  const [checked, setChecked] = useState(false);

  return (
    <main>
      <div className="harness-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h1>{t("zh-CN", "adminAppName")}</h1>
          <Button className="secondary" onClick={() => setChecked(true)}>
            检查连接
          </Button>
        </div>
        <p>{t("zh-CN", "adminWelcome")}</p>
        <p style={{ opacity: 0.7 }}>{t("zh-CN", "devNotice")}</p>
        {checked ? (
          <p>
            管理后台登录、用户邀请、模型策略与审计页面将在后续迭代中逐步接入。 API 文档：
            <a href="http://localhost:8000/docs" target="_blank" rel="noreferrer">
              /docs
            </a>
          </p>
        ) : null}
      </div>
    </main>
  );
}
