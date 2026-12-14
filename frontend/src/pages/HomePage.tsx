import React from "react";
import {
  CheckCircle,
  Clock,
  FileCheck2,
  MapPin,
  Phone,
  Printer,
  Shield,
  Upload,
} from "lucide-react";
import { Header } from "../components/Header";
import { UploadOrderForm } from "../components/UploadOrderForm";
import { useI18n } from "../i18n/I18nContext";

export const HomePage: React.FC = () => {
  const { t } = useI18n();

  return (
    <div className="min-h-screen bg-slate-50">
      <Header />

      {/* Hero Section */}
      <section className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6 lg:py-20">
          <div className="mx-auto max-w-3xl text-center">
            <span className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-brand-50 px-3.5 py-1 text-xs font-semibold text-brand-700">
              <Printer className="h-3.5 w-3.5" />
              PrintMate &mdash; Smart Printing. Made Simple.
            </span>
            <h1 className="mt-5 text-3xl font-extrabold tracking-tight text-navy-900 sm:text-5xl">
              {t.hero.heading}
            </h1>
            <p className="mt-4 text-base text-slate-600 sm:text-lg">{t.hero.description}</p>
            <div className="mt-8 flex flex-wrap items-center justify-center gap-4">
              <a
                href="#upload"
                className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-6 py-3.5 text-base font-bold text-white shadow-sm transition hover:bg-brand-700"
              >
                <Upload className="h-5 w-5" />
                {t.hero.cta}
              </a>
              <a
                href="/track"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-6 py-3.5 text-base font-semibold text-navy-900 hover:bg-slate-50"
              >
                {t.hero.trackCta}
              </a>
            </div>
          </div>
        </div>
      </section>

      {/* Upload & Order Configuration */}
      <section id="upload" className="mx-auto max-w-5xl px-4 py-12 sm:px-6">
        <UploadOrderForm />
      </section>

      {/* How It Works */}
      <section id="how-it-works" className="border-y border-slate-200 bg-white py-14">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="text-center">
            <h2 className="text-2xl font-extrabold text-navy-900 sm:text-3xl">How It Works</h2>
            <p className="mt-2 text-sm text-slate-600">
              Three simple steps from your phone or laptop to clean printed pages.
            </p>
          </div>
          <div className="mt-10 grid gap-6 md:grid-cols-3">
            {[
              {
                icon: Upload,
                step: "1. Upload Your PDF",
                desc: "Drag and drop your PDF, preview pages, and choose Black & White or Colour, copies, and page range.",
              },
              {
                icon: FileCheck2,
                step: "2. Shop Verification",
                desc: "Your document arrives securely at our print desk where our operator checks your settings and approves printing.",
              },
              {
                icon: CheckCircle,
                step: "3. Pick Up Ready Prints",
                desc: "Track your live status online with your Order ID and collect your freshly printed pages without waiting.",
              },
            ].map((item) => (
              <div
                key={item.step}
                className="rounded-2xl border border-slate-200 bg-slate-50 p-6"
              >
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-600 text-white">
                  <item.icon className="h-5 w-5" />
                </div>
                <h3 className="mt-4 text-lg font-bold text-navy-900">{item.step}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Available Printing Services */}
      <section id="services" className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
        <div className="text-center">
          <h2 className="text-2xl font-extrabold text-navy-900 sm:text-3xl">
            Available Printing Services
          </h2>
          <p className="mt-2 text-sm text-slate-600">
            Clear A4 printing powered by our shop Epson printer.
          </p>
        </div>
        <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {[
            {
              title: "Black & White A4 Printing",
              desc: "Crisp text and study notes, assignment sheets, resumes, and office forms.",
            },
            {
              title: "Colour A4 Printing",
              desc: "Vibrant charts, certificates, project diagrams, and presentations (when supported).",
            },
            {
              title: "Custom Page Selection",
              desc: "Print only the exact pages you need (e.g. 1-5 or 8,12) to save paper and time.",
            },
          ].map((svc) => (
            <div
              key={svc.title}
              className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
            >
              <h3 className="text-base font-bold text-navy-900">{svc.title}</h3>
              <p className="mt-2 text-sm text-slate-600">{svc.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Contact & Footer */}
      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
          <div className="grid gap-8 sm:grid-cols-3">
            <div>
              <h4 className="text-base font-bold text-navy-900">PrintMate Home Print Desk</h4>
              <p className="mt-2 text-sm text-slate-600">
                Smart Printing. Made Simple. Fast local PDF printing with zero USB-drive hassle.
              </p>
            </div>
            <div className="space-y-2 text-sm text-slate-600">
              <div className="flex items-center gap-2 font-semibold text-navy-900">
                <Clock className="h-4 w-4 text-brand-600" />
                Shop Hours
              </div>
              <p>Monday &ndash; Saturday: 8:30 AM &ndash; 8:30 PM</p>
              <p>Sunday: 10:00 AM &ndash; 2:00 PM</p>
            </div>
            <div className="space-y-2 text-sm text-slate-600">
              <div className="flex items-center gap-2 font-semibold text-navy-900">
                <MapPin className="h-4 w-4 text-brand-600" />
                Contact Us
              </div>
              <p className="flex items-center gap-1.5">
                <Phone className="h-4 w-4 text-slate-400" /> Ask at the shop counter for pickup
              </p>
              <p className="flex items-center gap-1.5 text-xs text-slate-500">
                <Shield className="h-3.5 w-3.5 text-emerald-600" /> Documents stay private and are never shared publicly.
              </p>
            </div>
          </div>
          <div className="mt-8 border-t border-slate-100 pt-6 text-center text-xs text-slate-500">
            &copy; {new Date().getFullYear()} PrintMate &mdash; Intelligent Printing Automation System.
          </div>
        </div>
      </footer>
    </div>
  );
};
