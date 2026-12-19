import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertCircle, ArrowLeft, Lock } from "lucide-react";
import { Logo } from "../components/Logo";
import { api } from "../services/api";

export const AdminLoginPage: React.FC = () => {
  const navigate = useNavigate();
  const [identifier, setIdentifier] = useState("admin");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await api.loginAdmin(identifier, password);
      navigate("/admin");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="flex justify-center">
          <Logo />
        </div>
        <h1 className="mt-6 text-center text-2xl font-extrabold text-navy-900">
          Operator Sign In
        </h1>
        <p className="mt-1 text-center text-sm text-slate-600">
          Sign in to review incoming documents and print orders.
        </p>

        {error && (
          <div className="mt-5 flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-3.5 text-sm text-red-800">
            <AlertCircle className="h-5 w-5 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label htmlFor="admin-user" className="block text-sm font-semibold text-navy-900">
              Username or Email
            </label>
            <input
              id="admin-user"
              type="text"
              required
              autoComplete="username"
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              placeholder="admin"
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-navy-900 focus:border-brand-500 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="admin-pass" className="block text-sm font-semibold text-navy-900">
              Password
            </label>
            <input
              id="admin-pass"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-navy-900 focus:border-brand-500 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand-600 px-5 py-3.5 text-base font-bold text-white hover:bg-brand-700 disabled:bg-slate-300"
          >
            <Lock className="h-4 w-4" />
            {loading ? "Signing In..." : "Open Print Dashboard"}
          </button>
        </form>

        <div className="mt-6 text-center">
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-600 hover:text-brand-600"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Customer Website
          </Link>
        </div>
      </div>
    </div>
  );
};
