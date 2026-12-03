"use client";

import { useRouter } from "next/navigation";

import { ConfirmButton } from "@/components/ui/ConfirmButton";
import { t } from "@/i18n";

/** The way into a photographer's photos: one deliberate step, never a side effect of a click on their name. */
export function OpenSpaceButton({ id, name }: { id: string; name: string }) {
  const router = useRouter();
  const p = t.userPage.profile;
  return (
    <ConfirmButton
      className="btn btn-ghost"
      icon="eye"
      title={p.openConfirmTitle(name)}
      body={p.openConfirmBody}
      confirmLabel={p.openConfirm}
      onConfirm={() => router.push(`/admin/users/${id}/space`)}
    >
      {p.openSpace}
    </ConfirmButton>
  );
}
