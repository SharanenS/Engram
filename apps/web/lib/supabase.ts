import "server-only";
import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
import { cache } from "react";

export function configuration() {
  const url = process.env.ENGRAM_SUPABASE_URL;
  const key = process.env.ENGRAM_SUPABASE_PUBLISHABLE_KEY;
  const origin = process.env.ENGRAM_WEB_ORIGIN || "http://localhost:3000";
  const api = process.env.ENGRAM_API_ORIGIN || "http://127.0.0.1:8000";
  if (
    !url ||
    !/^https:\/\/[a-z0-9-]+\.supabase\.co$/.test(url) ||
    !key?.startsWith("sb_publishable_")
  ) {
    return null;
  }
  const production =
    process.env.NODE_ENV === "production" &&
    !["localhost", "127.0.0.1"].includes(new URL(origin).hostname);
  if (
    production &&
    (!origin.startsWith("https://") || !api.startsWith("https://"))
  ) {
    throw new Error("Production origins require HTTPS");
  }
  return { url, key, origin, api, production };
}

// React cache is scoped to this server render, never shared between users/requests.
export const supabase = cache(async () => {
  const config = configuration();
  if (!config) throw new Error("Authentication has not been configured.");
  const jar = await cookies();
  return createServerClient(config.url, config.key, {
    cookieOptions: {
      httpOnly: true,
      secure: config.production,
      sameSite: "lax",
      path: "/",
    },
    cookies: {
      getAll: () => jar.getAll(),
      setAll: (values) => {
        for (const { name, value, options } of values)
          jar.set(name, value, options);
      },
    },
  });
});

export async function workspace(
  action: string,
  body: Record<string, unknown> = {},
) {
  const config = configuration();
  if (!config) throw new Error("Authentication has not been configured.");
  const client = await supabase();
  // Cookie session is only a transport credential. FastAPI verifies it with
  // Supabase and PostgreSQL rechecks membership/revocation for every command.
  const { data } = await client.auth.getSession();
  if (!data.session) throw new Error("Sign in to continue.");
  const response = await fetch(`${config.api}/api/v1/workspace/${action}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${data.session.access_token}`,
    },
    body: JSON.stringify({ body }),
    cache: "no-store",
    signal: AbortSignal.timeout(action === "invite" ? 35000 : 15000),
  });
  if (!response.ok)
    throw new Error(
      response.status === 401
        ? "Sign in again to continue."
        : "Workspace access is unavailable or denied.",
    );
  return response.json();
}
