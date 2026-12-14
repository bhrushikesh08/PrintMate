import React, { useEffect, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  FileText,
  Loader2,
  Printer,
  X,
} from "lucide-react";
import { api } from "../services/api";
import { AdminOrderCard, AdminPrinterIndicator } from "../types";
import { StatusBadge } from "./StatusBadge";

interface PrintPreviewModalProps {
  order: AdminOrderCard;
  printerStatus: AdminPrinterIndicator;
  onClose: () => void;
  onRequestPrint: (order: AdminOrderCard) => void;
}

export const PrintPreviewModal: React.FC<PrintPreviewModalProps> = ({
  order,
  printerStatus,
  onClose,
  onRequestPrint,
}) => {
  const [page, setPage] = useState(1);
  const [viewMode, setViewMode] = useState<"pages" | "pdf">("pages");
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [pdfUrl, setPdfUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let createdUrl: string | null = null;

    setLoading(true);
    setError(null);

    if (viewMode === "pages") {
      api
        .fetchAdminPreviewBlobUrl(order.id, page)
        .then((url) => {
          if (cancelled) {
            URL.revokeObjectURL(url);
            return;
          }
          createdUrl = url;
          setImageUrl((prev) => {
            if (prev) URL.revokeObjectURL(prev);
            return url;
          });
        })
        .catch((err) => {
          if (!cancelled) setError(err instanceof Error ? err.message : "Preview unavailable.");
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    } else {
      api
        .fetchAdminPdfBlobUrl(order.id)
        .then((url) => {
          if (cancelled) {
            URL.revokeObjectURL(url);
            return;
          }
          createdUrl = url;
          setPdfUrl((prev) => {
            if (prev) URL.revokeObjectURL(prev);
            return url;
          });
        })
        .catch((err) => {
          if (!cancelled) setError(err instanceof Error ? err.message : "PDF unavailable.");
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    }

    return () => {
      cancelled = true;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [order.id, page, viewMode]);

  const canPrint =
    order.status === "READY_FOR_APPROVAL" || order.status === "APPROVED";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/65 p-3 sm:p-6">
      <div className="flex h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        {/* Top Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-100 text-brand-700">
              <FileText className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h2 className="text-lg font-extrabold text-navy-900">
                  {order.original_filename}
                </h2>
                <StatusBadge status={order.status} />
              </div>
              <p className="text-xs text-slate-500">
                Order {order.order_code} &middot; Customer: {order.customer_name}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1 text-xs font-semibold">
              <button
                type="button"
                onClick={() => setViewMode("pages")}
                className={`rounded-lg px-3 py-1.5 ${
                  viewMode === "pages" ? "bg-white text-brand-700 shadow-sm" : "text-slate-600"
                }`}
              >
                Page View
              </button>
              <button
                type="button"
                onClick={() => setViewMode("pdf")}
                className={`rounded-lg px-3 py-1.5 ${
                  viewMode === "pdf" ? "bg-white text-brand-700 shadow-sm" : "text-slate-600"
                }`}
              >
                Full PDF Viewer
              </button>
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close Preview"
              className="rounded-xl border border-slate-200 p-2 text-slate-600 hover:bg-slate-100"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        {/* Main Content: Viewer + Print Preferences Summary */}
        <div className="grid flex-1 overflow-hidden lg:grid-cols-3">
          <div className="flex flex-col overflow-hidden bg-slate-100 lg:col-span-2">
            {viewMode === "pages" && (
              <div className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-2.5">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-semibold text-navy-900 hover:bg-slate-50 disabled:opacity-40"
                >
                  <ChevronLeft className="h-4 w-4" /> Previous
                </button>
                <span className="text-sm font-bold text-navy-900">
                  Page {page} of {order.page_count}
                </span>
                <button
                  type="button"
                  disabled={page >= order.page_count}
                  onClick={() => setPage((p) => Math.min(order.page_count, p + 1))}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-semibold text-navy-900 hover:bg-slate-50 disabled:opacity-40"
                >
                  Next <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            )}

            <div className="flex flex-1 items-center justify-center overflow-auto p-4">
              {loading ? (
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-600">
                  <Loader2 className="h-5 w-5 animate-spin text-brand-600" />
                  Loading document preview...
                </div>
              ) : error ? (
                <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                  {error}
                </div>
              ) : viewMode === "pages" && imageUrl ? (
                <img
                  src={imageUrl}
                  alt={`Page ${page} of ${order.original_filename}`}
                  className="max-h-full max-w-full rounded-lg border border-slate-300 bg-white shadow-md"
                />
              ) : viewMode === "pdf" && pdfUrl ? (
                <iframe
                  title="Embedded PDF Preview"
                  src={pdfUrl}
                  className="h-full w-full rounded-lg border border-slate-300 bg-white"
                />
              ) : null}
            </div>
          </div>

          {/* Right Summary & Giant Print Button */}
          <div className="flex flex-col justify-between border-t border-slate-200 bg-white p-6 lg:border-l lg:border-t-0">
            <div>
              <h3 className="text-base font-extrabold text-navy-900">Print Details</h3>
              <dl className="mt-4 space-y-3 text-sm">
                <div className="flex justify-between rounded-lg bg-slate-50 px-3 py-2">
                  <dt className="text-slate-600">Total Pages</dt>
                  <dd className="font-bold text-navy-900">{order.page_count}</dd>
                </div>
                <div className="flex justify-between rounded-lg bg-slate-50 px-3 py-2">
                  <dt className="text-slate-600">Pages to Print</dt>
                  <dd className="font-bold text-navy-900">
                    {order.page_selection_type === "ALL"
                      ? "All Pages"
                      : `Pages ${order.page_range}`}
                  </dd>
                </div>
                <div className="flex justify-between rounded-lg bg-slate-50 px-3 py-2">
                  <dt className="text-slate-600">Copies</dt>
                  <dd className="font-bold text-navy-900">{order.copies}</dd>
                </div>
                <div className="flex justify-between rounded-lg bg-slate-50 px-3 py-2">
                  <dt className="text-slate-600">Print Type</dt>
                  <dd className="font-bold text-navy-900">
                    {order.color_mode === "COLOR" ? "Colour" : "Black & White"}
                  </dd>
                </div>
                <div className="flex justify-between rounded-lg bg-slate-50 px-3 py-2">
                  <dt className="text-slate-600">Sides</dt>
                  <dd className="font-bold text-navy-900">
                    {order.sides === "DOUBLE" ? "Double-sided" : "Single-sided"}
                  </dd>
                </div>
                <div className="flex justify-between rounded-lg bg-slate-50 px-3 py-2">
                  <dt className="text-slate-600">Paper Size</dt>
                  <dd className="font-bold text-navy-900">{order.paper_size}</dd>
                </div>
                <div className="flex justify-between rounded-lg border border-blue-200 bg-brand-50 px-3 py-2.5">
                  <dt className="font-semibold text-brand-700">Estimated Paper Sheets</dt>
                  <dd className="text-base font-extrabold text-brand-700">
                    {order.estimated_sheets}
                  </dd>
                </div>
              </dl>

              {order.notes && (
                <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                  <strong>Customer Note:</strong> {order.notes}
                </div>
              )}

              <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                <strong>Printer Status:</strong> {printerStatus.label}
                {printerStatus.printer_name ? ` (${printerStatus.printer_name})` : ""}
              </div>
            </div>

            <div className="mt-6 space-y-3">
              {canPrint && (
                <button
                  type="button"
                  onClick={() => onRequestPrint(order)}
                  className="flex w-full items-center justify-center gap-2.5 rounded-2xl bg-brand-600 px-6 py-4 text-lg font-extrabold text-white shadow-md transition hover:bg-brand-700"
                >
                  <Printer className="h-6 w-6" />
                  PRINT NOW
                </button>
              )}
              <button
                type="button"
                onClick={onClose}
                className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-bold text-navy-900 hover:bg-slate-50"
              >
                Close Preview
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
