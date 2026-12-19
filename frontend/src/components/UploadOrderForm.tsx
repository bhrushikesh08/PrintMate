import React, { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  Copy,
  Eye,
  FileText,
  Info,
  Loader2,
  Minus,
  Plus,
  Printer,
  RefreshCw,
  UploadCloud,
} from "lucide-react";
import { api } from "../services/api";
import {
  ColorMode,
  DocumentInspectResult,
  OrderCreateResponse,
  PageSelectionType,
  PrintSides,
  PublicPrinterCapabilities,
} from "../types";
import { useI18n } from "../i18n/I18nContext";
import { newId } from "../lib/uuid";

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function estimateSelectedPages(
  selectionType: PageSelectionType,
  pageRange: string,
  totalPages: number
): { count: number; error: string | null } {
  if (selectionType === "ALL") return { count: totalPages, error: null };
  if (!pageRange.trim()) {
    return { count: 0, error: "Enter page numbers like 1-3 or 1,4,5" };
  }
  const set = new Set<number>();
  for (const partRaw of pageRange.split(",")) {
    const part = partRaw.trim();
    if (!part) continue;
    if (part.includes("-")) {
      const [a, b, ...rest] = part.split("-");
      if (rest.length > 0 || !/^\d+$/.test(a) || !/^\d+$/.test(b)) {
        return { count: 0, error: `Invalid range "${part}". Example: 1-3,5` };
      }
      const start = Number(a);
      const end = Number(b);
      if (start < 1 || end > totalPages || start > end) {
        return {
          count: 0,
          error: `Range "${part}" must be within 1-${totalPages}`,
        };
      }
      for (let p = start; p <= end; p++) set.add(p);
    } else {
      if (!/^\d+$/.test(part)) {
        return { count: 0, error: `Invalid page "${part}"` };
      }
      const p = Number(part);
      if (p < 1 || p > totalPages) {
        return { count: 0, error: `Page ${p} is outside 1-${totalPages}` };
      }
      set.add(p);
    }
  }
  if (set.size === 0) return { count: 0, error: "Select at least one page" };
  return { count: set.size, error: null };
}

export const UploadOrderForm: React.FC = () => {
  const { t } = useI18n();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const tokenCodeRef = useRef<HTMLElement | null>(null);

  const [capabilities, setCapabilities] = useState<PublicPrinterCapabilities | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [localPreviewUrl, setLocalPreviewUrl] = useState<string | null>(null);
  const [showPreviewModal, setShowPreviewModal] = useState(false);
  const [inspectResult, setInspectResult] = useState<DocumentInspectResult | null>(null);
  const [inspecting, setInspecting] = useState(false);
  const [dragOver, setDragOver] = useState(false);

  const [customerName, setCustomerName] = useState("");
  const [customerPhone, setCustomerPhone] = useState("");
  const [notes, setNotes] = useState("");

  const [colorMode, setColorMode] = useState<ColorMode>("BW");
  const [copies, setCopies] = useState(1);
  const [paperSize, setPaperSize] = useState("A4");
  const [sides, setSides] = useState<PrintSides>("SINGLE");
  const [pageSelection, setPageSelection] = useState<PageSelectionType>("ALL");
  const [pageRange, setPageRange] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [orderResult, setOrderResult] = useState<OrderCreateResponse | null>(null);
  const [copiedToken, setCopiedToken] = useState(false);
  const [copyFallbackHint, setCopyFallbackHint] = useState(false);
  const [idempotencyKey, setIdempotencyKey] = useState(() => newId());

  useEffect(() => {
    api
      .getPrinterCapabilities()
      .then((caps) => {
        setCapabilities(caps);
        if (!caps.supports_color) setColorMode("BW");
        if (!caps.supports_duplex) setSides("SINGLE");
        if (caps.supported_paper_sizes.length > 0) {
          setPaperSize(caps.supported_paper_sizes[0]);
        }
      })
      .catch(() => {
        // Safe baseline if backend isn't reachable yet
      });
  }, []);

  useEffect(() => {
    return () => {
      if (localPreviewUrl) URL.revokeObjectURL(localPreviewUrl);
    };
  }, [localPreviewUrl]);

  const maxUploadMb = capabilities?.max_upload_size_mb ?? 25;
  const maxCopies = capabilities?.max_copies ?? 50;

  const selectTrackingTokenFallback = () => {
    setCopiedToken(false);
    setCopyFallbackHint(true);
    if (tokenCodeRef.current && typeof window.getSelection === "function") {
      const selection = window.getSelection();
      if (selection) {
        const range = document.createRange();
        range.selectNodeContents(tokenCodeRef.current);
        selection.removeAllRanges();
        selection.addRange(range);
      }
    }
  };

  const handleCopyToken = () => {
    if (!orderResult) return;
    if (navigator.clipboard?.writeText) {
      void navigator.clipboard
        .writeText(orderResult.tracking_token)
        .then(() => {
          setCopyFallbackHint(false);
          setCopiedToken(true);
          setTimeout(() => setCopiedToken(false), 2000);
        })
        .catch(() => {
          selectTrackingTokenFallback();
        });
      return;
    }
    selectTrackingTokenFallback();
  };

  const handleFileChosen = async (file: File) => {
    setErrorMsg(null);
    setOrderResult(null);
    setCopiedToken(false);
    setCopyFallbackHint(false);

    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setErrorMsg("Only PDF files are supported. Please select a .pdf document.");
      return;
    }
    if (file.size > maxUploadMb * 1024 * 1024) {
      setErrorMsg(`File is too large. Maximum allowed size is ${maxUploadMb} MB.`);
      return;
    }

    setSelectedFile(file);
    if (localPreviewUrl) URL.revokeObjectURL(localPreviewUrl);
    setLocalPreviewUrl(URL.createObjectURL(file));
    setInspectResult(null);
    setInspecting(true);
    setIdempotencyKey(newId());

    try {
      const inspected = await api.inspectPdf(file);
      setInspectResult(inspected);
    } catch (err) {
      setSelectedFile(null);
      setInspectResult(null);
      setErrorMsg(err instanceof Error ? err.message : "Could not validate the selected PDF.");
    } finally {
      setInspecting(false);
    }
  };

  const handleRemoveFile = () => {
    if (localPreviewUrl) URL.revokeObjectURL(localPreviewUrl);
    setLocalPreviewUrl(null);
    setSelectedFile(null);
    setInspectResult(null);
    setErrorMsg(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const pageCalc = useMemo(() => {
    const total = inspectResult?.page_count ?? 0;
    if (!total) return { count: 0, error: null };
    return estimateSelectedPages(pageSelection, pageRange, total);
  }, [inspectResult, pageSelection, pageRange]);

  const estimatedSheets = useMemo(() => {
    if (!pageCalc.count) return 0;
    const perCopy = sides === "DOUBLE" ? Math.ceil(pageCalc.count / 2) : pageCalc.count;
    return perCopy * copies;
  }, [pageCalc.count, sides, copies]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    if (!selectedFile || !inspectResult) {
      setErrorMsg("Please upload a valid PDF document first.");
      return;
    }
    if (pageSelection === "CUSTOM" && pageCalc.error) {
      setErrorMsg(pageCalc.error);
      return;
    }

    const form = new FormData();
    form.append("file", selectedFile);
    form.append("customer_name", customerName.trim() || "Walk-in Customer");
    if (customerPhone.trim()) form.append("customer_phone", customerPhone.trim());
    if (notes.trim()) form.append("notes", notes.trim());
    form.append("color_mode", colorMode);
    form.append("copies", String(copies));
    form.append("paper_size", paperSize);
    form.append("sides", sides);
    form.append("page_selection_type", pageSelection);
    if (pageSelection === "CUSTOM") form.append("page_range", pageRange.trim());

    setSubmitting(true);
    try {
      const created = await api.submitOrder(form, idempotencyKey);
      setOrderResult(created);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to submit print order.");
    } finally {
      setSubmitting(false);
    }
  };

  if (orderResult) {
    const trackPath = `/track/${orderResult.order_code}?token=${encodeURIComponent(
      orderResult.tracking_token
    )}`;
    return (
      <div className="rounded-2xl border border-emerald-200 bg-white p-6 shadow-sm sm:p-8">
        <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-emerald-700">
            <CheckCircle2 className="h-7 w-7" />
          </div>
          <div>
            <h3 className="text-xl font-bold text-navy-900">Order Received!</h3>
            <p className="mt-1 text-sm text-slate-600">{orderResult.message}</p>
          </div>
        </div>

        <div className="mt-6 grid gap-4 rounded-xl border border-slate-200 bg-slate-50 p-5 sm:grid-cols-2">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Order ID
            </div>
            <div className="mt-1 text-2xl font-extrabold tracking-tight text-navy-900">
              {orderResult.order_code}
            </div>
          </div>
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Document &amp; Settings
            </div>
            <div className="mt-1 text-sm font-medium text-navy-900">
              {orderResult.original_filename} ({orderResult.page_count} pages)
            </div>
            <div className="text-xs text-slate-600">
              {orderResult.print_settings.copies} copy &middot;{" "}
              {orderResult.print_settings.color_mode === "COLOR" ? "Colour" : "Black & White"}{" "}
              &middot;{" "}
              {orderResult.print_settings.sides === "DOUBLE" ? "Double-sided" : "Single-sided"}{" "}
              &middot; {orderResult.print_settings.estimated_sheets} sheet(s)
            </div>
          </div>
        </div>

        <div className="mt-5 rounded-xl border border-blue-200 bg-brand-50 p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-brand-700">
            Private Tracking Token (Save this to check status)
          </div>
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
            <code
              ref={tokenCodeRef}
              className="break-all rounded bg-white px-2.5 py-1 text-xs font-semibold text-navy-900"
            >
              {orderResult.tracking_token}
            </code>
            <button
              type="button"
              onClick={handleCopyToken}
              className="inline-flex items-center gap-1.5 rounded-lg border border-blue-300 bg-white px-3 py-1.5 text-xs font-semibold text-brand-700 hover:bg-blue-50"
            >
              <Copy className="h-3.5 w-3.5" />
              {copiedToken ? "Copied" : "Copy Token"}
            </button>
          </div>
          {copyFallbackHint && (
            <p className="mt-2 text-xs font-medium text-brand-700">
              Press and hold to copy
            </p>
          )}
        </div>

        <div className="mt-6 flex flex-wrap gap-3">
          <Link
            to={trackPath}
            className="inline-flex items-center justify-center rounded-xl bg-brand-600 px-5 py-3 text-sm font-semibold text-white shadow-sm hover:bg-brand-700"
          >
            Track Order Status
          </Link>
          <button
            type="button"
            onClick={() => {
              handleRemoveFile();
              setOrderResult(null);
              setCustomerName("");
              setCustomerPhone("");
              setNotes("");
              setCopies(1);
              setPageSelection("ALL");
              setPageRange("");
            }}
            className="inline-flex items-center justify-center rounded-xl border border-slate-300 bg-white px-5 py-3 text-sm font-semibold text-navy-900 hover:bg-slate-50"
          >
            Print Another Document
          </button>
        </div>
      </div>
    );
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <h2 className="text-xl font-bold text-navy-900">{t.upload.title}</h2>
          <p className="mt-0.5 text-sm text-slate-500">
            PDF documents only &middot; Up to {maxUploadMb} MB
          </p>
        </div>
        {capabilities && (
          <div
            className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold ${
              capabilities.printer_connected
                ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                : "border-amber-200 bg-amber-50 text-amber-800"
            }`}
          >
            <Printer className="h-3.5 w-3.5" />
            {capabilities.printer_connected
              ? `Printer Ready (${capabilities.printer_name})`
              : capabilities.status_message}
          </div>
        )}
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="mt-5 flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"
        >
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* 1. PDF Upload Area */}
      <div className="mt-6">
        {!selectedFile ? (
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              const f = e.dataTransfer.files?.[0];
              if (f) void handleFileChosen(f);
            }}
            onClick={() => fileInputRef.current?.click()}
            className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-10 text-center transition ${
              dragOver
                ? "border-brand-500 bg-brand-50"
                : "border-slate-300 bg-slate-50 hover:border-brand-500 hover:bg-brand-50/40"
            }`}
          >
            <div className="flex h-14 w-14 items-center justify-center rounded-full bg-brand-100 text-brand-600">
              <UploadCloud className="h-7 w-7" />
            </div>
            <p className="mt-4 text-base font-semibold text-navy-900">{t.upload.dropTitle}</p>
            <p className="mt-1 text-sm text-slate-500">{t.upload.dropSubtitle}</p>
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,application/pdf"
              aria-label="Upload PDF file"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void handleFileChosen(f);
              }}
            />
          </div>
        ) : (
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-3.5">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-600 text-white">
                  <FileText className="h-5 w-5" />
                </div>
                <div>
                  <div className="font-semibold text-navy-900">{selectedFile.name}</div>
                  <div className="text-xs text-slate-600">
                    {formatFileSize(selectedFile.size)} &middot;{" "}
                    {inspecting ? (
                      <span className="inline-flex items-center gap-1 text-brand-600">
                        <Loader2 className="h-3 w-3 animate-spin" /> Checking PDF pages...
                      </span>
                    ) : inspectResult ? (
                      <span className="font-semibold text-emerald-700">
                        {inspectResult.page_count} page(s) verified
                      </span>
                    ) : null}
                  </div>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {localPreviewUrl && (
                  <button
                    type="button"
                    onClick={() => setShowPreviewModal(true)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-navy-900 hover:bg-slate-100"
                  >
                    <Eye className="h-4 w-4 text-brand-600" />
                    Preview PDF
                  </button>
                )}
                <button
                  type="button"
                  onClick={handleRemoveFile}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  {t.upload.removeReplace}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* 2. Printing Preferences */}
      <div className="mt-8 grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <h3 className="text-base font-bold text-navy-900">{t.upload.preferencesTitle}</h3>

          {/* Printing Type & Sides */}
          <div className="grid gap-5 sm:grid-cols-2">
            <div>
              <label className="block text-sm font-semibold text-navy-900">
                {t.upload.colorLabel}
              </label>
              <div className="mt-2 grid grid-cols-2 gap-2.5">
                <button
                  type="button"
                  onClick={() => setColorMode("BW")}
                  className={`rounded-xl border px-3 py-2.5 text-sm font-semibold transition ${
                    colorMode === "BW"
                      ? "border-brand-600 bg-brand-50 text-brand-700"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  {t.upload.bwOption}
                </button>
                <button
                  type="button"
                  disabled={capabilities ? !capabilities.supports_color : false}
                  onClick={() => setColorMode("COLOR")}
                  className={`rounded-xl border px-3 py-2.5 text-sm font-semibold transition ${
                    capabilities && !capabilities.supports_color
                      ? "cursor-not-allowed border-slate-200 bg-slate-100 text-slate-400"
                      : colorMode === "COLOR"
                      ? "border-brand-600 bg-brand-50 text-brand-700"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  {t.upload.colorOption}
                </button>
              </div>
              {capabilities && !capabilities.supports_color && (
                <p className="mt-1.5 flex items-center gap-1 text-xs text-slate-500">
                  <Info className="h-3.5 w-3.5" /> Colour not reported by connected printer.
                </p>
              )}
            </div>

            <div>
              <label className="block text-sm font-semibold text-navy-900">
                {t.upload.sidesLabel}
              </label>
              <div className="mt-2 grid grid-cols-2 gap-2.5">
                <button
                  type="button"
                  onClick={() => setSides("SINGLE")}
                  className={`rounded-xl border px-3 py-2.5 text-sm font-semibold transition ${
                    sides === "SINGLE"
                      ? "border-brand-600 bg-brand-50 text-brand-700"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  {t.upload.singleSided}
                </button>
                {capabilities?.supports_duplex ? (
                  <button
                    type="button"
                    onClick={() => setSides("DOUBLE")}
                    className={`rounded-xl border px-3 py-2.5 text-sm font-semibold transition ${
                      sides === "DOUBLE"
                        ? "border-brand-600 bg-brand-50 text-brand-700"
                        : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    {t.upload.doubleSided}
                  </button>
                ) : (
                  <div
                    className="flex items-center justify-center rounded-xl border border-slate-200 bg-slate-100 px-3 py-2.5 text-xs font-medium text-slate-400"
                    title="Double-sided printing is only shown when supported by the connected Epson printer"
                  >
                    No Duplex
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Copies & Paper Size */}
          <div className="grid gap-5 sm:grid-cols-2">
            <div>
              <label htmlFor="copies-input" className="block text-sm font-semibold text-navy-900">
                {t.upload.copiesLabel}
              </label>
              <div className="mt-2 inline-flex items-center rounded-xl border border-slate-200 bg-white">
                <button
                  type="button"
                  aria-label="Decrease copies"
                  onClick={() => setCopies((c) => Math.max(1, c - 1))}
                  className="px-3.5 py-2.5 text-slate-600 hover:bg-slate-50"
                >
                  <Minus className="h-4 w-4" />
                </button>
                <input
                  id="copies-input"
                  type="number"
                  min={1}
                  max={maxCopies}
                  value={copies}
                  onChange={(e) => {
                    const val = parseInt(e.target.value, 10);
                    if (!Number.isNaN(val)) {
                      setCopies(Math.max(1, Math.min(maxCopies, val)));
                    }
                  }}
                  className="w-16 border-x border-slate-200 py-2 text-center text-sm font-bold text-navy-900 focus:outline-none"
                />
                <button
                  type="button"
                  aria-label="Increase copies"
                  onClick={() => setCopies((c) => Math.min(maxCopies, c + 1))}
                  className="px-3.5 py-2.5 text-slate-600 hover:bg-slate-50"
                >
                  <Plus className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div>
              <label htmlFor="paper-size" className="block text-sm font-semibold text-navy-900">
                {t.upload.paperLabel}
              </label>
              <select
                id="paper-size"
                value={paperSize}
                onChange={(e) => setPaperSize(e.target.value)}
                className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm font-semibold text-navy-900 focus:border-brand-500 focus:outline-none"
              >
                {(capabilities?.supported_paper_sizes ?? ["A4"]).map((sz) => (
                  <option key={sz} value={sz}>
                    {sz}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Page Selection */}
          <div>
            <label className="block text-sm font-semibold text-navy-900">
              {t.upload.pagesLabel}
            </label>
            <div className="mt-2 flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => setPageSelection("ALL")}
                className={`rounded-xl border px-4 py-2 text-sm font-semibold ${
                  pageSelection === "ALL"
                    ? "border-brand-600 bg-brand-50 text-brand-700"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                {t.upload.allPages}
              </button>
              <button
                type="button"
                onClick={() => setPageSelection("CUSTOM")}
                className={`rounded-xl border px-4 py-2 text-sm font-semibold ${
                  pageSelection === "CUSTOM"
                    ? "border-brand-600 bg-brand-50 text-brand-700"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                {t.upload.customPages}
              </button>
            </div>
            {pageSelection === "CUSTOM" && (
              <div className="mt-3">
                <input
                  type="text"
                  placeholder="e.g. 1-3, 5"
                  value={pageRange}
                  onChange={(e) => setPageRange(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-navy-900 focus:border-brand-500 focus:outline-none sm:max-w-xs"
                />
                {pageCalc.error && (
                  <p className="mt-1 text-xs font-medium text-rose-600">{pageCalc.error}</p>
                )}
              </div>
            )}
          </div>

          {/* Customer Contact */}
          <div className="grid gap-4 border-t border-slate-100 pt-5 sm:grid-cols-2">
            <div>
              <label htmlFor="customer-name" className="block text-sm font-semibold text-navy-900">
                Your Name
              </label>
              <input
                id="customer-name"
                type="text"
                placeholder="e.g. Karthik Reddy"
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm text-navy-900 focus:border-brand-500 focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="customer-phone" className="block text-sm font-semibold text-navy-900">
                Phone Number (Optional)
              </label>
              <input
                id="customer-phone"
                type="tel"
                placeholder="For pickup updates"
                value={customerPhone}
                onChange={(e) => setCustomerPhone(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm text-navy-900 focus:border-brand-500 focus:outline-none"
              />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="order-notes" className="block text-sm font-semibold text-navy-900">
                Special Instructions (Optional)
              </label>
              <input
                id="order-notes"
                type="text"
                placeholder="e.g. Staple top-left corner"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm text-navy-900 focus:border-brand-500 focus:outline-none"
              />
            </div>
          </div>
        </div>

        {/* 3. Order Summary Card */}
        <div className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-slate-50 p-5">
          <div>
            <h3 className="text-base font-bold text-navy-900">{t.upload.summaryTitle}</h3>
            <dl className="mt-4 space-y-2.5 text-sm">
              <div className="flex justify-between">
                <dt className="text-slate-500">Document</dt>
                <dd className="max-w-[170px] truncate font-medium text-navy-900">
                  {selectedFile ? selectedFile.name : "Not selected"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">PDF Pages</dt>
                <dd className="font-semibold text-navy-900">
                  {inspectResult ? inspectResult.page_count : "—"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Printing Type</dt>
                <dd className="font-semibold text-navy-900">
                  {colorMode === "COLOR" ? "Colour" : "Black & White"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Sides</dt>
                <dd className="font-semibold text-navy-900">
                  {sides === "DOUBLE" ? "Double-sided" : "Single-sided"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Paper Size</dt>
                <dd className="font-semibold text-navy-900">{paperSize}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Copies</dt>
                <dd className="font-semibold text-navy-900">{copies}</dd>
              </div>
              <div className="flex justify-between border-t border-slate-200 pt-2.5">
                <dt className="font-semibold text-navy-900">Estimated Sheets</dt>
                <dd className="text-base font-extrabold text-brand-600">
                  {estimatedSheets || "—"}
                </dd>
              </div>
            </dl>
          </div>

          <button
            type="submit"
            disabled={!selectedFile || !inspectResult || inspecting || submitting}
            className="mt-6 flex w-full items-center justify-center gap-2 rounded-xl bg-brand-600 px-5 py-3.5 text-sm font-bold text-white shadow-sm transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Uploading Securely...
              </>
            ) : (
              t.upload.submitButton
            )}
          </button>
        </div>
      </div>

      {/* PDF Local Preview Modal */}
      {showPreviewModal && localPreviewUrl && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <div className="flex h-[85vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <div className="font-bold text-navy-900">Document Preview — {selectedFile?.name}</div>
              <button
                type="button"
                onClick={() => setShowPreviewModal(false)}
                className="rounded-lg bg-slate-100 px-3 py-1.5 text-sm font-semibold text-navy-900 hover:bg-slate-200"
              >
                Close
              </button>
            </div>
            <iframe
              title="Selected PDF Preview"
              src={localPreviewUrl}
              className="h-full w-full flex-1 bg-slate-100"
            />
          </div>
        </div>
      )}
    </form>
  );
};
