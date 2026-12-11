import Link from "next/link";
import { BrandMark } from "@/components/brand-mark";
import { SidebarCloseButton, SidebarCollapseToggle } from "./sidebar-buttons";

export function SidebarHeader() {
  return (
    <div className="flex items-center justify-between gap-2 md:collapsed:flex-col md:collapsed:gap-3">
      <Link
        href="/"
        className="flex items-center gap-2.5 rounded-item px-1.5 py-1 text-ink hover:text-ink md:collapsed:px-0"
      >
        <BrandMark className="h-6 w-7.5" />
        <span className="text-brand font-semibold md:collapsed:sr-only">ledgerline</span>
      </Link>
      <SidebarCollapseToggle className="max-md:hidden" />
      <SidebarCloseButton className="md:hidden" />
    </div>
  );
}
