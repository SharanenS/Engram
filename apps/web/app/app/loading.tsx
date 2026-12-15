import { LoaderCircle } from "lucide-react";

export default function Loading() {
  return (
    <div className="section-page page-loading" role="status">
      <LoaderCircle size={20} className="loading-icon" />
      <span>Opening your workspace…</span>
    </div>
  );
}
