import { AuthForm } from "../../components/auth-form";
import { configuration } from "../../lib/supabase";
export default function Login() {
  return <AuthForm mode="login" configured={Boolean(configuration())} />;
}

export const dynamic = "force-dynamic";
