export type OrderStatus =
  | "RECEIVED"
  | "PROCESSING"
  | "READY_FOR_APPROVAL"
  | "APPROVED"
  | "REJECTED"
  | "QUEUED"
  | "SUBMITTED_TO_SPOOLER"
  | "SPOOLING"
  | "SPOOLER_COMPLETED"
  | "COMPLETED"
  | "FAILED"
  | "UNKNOWN";

export type ColorMode = "BW" | "COLOR";
export type PrintSides = "SINGLE" | "DOUBLE";
export type PageSelectionType = "ALL" | "CUSTOM";
export type PrintJobStatus =
  | "QUEUED"
  | "CLAIMED"
  | "SUBMITTED_TO_SPOOLER"
  | "SPOOLING"
  | "SPOOLER_COMPLETED"
  | "COMPLETED"
  | "FAILED"
  | "UNKNOWN";

export interface PublicPrinterCapabilities {
  agent_online: boolean;
  printer_connected: boolean;
  printer_status: string;
  printer_name: string | null;
  supports_color: boolean;
  supports_duplex: boolean;
  supported_paper_sizes: string[];
  max_copies: number;
  max_upload_size_mb: number;
  status_message: string;
}

export interface DocumentInspectResult {
  filename: string;
  file_size_bytes: number;
  page_count: number;
  sha256_hash: string;
  paper_dimensions: string[];
  is_valid_pdf: boolean;
}

export interface PrintSettings {
  color_mode: ColorMode;
  copies: number;
  paper_size: string;
  sides: PrintSides;
  page_selection_type: PageSelectionType;
  page_range: string | null;
  estimated_sheets: number;
}

export interface OrderCreateResponse {
  order_code: string;
  tracking_token: string;
  status: OrderStatus;
  original_filename: string;
  file_size_bytes: number;
  page_count: number;
  print_settings: PrintSettings;
  created_at: string;
  message: string;
}

export interface OrderStatusHistoryItem {
  from_status: OrderStatus | null;
  to_status: OrderStatus;
  note: string | null;
  created_at: string;
}

export interface CustomerOrderStatus {
  order_code: string;
  status: OrderStatus;
  customer_name: string;
  original_filename: string;
  file_size_bytes: number;
  page_count: number;
  print_settings: PrintSettings;
  rejection_reason: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  delivered_at: string | null;
  status_history: OrderStatusHistoryItem[];
}

export interface AdminUser {
  id: string;
  email: string;
  username: string;
  full_name: string;
  role: "ADMIN" | "CUSTOMER" | "AGENT";
  is_active: boolean;
}

export interface AdminPrinterIndicator {
  indicator:
    | "PRINTER_CONNECTED"
    | "PRINTER_OFFLINE"
    | "PRINTER_ERROR"
    | "AGENT_DISCONNECTED";
  label: string;
  printer_name: string | null;
  driver_name: string | null;
  supports_color: boolean;
  supports_duplex: boolean;
  supported_paper_sizes: string[];
  last_heartbeat_at: string | null;
  detail: string | null;
}

export interface AdminDashboardCounts {
  new_orders: number;
  waiting_for_approval: number;
  printing: number;
  completed_orders: number;
  todays_total_orders: number;
}

export interface AdminOrderCard {
  id: string;
  order_code: string;
  customer_name: string;
  customer_phone: string | null;
  original_filename: string;
  file_size_bytes: number;
  page_count: number;
  copies: number;
  color_mode: ColorMode;
  sides: PrintSides;
  paper_size: string;
  page_selection_type: PageSelectionType;
  page_range: string | null;
  estimated_sheets: number;
  status: OrderStatus;
  rejection_reason: string | null;
  notes: string | null;
  latest_job_status: PrintJobStatus | null;
  latest_job_error: string | null;
  spooler_job_id: number | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  delivered_at: string | null;
}

export interface AdminOrderDetail extends AdminOrderCard {
  customer_email: string | null;
  approved_at: string | null;
  status_history: OrderStatusHistoryItem[];
}

export interface AdminDashboardData {
  counts: AdminDashboardCounts;
  printer_status: AdminPrinterIndicator;
  active_orders: AdminOrderCard[];
}
