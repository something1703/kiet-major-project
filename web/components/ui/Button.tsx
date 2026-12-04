import Link from "next/link";
import type { ButtonHTMLAttributes, ComponentProps } from "react";
import { LoaderCircle } from "lucide-react";

// After InnoTech26's buttons (client/components/ui/form.tsx), in KIET's colours. One primary action per screen.
const variants = {
  primary: "bg-brand-600 text-white shadow-lg shadow-brand-600/25 hover:bg-brand-700",
  dark: "bg-navy-900 text-white hover:bg-navy-800",
  secondary: "border border-navy-900/15 bg-white text-navy-900 hover:border-navy-900",
  ghost: "text-navy-900 hover:bg-surface",
  danger: "bg-critical text-white shadow-lg shadow-critical/20 hover:brightness-95",
  link: "text-brand-600 underline-offset-4 hover:underline",
};

// md and lg are at least 44 px tall (ui-ux §8 touch targets); sm is for dense desktop rows.
const sizes = {
  sm: "min-h-9 px-4 py-1.5 text-sm",
  md: "min-h-11 px-6 py-2.5 text-sm",
  lg: "min-h-12 px-7 py-3 text-base",
};

export type ButtonVariant = keyof typeof variants;
type Size = keyof typeof sizes;

export function buttonClass(variant: ButtonVariant = "primary", size: Size = "md", extra = "") {
  const padding = variant === "link" ? "p-0 text-sm" : sizes[size];
  return `inline-flex shrink-0 items-center justify-center gap-2 rounded-full font-semibold transition disabled:pointer-events-none disabled:opacity-50 ${variants[variant]} ${padding} ${extra}`;
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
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

export function ButtonLink({ variant = "secondary", size = "md", className = "", ...props }: ComponentProps<typeof Link> & { variant?: ButtonVariant; size?: Size }) {
  return <Link className={buttonClass(variant, size, className)} {...props} />;
}
