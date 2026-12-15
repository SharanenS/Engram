import { AuthForm } from "../../components/auth-form";
import { configuration } from "../../lib/supabase";
export default function Reset() {
  return <AuthForm mode="reset" configured={Boolean(configuration())} />;
}

export const dynamic = "force-dynamic";
