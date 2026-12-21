import { Check, Circle } from "lucide-react";

function PasswordRequirements({ password = "", email = "" }) {
  const normalizedEmail = email.trim().toLowerCase();
  const checks = [
    {
      label: "At least 12 characters",
      passed: password.length >= 12,
    },
    {
      label: "Maximum 72 characters",
      passed: password.length > 0 && password.length <= 72,
    },
    {
      label: "Not the same as your email",
      passed:
        password.length > 0 &&
        (!normalizedEmail || password.toLowerCase() !== normalizedEmail),
    },
  ];

  return (
    <ul className="space-y-1.5 pt-1" aria-label="Password requirements">
      {checks.map((item) => (
        <li
          key={item.label}
          className={`flex items-center gap-2 text-xs transition-colors ${
            item.passed
              ? "font-medium text-[var(--jet-black)]"
              : "text-[var(--blue-slate)]"
          }`}
        >
          {item.passed ? (
            <Check size={13} strokeWidth={2} aria-hidden="true" />
          ) : (
            <Circle size={13} strokeWidth={1.75} aria-hidden="true" />
          )}
          <span>{item.label}</span>
        </li>
      ))}
    </ul>
  );
}

export default PasswordRequirements;
