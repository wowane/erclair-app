"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ConfirmButton } from "@/components/ui/ConfirmButton";
import { CopyField } from "@/components/ui/CopyField";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";
import type { User } from "@/lib/api/types";
import { toast } from "@/lib/toast";

export function UserActions({ user }: { user: User }) {
  const router = useRouter();
  const [webPassword, setWebPassword] = useState<string | null>(null);
  const u = t.userPage;

  return (
    <section className="card danger-zone" aria-labelledby="manage-title">
      <h2 id="manage-title" style={{ marginBottom: 4 }}>
        {u.manage}
      </h2>

      <div className="action-row">
        <div className="txt">
          <strong>{u.webPwTitle}</strong>
          <span className="muted small">{u.webPwText}</span>
        </div>
        <ConfirmButton
          className="btn btn-ghost"
          icon="key"
          title={u.webPwConfirmTitle}
          body={u.webPwConfirmBody(user.name)}
          confirmLabel={u.reset}
          onConfirm={async () => {
            const r = await call<{ web_password: string }>("POST", `/admin/users/${user.id}/web-password`);
            setWebPassword(r.web_password);
          }}
        >
          {u.reset}
        </ConfirmButton>
      </div>
      {webPassword && (
        <div className="creds" style={{ paddingBottom: 14 }}>
          <CopyField k={u.newPassword} value={webPassword} fresh />
        </div>
      )}

      <div className="action-row" id="user-mfa">
        <div className="txt">
          <strong>{t.mfa.admin.title}</strong>
          <span className="muted small">{t.mfa.admin.text}</span>
        </div>
        <ConfirmButton
          className="btn btn-ghost"
          icon="lock"
          title={t.mfa.admin.confirmTitle(user.name)}
          body={t.mfa.admin.confirmBody}
          confirmLabel={t.mfa.admin.reset}
          onConfirm={async () => {
            await call("DELETE", `/admin/users/${user.id}/mfa`);
            toast.success(t.mfa.admin.done);
          }}
        >
          {t.mfa.admin.reset}
        </ConfirmButton>
      </div>

      <div className="action-row">
        <div className="txt">
          <strong>{user.disabled ? u.reactivateTitle : u.suspendTitle}</strong>
          <span className="muted small">{user.disabled ? u.reactivateText : u.suspendText}</span>
        </div>
        <ConfirmButton
          className={user.disabled ? "btn" : "btn btn-ghost"}
          icon={user.disabled ? "play" : "pause"}
          title={user.disabled ? u.reactivateConfirm(user.name) : u.suspendConfirm(user.name)}
          body={user.disabled ? u.reactivateBody : u.suspendBody}
          confirmLabel={user.disabled ? u.reactivate : u.suspend}
          onConfirm={async () => {
            await call("PATCH", `/admin/users/${user.id}`, { disabled: !user.disabled });
            toast.success(user.disabled ? u.reactivatedToast : u.suspendedToast);
            router.refresh();
          }}
        >
          {user.disabled ? u.reactivate : u.suspend}
        </ConfirmButton>
      </div>

      <div className="action-row">
        <div className="txt">
          <strong>{u.deleteTitle}</strong>
          <span className="muted small">{u.deleteText}</span>
        </div>
        <ConfirmButton
          className="btn btn-danger"
          icon="trash"
          title={u.deleteConfirm(user.name)}
          body={u.deleteBody(user.ftp_username ?? "")}
          confirmLabel={u.deleteForever}
          danger
          onConfirm={async () => {
            await call("DELETE", `/admin/users/${user.id}`);
            router.push("/admin/settings/photographers");
            router.refresh();
          }}
        >
          {u.delete}
        </ConfirmButton>
      </div>
      <p className="small muted note">
        <Icon name="info" />
        {u.note}
      </p>
    </section>
  );
}
