import Link from "next/link";
import { buttonStyles } from "@/components/ui/button";
import { PlusIcon } from "@/components/ui/icons";
import { Tooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/cn";

export function NewQuestionLink() {
  return (
    <Tooltip label="New question" contentClassName="hidden md:collapsed:flex">
      <Link
        href="/"
        className={cn(
          buttonStyles({ variant: "primary", size: "md" }),
          "w-full overflow-hidden md:collapsed:w-10 md:collapsed:px-0",
        )}
      >
        <PlusIcon className="size-4" />
        <span className="md:collapsed:sr-only">New question</span>
      </Link>
    </Tooltip>
  );
}
