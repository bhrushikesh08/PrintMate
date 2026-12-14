import React from "react";
import { Printer } from "lucide-react";

interface LogoProps {
  compact?: boolean;
}

export const Logo: React.FC<LogoProps> = ({ compact = false }) => {
  return (
    <div className="inline-flex items-center gap-2.5">
      <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-600 text-white shadow-sm">
        <Printer className="h-5 w-5" />
      </div>
      <div className="leading-tight">
        <div className="text-lg font-extrabold tracking-tight text-navy-900">PrintMate</div>
        {!compact && (
          <div className="text-xs font-medium text-slate-500">Smart Printing. Made Simple.</div>
        )}
      </div>
    </div>
  );
};
