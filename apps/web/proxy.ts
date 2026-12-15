import { createServerClient } from "@supabase/ssr";
import { type NextRequest, NextResponse } from "next/server";
import { configuration } from "./lib/supabase";

export async function proxy(request: NextRequest) {
  const config = configuration();
  if (!config) return NextResponse.next();
  // Overwrite the caller's value: this selects a query shape, never grants access.
  request.headers.set(
    "x-engram-page",
    request.nextUrl.pathname === "/app/settings" ? "settings" : "default",
  );
  let response = NextResponse.next({ request });
  const client = createServerClient(config.url, config.key, {
    cookieOptions: {
      httpOnly: true,
      secure: config.production,
      sameSite: "lax",
      path: "/",
    },
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll: (values) => {
        for (const { name, value } of values) request.cookies.set(name, value);
        response = NextResponse.next({ request });
        for (const { name, value, options } of values)
          response.cookies.set(name, value, options);
      },
    },
  });
  try {
    // Refresh transport credentials only. FastAPI verifies identity and SQL
    // checks live membership/revocation before any protected data is returned.
    await client.auth.getSession();
  } catch {
    /* Protected data still fails closed in FastAPI. */
  }
  response.headers.set("Cache-Control", "private, no-store");
  return response;
}
export const config = {
  matcher: ["/app/:path*", "/onboarding", "/reset-password", "/api/:path*"],
};
