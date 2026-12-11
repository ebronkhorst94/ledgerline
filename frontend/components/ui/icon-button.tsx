import type { ComponentProps } from "react";
import { Button } from "./button";

export type IconButtonProps = Omit<ComponentProps<typeof Button>, "aria-label" | "size"> & {
  /** Accessible name; icon-only buttons have no visible text. */
  label: string;
  size?: "icon" | "icon-sm";
};

export function IconButton({ label, variant = "ghost", size = "icon-sm", ...props }: IconButtonProps) {
  return <Button aria-label={label} variant={variant} size={size} {...props} />;
}
