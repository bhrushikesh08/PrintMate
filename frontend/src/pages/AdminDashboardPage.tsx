import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Eye,
  FileText,
  History,
  Inbox,
  LogOut,
  Printer,
  RefreshCw,
  Search,
  WifiOff,
  XCircle,
} from "lucide-react";
import { Logo } from "../components/Logo";
import { PrintPreviewModal } from "../components/PrintPreviewModal";
import { StatusBadge } from "../components/StatusBadge";
import { useI18n } from "../i18n/I18nContext";
import { api, getStoredAuth } from "../services/api";
import { AdminDashboardData, AdminOrderCard, AdminPrinterIndicator } from "../types";

const PRINTER_BANNER_STYLE: Record<
  AdminPrinterIndicator["indicator"],
  { bg: string; icon: React.ComponentType<{ className?: string }> }
> = {
  PRINTER_CONNECTED: {
    bg: "border-emerald-200 bg-emerald-50 text-emerald-900",
    icon: CheckCircle2,
  },
  PRINTER_OFFLINE: {
    bg: "border-amber-300 bg-amber-50 text-amber-900",
    icon: AlertTriangle,
  },
  PRINTER_ERROR: {
    bg: "border-red-300 bg-red-50 text-red-900",
    icon: XCircle,
  },
  AGENT_DISCONNECTED: {
    bg: "border-slate-300 bg-slate-100 text-slate-900",
    icon: WifiOff,
  },
};

export const AdminDashboardPage: React.FC = () => {
  const navigate = useNavigate();
  const { t } = useI18n();

  const [tab, setTab] = useState<"active" | "completed">("active");
  const [dashboard, setDashboard] = useState<AdminDashboardData | null>(null);
  const [completedOrders, setCompletedOrders] = useState<AdminOrderCard[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionBusyId, setActionBusyId] = useState<string | null>(null);

  const [previewOrder, setPreviewOrder] = useState<AdminOrderCard | null>(null);
  const [confirmPrintOrder, setConfirmPrintOrder] = useState<AdminOrderCard | null>(null);
  const [confirmRetryOrder, setConfirmRetryOrder] = useState<AdminOrderCard | null>(null);
  const [confirmCompleteOrder, setConfirmCompleteOrder] = useState<AdminOrderCard | null>(null);
  const [rejectOrderTarget, setRejectOrderTarget] = useState<AdminOrderCard | null>(null);
  const [rejectReason, setRejectReason] = useState("Document unclear or invalid print request");

  const loadData = useCallback(async () => {
    if (!getStoredAuth()) {
      const restored = await api.restoreSession();
      if (!restored) {
        navigate("/admin/login");
        return;
      }
    }
    try {
      const data = await api.getAdminDashboard();
      setDashboard(data);
      if (tab === "completed") {
        const history = await api.getAdminOrders({
          scope: "completed",
          status: statusFilter || undefined,
          search: searchQuery || undefined,
        });
        setCompletedOrders(history);
      }
      setError(null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load dashboard.";
      if (msg.toLowerCase().includes("not authenticated") || msg.includes("401")) {
        await api.logoutAdmin();
        navigate("/admin/login");
        return;
      }
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, [navigate, tab, searchQuery, statusFilter]);

  useEffect(() => {
    void loadData();
    const timer = setInterval(() => {
      void loadData();
    }, 6000);
    return () => clearInterval(timer);
  }, [loadData]);

  const handleApproveOnly = async (order: AdminOrderCard) => {
    setActionBusyId(order.id);
    try {
      await api.approveOrder(order.id, { start_print: false, confirmed: false });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not approve order.");
    } finally {
      setActionBusyId(null);
    }
  };

  const handleConfirmPrintNow = async () => {
    if (!confirmPrintOrder) return;
    setActionBusyId(confirmPrintOrder.id);
    try {
      await api.approveOrder(confirmPrintOrder.id, {
        start_print: true,
        confirmed: true,
      });
      setConfirmPrintOrder(null);
      setPreviewOrder(null);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start printing.");
    } finally {
      setActionBusyId(null);
    }
  };

  const handleConfirmReject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rejectOrderTarget) return;
    setActionBusyId(rejectOrderTarget.id);
    try {
      await api.rejectOrder(rejectOrderTarget.id, rejectReason);
      setRejectOrderTarget(null);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reject order.");
    } finally {
      setActionBusyId(null);
    }
  };

  const handleConfirmRetry = async () => {
    if (!confirmRetryOrder) return;
    setActionBusyId(confirmRetryOrder.id);
    try {
      await api.retryOrder(confirmRetryOrder.id, true);
      setConfirmRetryOrder(null);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not retry order.");
    } finally {
      setActionBusyId(null);
    }
  };

  const handleConfirmComplete = async () => {
    if (!confirmCompleteOrder) return;
    setActionBusyId(confirmCompleteOrder.id);
    try {
      await api.completeOrder(confirmCompleteOrder.id, {});
      setConfirmCompleteOrder(null);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not mark order as completed.");
    } finally {
      setActionBusyId(null);
    }
  };

  const printer = dashboard?.printer_status;
  const printerStyle = printer
    ? PRINTER_BANNER_STYLE[printer.indicator]
    : PRINTER_BANNER_STYLE.AGENT_DISCONNECTED;
  const PrinterIcon = printerStyle.icon;

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Simple Top Bar */}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-4">
            <Link to="/">
              <Logo />
            </Link>
            <div className="hidden border-l border-slate-200 pl-4 sm:block">
              <h1 className="text-base font-extrabold text-navy-900">{t.admin.title}</h1>
              <p className="text-xs text-slate-500">{t.admin.subtitle}</p>
            </div>
          </div>
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => void loadData()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-navy-900 hover:bg-slate-50"
            >
              <RefreshCw className="h-4 w-4" />
              Refresh
            </button>
            <button
              type="button"
              onClick={() => {
                void api.logoutAdmin().then(() => navigate("/admin/login"));
              }}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-100"
            >
              <LogOut className="h-4 w-4" />
              Sign Out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        {/* Printer Status Banner */}
        {printer && (
          <div
            className={`flex flex-wrap items-center justify-between gap-4 rounded-2xl border p-5 shadow-sm ${printerStyle.bg}`}
          >
            <div className="flex items-center gap-3.5">
              <PrinterIcon className="h-8 w-8 shrink-0" />
              <div>
                <div className="text-lg font-extrabold">{printer.label}</div>
                <div className="text-sm opacity-90">
                  {printer.printer_name ? `${printer.printer_name} — ` : ""}
                  {printer.detail}
                </div>
              </div>
            </div>
            {printer.printer_name && (
              <div className="flex flex-wrap gap-2 text-xs font-semibold">
                <span className="rounded-lg bg-white/80 px-3 py-1.5">
                  {printer.supports_color ? "Colour Supported" : "Black & White Only"}
                </span>
                <span className="rounded-lg bg-white/80 px-3 py-1.5">
                  {printer.supports_duplex ? "Double-Sided Supported" : "Single-Sided Only"}
                </span>
              </div>
            )}
          </div>
        )}

        {error && (
          <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm font-medium text-red-800">
            {error}
          </div>
        )}

        {/* 5 Simple Counter Cards */}
        {dashboard && (
          <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
            {[
              { label: t.admin.newOrders, value: dashboard.counts.new_orders, accent: "text-amber-700" },
              {
                label: t.admin.waitingApproval,
                value: dashboard.counts.waiting_for_approval,
                accent: "text-brand-700",
              },
              { label: t.admin.printing, value: dashboard.counts.printing, accent: "text-indigo-700" },
              {
                label: t.admin.completed,
                value: dashboard.counts.completed_orders,
                accent: "text-emerald-700",
              },
              {
                label: t.admin.todaysTotal,
                value: dashboard.counts.todays_total_orders,
                accent: "text-navy-900",
              },
            ].map((stat) => (
              <div
                key={stat.label}
                className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
              >
                <div className="text-xs font-semibold text-slate-500">{stat.label}</div>
                <div className={`mt-1.5 text-3xl font-extrabold ${stat.accent}`}>
                  {stat.value}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Simple Two-Button Tab Switcher */}
        <div className="mt-8 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => setTab("active")}
            className={`inline-flex items-center gap-2 rounded-xl px-5 py-3 text-base font-bold transition ${
              tab === "active"
                ? "bg-navy-900 text-white shadow-sm"
                : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
            }`}
          >
            <Inbox className="h-5 w-5" />
            Incoming &amp; Active Orders
          </button>
          <button
            type="button"
            onClick={() => setTab("completed")}
            className={`inline-flex items-center gap-2 rounded-xl px-5 py-3 text-base font-bold transition ${
              tab === "completed"
                ? "bg-navy-900 text-white shadow-sm"
                : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
            }`}
          >
            <History className="h-5 w-5" />
            Completed History
          </button>
        </div>

        {/* Active Orders View (Big Cards) */}
        {tab === "active" && (
          <div className="mt-6 space-y-4">
            {loading && !dashboard ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-slate-500">
                Loading print orders...
              </div>
            ) : !dashboard || dashboard.active_orders.length === 0 ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center">
                <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-500" />
                <h2 className="mt-3 text-xl font-bold text-navy-900">No Pending Orders</h2>
                <p className="mt-1 text-sm text-slate-500">
                  New documents uploaded by customers will appear here automatically.
                </p>
              </div>
            ) : (
              dashboard.active_orders.map((order) => {
                const canApproveOrPrint =
                  order.status === "READY_FOR_APPROVAL" || order.status === "APPROVED";
                const isBusy = actionBusyId === order.id;
                return (
                  <div
                    key={order.id}
                    className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-4">
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2.5">
                          <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-extrabold text-navy-900">
                            {order.order_code}
                          </span>
                          <StatusBadge status={order.status} large />
                          <span className="text-xs text-slate-500">
                            {new Date(order.created_at).toLocaleString()}
                          </span>
                        </div>
                        <h3 className="flex items-center gap-2 pt-1 text-xl font-extrabold text-navy-900">
                          <FileText className="h-5 w-5 text-brand-600" />
                          {order.original_filename}
                        </h3>
                        <p className="text-sm font-medium text-slate-700">
                          Customer:{" "}
                          <span className="font-bold text-navy-900">{order.customer_name}</span>
                          {order.customer_phone ? ` (${order.customer_phone})` : ""}
                        </p>
                      </div>

                      {/* Clear Print Specs Pill Group */}
                      <div className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
                        <div className="rounded-xl bg-slate-50 px-3.5 py-2 text-center">
                          <div className="text-xs text-slate-500">Pages</div>
                          <div className="font-extrabold text-navy-900">{order.page_count}</div>
                        </div>
                        <div className="rounded-xl bg-slate-50 px-3.5 py-2 text-center">
                          <div className="text-xs text-slate-500">Copies</div>
                          <div className="font-extrabold text-navy-900">{order.copies}</div>
                        </div>
                        <div className="rounded-xl bg-slate-50 px-3.5 py-2 text-center">
                          <div className="text-xs text-slate-500">Type</div>
                          <div className="font-extrabold text-navy-900">
                            {order.color_mode === "COLOR" ? "Colour" : "B & W"}
                          </div>
                        </div>
                        <div className="rounded-xl bg-slate-50 px-3.5 py-2 text-center">
                          <div className="text-xs text-slate-500">Sides</div>
                          <div className="font-extrabold text-navy-900">
                            {order.sides === "DOUBLE" ? "Double" : "Single"}
                          </div>
                        </div>
                      </div>
                    </div>

                    {order.latest_job_error && (
                      <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-3 text-sm font-medium text-red-800">
                        Printer message: {order.latest_job_error}
                      </div>
                    )}

                    {/* Large Easy-to-Tap Action Buttons */}
                    <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-4">
                      <button
                        type="button"
                        onClick={() => setPreviewOrder(order)}
                        className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-5 py-3 text-sm font-bold text-navy-900 hover:bg-slate-50"
                      >
                        <Eye className="h-4 w-4 text-brand-600" />
                        {t.admin.viewDocument}
                      </button>

                      {order.status === "READY_FOR_APPROVAL" && (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => void handleApproveOnly(order)}
                          className="inline-flex items-center gap-2 rounded-xl border border-blue-200 bg-brand-50 px-5 py-3 text-sm font-bold text-brand-700 hover:bg-blue-100 disabled:opacity-50"
                        >
                          <Check className="h-4 w-4" />
                          {t.admin.approve}
                        </button>
                      )}

                      {canApproveOrPrint && (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => setConfirmPrintOrder(order)}
                          className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-6 py-3 text-base font-extrabold text-white shadow-sm hover:bg-brand-700 disabled:opacity-50"
                        >
                          <Printer className="h-5 w-5" />
                          {t.admin.printNow}
                        </button>
                      )}

                      {(order.status === "FAILED" || order.status === "UNKNOWN") &&
                        order.spooler_job_id === null && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => setConfirmRetryOrder(order)}
                            className="inline-flex items-center gap-2 rounded-xl border border-amber-300 bg-amber-50 px-5 py-3 text-sm font-bold text-amber-900 hover:bg-amber-100 disabled:opacity-50"
                          >
                            <RefreshCw className="h-4 w-4" />
                            Retry Print
                          </button>
                        )}

                      {(order.status === "SPOOLER_COMPLETED" ||
                        order.status === "FAILED" ||
                        order.status === "UNKNOWN") && (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => setConfirmCompleteOrder(order)}
                          className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-6 py-3 text-base font-extrabold text-white shadow-sm hover:bg-emerald-700 disabled:opacity-50"
                        >
                          <CheckCircle2 className="h-5 w-5" />
                          {t.admin.markCompleted}
                        </button>
                      )}

                      {canApproveOrPrint && (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => setRejectOrderTarget(order)}
                          className="ml-auto inline-flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-bold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
                        >
                          <XCircle className="h-4 w-4" />
                          {t.admin.rejectOrder}
                        </button>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>
        )}

        {/* Completed History View with Search & Filter */}
        {tab === "completed" && (
          <div className="mt-6 space-y-4">
            <div className="flex flex-wrap gap-3 rounded-2xl border border-slate-200 bg-white p-4">
              <div className="relative flex-1">
                <Search className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                <input
                  type="text"
                  placeholder="Search by Order ID, customer name, or file name..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 py-2.5 pl-10 pr-4 text-sm text-navy-900 focus:border-brand-500 focus:outline-none"
                />
              </div>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-navy-900 focus:border-brand-500 focus:outline-none"
              >
                <option value="">All Completed &amp; Rejected</option>
                <option value="COMPLETED">Completed Only</option>
                <option value="REJECTED">Rejected Only</option>
              </select>
            </div>

            {completedOrders.length === 0 ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
                No completed orders match your search.
              </div>
            ) : (
              completedOrders.map((order) => (
                <div
                  key={order.id}
                  className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
                >
                  <div>
                    <div className="flex items-center gap-2.5">
                      <span className="text-xs font-extrabold text-slate-500">
                        {order.order_code}
                      </span>
                      <StatusBadge status={order.status} />
                    </div>
                    <div className="mt-1 text-base font-bold text-navy-900">
                      {order.original_filename}
                    </div>
                    <div className="text-xs text-slate-600">
                      Customer: {order.customer_name} &middot; {order.copies} copy &middot;{" "}
                      {order.color_mode === "COLOR" ? "Colour" : "Black & White"} &middot;{" "}
                      {order.sides === "DOUBLE" ? "Double-sided" : "Single-sided"} &middot;{" "}
                      {order.delivered_at
                        ? `Closed ${new Date(order.delivered_at).toLocaleString()}`
                        : order.completed_at
                        ? `Finished ${new Date(order.completed_at).toLocaleString()}`
                        : `Updated ${new Date(order.updated_at).toLocaleString()}`}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setPreviewOrder(order)}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-navy-900 hover:bg-slate-50"
                  >
                    <Eye className="h-4 w-4 text-brand-600" />
                    View Document
                  </button>
                </div>
              ))
            )}
          </div>
        )}
      </main>

      {/* Print Preview Modal */}
      {previewOrder && printer && (
        <PrintPreviewModal
          order={previewOrder}
          printerStatus={printer}
          onClose={() => setPreviewOrder(null)}
          onRequestPrint={(ord) => setConfirmPrintOrder(ord)}
        />
      )}

      {/* Confirmation Dialog before Printing */}
      {confirmPrintOrder && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl">
            <h2 className="text-xl font-extrabold text-navy-900">
              {t.admin.confirmPrintTitle}
            </h2>
            <p className="mt-2 text-sm text-slate-600">{t.admin.confirmPrintMessage}</p>
            <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
              <div className="font-bold text-navy-900">{confirmPrintOrder.original_filename}</div>
              <div className="mt-1 text-slate-600">
                {confirmPrintOrder.copies} copy &middot; {confirmPrintOrder.page_count} page(s)
                &middot;{" "}
                {confirmPrintOrder.color_mode === "COLOR" ? "Colour" : "Black & White"}
              </div>
            </div>
            <div className="mt-6 flex gap-3">
              <button
                type="button"
                onClick={() => setConfirmPrintOrder(null)}
                className="flex-1 rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-bold text-navy-900 hover:bg-slate-50"
              >
                {t.admin.cancel}
              </button>
              <button
                type="button"
                disabled={actionBusyId === confirmPrintOrder.id}
                onClick={() => void handleConfirmPrintNow()}
                className="flex-1 rounded-xl bg-brand-600 px-4 py-3 text-sm font-extrabold text-white hover:bg-brand-700 disabled:bg-slate-300"
              >
                {t.admin.confirmPrintAction}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Reject Reason Modal */}
      {rejectOrderTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <form
            onSubmit={handleConfirmReject}
            className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl"
          >
            <h2 className="text-xl font-extrabold text-navy-900">Reject Print Order</h2>
            <p className="mt-1 text-sm text-slate-600">
              Order {rejectOrderTarget.order_code} ({rejectOrderTarget.original_filename})
            </p>
            <label className="mt-4 block text-sm font-semibold text-navy-900">
              Reason for Rejection
            </label>
            <textarea
              required
              rows={3}
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-300 p-3 text-sm text-navy-900 focus:border-brand-500 focus:outline-none"
            />
            <div className="mt-5 flex gap-3">
              <button
                type="button"
                onClick={() => setRejectOrderTarget(null)}
                className="flex-1 rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-bold text-navy-900 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={actionBusyId === rejectOrderTarget.id}
                className="flex-1 rounded-xl bg-rose-600 px-4 py-3 text-sm font-bold text-white hover:bg-rose-700"
              >
                Reject Order
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Confirm Retry Modal */}
      {confirmRetryOrder && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl">
            <h2 className="text-xl font-extrabold text-navy-900">Confirm Print Retry</h2>
            <p className="mt-2 text-sm text-slate-600">
              No Windows spooler job ID was recorded for {confirmRetryOrder.order_code}. Re-queue{" "}
              <strong>{confirmRetryOrder.original_filename}</strong> for printing?
            </p>
            <div className="mt-6 flex gap-3">
              <button
                type="button"
                onClick={() => setConfirmRetryOrder(null)}
                className="flex-1 rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-bold text-navy-900 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={actionBusyId === confirmRetryOrder.id}
                onClick={() => void handleConfirmRetry()}
                className="flex-1 rounded-xl bg-amber-600 px-4 py-3 text-sm font-extrabold text-white hover:bg-amber-700 disabled:bg-slate-300"
              >
                Yes, Retry Print
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Confirm Mark as Completed Modal */}
      {confirmCompleteOrder && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl">
            <h2 className="text-xl font-extrabold text-navy-900">
              {t.admin.confirmCompleteTitle}
            </h2>
            <p className="mt-2 text-sm text-slate-600">{t.admin.confirmCompleteMessage}</p>
            <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
              <div className="font-bold text-navy-900">
                {confirmCompleteOrder.original_filename}
              </div>
              <div className="mt-1 text-slate-600">
                Order {confirmCompleteOrder.order_code} &middot;{" "}
                {confirmCompleteOrder.customer_name}
              </div>
            </div>
            <div className="mt-6 flex gap-3">
              <button
                type="button"
                onClick={() => setConfirmCompleteOrder(null)}
                className="flex-1 rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-bold text-navy-900 hover:bg-slate-50"
              >
                {t.admin.cancel}
              </button>
              <button
                type="button"
                disabled={actionBusyId === confirmCompleteOrder.id}
                onClick={() => void handleConfirmComplete()}
                className="flex-1 rounded-xl bg-emerald-600 px-4 py-3 text-sm font-extrabold text-white hover:bg-emerald-700 disabled:bg-slate-300"
              >
                {t.admin.confirmCompleteAction}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
