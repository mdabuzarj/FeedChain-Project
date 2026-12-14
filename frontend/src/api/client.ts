const API_URL: string = import.meta.env.VITE_API_URL ?? 'http://localhost:8000';

export const DEMO_LOGIN_ENABLED = import.meta.env.VITE_ENABLE_DEMO_LOGIN === 'true';

const TOKEN_KEY = 'feedchain_token';
const USER_KEY = 'feedchain_user';

export type Role = 'donor' | 'ngo' | 'admin';

// ---------- types ----------
export type User = { user_id: string; role: Role; verified?: boolean; email?: string };

export type LoginResponse = {
  access_token: string;
  token_type: string;
  user_id: string;
  role: Role;
  verified: boolean;
};

export type RegisterResponse = {
  message: string;
  user_id: string;
  email: string;
  role: string;
  verified: boolean;
};

export type FoodPost = {
  id: string;
  donor_id: string;
  food_type: string;
  quantity: string;
  expiry_time: string;
  pickup_lat?: number | null;
  pickup_lng?: number | null;
  distance_km?: number | null;
  status: 'posted' | 'claimed' | 'picked' | 'closed';
  created_at?: string;
};

export type Claim = {
  id: string;
  food_post_id: string;
  ngo_id: string;
  status: 'claimed' | 'picked' | 'distributed' | 'cancelled';
  claimed_at: string;
  picked_at?: string | null;
  distributed_at?: string | null;
  people_served?: number | null;
  distribution_location?: string | null;
  impact_note?: string | null;
  pickup_otp?: string | null; // only present for the donor, while a pickup is pending
  food_posts?: FoodPost | FoodPost[] | null;
};

export type DistributionForm = {
  distribution_location: string;
  people_fed: number;
  impact_note?: string;
};

export type ImpactSummary = {
  meals_served: number;
  active_ngos: number;
  successful_distributions: number;
};

export type NgoAccount = {
  id: string;
  email: string;
  org_name?: string | null;
  verified: boolean;
  created_at?: string;
};

// ---------- helpers ----------
// The API stores statuses in UPPER_CASE; the UI works with lower case.
function lowerStatus<T extends { status?: string }>(obj: T): T {
  return obj && typeof obj.status === 'string'
    ? { ...obj, status: obj.status.toLowerCase() }
    : obj;
}

function normalizePost(p: FoodPost): FoodPost {
  return lowerStatus(p);
}

function normalizeClaim(c: Claim): Claim {
  const out = lowerStatus(c);
  const fp = out.food_posts;
  if (Array.isArray(fp)) out.food_posts = fp.map(normalizePost);
  else if (fp) out.food_posts = normalizePost(fp);
  return out;
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = localStorage.getItem(TOKEN_KEY);
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) ?? {}),
  };
  if (token) headers['Authorization'] = `Bearer ${token}`;

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...options, headers });
  } catch {
    throw new Error('Cannot reach the server. Please try again in a moment.');
  }

  if (res.status === 401 && token) {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    window.dispatchEvent(new Event('feedchain_unauthorized'));
  }

  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    throw new Error(res.ok ? text : `Request failed (${res.status})`);
  }

  if (!res.ok) {
    const detail = (data as { detail?: unknown } | null)?.detail;
    if (typeof detail === 'string') throw new Error(detail);
    if (Array.isArray(detail) && detail[0]?.msg) throw new Error(String(detail[0].msg));
    throw new Error(`Request failed (${res.status})`);
  }
  return data as T;
}

// ---------- endpoints ----------
export const auth = {
  register: (body: { email: string; password: string; role: 'donor' | 'ngo'; org_name?: string }) =>
    api<RegisterResponse>('/auth/register', { method: 'POST', body: JSON.stringify(body) }),
  loginWithPassword: (email: string, password: string) =>
    api<LoginResponse>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  loginWithRole: (role: Role) =>
    api<LoginResponse>('/auth/login', { method: 'POST', body: JSON.stringify({ role }) }),
  me: () => api<User>('/auth/me'),
};

export const foodPosts = {
  create: (body: {
    food_type: string;
    quantity: string;
    expiry_time: string;
    pickup_lat?: number;
    pickup_lng?: number;
  }) =>
    api<FoodPost>('/food-posts', { method: 'POST', body: JSON.stringify(body) }).then(normalizePost),
  my: () => api<FoodPost[]>('/food-posts/my').then((l) => l.map(normalizePost)),
  nearby: (lat: number, lng: number, radiusKm = 25) =>
    api<FoodPost[]>(
      `/food-posts/nearby?lat=${encodeURIComponent(lat)}&lng=${encodeURIComponent(lng)}&radius_km=${radiusKm}`
    ).then((l) => l.map(normalizePost)),
};

export const claims = {
  claim: (postId: string) =>
    api<{ message: string; claim_id: string }>(`/food-posts/${postId}/claim`, { method: 'POST' }),
  my: () => api<Claim[]>('/claims/my').then((l) => l.map(normalizeClaim)),
  forDonor: () => api<Claim[]>('/claims/for-donor').then((l) => l.map(normalizeClaim)),
  cancel: (claimId: string) =>
    api<{ message: string }>(`/claims/${claimId}/cancel`, { method: 'POST' }),
  pickup: (claimId: string) =>
    api<{ message: string }>(`/claims/${claimId}/pickup`, { method: 'POST' }),
  verify: (claimId: string, otp: string) =>
    api<{ message: string }>(`/claims/${claimId}/verify`, {
      method: 'POST',
      body: JSON.stringify({ otp }),
    }),
};

export const distribution = {
  distribute: (claimId: string, form: DistributionForm) =>
    api<{ message: string }>(`/claims/${claimId}/distribute`, {
      method: 'POST',
      body: JSON.stringify({
        people_served: form.people_fed,
        location: form.distribution_location,
        impact_note: form.impact_note,
      }),
    }),
};

export const impact = {
  summary: () => api<ImpactSummary>('/impact/summary'),
};

export const admin = {
  overview: () =>
    api<{ food_posts: FoodPost[]; claims: Claim[] }>('/admin/overview').then((r) => ({
      food_posts: r.food_posts.map(normalizePost),
      claims: r.claims.map(normalizeClaim),
    })),
  ngos: () => api<NgoAccount[]>('/admin/ngos'),
  verifyNgo: (id: string) => api<{ message: string }>(`/admin/ngos/${id}/verify`, { method: 'POST' }),
};
