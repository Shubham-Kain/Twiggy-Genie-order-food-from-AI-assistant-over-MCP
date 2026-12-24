const API_BASE = (process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000").replace(/\/+$/, "");

export interface User {
  id: string;
  name: string;
  email: string;
  city: string;
  address: string;
  latitude: number;
  longitude: number;
  diet: "veg" | "jain" | "eggetarian" | "nonveg";
  allergens: string[];
  default_budget: number;
}

export interface CartItem {
  id: string;
  dish_id: string;
  dish_name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  unit_price: number;
  quantity: number;
  subtotal: number;
  prep_minutes: number;
}

export interface Cart {
  id: string;
  user_id: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  restaurant_is_open: boolean | null;
  version: number;
  items: CartItem[];
  subtotal: number;
  total: number;
  estimated_delivery_minutes: number | null;
  requires_high_value_approval: boolean;
}

export interface Order {
  id: string;
  user_id: string;
  restaurant_id: string;
  restaurant_name: string | null;
  status: string;
  subtotal: number;
  total: number;
  estimated_delivery_minutes: number;
  delivery_address: string;
  created_at: string;
  updated_at: string;
  delivered_at: string | null;
  items: {
    id: string;
    dish_id: string;
    dish_name_snapshot: string;
    unit_price_snapshot: number;
    quantity: number;
    subtotal: number;
  }[];
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("twiggy_token");
}

export function setToken(token: string) {
  localStorage.setItem("twiggy_token", token);
}

export function clearToken() {
  localStorage.removeItem("twiggy_token");
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  } catch {
    throw new Error(
      `Cannot reach backend (${API_BASE}). If using Render free tier, wait 30s for wake-up and verify NEXT_PUBLIC_BACKEND_URL & FRONTEND_URL.`
    );
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || body.message || `Request failed (${res.status})`);
  }
  return res.json();
}

export const api = {
  signup: (data: {
    name: string;
    email: string;
    password: string;
    city: string;
    address: string;
    diet: string;
    allergens: string[];
    default_budget: number;
  }) => apiFetch<{ token: string; user: User }>("/api/auth/signup", { method: "POST", body: JSON.stringify(data) }),

  login: (data: { email: string; password: string }) =>
    apiFetch<{ token: string; user: User }>("/api/auth/login", { method: "POST", body: JSON.stringify(data) }),

  me: () => apiFetch<User>("/api/auth/me"),

  updateProfile: (data: Partial<User>) =>
    apiFetch<User>("/api/auth/profile", { method: "PUT", body: JSON.stringify(data) }),

  getCart: () => apiFetch<Cart>("/api/cart"),

  updateCartItem: (itemId: string, quantity: number) =>
    apiFetch<Cart>(`/api/cart/items/${itemId}`, { method: "PUT", body: JSON.stringify({ quantity }) }),

  removeCartItem: (itemId: string) =>
    apiFetch<Cart>(`/api/cart/items/${itemId}`, { method: "DELETE" }),

  listOrders: () => apiFetch<Order[]>("/api/orders"),

  getOrder: (orderId: string) => apiFetch<Order>(`/api/orders/${orderId}`),

  getUsual: () =>
    apiFetch<{
      has_history: boolean;
      favorite_restaurants: { restaurant_id: string; restaurant_name: string; orders: number }[];
      usual_dishes: { dish_id: string; dish_name: string; restaurant_name: string; count: number }[];
    }>("/api/orders/usual"),

  cancelOrder: (orderId: string) => apiFetch<Order>(`/api/orders/${orderId}/cancel`, { method: "POST" }),

  deleteOrder: (orderId: string) =>
    apiFetch<{ deleted: boolean; order_id: string }>(`/api/orders/${orderId}`, { method: "DELETE" }),

  listConversations: () =>
    apiFetch<{ id: string; thread_id: string; title: string; updated_at: string; message_count: number }[]>(
      "/api/chat/conversations"
    ),

  createConversation: () =>
    apiFetch<{ id: string; thread_id: string; title: string }>("/api/chat/conversations", {
      method: "POST",
      body: JSON.stringify({ title: "New Order Chat" }),
    }),

  getConversation: (threadId: string) =>
    apiFetch<{ id: string; thread_id: string; title: string; messages: any[]; pending_state: any }>(
      `/api/chat/conversations/${threadId}`
    ),

  deleteConversation: (threadId: string) =>
    apiFetch<{ deleted: boolean; thread_id: string }>(`/api/chat/conversations/${threadId}`, {
      method: "DELETE",
    }),

  getSuggestions: () =>
    apiFetch<{
      period: string;
      weather: { temperature_c: number | null; condition: string; is_rainy: boolean };
      headline: string;
      picks: {
        restaurant_id: string;
        restaurant_name: string;
        dish_id: string;
        dish_name: string;
        price: number;
        eta_minutes: number;
        prompt: string;
      }[];
    }>("/api/suggestions"),

  createGroupOrder: (restaurantId?: string) =>
    apiFetch<{ share_code: string; restaurant_name: string; restaurant_id: string }>("/api/group-orders", {
      method: "POST",
      body: JSON.stringify({ restaurant_id: restaurantId || null, title: "Group Feast" }),
    }),

  syncGroupOrderToCart: (shareCode: string) =>
    apiFetch<{ cart: Cart; skipped_unsafe_items: string[] }>(`/api/group-orders/${shareCode}/sync-to-cart`, {
      method: "POST",
    }),
};

export async function publicGroupFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init.headers as Record<string, string> | undefined) },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return res.json();
}

export async function streamChat(
  threadId: string | null,
  message: string,
  onEvent: (ev: any) => void
) {
  const token = getToken();
  const res = await fetch(`${API_BASE}/api/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ thread_id: threadId, message }),
  });

  if (!res.ok || !res.body) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Stream failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n\n");
    buffer = lines.pop() || "";
    for (const chunk of lines) {
      const dataLine = chunk
        .split("\n")
        .find((l) => l.startsWith("data: "));
      if (!dataLine) continue;
      try {
        const parsed = JSON.parse(dataLine.slice(6));
        onEvent(parsed);
      } catch {
        // ignore partial JSON
      }
    }
  }
}
