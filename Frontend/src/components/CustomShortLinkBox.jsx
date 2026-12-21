import { useState } from "react";
import { AlertCircle, Check, Copy, Loader2 } from "lucide-react";

/**
 * Connected domain prefix and slug control.
 * Supports smooth focus glow, optional status icon swap, and copy morph.
 */
function CustomShortLinkBox({
  prefix = "snip.to/",
  value = "",
  onChange,
  placeholder = "auto-generated",
  readOnly = false,
  status = "idle", // "idle" | "checking" | "available" | "unavailable"
  showCopy = false,
  copyValue,
  ariaLabel = "Short link",
}) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    const text = copyValue || `${prefix}${value}`;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard may be unavailable in insecure contexts.
    }
  }

  return (
    <div className="snip-shortbox">
      <span className="snip-shortbox-prefix">{prefix}</span>
      <input
        type="text"
        value={value}
        onChange={onChange}
        readOnly={readOnly}
        placeholder={placeholder}
        aria-label={ariaLabel}
        className="snip-shortbox-input"
      />
      {status !== "idle" && (
        <span
          className="inline-flex items-center px-2.5 text-[var(--jet-black)] animate-scale-in"
          aria-live="polite"
        >
          {status === "checking" && (
            <Loader2
              size={15}
              strokeWidth={1.75}
              className="animate-spin text-[var(--blue-slate)]"
              aria-label="Checking"
            />
          )}
          {status === "available" && (
            <Check
              size={15}
              strokeWidth={2}
              className="text-[var(--jet-black)]"
              aria-label="Ready"
            />
          )}
          {status === "unavailable" && (
            <AlertCircle
              size={15}
              strokeWidth={1.75}
              className="text-[var(--jet-black)]"
              aria-label="Unavailable"
            />
          )}
        </span>
      )}
      {showCopy && (
        <button
          type="button"
          onClick={handleCopy}
          aria-label={copied ? "Copied short link" : "Copy short link"}
          className="snip-shortbox-action"
        >
          {copied ? (
            <>
              <Check size={14} strokeWidth={2} aria-hidden="true" />
              <span>Copied</span>
            </>
          ) : (
            <>
              <Copy size={14} strokeWidth={1.75} aria-hidden="true" />
              <span>Copy</span>
            </>
          )}
        </button>
      )}
    </div>
  );
}

export default CustomShortLinkBox;
