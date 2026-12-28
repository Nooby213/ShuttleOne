export function Logo() {
  return (
    <span className="flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className="size-8" aria-hidden="true">
        <path d="M5 5 L16 21 M12 3 L17 20 M20 3 L18.5 20" stroke="#fff" strokeWidth="2.4" />
        <path d="M5 5 Q13 1 20 3" stroke="#fff" strokeWidth="2.4" fill="none" />
        <path d="M8 10 L19 9" stroke="#fff" strokeWidth="1.8" />
        <circle cx="19" cy="25" r="5" fill="var(--color-mint)" />
      </svg>
      <span className="text-lg whitespace-nowrap max-[359px]:sr-only font-extrabold tracking-tight">
        Shuttle<span className="text-mint">One</span>
      </span>
    </span>
  );
}
