function OtpInput({ value, onChange, disabled = false }) {
  const digits = value.padEnd(6, " ").slice(0, 6).split("");

  function handleChange(index, nextChar) {
    const cleaned = nextChar.replace(/\D/g, "");
    const chars = value.padEnd(6, "").split("");
    chars[index] = cleaned.slice(-1);
    onChange(chars.join("").replace(/\s/g, "").slice(0, 6));
    if (cleaned && index < 5) {
      const next = document.getElementById(`otp-digit-${index + 1}`);
      if (next) next.focus();
    }
  }

  function handleKeyDown(index, event) {
    if (event.key === "Backspace" && !digits[index].trim() && index > 0) {
      const prev = document.getElementById(`otp-digit-${index - 1}`);
      if (prev) prev.focus();
    }
  }

  function handlePaste(event) {
    event.preventDefault();
    const pasted = event.clipboardData
      .getData("text")
      .replace(/\D/g, "")
      .slice(0, 6);
    if (pasted) onChange(pasted);
  }

  return (
    <div className="grid grid-cols-6 gap-2" onPaste={handlePaste}>
      {digits.map((digit, index) => (
        <input
          key={index}
          id={`otp-digit-${index}`}
          type="text"
          inputMode="numeric"
          maxLength={1}
          disabled={disabled}
          value={digit.trim()}
          onChange={(event) => handleChange(index, event.target.value)}
          onKeyDown={(event) => handleKeyDown(index, event)}
          aria-label={`Digit ${index + 1}`}
          className="snip-input font-mono-code h-12 text-center text-lg font-medium"
        />
      ))}
    </div>
  );
}

export default OtpInput;
