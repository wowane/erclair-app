"use client";

import { useState } from "react";

import { type Failure, failureOf } from "@/lib/api/client";

/** One async action (a form submission, a button) and its state: `busy` while it runs, `error` (message and the
 *  form field it is about) when it fails, `done` once it succeeded. Starting a run clears the previous outcome. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Failure | null>(null);
  const [done, setDone] = useState(false);

  /** Runs `action`; resolves to whether it succeeded (a failure is kept in `error`, never thrown). */
  async function run(action: () => Promise<unknown>): Promise<boolean> {
    setBusy(true);
    setError(null);
    setDone(false);
    try {
      await action();
      setDone(true);
      return true;
    } catch (err) {
      setError(failureOf(err));
      return false;
    } finally {
      setBusy(false);
    }
  }

  return {
    busy,
    error,
    done,
    run,
    /** Forget the last outcome (the form was edited again). */
    reset: () => {
      setError(null);
      setDone(false);
    },
    /** A failure found before any call (a confirmation that does not match). */
    fail: (failure: Failure) => {
      setDone(false);
      setError(failure);
    },
    /** The message to show under `field`, when the last failure is about it. */
    fieldError: (field: string) => (error?.field === field ? error.message : null),
    /** The failure that names no field: shown at the top of the form. */
    formError: error && !error.field ? error.message : null,
  };
}
