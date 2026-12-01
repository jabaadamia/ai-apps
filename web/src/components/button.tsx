import Link from "next/link";
import type { AnchorHTMLAttributes, ButtonHTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

/**
 * Figma: "Button v2". Primary is the one main action of a view (ivory fill), Secondary is a
 * hairline outline, Ghost is text only. Pass `href` to render a link that looks like a button.
 */
export type ButtonVariant = "primary" | "secondary" | "ghost";

const VARIANTS: Record<ButtonVariant, string> = {
  primary: "bg-fg text-fg-inverse hover:bg-fg/90",
  secondary: "border border-line-strong text-fg hover:bg-hover",
  ghost: "text-fg-muted hover:text-fg",
};

const BASE =
  "inline-flex items-center justify-center gap-2 rounded-[4px] px-[18px] py-[11px] text-sm font-medium leading-[18px] " +
  "transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-ember " +
  "disabled:pointer-events-none disabled:opacity-50";

type Common = { variant?: ButtonVariant; className?: string; children: ReactNode };
type AsButton = Common & ButtonHTMLAttributes<HTMLButtonElement> & { href?: undefined };
type AsLink = Common & Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href"> & { href: string };

type LinkRest = Omit<AsLink, keyof Common>;
type ButtonRest = Omit<AsButton, keyof Common>;

function isLink(rest: LinkRest | ButtonRest): rest is LinkRest {
  return typeof rest.href === "string";
}

export function Button(props: AsButton | AsLink) {
  const { variant = "secondary", className, children, ...rest } = props;
  const classes = cn(BASE, VARIANTS[variant], className);
  if (isLink(rest)) {
    return (
      <Link className={classes} {...rest}>
        {children}
      </Link>
    );
  }
  const { type = "button", ...buttonRest } = rest;
  return (
    <button type={type} className={classes} {...buttonRest}>
      {children}
    </button>
  );
}
