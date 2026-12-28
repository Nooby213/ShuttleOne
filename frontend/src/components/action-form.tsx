"use client";

import { unstable_rethrow } from "next/navigation";
import { type ReactNode, type SubmitEvent, useState, useTransition } from "react";

export type FormAction = (form: FormData) => Promise<string | null>;

/**
 * A form for a server action that returns a message when it refuses. Unlike a plain `action`, it
 * keeps what was typed after a refusal, so a long pasted list is not lost.
 */
export function ActionForm({
  action,
  children,
  className,
  clear = false,
  label,
}: {
  action: FormAction;
  children: ReactNode;
  className?: string;
  /** Empties the form after it worked, for forms that add one thing after another. */
  clear?: boolean;
  label?: string;
}) {
  const [message, setMessage] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form, event.nativeEvent.submitter);
    startTransition(async () => {
      let refusal: string | null;
      try {
        refusal = await action(data);
      } catch (error) {
        unstable_rethrow(error); // a redirect arrives as an error
        refusal = "저장하지 못했어요. 잠시 후 다시 시도해 주세요.";
      }
      setMessage(refusal);
      if (clear && refusal === null) form.reset();
    });
  }

  return (
    <form onSubmit={submit} aria-label={label}>
      <fieldset disabled={pending} className={`min-w-0 disabled:opacity-60 ${className ?? ""}`}>
        {children}
      </fieldset>
      <p role="alert" className="mt-1 font-bold text-red-700 empty:hidden">
        {message}
      </p>
    </form>
  );
}
