import { AlertCircle, CheckCircle2, Info } from "lucide-react";

function Alert({ type = "info", children, className = "" }) {
  if (!children) return null;

  const isError = type === "error";
  const isSuccess = type === "success";
  const Icon = isError ? AlertCircle : isSuccess ? CheckCircle2 : Info;

  return (
    <div
      role={isError ? "alert" : "status"}
      className={`flex items-start gap-2.5 rounded-[var(--r-control)] border px-3.5 py-3 text-sm leading-5 animate-fade-in ${
        isError
          ? "border-[var(--jet-black)] bg-[var(--jet-black)] text-[var(--light-cyan)]"
          : isSuccess
            ? "border-[var(--blue-slate)] bg-[var(--light-cyan)] text-[var(--jet-black)]"
            : "border-[var(--cool-steel)] bg-[var(--surface-subtle)] text-[var(--blue-slate)]"
      } ${className}`}
    >
      <Icon
        size={16}
        strokeWidth={1.75}
        className="mt-0.5 shrink-0"
        aria-hidden="true"
      />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}

export default Alert;
