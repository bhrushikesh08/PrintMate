import React, { createContext, useContext, useState } from "react";
import { en, TranslationDict } from "./en";

export type Locale = "en" | "te";

/**
 * Telugu translation dictionary scaffold.
 * Keys fallback seamlessly to English until Telugu copy is enabled.
 */
const teOverrides: Partial<Record<keyof TranslationDict, Record<string, string>>> = {
  brand: {
    name: "PrintMate",
    tagline: "స్మార్ట్ ప్రింటింగ్. మరింత సులభం.",
  },
};

interface I18nContextValue {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: TranslationDict;
  tBrandTagline: string;
}

const I18nContext = createContext<I18nContextValue>({
  locale: "en",
  setLocale: () => {},
  t: en,
  tBrandTagline: en.brand.tagline,
});

export const I18nProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [locale, setLocale] = useState<Locale>("en");
  const tBrandTagline =
    locale === "te" && teOverrides.brand?.tagline ? teOverrides.brand.tagline : en.brand.tagline;

  return (
    <I18nContext.Provider value={{ locale, setLocale, t: en, tBrandTagline }}>
      {children}
    </I18nContext.Provider>
  );
};

export const useI18n = () => useContext(I18nContext);
