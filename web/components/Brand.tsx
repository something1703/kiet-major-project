import Image from "next/image";

/** The official KIET logo (from InnoTech26's brand folder). */
export function KietLogo({ className = "h-9 w-auto", priority = false }: { className?: string; priority?: boolean }) {
  return <Image src="/images/brand/kiet-logo.png" alt="KIET Deemed to be University" width={624} height={269} priority={priority} className={className} />;
}

/** The portal's name. `light` for dark backgrounds. */
export function Wordmark({ light = false, className = "" }: { light?: boolean; className?: string }) {
  return (
    <span className={`font-display text-lg font-bold leading-none tracking-tight ${light ? "text-white" : "text-navy-900"} ${className}`}>
      KIET <span className={light ? "text-brand-400" : "text-brand-600"}>Projects</span>
    </span>
  );
}
