"use client";
import { LoaderCircle } from "lucide-react";
import { useLinkStatus } from "next/link";

export function NavigationFeedback() {
  const { pending } = useLinkStatus();
  return pending ? (
    <span role="status" className="navigation-feedback">
      <LoaderCircle size={14} className="loading-icon" />
      <span className="sr-only">Opening page…</span>
    </span>
  ) : null;
}
