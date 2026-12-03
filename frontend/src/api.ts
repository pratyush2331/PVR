import { useQuery } from "@tanstack/react-query";
export const base = "/api/v1";
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function api<T = any>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(base + path, {
    ...options,
    credentials: "same-origin",
    headers: {
      ...(options.body instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
      ...options.headers,
    },
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    if (response.status === 401 && !path.startsWith("/auth/"))
      window.dispatchEvent(new Event("session-ended"));
    throw new ApiError(
      response.status,
      error.detail || "Request failed. Try again.",
    );
  }
  return response.json();
}
export const post = (path: string, body: unknown = {}, method = "POST") =>
  api(path, { method, body: JSON.stringify(body) });
export function useData<T = any>(path: string, enabled = true) {
  return useQuery<T>({
    queryKey: [path],
    queryFn: () => api<T>(path),
    enabled,
    retry: false,
  });
}
export type Identity = {
  username: string;
  role: string;
  permissions: string[];
};
export type CaseRow = {
  id: string;
  property: string;
  property_name: string;
  category: string;
  quarter: string;
  reason: string | null;
  number: string | null;
  until: string | null;
  validity: string;
  status: string;
  automated: string;
  synthetic: boolean;
  created: string;
  updated: string;
};
export const categories: Record<string, string> = {
  FIRE_SAFETY: "Fire Safety",
  FSSAI: "FSSAI",
  SHOP_ACT: "Shop Act",
  ELECTRICITY_BOARD: "Electricity Board",
};
export const percent = (value: number | null | undefined) =>
  value == null
    ? "—"
    : new Intl.NumberFormat("en-IN", {
        style: "percent",
        maximumFractionDigits: 1,
      }).format(value);
export const dateText = (value?: string | null) =>
  value
    ? new Date(
        value.length === 10 ? value + "T00:00:00" : value,
      ).toLocaleDateString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
      })
    : "—";
export function download(name: string, data: unknown) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
