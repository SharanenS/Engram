import { NextResponse } from "next/server";
import { callbackDestination } from "../../../lib/auth-feedback";
import { safeNext } from "../../../lib/security";
import { configuration, supabase } from "../../../lib/supabase";

export async function GET(request: Request) {
  const url = new URL(request.url);
  const config = configuration();
  if (!config)
    return NextResponse.redirect(
      new URL("/login?error=configuration", url.origin),
    );
  const client = await supabase();
  const destination = await callbackDestination(
    client.auth,
    url.searchParams.get("code"),
    safeNext(url.searchParams.get("next")) === "/reset-password",
    url.searchParams.get("sb_flow_id"),
  );
  return NextResponse.redirect(new URL(destination, config.origin));
}
