import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { UploadOrderForm } from "../components/UploadOrderForm";
import { AdminDashboardPage } from "../pages/AdminDashboardPage";
import { TrackOrderPage } from "../pages/TrackOrderPage";
import { api, setStoredAuth } from "../services/api";

describe("Customer UploadOrderForm", () => {
  it("validates non-PDF upload and hides duplex when printer does not support it", async () => {
    vi.spyOn(api, "getPrinterCapabilities").mockResolvedValue({
      agent_online: true,
      printer_connected: true,
      printer_status: "PRINTER_CONNECTED",
      printer_name: "EPSON L3250 Series",
      supports_color: true,
      supports_duplex: false,
      supported_paper_sizes: ["A4"],
      max_copies: 20,
      max_upload_size_mb: 25,
      status_message: "Ready",
    });

    render(
      <MemoryRouter>
        <UploadOrderForm />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/EPSON L3250 Series/)).toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: "Double-sided" })).not.toBeInTheDocument();

    const user = userEvent.setup({ applyAccept: false });
    const fileInput = screen.getByLabelText("Upload PDF file") as HTMLInputElement;
    const badFile = new File(["hello"], "notes.txt", { type: "text/plain" });
    await user.upload(fileInput, badFile);
    expect(screen.getByRole("alert")).toHaveTextContent(/Only PDF files are supported/i);
  });

  it("inspects and submits a valid PDF order", async () => {
    vi.spyOn(api, "getPrinterCapabilities").mockResolvedValue({
      agent_online: true,
      printer_connected: true,
      printer_status: "PRINTER_CONNECTED",
      printer_name: "EPSON L3250 Series",
      supports_color: true,
      supports_duplex: true,
      supported_paper_sizes: ["A4"],
      max_copies: 20,
      max_upload_size_mb: 25,
      status_message: "Ready",
    });
    vi.spyOn(api, "inspectPdf").mockResolvedValue({
      filename: "assignment.pdf",
      file_size_bytes: 12000,
      page_count: 5,
      sha256_hash: "abc",
      paper_dimensions: ["210x297mm"],
      is_valid_pdf: true,
    });
    const submitSpy = vi.spyOn(api, "submitOrder").mockResolvedValue({
      order_code: "PM-20261214-ABCD1",
      tracking_token: "tok-12345",
      status: "READY_FOR_APPROVAL",
      original_filename: "assignment.pdf",
      file_size_bytes: 12000,
      page_count: 5,
      print_settings: {
        color_mode: "BW",
        copies: 1,
        paper_size: "A4",
        sides: "SINGLE",
        page_selection_type: "ALL",
        page_range: null,
        estimated_sheets: 5,
      },
      created_at: new Date().toISOString(),
      message: "Your PDF has been uploaded and is waiting for shop approval.",
    });

    render(
      <MemoryRouter>
        <UploadOrderForm />
      </MemoryRouter>
    );

    const fileInput = screen.getByLabelText("Upload PDF file") as HTMLInputElement;
    const pdfFile = new File(["%PDF-1.4 mock"], "assignment.pdf", {
      type: "application/pdf",
    });
    await userEvent.upload(fileInput, pdfFile);

    await waitFor(() => {
      expect(screen.getByText(/5 page\(s\) verified/i)).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /Submit Print Order/i }));

    await waitFor(() => {
      expect(submitSpy).toHaveBeenCalledTimes(1);
      expect(screen.getByText("Order Received!")).toBeInTheDocument();
      expect(screen.getByText("PM-20261214-ABCD1")).toBeInTheDocument();
    });
  });

  it("renders without throwing when crypto.randomUUID is unavailable (plain HTTP LAN)", async () => {
    vi.spyOn(api, "getPrinterCapabilities").mockResolvedValue({
      agent_online: true,
      printer_connected: true,
      printer_status: "PRINTER_CONNECTED",
      printer_name: "EPSON L3250 Series",
      supports_color: false,
      supports_duplex: false,
      supported_paper_sizes: ["A4"],
      max_copies: 20,
      max_upload_size_mb: 25,
      status_message: "Ready",
    });

    const cryptoProto = Object.getPrototypeOf(globalThis.crypto);
    const originalDesc = Object.getOwnPropertyDescriptor(cryptoProto, "randomUUID");
    Object.defineProperty(cryptoProto, "randomUUID", {
      value: undefined,
      configurable: true,
      writable: true,
    });

    try {
      render(
        <MemoryRouter>
          <UploadOrderForm />
        </MemoryRouter>
      );
      expect(screen.getByText("Upload & Configure Your Print Order")).toBeInTheDocument();
      await waitFor(() => {
        expect(screen.getByText(/EPSON L3250 Series/)).toBeInTheDocument();
      });
    } finally {
      if (originalDesc) {
        Object.defineProperty(cryptoProto, "randomUUID", originalDesc);
      }
    }
    expect(typeof globalThis.crypto.randomUUID).toBe("function");
  });
});

describe("Mother's Admin Dashboard & Order Tracking", () => {
  it("renders printer status, order cards, and requires confirmation before printing", async () => {
    setStoredAuth({ access_token: "tok" });

    vi.spyOn(api, "getAdminDashboard").mockResolvedValue({
      counts: {
        new_orders: 1,
        waiting_for_approval: 1,
        printing: 0,
        completed_orders: 4,
        todays_total_orders: 5,
      },
      printer_status: {
        indicator: "PRINTER_CONNECTED",
        label: "Printer Connected",
        printer_name: "EPSON L3250 Series",
        driver_name: "EPSON L3250 Series",
        supports_color: true,
        supports_duplex: false,
        supported_paper_sizes: ["A4"],
        last_heartbeat_at: new Date().toISOString(),
        detail: "Ready for printing",
      },
      active_orders: [
        {
          id: "order-uuid-1",
          order_code: "PM-20261214-XYZ99",
          customer_name: "Suresh",
          customer_phone: "9998887776",
          original_filename: "resume.pdf",
          file_size_bytes: 24000,
          page_count: 2,
          copies: 3,
          color_mode: "BW",
          sides: "SINGLE",
          paper_size: "A4",
          page_selection_type: "ALL",
          page_range: null,
          estimated_sheets: 6,
          status: "READY_FOR_APPROVAL",
          rejection_reason: null,
          notes: null,
          latest_job_status: null,
          latest_job_error: null,
          spooler_job_id: null,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          completed_at: null,
          delivered_at: null,
        },
      ],
    });

    const approveSpy = vi.spyOn(api, "approveOrder").mockResolvedValue({
      id: "order-uuid-1",
      order_code: "PM-20261214-XYZ99",
      customer_name: "Suresh",
      customer_phone: "9998887776",
      customer_email: null,
      original_filename: "resume.pdf",
      file_size_bytes: 24000,
      page_count: 2,
      copies: 3,
      color_mode: "BW",
      sides: "SINGLE",
      paper_size: "A4",
      page_selection_type: "ALL",
      page_range: null,
      estimated_sheets: 6,
      status: "QUEUED",
      rejection_reason: null,
      notes: null,
      latest_job_status: "QUEUED",
      latest_job_error: null,
      spooler_job_id: null,
      approved_at: new Date().toISOString(),
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      completed_at: null,
      delivered_at: null,
      status_history: [],
    });

    render(
      <MemoryRouter>
        <AdminDashboardPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Printer Connected")).toBeInTheDocument();
      expect(screen.getByText("resume.pdf")).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /PRINT NOW/i }));
    expect(screen.getByText("Confirm Printing")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Yes, Print Now/i }));
    await waitFor(() => {
      expect(approveSpy).toHaveBeenCalledWith("order-uuid-1", {
        start_print: true,
        confirmed: true,
      });
    });
  });

  it("displays order status updates on tracking page", async () => {
    vi.spyOn(api, "getOrderStatus")
      .mockResolvedValueOnce({
        order_code: "PM-20261214-TRK01",
        status: "SPOOLER_COMPLETED",
        customer_name: "Meena",
        original_filename: "hall_ticket.pdf",
        file_size_bytes: 15000,
        page_count: 1,
        print_settings: {
          color_mode: "COLOR",
          copies: 1,
          paper_size: "A4",
          sides: "SINGLE",
          page_selection_type: "ALL",
          page_range: null,
          estimated_sheets: 1,
        },
        rejection_reason: null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        completed_at: new Date().toISOString(),
        delivered_at: null,
        status_history: [
          {
            from_status: "SPOOLING",
            to_status: "SPOOLER_COMPLETED",
            note: "Spooler finished job",
            created_at: new Date().toISOString(),
          },
        ],
      })
      .mockResolvedValueOnce({
        order_code: "PM-20261214-TRK02",
        status: "COMPLETED",
        customer_name: "Meena",
        original_filename: "hall_ticket_2.pdf",
        file_size_bytes: 15000,
        page_count: 1,
        print_settings: {
          color_mode: "COLOR",
          copies: 1,
          paper_size: "A4",
          sides: "SINGLE",
          page_selection_type: "ALL",
          page_range: null,
          estimated_sheets: 1,
        },
        rejection_reason: null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        completed_at: new Date().toISOString(),
        delivered_at: new Date().toISOString(),
        status_history: [
          {
            from_status: "SPOOLER_COMPLETED",
            to_status: "COMPLETED",
            note: "Handed over to customer",
            created_at: new Date().toISOString(),
          },
        ],
      });

    const firstRender = render(
      <MemoryRouter initialEntries={["/track/PM-20261214-TRK01?token=secret-tok"]}>
        <Routes>
          <Route path="/track/:orderCode" element={<TrackOrderPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("hall_ticket.pdf")).toBeInTheDocument();
      expect(screen.getAllByText("Printed - Not Closed Yet").length).toBeGreaterThan(0);
    });

    firstRender.unmount();

    render(
      <MemoryRouter initialEntries={["/track/PM-20261214-TRK02?token=secret-tok"]}>
        <Routes>
          <Route path="/track/:orderCode" element={<TrackOrderPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("hall_ticket_2.pdf")).toBeInTheDocument();
      expect(screen.getAllByText("Completed").length).toBeGreaterThan(0);
    });
  });

  it("restores session via httpOnly cookie /auth/refresh without localStorage", async () => {
    setStoredAuth(null);
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          access_token: "fresh-access-tok",
          token_type: "bearer",
          expires_in: 3600,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    const ok = await api.restoreSession();
    expect(ok).toBe(true);
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.stringContaining("/auth/refresh"),
      expect.objectContaining({ method: "POST", credentials: "include" })
    );
    expect(localStorage.length).toBe(0);
    setStoredAuth(null);
  });
});
