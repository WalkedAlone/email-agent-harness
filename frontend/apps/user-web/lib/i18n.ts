"use client";

import { SUPPORTED_LOCALES, t as translate } from "@harness/ui";
import { useEffect, useState } from "react";

import { readLocale, saveLocale } from "./session";

export function useI18n() {
  const [locale, setLocaleState] = useState<string>("zh-CN");

  useEffect(() => {
    setLocaleState(readLocale());
  }, []);

  const setLocale = (next: string) => {
    setLocaleState(next);
    saveLocale(next);
  };

  const toggleLocale = () => {
    const index = SUPPORTED_LOCALES.indexOf(locale as (typeof SUPPORTED_LOCALES)[number]);
    setLocale(SUPPORTED_LOCALES[(index + 1) % SUPPORTED_LOCALES.length] ?? "zh-CN");
  };

  const t = (key: string) => translate(locale, key);
  return { locale, setLocale, toggleLocale, t };
}
