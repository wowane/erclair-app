"use client";

import { useState } from "react";
import { ConfirmButton } from "@/components/ui/ConfirmButton";
import { CopyField } from "@/components/ui/CopyField";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";
import type { Space } from "@/lib/api/types";
import { ago } from "@/lib/format";
import { CameraHelp } from "./CameraHelp";

const LIVE_WINDOW_MS = 10 * 60 * 1000;

export function FtpStatusPill({ ftp, disabled }: { ftp: Space["ftp"]; disabled: boolean }) {
  if (disabled || ftp.enabled === false)
    return (
      <span className="pill pill-danger">
        <span className="dot" />
        {t.ftp.suspended}
      </span>
    );
  if (!ftp.last_login)
    return (
      <span className="pill pill-off">
        <span className="dot" />
        {t.ftp.waiting}
      </span>
    );
  const live = Date.now() - new Date(ftp.last_login).getTime() < LIVE_WINDOW_MS;
  return (
    <span className={`pill ${live ? "pill-live" : "pill-off"}`} suppressHydrationWarning>
      <span className="dot" />
      {live ? t.ftp.connected : t.ftp.seen} {ago(ftp.last_login)}
    </span>
  );
}

export function FtpCard({
  space,
  rotatePath,
  self,
  help = true,
  status = true,
}: {
  space: Space;
  rotatePath: string;
  self: boolean;
  /** Show the "?" opening the camera setup help (hidden on the full setup page). */
  help?: boolean;
  /** The connection pill; the space shows the camera's state on the import route instead. */
  status?: boolean;
}) {
  const { ftp, user } = space;
  const [password, setPassword] = useState<string | null>(null);
  const protocol = ftp.protocol ? t.ftp.protocols[ftp.protocol] : null;
  // FTPS asks the camera one more question (explicit or implicit TLS): shown as a quiet tag next to the protocol.
  const tls = ftp.protocol === "ftps" || ftp.protocol === "ftps_implicit" ? t.ftp.tls[ftp.protocol] : null;

  async function rotate() {
    const r = await call<{ ftp_password: string }>("POST", rotatePath);
    setPassword(r.ftp_password);
  }

  return (
    <section className={`card ftp-card on-dark${help ? " has-help" : ""}`} aria-labelledby="ftp-title">
      {help && <CameraHelp />}
      <div className="card-head">
        <div>
          <h2 id="ftp-title">{t.ftp.title}</h2>
          <p className="muted small" style={{ marginTop: 4 }}>
            {t.ftp.subtitle}
          </p>
        </div>
        {status && <FtpStatusPill ftp={ftp} disabled={user.disabled} />}
      </div>

      <div className="ftp-fields">
        <CopyField k={t.ftp.server} value={ftp.host} />
        <CopyField k={t.ftp.port} value={String(ftp.port)} />
        <CopyField k={t.ftp.username} value={ftp.username ?? ""} />
        {password ? (
          <CopyField k={t.ftp.password} value={password} fresh />
        ) : (
          <CopyField k={t.ftp.password} value="" display="••••••••••••••••" masked />
        )}
        <CopyField k={t.ftp.mode} value={t.ftp.passive} />
        {protocol && (
          <CopyField
            k={t.ftp.protocol}
            value={protocol}
            display={
              tls ? (
                <>
                  {protocol} <span className="ftp-tls">{tls}</span>
                </>
              ) : undefined
            }
          />
        )}
      </div>

      <div style={{ marginTop: 16 }} className="stack">
        {password ? (
          <p className="alert alert-warn" role="status">
            <Icon name="key" />
            <span>{t.ftp.newPasswordShown}</span>
          </p>
        ) : (
          <p className="muted small">{t.ftp.passwordHint}</p>
        )}
        <div>
          <ConfirmButton
            className="btn btn-ghost btn-sm"
            icon="refresh"
            title={t.ftp.rotateTitle}
            body={t.ftp.rotateBody(self)}
            confirmLabel={t.ftp.rotateConfirm}
            onConfirm={rotate}
          >
            {t.ftp.rotateButton}
          </ConfirmButton>
        </div>
      </div>
    </section>
  );
}
