import React, { useEffect, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { AlertCircle, CheckCircle2, Clock, RefreshCw, Search } from "lucide-react";
import { Header } from "../components/Header";
import { StatusBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import { CustomerOrderStatus } from "../types";

export const TrackOrderPage: React.FC = () => {
  const { orderCode: paramCode } = useParams();
  const [searchParams] = useSearchParams();

  const [orderCode, setOrderCode] = useState(paramCode ?? "");
  const [token, setToken] = useState(searchParams.get("token") ?? "");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [order, setOrder] = useState<CustomerOrderStatus | null>(null);

  const fetchStatus = async (code: string, tok: string) => {
    if (!code.trim() || !tok.trim()) {
      setError("Please enter both your Order ID and Tracking Token.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await api.getOrderStatus(code.trim(), tok.trim());
      setOrder(data);
    } catch (err) {
      setOrder(null);
      setError(err instanceof Error ? err.message : "Could not load order status.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (paramCode && searchParams.get("token")) {
      void fetchStatus(paramCode, searchParams.get("token") ?? "");
    }
  }, [paramCode, searchParams]);

  return (
    <div className="min-h-screen bg-slate-50">
      <Header />
      <main className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
          <h1 className="text-2xl font-extrabold text-navy-900">Track Your Print Order</h1>
          <p className="mt-1 text-sm text-slate-600">
            Enter your Order ID and private tracking token to check live printing progress.
          </p>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void fetchStatus(orderCode, token);
            }}
            className="mt-6 grid gap-4 sm:grid-cols-3"
          >
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-500">
                Order ID
              </label>
              <input
                type="text"
                placeholder="PM-20261214-XXXXX"
                value={orderCode}
                onChange={(e) => setOrderCode(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm font-semibold text-navy-900 focus:border-brand-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-500">
                Tracking Token
              </label>
              <input
                type="text"
                placeholder="Paste your token"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-navy-900 focus:border-brand-500 focus:outline-none"
              />
            </div>
            <div className="flex items-end">
              <button
                type="submit"
                disabled={loading}
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-brand-700 disabled:bg-slate-300"
              >
                <Search className="h-4 w-4" />
                {loading ? "Checking..." : "Check Status"}
              </button>
            </div>
          </form>

          {error && (
            <div className="mt-5 flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
              <AlertCircle className="h-5 w-5 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {order && (
            <div className="mt-8 space-y-6 border-t border-slate-100 pt-6">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Order {order.order_code}
                  </div>
                  <h2 className="mt-1 text-xl font-bold text-navy-900">
                    {order.original_filename}
                  </h2>
                  <p className="text-sm text-slate-600">
                    {order.page_count} pages &middot; {order.print_settings.copies} copy &middot;{" "}
                    {order.print_settings.color_mode === "COLOR" ? "Colour" : "Black & White"} &middot;{" "}
                    {order.print_settings.sides === "DOUBLE" ? "Double-sided" : "Single-sided"}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={order.status} large />
                  <button
                    type="button"
                    onClick={() => void fetchStatus(orderCode, token)}
                    title="Refresh status"
                    className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50"
                  >
                    <RefreshCw className="h-4 w-4" />
                  </button>
                </div>
              </div>

              {order.rejection_reason && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
                  <strong>Reason:</strong> {order.rejection_reason}
                </div>
              )}

              <div>
                <h3 className="text-sm font-bold text-navy-900">Order Progress</h3>
                <ol className="mt-3 space-y-3">
                  {order.status_history.map((item, idx) => (
                    <li
                      key={`${item.to_status}-${idx}`}
                      className="flex items-start gap-3 rounded-xl border border-slate-100 bg-slate-50 p-3.5"
                    >
                      {item.to_status === "SPOOLER_COMPLETED" ||
                      item.to_status === "COMPLETED" ? (
                        <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
                      ) : (
                        <Clock className="mt-0.5 h-5 w-5 shrink-0 text-brand-600" />
                      )}
                      <div className="flex-1">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <StatusBadge status={item.to_status} />
                          <span className="text-xs text-slate-500">
                            {new Date(item.created_at).toLocaleString()}
                          </span>
                        </div>
                        {item.note && (
                          <p className="mt-1 text-xs text-slate-600">{item.note}</p>
                        )}
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
};
