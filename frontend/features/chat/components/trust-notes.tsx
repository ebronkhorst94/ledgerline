import type { ComponentType } from "react";
import { CheckIcon, LockIcon, ShieldIcon, type IconProps } from "@/components/ui/icons";

const notes: readonly { label: string; Icon: ComponentType<IconProps> }[] = [
  { label: "Read-only access", Icon: LockIcon },
  { label: "Personal data is redacted", Icon: ShieldIcon },
  { label: "Every answer is checked", Icon: CheckIcon },
];

export function TrustNotes() {
  return (
    <ul className="flex flex-wrap justify-center gap-x-5 gap-y-2 text-xs text-muted">
      {notes.map(({ label, Icon }) => (
        <li key={label} className="inline-flex items-center gap-1.5">
          <Icon className="size-3.25" />
          {label}
        </li>
      ))}
    </ul>
  );
}
