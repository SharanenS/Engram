import { AuthForm } from "../../components/auth-form";
import { configuration } from "../../lib/supabase";
export default function Password() {
  return <AuthForm mode="password" configured={Boolean(configuration())} />;
}

export const dynamic = "force-dynamic";
