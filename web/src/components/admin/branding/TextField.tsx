"use client";

export function TextField({
  id,
  label,
  hint,
  error,
  value,
  maxLength,
  placeholder,
  onChange,
}: {
  id: string;
  label: string;
  hint?: string;
  error: string | null;
  value: string;
  maxLength: number;
  placeholder?: string;
  onChange: (value: string) => void;
}) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        className="input"
        value={value}
        maxLength={maxLength}
        placeholder={placeholder}
        aria-invalid={!!error}
        aria-describedby={hint || error ? `${id}-hint` : undefined}
        onChange={(e) => onChange(e.target.value)}
      />
      {(error || hint) && (
        <span className={error ? "error" : "hint"} id={`${id}-hint`}>
          {error ?? hint}
        </span>
      )}
    </div>
  );
}
