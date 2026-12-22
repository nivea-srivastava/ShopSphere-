"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { LogOut, Package, ShoppingCart, Store, Zap } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { CartResponse } from "@/lib/types";
import { useAuthStore } from "@/store/auth-store";

export function Navbar() {
  const { user, accessToken, clearSession } = useAuthStore();
  const { data: cart } = useQuery({
    queryKey: ["cart"],
    queryFn: () => apiFetch<CartResponse>("/cart"),
    enabled: Boolean(accessToken),
  });

  return (
    <header className="sticky top-0 z-40 border-b border-zinc-200 bg-white/90 backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/90">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5">
        <Link href="/" className="flex items-center gap-2 text-lg font-bold tracking-tight">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-orange-600 text-white">
            <Zap className="h-4 w-4" />
          </span>
          ShopSphere
        </Link>

        <nav className="flex items-center gap-4 text-sm font-medium">
          <Link href="/" className="hover:text-orange-600">
            Storefront
          </Link>
          {user && (
            <>
              <Link href="/orders" className="inline-flex items-center gap-1 hover:text-orange-600">
                <Package className="h-4 w-4" /> Orders
              </Link>
              {(user.role === "vendor" || user.role === "admin") && (
                <Link href="/vendor" className="inline-flex items-center gap-1 hover:text-orange-600">
                  <Store className="h-4 w-4" /> Vendor Hub
                </Link>
              )}
              <Link
                href="/cart"
                className="inline-flex items-center gap-1.5 rounded-full bg-zinc-900 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-orange-600 dark:bg-zinc-100 dark:text-zinc-900"
              >
                <ShoppingCart className="h-3.5 w-3.5" />
                Cart ({cart?.item_count ?? 0})
              </Link>
              <button
                type="button"
                onClick={() => {
                  clearSession();
                  window.location.href = "/";
                }}
                className="inline-flex items-center gap-1 text-xs text-zinc-500 hover:text-red-600"
              >
                <LogOut className="h-3.5 w-3.5" /> Sign Out
              </button>
            </>
          )}
          {!user && (
            <div className="flex items-center gap-2">
              <Link
                href="/login"
                className="rounded-lg border border-zinc-300 px-3 py-1.5 text-xs font-semibold hover:bg-zinc-100 dark:border-zinc-700"
              >
                Sign In
              </Link>
              <Link
                href="/register"
                className="rounded-lg bg-orange-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-orange-500"
              >
                Register
              </Link>
            </div>
          )}
        </nav>
      </div>
    </header>
  );
}
