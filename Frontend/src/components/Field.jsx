function Field({
  id,
  label,
  hint,
  error,
  className = "",
  ...props
}) {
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
      <input id={id} className="snip-input" {...props} />
      {hint && !error && (
        <p className="text-xs text-[var(--blue-slate)]">{hint}</p>
      )}
      {error && (
        <p className="text-xs font-medium text-[var(--jet-black)]">{error}</p>
      )}
    </div>
  );
}

export default Field;
