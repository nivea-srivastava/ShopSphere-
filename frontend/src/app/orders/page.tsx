"use client";

import { useQuery } from "@tanstack/react-query";
import { apiFetch, formatMoney } from "@/lib/api";
import type { Order } from "@/lib/types";
import { useAuthStore } from "@/store/auth-store";

export default function OrdersPage() {
  const { accessToken } = useAuthStore();
  const { data: orders = [] } = useQuery({
    queryKey: ["orders"],
    queryFn: () => apiFetch<Order[]>("/orders"),
    enabled: Boolean(accessToken),
  });

  return (
    <main className="mx-auto max-w-4xl px-4 py-10">
      <h1 className="text-2xl font-bold">Orders &amp; Kafka Saga Timeline</h1>
      <p className="mt-1 text-sm text-zinc-500">
        Every order records its distributed Saga steps and Transactional Outbox event.
      </p>

      <div className="mt-6 space-y-5">
        {orders.map((order) => (
          <div
            key={order.id}
            className="rounded-2xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-100 pb-3 dark:border-zinc-800">
              <div>
                <p className="font-mono text-xs text-zinc-400">Order {order.id}</p>
                <p className="text-lg font-bold">{formatMoney(order.total_cents)}</p>
              </div>
              <span
                className={`rounded-full px-3 py-1 text-xs font-bold uppercase ${
                  order.status === "paid"
                    ? "bg-emerald-100 text-emerald-700"
                    : "bg-red-100 text-red-700"
                }`}
              >
                {order.status}
              </span>
            </div>

            <ul className="mt-3 space-y-1 text-sm">
              {order.items.map((it) => (
                <li key={it.id} className="flex justify-between">
                  <span>
                    {it.product_name} × {it.quantity}
                  </span>
                  <span>{formatMoney(it.unit_price_cents * it.quantity)}</span>
                </li>
              ))}
            </ul>

            <div className="mt-4 rounded-xl bg-zinc-50 p-3 dark:bg-zinc-950">
              <p className="text-xs font-semibold uppercase text-zinc-500">Saga Execution Log</p>
              <div className="mt-2 flex flex-wrap gap-2">
                {order.saga_log.map((s, idx) => (
                  <span
                    key={idx}
                    className={`rounded-md px-2 py-1 font-mono text-xs ${
                      s.status === "ok"
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {s.step} ({s.status})
                  </span>
                ))}
              </div>
            </div>
          </div>
        ))}
      </div>
    </main>
  );
}
