import type { ComponentProps } from "react";
import { cn } from "@/lib/cn";

type ButtonVariant = "primary" | "ghost";
type ButtonSize = "md" | "icon" | "icon-sm";

type ButtonStyleOptions = {
  variant?: ButtonVariant;
  size?: ButtonSize;
};

const base =
  "inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap font-medium transition-colors duration-150 disabled:cursor-not-allowed";

const variants: Record<ButtonVariant, string> = {
  primary:
    "bg-ink text-white hover:bg-ink/90 hover:text-white disabled:bg-line-strong disabled:hover:bg-line-strong",
  ghost: "text-muted hover:bg-surface-muted hover:text-ink",
};

const sizes: Record<ButtonSize, string> = {
  md: "h-10 rounded-control px-4 text-sm",
  icon: "size-10 rounded-control",
  "icon-sm": "size-9 rounded-control",
};

/** Shared so links (e.g. next/link) can look like buttons. */
export function buttonStyles({ variant = "primary", size = "md" }: ButtonStyleOptions = {}) {
  return cn(base, variants[variant], sizes[size]);
}

export type ButtonProps = ComponentProps<"button"> & ButtonStyleOptions;

export function Button({ variant, size, className, type = "button", ...props }: ButtonProps) {
  return <button type={type} className={cn(buttonStyles({ variant, size }), className)} {...props} />;
}
