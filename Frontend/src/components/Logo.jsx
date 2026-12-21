import { Link2 } from "lucide-react";

function Logo({ dark = false, size = "md" }) {
  const iconBox = size === "sm" ? "h-7 w-7" : "h-8 w-8";
  const iconSize = size === "sm" ? 15 : 17;
  const textSize = size === "sm" ? "text-base" : "text-lg";

  return (
    <span className="inline-flex items-center gap-2.5 select-none">
      <span
        className={`inline-flex ${iconBox} items-center justify-center rounded-[var(--r-control)] ${
          dark
            ? "bg-[var(--light-cyan)] text-[var(--jet-black)]"
            : "bg-[var(--jet-black)] text-[var(--light-cyan)]"
        }`}
      >
        <Link2 size={iconSize} strokeWidth={1.75} aria-hidden="true" />
      </span>
      <span
        className={`${textSize} font-semibold tracking-tight ${
          dark ? "text-[var(--light-cyan)]" : "text-[var(--jet-black)]"
        }`}
      >
        snip
      </span>
    </span>
  );
}

export default Logo;
