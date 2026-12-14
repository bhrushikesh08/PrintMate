import React, { useState } from "react";
import { Link } from "react-router-dom";
import { Menu, Search, ShieldCheck, X } from "lucide-react";
import { Logo } from "./Logo";
import { useI18n } from "../i18n/I18nContext";

export const Header: React.FC = () => {
  const [open, setOpen] = useState(false);
  const { t } = useI18n();

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5 sm:px-6">
        <Link to="/" aria-label="PrintMate Home">
          <Logo />
        </Link>

        <nav className="hidden items-center gap-6 text-sm font-medium text-slate-600 md:flex">
          <a href="/#upload" className="hover:text-brand-600">
            {t.nav.upload}
          </a>
          <a href="/#how-it-works" className="hover:text-brand-600">
            {t.nav.howItWorks}
          </a>
          <a href="/#services" className="hover:text-brand-600">
            {t.nav.services}
          </a>
          <Link
            to="/track"
            className="inline-flex items-center gap-1.5 text-navy-900 hover:text-brand-600"
          >
            <Search className="h-4 w-4" />
            {t.nav.trackOrder}
          </Link>
          <Link
            to="/admin"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 font-semibold text-navy-900 hover:bg-slate-100"
          >
            <ShieldCheck className="h-4 w-4 text-brand-600" />
            {t.nav.operatorPortal}
          </Link>
        </nav>

        <button
          type="button"
          className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 md:hidden"
          onClick={() => setOpen((v) => !v)}
          aria-label="Toggle Menu"
        >
          {open ? <X className="h-6 w-6" /> : <Menu className="h-6 w-6" />}
        </button>
      </div>

      {open && (
        <div className="border-t border-slate-200 bg-white px-4 py-4 md:hidden">
          <div className="flex flex-col gap-3 text-sm font-medium text-slate-700">
            <a href="/#upload" onClick={() => setOpen(false)}>
              {t.nav.upload}
            </a>
            <a href="/#how-it-works" onClick={() => setOpen(false)}>
              {t.nav.howItWorks}
            </a>
            <a href="/#services" onClick={() => setOpen(false)}>
              {t.nav.services}
            </a>
            <Link to="/track" onClick={() => setOpen(false)}>
              {t.nav.trackOrder}
            </Link>
            <Link
              to="/admin"
              onClick={() => setOpen(false)}
              className="inline-flex items-center gap-1.5 font-semibold text-brand-600"
            >
              <ShieldCheck className="h-4 w-4" />
              {t.nav.operatorPortal}
            </Link>
          </div>
        </div>
      )}
    </header>
  );
};
