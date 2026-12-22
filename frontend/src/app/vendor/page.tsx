"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { apiFetch, formatMoney } from "@/lib/api";
import type { VendorAnalytics } from "@/lib/types";
import { useAuthStore } from "@/store/auth-store";

export default function VendorDashboardPage() {
  const queryClient = useQueryClient();
  const { accessToken } = useAuthStore();
  const [name, setName] = useState("");
  const [category, setCategory] = useState("Electronics");
  const [price, setPrice] = useState("99");
  const [stock, setStock] = useState("20");
  const [isFlash, setIsFlash] = useState(false);

  const { data: stats } = useQuery({
    queryKey: ["vendor-analytics"],
    queryFn: () => apiFetch<VendorAnalytics>("/vendor/analytics"),
    enabled: Boolean(accessToken),
  });

  const createProduct = useMutation({
    mutationFn: () =>
      apiFetch("/products", {
        method: "POST",
        body: JSON.stringify({
          name,
          category,
          description: `${name} — listed via ShopSphere Vendor Hub.`,
          price_cents: Math.round(Number(price) * 100),
          flash_price_cents: isFlash ? Math.round(Number(price) * 70) : null,
          is_flash_sale: isFlash,
          stock: Number(stock),
        }),
      }),
    onSuccess: () => {
      setName("");
      void queryClient.invalidateQueries({ queryKey: ["products"] });
      void queryClient.invalidateQueries({ queryKey: ["vendor-analytics"] });
    },
  });

  return (
    <main className="mx-auto max-w-5xl px-4 py-10 space-y-8">
      <h1 className="text-2xl font-bold">Vendor Analytics &amp; Catalog Hub</h1>

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900">
          <p className="text-xs text-zinc-500">Total Revenue</p>
          <p className="mt-1 text-2xl font-extrabold text-emerald-600">
            {formatMoney(stats?.total_revenue_cents ?? 0)}
          </p>
        </div>
        <div className="rounded-2xl border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900">
          <p className="text-xs text-zinc-500">Paid Orders</p>
          <p className="mt-1 text-2xl font-extrabold">{stats?.total_orders ?? 0}</p>
        </div>
        <div className="rounded-2xl border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900">
          <p className="text-xs text-zinc-500">Units Sold</p>
          <p className="mt-1 text-2xl font-extrabold">{stats?.total_units_sold ?? 0}</p>
        </div>
      </div>

      <section className="rounded-2xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
        <h2 className="text-lg font-semibold">List a New Product / Flash Sale</h2>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (name.trim()) createProduct.mutate();
          }}
          className="mt-4 grid gap-3 sm:grid-cols-2"
        >
          <input
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Product Name"
            className="rounded-lg border border-zinc-300 bg-transparent px-3 py-2 text-sm dark:border-zinc-700"
          />
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
          >
            <option value="Electronics">Electronics</option>
            <option value="Audio">Audio</option>
            <option value="Workspace">Workspace</option>
            <option value="Travel">Travel</option>
          </select>
          <input
            type="number"
            min="1"
            value={price}
            onChange={(e) => setPrice(e.target.value)}
            placeholder="Price ($)"
            className="rounded-lg border border-zinc-300 bg-transparent px-3 py-2 text-sm dark:border-zinc-700"
          />
          <input
            type="number"
            min="1"
            value={stock}
            onChange={(e) => setStock(e.target.value)}
            placeholder="Initial Stock"
            className="rounded-lg border border-zinc-300 bg-transparent px-3 py-2 text-sm dark:border-zinc-700"
          />
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={isFlash} onChange={(e) => setIsFlash(e.target.checked)} />
            Enable Flash Sale (30% off, Redis Lua atomic stock)
          </label>
          <button
            type="submit"
            className="rounded-lg bg-orange-600 px-4 py-2 text-sm font-semibold text-white hover:bg-orange-500"
          >
            Publish Product
          </button>
        </form>
      </section>
    </main>
  );
}
