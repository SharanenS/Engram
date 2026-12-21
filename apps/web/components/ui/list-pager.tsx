"use client";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "./button";

export function ListPager({
  page,
  pageSize,
  total,
  hasMore,
  busy = false,
  onPage,
  onSize,
  label = "items",
}: {
  page: number;
  pageSize: number;
  total?: number;
  hasMore?: boolean;
  busy?: boolean;
  onPage: (page: number) => void;
  onSize: (size: number) => void;
  label?: string;
}) {
  const pages =
    total === undefined ? undefined : Math.max(1, Math.ceil(total / pageSize));
  const current = pages === undefined ? page : Math.min(page, pages - 1);
  return (
    <nav className="list-pager" aria-label={`${label} pagination`}>
      <label>
        Per page
        <select
          aria-label={`${label} per page`}
          value={pageSize}
          disabled={busy}
          onChange={(event) => onSize(Number(event.target.value))}
        >
          {[5, 10, 25, 50].map((size) => (
            <option key={size} value={size}>
              {size}
            </option>
          ))}
        </select>
      </label>
      <span className="list-pager-range">
        {total === undefined
          ? `Page ${current + 1}`
          : total
            ? `${current * pageSize + 1}–${Math.min((current + 1) * pageSize, total)} of ${total}`
            : `0 ${label}`}
      </span>
      <div>
        <Button
          variant="ghost"
          disabled={busy || current === 0}
          onClick={() => onPage(current - 1)}
          aria-label="Previous page"
        >
          <ChevronLeft size={16} />
        </Button>
        {pages !== undefined
          ? Array.from(
              { length: Math.min(pages, 5) },
              (_, index) =>
                Math.max(0, Math.min(current - 2, pages - 5)) + index,
            ).map((index) => (
              <button
                type="button"
                className="pager-number"
                aria-current={current === index ? "page" : undefined}
                key={index}
                disabled={busy}
                onClick={() => onPage(index)}
              >
                {index + 1}
              </button>
            ))
          : null}
        <Button
          variant="ghost"
          disabled={
            busy || (pages === undefined ? !hasMore : current + 1 >= pages)
          }
          onClick={() => onPage(current + 1)}
          aria-label="Next page"
        >
          <ChevronRight size={16} />
        </Button>
      </div>
    </nav>
  );
}
