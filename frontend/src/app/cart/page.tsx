"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError, apiFetch, formatMoney } from "@/lib/api";
import type { CartResponse, Order } from "@/lib/types";
import { useAuthStore } from "@/store/auth-store";

export default function CartPage() {
  const queryClient = useQueryClient();
  const { accessToken } = useAuthStore();
  const [couponCode, setCouponCode] = useState("");
  const [simulateFail, setSimulateFail] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const { data: cart } = useQuery({
    queryKey: ["cart"],
    queryFn: () => apiFetch<CartResponse>("/cart"),
    enabled: Boolean(accessToken),
  });

  const updateQty = useMutation({
    mutationFn: ({ product_id, quantity }: { product_id: string; quantity: number }) =>
      apiFetch<CartResponse>("/cart/items", {
        method: "PUT",
        body: JSON.stringify({ product_id, quantity }),
      }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["cart"] }),
  });

  const checkoutMutation = useMutation({
    mutationFn: () =>
      apiFetch<Order>("/orders/checkout", {
        method: "POST",
        headers: { "Idempotency-Key": `checkout-${Date.now()}` },
        body: JSON.stringify({
          coupon_code: couponCode.trim() || null,
          simulate_payment_failure: simulateFail,
        }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["cart"] });
      void queryClient.invalidateQueries({ queryKey: ["orders"] });
      window.location.href = "/orders";
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Checkout failed."),
  });

  return (
    <main className="mx-auto max-w-3xl px-4 py-10">
      <h1 className="text-2xl font-bold">Redis Shopping Cart &amp; ACID Checkout</h1>
      {error && <p className="mt-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}

      {!cart || cart.items.length === 0 ? (
        <p className="mt-6 text-sm text-zinc-500">Your cart is empty. Add products from the storefront!</p>
      ) : (
        <div className="mt-6 space-y-4">
          {cart.items.map((item) => (
            <div
              key={item.product_id}
              className="flex items-center justify-between rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900"
            >
              <div>
                <h2 className="font-semibold">{item.name}</h2>
                <p className="text-xs text-zinc-500">
                  {formatMoney(item.unit_price_cents)} each {item.is_flash_sale ? "· ⚡ Flash Sale" : ""}
                </p>
              </div>
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => updateQty.mutate({ product_id: item.product_id, quantity: item.quantity - 1 })}
                  className="h-7 w-7 rounded-md border border-zinc-300 text-sm"
                >
                  -
                </button>
                <span className="text-sm font-semibold">{item.quantity}</span>
                <button
                  type="button"
                  onClick={() => updateQty.mutate({ product_id: item.product_id, quantity: item.quantity + 1 })}
                  className="h-7 w-7 rounded-md border border-zinc-300 text-sm"
                >
                  +
                </button>
                <span className="w-20 text-right font-bold">{formatMoney(item.line_total_cents)}</span>
              </div>
            </div>
          ))}

          <div className="rounded-2xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
            <div className="flex items-center justify-between text-lg font-bold">
              <span>Subtotal</span>
              <span>{formatMoney(cart.subtotal_cents)}</span>
            </div>

            <div className="mt-4 flex gap-2">
              <input
                type="text"
                value={couponCode}
                onChange={(e) => setCouponCode(e.target.value)}
                placeholder="Coupon code (try SAVE20 or FLAT25)"
                className="flex-1 rounded-lg border border-zinc-300 bg-transparent px-3 py-2 text-sm dark:border-zinc-700"
              />
            </div>

            <label className="mt-4 flex items-center gap-2 text-xs text-zinc-600 dark:text-zinc-400">
              <input
                type="checkbox"
                checked={simulateFail}
                onChange={(e) => setSimulateFail(e.target.checked)}
              />
              Simulate Payment Failure (tests Saga compensating stock rollback!)
            </label>

            <button
              type="button"
              disabled={checkoutMutation.isPending}
              onClick={() => checkoutMutation.mutate()}
              className="mt-5 w-full rounded-xl bg-orange-600 py-3 text-sm font-bold text-white hover:bg-orange-500 disabled:opacity-50"
            >
              {checkoutMutation.isPending ? "Running Order Saga..." : "Place Idempotent Order"}
            </button>
          </div>
        </div>
      )}
    </main>
  );
}
