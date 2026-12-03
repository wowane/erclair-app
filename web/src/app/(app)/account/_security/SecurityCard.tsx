"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { ApiError, call } from "@/lib/api/client";
import type { MfaStatus } from "@/lib/api/types";
import { type CreationOptionsJson, createPasskey, PasskeyCancelled, passkeysSupported } from "@/lib/webauthn";
import { EmailMethod } from "./EmailMethod";
import { PasskeysMethod } from "./PasskeysMethod";
import { type Ask, OnOff, PasswordDialog } from "./parts";
import { RecoveryCodes } from "./RecoveryCodes";
import { TotpMethod } from "./TotpMethod";

type Enrolled = { recovery_codes: string[] | null };

/** Second factors of the signed-in account: authenticator app, passkeys and security keys, e-mailed code, recovery
 *  codes. Every change opens one dialog asking for the current password (the API enforces it).
 *  State lives here; each method renders itself from props (`TotpMethod`, `PasskeysMethod`, `EmailMethod`…). */
export function SecurityCard({ initial }: { initial: MfaStatus }) {
  const m = t.mfa;
  const router = useRouter();
  const act = useAction();
  const [status, setStatus] = useState(initial);
  const [password, setPassword] = useState("");
  const [ask, setAsk] = useState<Ask | null>(null);
  const [totp, setTotp] = useState<{ secret: string; uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [emailSent, setEmailSent] = useState(false);
  const [passkeyName, setPasskeyName] = useState("");
  const [codes, setCodes] = useState<string[] | null>(null);
  const [supported, setSupported] = useState(true);
  const [opened, setOpened] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const prompt = useAction();

  useEffect(() => setSupported(passkeysSupported()), []);

  useEffect(() => {
    const d = dialog.current;
    if (ask && d && !d.open) d.showModal();
  }, [ask]);

  /** Opens the password dialog; `run` gets the password once it is typed. */
  function needPassword(next: Ask) {
    setPassword("");
    prompt.reset();
    setAsk(next);
  }

  function closePrompt() {
    dialog.current?.close();
    setAsk(null);
    setPassword("");
    prompt.reset();
  }

  async function submitPrompt() {
    if (!ask || !password) return;
    if (await prompt.run(() => ask.run(password))) closePrompt();
  }

  async function refresh() {
    setStatus(await call<MfaStatus>("GET", "/me/mfa"));
    router.refresh(); // the shell unlocks when the requirement is met
  }

  /** A factor was turned on: forget the password and the code, show the recovery codes when they came with it. */
  async function enrolled(r: Enrolled) {
    setCode("");
    setTotp(null);
    setEmailSent(false);
    setPasskeyName("");
    if (r.recovery_codes) setCodes(r.recovery_codes);
    await refresh();
  }

  /** A factor was turned off, or the codes were drawn again. */
  async function changed() {
    await refresh();
  }

  const startTotp = () =>
    needPassword({
      title: m.totpAskTitle,
      body: m.askBody,
      confirm: m.askContinue,
      run: async (password) => setTotp(await call("POST", "/me/mfa/totp", { password })),
    });
  const confirmTotp = () =>
    act.run(async () => enrolled(await call<Enrolled>("POST", "/me/mfa/totp/confirm", { code })));

  const addPasskey = () =>
    needPassword({
      title: m.passkeys.addTitle,
      body: m.askBody,
      confirm: m.askContinue,
      run: async (password) => {
        const options = await call<CreationOptionsJson>("POST", "/me/mfa/passkeys/options", { password });
        let credential: Awaited<ReturnType<typeof createPasskey>>;
        try {
          credential = await createPasskey(options);
        } catch (err) {
          if (err instanceof PasskeyCancelled) throw new ApiError(0, "cancelled", m.passkeys.cancelled);
          throw err;
        }
        const name = passkeyName.trim() || m.passkeys.defaultName;
        await enrolled(await call<Enrolled>("POST", "/me/mfa/passkeys", { name, credential }));
      },
    });

  const askEmail = () =>
    needPassword({
      title: m.email.title,
      body: m.askBody,
      confirm: m.askContinue,
      run: sendEmail,
    });
  const sendEmail = async (password: string) => {
    await call("POST", "/me/mfa/email", { password });
    setEmailSent(true);
  };
  const confirmEmail = () =>
    act.run(async () => enrolled(await call<Enrolled>("POST", "/me/mfa/email/confirm", { code })));

  const remove = (path: string) => async (password: string) => {
    await call("DELETE", path, { password });
    await changed();
  };

  const askRemove = (path: string, title: string, body: string, confirm: string) => () =>
    needPassword({ title, body, confirm, danger: true, run: remove(path) });

  /** The switch is on while a method exists, or while the person is setting the first one up. */
  const on = status.enabled || opened;

  function pick(next: boolean) {
    if (next === on) return;
    if (next) setOpened(true);
    else if (!status.enabled) setOpened(false);
    else if (!status.required)
      needPassword({
        title: m.offTitle,
        body: m.offBody,
        confirm: m.offConfirm,
        danger: true,
        run: turnOff,
      });
  }

  /** Turning the switch off removes every method: the last removal drops the recovery codes. */
  async function turnOff(password: string) {
    if (status.totp) await call("DELETE", "/me/mfa/totp", { password });
    for (const p of status.passkeys) await call("DELETE", `/me/mfa/passkeys/${p.id}`, { password });
    if (status.email.enabled) await call("DELETE", "/me/mfa/email", { password });
    setOpened(false);
    setCodes(null);
    await changed();
  }

  /** On while enabled, or while the code that will enable it is awaited; off again cancels or asks to confirm. */
  const emailOn = status.email.enabled || emailSent;

  function pickEmail(next: boolean) {
    if (next === emailOn) return;
    if (next) askEmail();
    else if (status.email.enabled)
      askRemove("/me/mfa/email", m.email.removeTitle, m.email.removeBody, m.email.remove)();
    else {
      setEmailSent(false);
      setCode("");
    }
  }

  const regenerate = () =>
    needPassword({
      title: m.recovery.generate,
      body: m.recovery.generateWarn,
      confirm: m.recovery.generate,
      run: async (password) => {
        const r = await call<{ recovery_codes: string[] }>("POST", "/me/mfa/recovery-codes", { password });
        setCodes(r.recovery_codes);
        await changed();
      },
    });

  const passwordError = prompt.fieldError("password");
  const codeError = act.fieldError("code");
  const passkeyBlocked = !supported ? m.passkeys.unsupported : status.passkeys_available ? null : m.passkeys.needsHttps;
  const emailBlocked =
    status.email.available || status.email.enabled ? null : status.email.address ? m.email.noMail : m.email.noAddress;

  return (
    <section className="card stack" id="security" aria-labelledby="security-title">
      <div className="card-head" style={{ marginBottom: 0 }}>
        <div>
          <h2 id="security-title">{m.title}</h2>
          <p className="muted small" style={{ marginTop: 4 }}>
            {m.lede}
          </p>
        </div>
        <OnOff
          id="mfa-switch"
          label={m.switchLabel}
          value={on}
          onPick={pick}
          disabled={(v) => act.busy || (!v && status.required && status.enabled)}
          offTitle={status.required ? m.offLocked : undefined}
        />
      </div>

      {status.setup_required && (
        <div className="alert" role="alert" id="mfa-required">
          <Icon name="lock" />
          <span>
            <strong>{m.requiredTitle}</strong>
            <br />
            {m.requiredText}
          </span>
        </div>
      )}
      {act.formError && (
        <p className="alert" role="alert">
          <Icon name="alert" />
          {act.formError}
        </p>
      )}

      {on && (
        <div className="stack mfa-panel" id="mfa-panel">
          {codes && <RecoveryCodes codes={codes} onDone={() => setCodes(null)} />}

          <TotpMethod
            enabled={status.totp}
            setup={totp}
            code={code}
            codeError={codeError}
            busy={act.busy}
            onCode={setCode}
            onStart={startTotp}
            onConfirm={confirmTotp}
            onCancel={() => setTotp(null)}
            onRemove={askRemove("/me/mfa/totp", m.totp.removeTitle, m.totp.removeBody, m.totp.remove)}
          />

          <PasskeysMethod
            passkeys={status.passkeys}
            blocked={passkeyBlocked}
            name={passkeyName}
            busy={act.busy}
            onName={setPasskeyName}
            onAdd={addPasskey}
            onRemove={(p) =>
              askRemove(
                `/me/mfa/passkeys/${p.id}`,
                m.passkeys.removeTitle(p.name),
                m.passkeys.removeBody,
                m.passkeys.remove,
              )()
            }
          />

          <EmailMethod
            email={status.email}
            on={emailOn}
            sent={emailSent}
            blocked={emailBlocked}
            code={code}
            codeError={codeError}
            busy={act.busy}
            onPick={pickEmail}
            onCode={setCode}
            onResend={askEmail}
            onConfirm={confirmEmail}
          />

          {status.enabled && (
            <div className="mfa-method" id="mfa-recovery">
              <div className="action-row">
                <div className="txt">
                  <strong>{m.recovery.title}</strong>
                  <span className="muted small">
                    {m.recovery.hint} {m.recovery.remaining(status.recovery_remaining)}.
                  </span>
                </div>
                <button type="button" className="btn btn-ghost" id="mfa-recovery-generate" onClick={regenerate}>
                  <Icon name="refresh" />
                  {m.recovery.generate}
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      <PasswordDialog
        dialog={dialog}
        ask={ask}
        password={password}
        error={passwordError}
        formError={prompt.formError}
        busy={prompt.busy}
        onPassword={setPassword}
        onSubmit={() => void submitPrompt()}
        onClose={closePrompt}
      />
    </section>
  );
}
