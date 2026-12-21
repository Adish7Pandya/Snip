import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";

function PasswordField({ id, label, hint, className = "", ...props }) {
  const [visible, setVisible] = useState(false);

  return (
    <div className={`space-y-1.5 ${className}`}>
      {label && (
        <label
          htmlFor={id}
          className="block text-xs font-medium text-[var(--jet-black)]"
        >
          {label}
        </label>
      )}
      <div className="relative">
        <input
          id={id}
          type={visible ? "text" : "password"}
          className="snip-input pr-10"
          {...props}
        />
        <button
          type="button"
          onClick={() => setVisible((prev) => !prev)}
          aria-label={visible ? "Hide password" : "Show password"}
          className="absolute right-2 top-1/2 -translate-y-1/2 inline-flex h-7 w-7 items-center justify-center rounded-[var(--r-control-inner)] text-[var(--blue-slate)] transition-colors hover:bg-[var(--surface-subtle)] hover:text-[var(--jet-black)]"
        >
          {visible ? (
            <EyeOff size={16} strokeWidth={1.75} aria-hidden="true" />
          ) : (
            <Eye size={16} strokeWidth={1.75} aria-hidden="true" />
          )}
        </button>
      </div>
      {hint && <p className="text-xs text-[var(--blue-slate)]">{hint}</p>}
    </div>
  );
}

export default PasswordField;
