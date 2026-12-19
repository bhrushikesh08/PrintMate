import {
  AdminDashboardData,
  AdminOrderCard,
  AdminOrderDetail,
  AdminUser,
  CustomerOrderStatus,
  DocumentInspectResult,
  OrderCreateResponse,
  PublicPrinterCapabilities,
} from "../types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "/api";

interface InMemoryAuth {
  access_token: string;
  user?: AdminUser;
}

let inMemoryAuth: InMemoryAuth | null = null;
let pendingRefreshPromise: Promise<boolean> | null = null;

export function getStoredAuth(): InMemoryAuth | null {
  return inMemoryAuth;
}

export function setStoredAuth(data: InMemoryAuth | null): void {
  inMemoryAuth = data;
}

async function refreshSessionFromCookie(): Promise<boolean> {
  if (pendingRefreshPromise) {
    return pendingRefreshPromise;
  }
  pendingRefreshPromise = (async () => {
    try {
      const refreshResp = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        credentials: "include",
      });
      if (!refreshResp.ok) {
        inMemoryAuth = null;
        return false;
      }
      const nextTokens = await refreshResp.json();
      inMemoryAuth = {
        access_token: nextTokens.access_token,
        user: nextTokens.user ?? inMemoryAuth?.user,
      };
      return true;
    } catch {
      inMemoryAuth = null;
      return false;
    } finally {
      pendingRefreshPromise = null;
    }
  })();
  return pendingRefreshPromise;
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") {
      return body.detail;
    }
    if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
      return body.detail[0].msg;
    }
  } catch {
    // ignore JSON error
  }
  return `Request failed (${response.status})`;
}

async function adminFetch(path: string, init: RequestInit = {}): Promise<Response> {
  if (!inMemoryAuth?.access_token) {
    const restored = await refreshSessionFromCookie();
    if (!restored || !inMemoryAuth?.access_token) {
      throw new Error("Not authenticated");
    }
  }
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${inMemoryAuth.access_token}`);

  let resp = await fetch(`${API_BASE}${path}`, { ...init, headers });

  if (resp.status === 401) {
    const refreshed = await refreshSessionFromCookie();
    if (refreshed && inMemoryAuth?.access_token) {
      headers.set("Authorization", `Bearer ${inMemoryAuth.access_token}`);
      resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
    } else {
      setStoredAuth(null);
    }
  }

  return resp;
}

export const api = {
  async getPrinterCapabilities(): Promise<PublicPrinterCapabilities> {
    const resp = await fetch(`${API_BASE}/orders/printer-capabilities`);
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    return resp.json();
  },

  async inspectPdf(file: File): Promise<DocumentInspectResult> {
    const form = new FormData();
    form.append("file", file);
    const resp = await fetch(`${API_BASE}/orders/inspect`, {
      method: "POST",
      body: form,
    });
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    return resp.json();
  },

  async submitOrder(
    formData: FormData,
    idempotencyKey: string
  ): Promise<OrderCreateResponse> {
    const resp = await fetch(`${API_BASE}/orders`, {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: formData,
    });
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    return resp.json();
  },

  async getOrderStatus(
    orderCode: string,
    trackingToken: string
  ): Promise<CustomerOrderStatus> {
    const params = new URLSearchParams({ token: trackingToken });
    const resp = await fetch(
      `${API_BASE}/orders/${encodeURIComponent(orderCode.trim())}/status?${params.toString()}`
    );
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    return resp.json();
  },

  getCustomerPreviewPageUrl(
    orderCode: string,
    pageNumber: number,
    trackingToken: string
  ): string {
    const params = new URLSearchParams({ token: trackingToken });
    return `${API_BASE}/orders/${encodeURIComponent(orderCode)}/preview/page/${pageNumber}?${params.toString()}`;
  },

  async loginAdmin(usernameOrEmail: string, password: string): Promise<AdminUser> {
    const resp = await fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username_or_email: usernameOrEmail, password }),
    });
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    const data = await resp.json();
    if (data.user?.role !== "ADMIN") {
      throw new Error("Operator (Admin) account required to open this dashboard.");
    }
    setStoredAuth({
      access_token: data.access_token,
      user: data.user,
    });
    return data.user;
  },

  async restoreSession(): Promise<boolean> {
    if (inMemoryAuth?.access_token) return true;
    return refreshSessionFromCookie();
  },

  async logoutAdmin(): Promise<void> {
    setStoredAuth(null);
    try {
      await fetch(`${API_BASE}/auth/logout`, {
        method: "POST",
        credentials: "include",
      });
    } catch {
      // ignore network errors on logout
    }
  },

  async getAdminDashboard(): Promise<AdminDashboardData> {
    const resp = await adminFetch("/admin/dashboard");
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    return resp.json();
  },

  async getAdminOrders(params: {
    scope?: "active" | "completed" | "all";
    status?: string;
    search?: string;
  }): Promise<AdminOrderCard[]> {
    const qs = new URLSearchParams();
    if (params.scope) qs.set("scope", params.scope);
    if (params.status) qs.set("status", params.status);
    if (params.search) qs.set("search", params.search);
    const resp = await adminFetch(`/admin/orders?${qs.toString()}`);
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    return resp.json();
  },

  async getAdminOrderDetail(orderId: string): Promise<AdminOrderDetail> {
    const resp = await adminFetch(`/admin/orders/${orderId}`);
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    return resp.json();
  },

  async fetchAdminPreviewBlobUrl(orderId: string, pageNumber: number): Promise<string> {
    const resp = await adminFetch(`/admin/orders/${orderId}/document/preview/${pageNumber}`);
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    const blob = await resp.blob();
    return URL.createObjectURL(blob);
  },

  async fetchAdminPdfBlobUrl(orderId: string): Promise<string> {
    const resp = await adminFetch(`/admin/orders/${orderId}/document/pdf`);
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    const blob = await resp.blob();
    return URL.createObjectURL(blob);
  },

  async approveOrder(
    orderId: string,
    payload: { start_print: boolean; confirmed: boolean; note?: string }
  ): Promise<AdminOrderDetail> {
    const resp = await adminFetch(`/admin/orders/${orderId}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    return resp.json();
  },

  async rejectOrder(orderId: string, reason: string): Promise<AdminOrderDetail> {
    const resp = await adminFetch(`/admin/orders/${orderId}/reject`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reason }),
    });
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    return resp.json();
  },

  async retryOrder(orderId: string, confirmed: boolean): Promise<AdminOrderDetail> {
    const resp = await adminFetch(`/admin/orders/${orderId}/retry`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirmed }),
    });
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    return resp.json();
  },

  async completeOrder(
    orderId: string,
    payload: { note?: string } = {}
  ): Promise<AdminOrderDetail> {
    const resp = await adminFetch(`/admin/orders/${orderId}/complete`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) throw new Error(await parseErrorMessage(resp));
    return resp.json();
  },
};
