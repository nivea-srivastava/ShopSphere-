"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Flame, Search, ShoppingBag, Star } from "lucide-react";
import { ApiError, apiFetch, formatMoney } from "@/lib/api";
import type { Product } from "@/lib/types";
import { useAuthStore } from "@/store/auth-store";

export default function StorefrontPage() {
  const queryClient = useQueryClient();
  const { accessToken } = useAuthStore();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [flashOnly, setFlashOnly] = useState(false);
  const [sort, setSort] = useState("newest");
  const [toast, setToast] = useState<string | null>(null);

  const queryParams = new URLSearchParams();
  if (search.trim()) queryParams.set("q", search.trim());
  if (category) queryParams.set("category", category);
  if (flashOnly) queryParams.set("flash_only", "true");
  queryParams.set("sort", sort);

  const { data: products = [], isLoading } = useQuery({
    queryKey: ["products", search, category, flashOnly, sort],
    queryFn: () => apiFetch<Product[]>(`/products?${queryParams.toString()}`),
  });

  const addToCart = useMutation({
    mutationFn: (productId: string) =>
      apiFetch("/cart/items", {
        method: "PUT",
        body: JSON.stringify({ product_id: productId, quantity: 1 }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["cart"] });
      setToast("Added to Redis cart!");
      setTimeout(() => setToast(null), 2500);
    },
    onError: (err) => {
      setToast(err instanceof ApiError ? err.message : "Sign in to add items to cart.");
      setTimeout(() => setToast(null), 3000);
    },
  });

  return (
    <main className="mx-auto max-w-6xl px-4 py-10">
      {/* Hero Flash-Sale Banner */}
      <section className="rounded-3xl bg-gradient-to-r from-orange-600 to-rose-600 p-8 text-white shadow-lg">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="max-w-xl">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/20 px-3 py-1 text-xs font-semibold">
              <Flame className="h-3.5 w-3.5" /> Atomic Redis Lua Flash Sales · Kafka Order Saga
            </span>
            <h1 className="mt-3 text-3xl font-extrabold sm:text-4xl">
              High-Concurrency Marketplace
            </h1>
            <p className="mt-2 text-sm text-orange-100">
              Try coupon <code className="rounded bg-black/20 px-1.5 py-0.5 font-mono">SAVE20</code> (20% off)
              or <code className="rounded bg-black/20 px-1.5 py-0.5 font-mono">FLAT25</code> ($25 off $100+)
              at checkout. Test compensating Saga rollbacks with one click!
            </p>
          </div>
          <button
            type="button"
            onClick={() => setFlashOnly((v) => !v)}
            className="rounded-xl bg-white px-5 py-2.5 text-sm font-bold text-orange-600 shadow hover:bg-orange-50"
          >
            {flashOnly ? "Show All Products" : "⚡ View Flash Sales"}
          </button>
        </div>
      </section>

      {toast && (
        <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm font-medium text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-200">
          {toast}
        </div>
      )}

      {/* Search & Filters */}
      <section className="mt-8 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-zinc-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search products..."
            className="w-full rounded-xl border border-zinc-300 bg-white py-2 pl-9 pr-3 text-sm dark:border-zinc-700 dark:bg-zinc-900"
          />
        </div>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-xl border border-zinc-300 bg-white px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
        >
          <option value="">All Categories</option>
          <option value="Electronics">Electronics</option>
          <option value="Audio">Audio</option>
          <option value="Workspace">Workspace</option>
          <option value="Travel">Travel</option>
        </select>
        <select
          value={sort}
          onChange={(e) => setSort(e.target.value)}
          className="rounded-xl border border-zinc-300 bg-white px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
        >
          <option value="newest">Featured</option>
          <option value="price_asc">Price: Low to High</option>
          <option value="price_desc">Price: High to Low</option>
          <option value="rating">Top Rated</option>
        </select>
      </section>

      {/* Product Grid */}
      <section className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {isLoading ? (
          <p className="text-sm text-zinc-500">Loading catalog...</p>
        ) : (
          products.map((p) => {
            const effectivePrice =
              p.is_flash_sale && p.flash_price_cents ? p.flash_price_cents : p.price_cents;
            return (
              <div
                key={p.id}
                className="flex flex-col justify-between rounded-2xl border border-zinc-200 bg-white p-5 shadow-xs transition hover:border-orange-400 dark:border-zinc-800 dark:bg-zinc-900"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="rounded-full bg-zinc-100 px-2.5 py-0.5 text-xs font-medium dark:bg-zinc-800">
                      {p.category}
                    </span>
                    {p.is_flash_sale && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-orange-100 px-2.5 py-0.5 text-xs font-bold text-orange-700 dark:bg-orange-950 dark:text-orange-300">
                        <Flame className="h-3 w-3" /> FLASH SALE
                      </span>
                    )}
                  </div>

                  <h2 className="mt-3 text-lg font-bold">{p.name}</h2>
                  <p className="mt-1 text-sm text-zinc-500 line-clamp-2">{p.description}</p>
                </div>

                <div className="mt-5 border-t border-zinc-100 pt-4 dark:border-zinc-800">
                  <div className="flex items-center justify-between">
                    <div className="flex items-baseline gap-2">
                      <span className="text-xl font-extrabold text-orange-600">
                        {formatMoney(effectivePrice)}
                      </span>
                      {p.is_flash_sale && p.flash_price_cents && (
                        <span className="text-xs text-zinc-400 line-through">
                          {formatMoney(p.price_cents)}
                        </span>
                      )}
                    </div>
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-500">
                      <Star className="h-3.5 w-3.5 fill-amber-400" />
                      {p.avg_rating.toFixed(1)} ({p.review_count})
                    </span>
                  </div>

                  <div className="mt-3 flex items-center justify-between">
                    <span className="text-xs text-zinc-500">
                      {p.stock > 0 ? `${p.stock} in stock (v${p.version})` : "Sold Out"}
                    </span>
                    {accessToken ? (
                      <button
                        type="button"
                        disabled={p.stock === 0 || addToCart.isPending}
                        onClick={() => addToCart.mutate(p.id)}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-orange-600 disabled:opacity-40 dark:bg-zinc-100 dark:text-zinc-900"
                      >
                        <ShoppingBag className="h-3.5 w-3.5" /> Add to Cart
                      </button>
                    ) : (
                      <Link
                        href="/login"
                        className="rounded-lg border border-zinc-300 px-3 py-1.5 text-xs font-semibold hover:border-orange-500"
                      >
                        Sign in to buy
                      </Link>
                    )}
                  </div>
                </div>
              </div>
            );
          })
        )}
      </section>
    </main>
  );
}
