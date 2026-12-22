export interface User {
  id: string;
  email: string;
  full_name: string;
  role: "customer" | "vendor" | "admin" | string;
}

export interface AuthResponse {
  access_token: string;
  refresh_token: string;
  user: User;
}

export interface Product {
  id: string;
  vendor_id: string;
  name: string;
  slug: string;
  category: string;
  description: string;
  price_cents: number;
  flash_price_cents: number | null;
  is_flash_sale: boolean;
  stock: number;
  version: number;
  image_url: string | null;
  avg_rating: number;
  review_count: number;
}

export interface Review {
  id: string;
  product_id: string;
  author_name: string;
  rating: number;
  comment: string;
  created_at: string;
}

export interface CartItem {
  product_id: string;
  name: string;
  unit_price_cents: number;
  quantity: number;
  line_total_cents: number;
  is_flash_sale: boolean;
  available_stock: number;
}

export interface CartResponse {
  items: CartItem[];
  subtotal_cents: number;
  item_count: number;
}

export interface OrderItem {
  id: string;
  product_id: string | null;
  product_name: string;
  unit_price_cents: number;
  quantity: number;
}

export interface Order {
  id: string;
  status: string;
  subtotal_cents: number;
  discount_cents: number;
  total_cents: number;
  coupon_code: string | null;
  saga_log: { step: string; status: string; at: string }[];
  items: OrderItem[];
  created_at: string;
}

export interface VendorAnalytics {
  total_revenue_cents: number;
  total_units_sold: number;
  total_orders: number;
  low_stock_products: { id: string; name: string; stock: number }[];
  top_products: {
    product_id: string | null;
    product_name: string;
    units_sold: number;
    revenue_cents: number;
  }[];
}
