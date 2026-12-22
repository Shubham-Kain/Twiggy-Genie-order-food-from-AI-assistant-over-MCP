"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Clock, Package, RefreshCw, Trash2 } from "lucide-react";
import { api, getToken, Order } from "@/lib/api";
import { ThemeToggle } from "@/components/ThemeToggle";

const STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

export default function OrdersPage() {
  const router = useRouter();
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadOrders() {
    try {
      const data = await api.listOrders();
      setOrders(data);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!getToken()) {
      router.push("/login");
      return;
    }
    loadOrders();
    const id = setInterval(loadOrders, 8000);
    return () => clearInterval(id);
  }, []);

  async function handleCancel(orderId: string) {
    setError("");
    try {
      await api.cancelOrder(orderId);
      await loadOrders();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleDelete(orderId: string) {
    setError("");
    try {
      await api.deleteOrder(orderId);
      setOrders((prev) => prev.filter((o) => o.id !== orderId));
    } catch (err: any) {
      setError(err.message);
    }
  }

  return (
    <div className="min-h-screen bg-[#FAF9F6] px-4 py-8 text-zinc-900 dark:bg-zinc-950 dark:text-zinc-100">
      <div className="mx-auto max-w-3xl">
        <div className="mb-6 flex items-center justify-between">
          <Link
            href="/chat"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Genie Chat
          </Link>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <button
              onClick={loadOrders}
              className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-zinc-700 shadow-sm hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200 dark:hover:bg-zinc-700"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Status
            </button>
          </div>
        </div>

        <h1 className="mb-5 text-2xl font-extrabold tracking-tight text-zinc-900 dark:text-zinc-100">Your Orders</h1>
        {error && (
          <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/60 dark:text-rose-300">
            {error}
          </div>
        )}

        {loading ? (
          <p className="text-sm text-zinc-500 dark:text-zinc-400">Loading orders...</p>
        ) : orders.length === 0 ? (
          <div className="rounded-2xl border border-zinc-200 bg-white p-12 text-center shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
            <Package className="mx-auto mb-3 h-10 w-10 text-zinc-300 dark:text-zinc-600" />
            <p className="text-sm font-medium text-zinc-700 dark:text-zinc-300">No orders yet</p>
            <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
              Start chatting with Genie to place your first order.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {orders.map((o) => {
              const stepIdx = STEPS.indexOf(o.status);
              return (
                <div
                  key={o.id}
                  className="rounded-2xl border border-zinc-200/90 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-mono text-xs font-medium text-zinc-400 dark:text-zinc-500">{o.id}</span>
                      <h2 className="text-lg font-bold text-zinc-900 dark:text-zinc-100">
                        {o.restaurant_name || o.restaurant_id}
                      </h2>
                    </div>
                    <span
                      className={`rounded-full px-3 py-1 text-xs font-bold ${
                        o.status === "CANCELLED"
                          ? "bg-rose-100 text-rose-700 dark:bg-rose-950 dark:text-rose-300"
                          : o.status === "DELIVERED"
                          ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300"
                          : "bg-orange-100 text-orange-700 dark:bg-orange-950 dark:text-orange-300"
                      }`}
                    >
                      {o.status.replace(/_/g, " ")}
                    </span>
                  </div>

                  {o.status !== "CANCELLED" && (
                    <div className="mt-5 grid grid-cols-5 gap-1.5">
                      {STEPS.map((st, idx) => (
                        <div key={st} className="text-center">
                          <div
                            className={`h-2 rounded-full transition-colors ${
                              idx < stepIdx
                                ? "bg-emerald-500"
                                : idx === stepIdx
                                ? "bg-orange-600"
                                : "bg-zinc-200 dark:bg-zinc-700"
                            }`}
                          />
                          <span className="mt-1.5 block text-[10px] font-semibold text-zinc-500 dark:text-zinc-400">
                            {st.replace(/_/g, " ")}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="mt-5 space-y-1.5 border-t border-zinc-100 pt-3.5 text-sm dark:border-zinc-800">
                    {o.items.map((it) => (
                      <div key={it.id} className="flex justify-between text-zinc-700 dark:text-zinc-300">
                        <span>{it.quantity}× {it.dish_name_snapshot}</span>
                        <span className="font-semibold tabular-nums">₹{it.subtotal}</span>
                      </div>
                    ))}
                  </div>

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-zinc-100 pt-3.5 dark:border-zinc-800">
                    <div className="flex items-center gap-3 text-sm font-bold text-zinc-900 tabular-nums dark:text-zinc-100">
                      <span>Total: ₹{o.total}</span>
                      <span className="inline-flex items-center gap-1 text-xs font-medium text-zinc-500 dark:text-zinc-400">
                        <Clock className="h-3.5 w-3.5" />
                        ETA {o.estimated_delivery_minutes} mins
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      {(o.status === "PLACED" || o.status === "ACCEPTED") && (
                        <button
                          onClick={() => handleCancel(o.id)}
                          className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-1.5 text-xs font-semibold text-rose-700 transition hover:bg-rose-100 dark:border-rose-900 dark:bg-rose-950/60 dark:text-rose-300"
                        >
                          Cancel Order
                        </button>
                      )}
                      <button
                        onClick={() => handleDelete(o.id)}
                        aria-label={`Delete order ${o.id}`}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-1.5 text-xs font-semibold text-zinc-700 transition hover:border-rose-300 hover:bg-rose-50 hover:text-rose-700 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-300 dark:hover:border-rose-800 dark:hover:bg-rose-950/50 dark:hover:text-rose-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Delete
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
