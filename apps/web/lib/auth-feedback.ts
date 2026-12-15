/** Public, account-independent messages; never expose provider response bodies. */
export function emailFailure(error: {
  code?: string;
  status?: number;
  name?: string;
}) {
  if (error.status === 429 || error.code === "over_email_send_rate_limit")
    return {
      status: 429,
      error:
        "The email service has reached its sending limit. Please wait before requesting another link.",
    };
  if (error.code === "email_address_not_authorized")
    return {
      status: 503,
      error:
        "Email delivery is restricted by the project's email service. Contact the workspace owner to finish email setup.",
    };
  if (error.code === "email_not_confirmed" || error.code === "user_not_found")
    return null; // Keep account eligibility private.
  return {
    status: 503,
    error:
      "The email service could not accept this request. Please try again later. No delivery has been confirmed.",
  };
}

export function callbackNotice(
  error: { code?: string; name?: string } | null,
  recovery: boolean,
) {
  if (
    error?.name === "AuthRetryableFetchError" ||
    error?.code === "request_timeout"
  )
    return "connection";
  return recovery ? "recovery" : "verification";
}

export const callbackMessages: Record<string, string> = {
  verification:
    "We couldn't start a session from this link. If you've verified your email, sign in below. Otherwise, request a fresh verification link and open it in this browser.",
  recovery:
    "We couldn't open the password recovery session. Request a fresh recovery link and open it in the browser where you requested it.",
  connection:
    "We couldn't reach the sign-in service. Please try signing in. Your account may already be verified.",
  configuration:
    "Sign-in is temporarily unavailable. Please contact the workspace owner.",
};

type CallbackAuth = {
  exchangeCodeForSession: (
    code: string,
    options?: { flowId?: string },
  ) => Promise<{ error: { code?: string; name?: string } | null }>;
  getUser: () => Promise<{
    data: { user: { email_confirmed_at?: string | null } | null };
  }>;
};

export async function callbackDestination(
  auth: CallbackAuth,
  code: string | null,
  recovery: boolean,
  flowId: string | null = null,
) {
  let notice = callbackNotice(null, recovery);
  if (code) {
    try {
      const { error } = await auth.exchangeCodeForSession(
        code,
        flowId === null ? undefined : { flowId },
      );
      if (!error) return recovery ? "/reset-password" : "/app";
      notice = callbackNotice(error, recovery);
      // Recover an already verified session after a consumed signup link.
      // Existing sign-in must never stand in for a new recovery exchange.
      if (!recovery && notice !== "connection") {
        const { data } = await auth.getUser();
        if (data.user?.email_confirmed_at) return "/app";
      }
    } catch {
      notice = "connection";
    }
  }
  return `/login?error=${notice}`;
}
