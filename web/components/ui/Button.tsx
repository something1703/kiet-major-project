import Link from "next/link";
import type { ButtonHTMLAttributes, ComponentProps } from "react";
import { LoaderCircle } from "lucide-react";

// Copied from InnoTech26 (components/ui/Button.tsx), on the portal's palette. One primary (orange) action per screen.
type Variant = "primary" | "secondary" | "danger" | "ghost";
type Size = "sm" | "md";

const variants: Record<Variant, string> = {
  primary: "bg-accent-600 text-white hover:bg-accent-700",
  secondary: "bg-white text-navy-900 ring-1 ring-inset ring-line hover:bg-surface",
  danger: "bg-critical text-white hover:brightness-95",
  ghost: "text-navy-900 hover:bg-surface",
};

// Touch targets of at least 44 px on phones (ui-ux §8); the small size is for dense desktop tables only.
const sizes: Record<Size, string> = {
  sm: "min-h-9 px-3.5 text-sm",
  md: "min-h-11 px-5 text-base",
};

export function buttonClass(variant: Variant = "primary", size: Size = "md", extra = "") {
  return `inline-flex shrink-0 items-center justify-center gap-2 rounded-full font-semibold transition disabled:cursor-not-allowed disabled:opacity-55 ${variants[variant]} ${sizes[size]} ${extra}`;
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  size?: Size;
  /** Shows a spinner and disables the button while a request runs. */
  pending?: boolean;
};

export function Button({ variant = "primary", size = "md", pending = false, disabled, className = "", children, type = "button", ...props }: ButtonProps) {
  return (
    <button type={type} disabled={disabled || pending} aria-busy={pending || undefined} className={buttonClass(variant, size, className)} {...props}>
      {pending && <LoaderCircle aria-hidden="true" className="size-4 animate-spin" />}
      {children}
    </button>
  );
}

export function ButtonLink({ variant = "secondary", size = "md", className = "", ...props }: ComponentProps<typeof Link> & { variant?: Variant; size?: Size }) {
  return <Link className={buttonClass(variant, size, className)} {...props} />;
}
