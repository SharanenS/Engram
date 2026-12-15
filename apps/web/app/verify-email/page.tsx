import { AuthForm } from "../../components/auth-form";
import { configuration } from "../../lib/supabase";
export default function Verify() {
  return <AuthForm mode="resend" configured={Boolean(configuration())} />;
}

export const dynamic = "force-dynamic";
