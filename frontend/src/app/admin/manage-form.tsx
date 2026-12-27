"use client";

import { type ReactNode, useActionState } from "react";

import { manage } from "./actions";

/** Turns the submit buttons inside it into management actions. */
export function ManageForm({ children }: { children: ReactNode }) {
  const [message, action, pending] = useActionState(manage, null);
  return (
    <form action={action}>
      <fieldset disabled={pending} className="min-w-0 disabled:opacity-60">
        {children}
      </fieldset>
      <p role="status" className="font-bold">
        {message}
      </p>
    </form>
  );
}
