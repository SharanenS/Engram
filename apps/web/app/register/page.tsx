import { AuthForm } from "../../components/auth-form";
import { configuration } from "../../lib/supabase";
export default function Register() {
  return <AuthForm mode="register" configured={Boolean(configuration())} />;
}

export const dynamic = "force-dynamic";
