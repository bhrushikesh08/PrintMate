import React from "react";
import { OrderStatus } from "../types";

const STATUS_META: Record<OrderStatus, { label: string; classes: string }> = {
  RECEIVED: { label: "Received", classes: "bg-slate-100 text-slate-700 border-slate-200" },
  PROCESSING: { label: "Checking PDF", classes: "bg-slate-100 text-slate-700 border-slate-200" },
  READY_FOR_APPROVAL: {
    label: "Waiting for Approval",
    classes: "bg-amber-50 text-amber-800 border-amber-200",
  },
  APPROVED: { label: "Approved", classes: "bg-blue-50 text-blue-700 border-blue-200" },
  REJECTED: { label: "Rejected", classes: "bg-rose-50 text-rose-700 border-rose-200" },
  QUEUED: { label: "In Print Queue", classes: "bg-blue-50 text-blue-800 border-blue-200" },
  SUBMITTED_TO_SPOOLER: {
    label: "Sent to Printer",
    classes: "bg-indigo-50 text-indigo-800 border-indigo-200",
  },
  SPOOLING: { label: "Printing Now", classes: "bg-indigo-100 text-indigo-900 border-indigo-300" },
  SPOOLER_COMPLETED: {
    label: "Printed - Not Closed Yet",
    classes: "bg-amber-50 text-amber-800 border-amber-200",
  },
  COMPLETED: {
    label: "Completed",
    classes: "bg-emerald-100 text-emerald-900 border-emerald-300",
  },
  FAILED: { label: "Print Failed", classes: "bg-red-50 text-red-800 border-red-200" },
  UNKNOWN: { label: "Check Printer", classes: "bg-orange-50 text-orange-800 border-orange-200" },
};

export const StatusBadge: React.FC<{ status: OrderStatus; large?: boolean }> = ({
  status,
  large = false,
}) => {
  const meta = STATUS_META[status] ?? {
    label: status,
    classes: "bg-slate-100 text-slate-700 border-slate-200",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full border font-semibold ${meta.classes} ${
        large ? "px-3.5 py-1 text-sm" : "px-2.5 py-0.5 text-xs"
      }`}
    >
      {meta.label}
    </span>
  );
};
