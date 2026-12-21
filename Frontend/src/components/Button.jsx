import { Loader2 } from "lucide-react";

const variantMap = {
  primary: "snip-btn-primary",
  secondary: "snip-btn-secondary",
  slate: "snip-btn-slate",
  ghost: "snip-btn-ghost",
  danger: "snip-btn-secondary",
};

function Button({
  type = "button",
  variant = "primary",
  size = "md",
  busy = false,
  disabled = false,
  fullWidth = false,
  className = "",
  children,
  ...props
}) {
  const sizeClass = size === "sm" ? "snip-btn-sm" : "";
  const widthClass = fullWidth ? "w-full" : "";

  return (
    <button
      type={type}
      disabled={disabled || busy}
      className={`snip-btn ${variantMap[variant] || variantMap.primary} ${sizeClass} ${widthClass} ${className}`}
      {...props}
    >
      {busy && (
        <Loader2
          size={15}
          strokeWidth={1.75}
          className="animate-spin"
          aria-hidden="true"
        />
      )}
      {children}
    </button>
  );
}

export default Button;
