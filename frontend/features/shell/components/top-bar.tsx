import Link from "next/link";
import { BrandMark } from "@/components/brand-mark";
import { QueryBoundary } from "@/components/query-boundary";
import {
  ApiStatus,
  ApiStatusError,
  ApiStatusFallback,
} from "@/features/health/components/api-status";
import { SidebarMenuButton } from "./sidebar-buttons";

export function TopBar() {
  return (
    <header className="flex h-14 shrink-0 items-center gap-2 px-3 sm:px-4">
      <SidebarMenuButton className="md:hidden" />
      <Link href="/" className="flex items-center gap-2 rounded-item px-1 py-1 text-ink hover:text-ink md:hidden">
        <BrandMark className="h-5 w-6.25" />
        <span className="text-base font-semibold tracking-[-0.3px]">ledgerline</span>
      </Link>
      <div className="ml-auto">
        <QueryBoundary loading={<ApiStatusFallback />} error={<ApiStatusError />}>
          <ApiStatus />
        </QueryBoundary>
      </div>
    </header>
  );
}
