"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { phoneOs } from "@/lib/device";

type Step = { title: string; path?: string[]; text?: string };
type Tab = "phone" | "camera";
type Os = "ios" | "android";

function Steps({ steps }: { steps: Step[] }) {
  return (
    <ol className="steps">
      {steps.map((step) => (
        <li key={step.title}>
          <div>
            <strong>{step.title}</strong>
            {step.path && (
              <span className="path">
                {step.path.map((it) => (
                  <span key={it}>{it}</span>
                ))}
              </span>
            )}
            {step.text && (
              <p className="muted small" style={{ marginTop: step.path ? 4 : 0 }}>
                {step.text}
              </p>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}

function Segments<T extends string>({
  label,
  value,
  options,
  onChange,
  idPrefix,
}: {
  label: string;
  value: T;
  options: { id: T; label: string; icon?: "smartphone" | "camera" }[];
  onChange: (v: T) => void;
  idPrefix: string;
}) {
  return (
    <div className="seg" role="tablist" aria-label={label}>
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          role="tab"
          id={`${idPrefix}-${o.id}`}
          aria-selected={value === o.id}
          onClick={() => onChange(o.id)}
        >
          {o.icon && <Icon name={o.icon} />}
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** The FTP card's "?": a sheet with the two things to do, in order: share the phone's connection, then
 *  fill in the camera. The full page (brand manuals) stays one tap away. */
export function CameraHelp() {
  const ref = useRef<HTMLDialogElement>(null);
  const [tab, setTab] = useState<Tab>("phone");
  const [os, setOs] = useState<Os>("ios");
  // Read when the sheet opens (never during render: the server has no user agent): a phone only sees its own system.
  const [detected, setDetected] = useState<Os | null>(null);
  const h = t.guide.helpSheet;

  return (
    <>
      <button
        type="button"
        className="btn btn-quiet btn-icon help-link"
        id="ftp-help"
        title={t.guide.help}
        aria-label={t.guide.help}
        onClick={() => {
          const found = phoneOs(navigator.userAgent, navigator.maxTouchPoints);
          setDetected(found);
          if (found) setOs(found);
          ref.current?.showModal();
        }}
      >
        <Icon name="help" />
      </button>
      <dialog ref={ref} className="modal help-modal" aria-labelledby="help-title">
        <div className="body">
          <div className="help-head">
            <h2 id="help-title">{t.guide.title}</h2>
            <button
              type="button"
              className="btn btn-quiet btn-icon"
              onClick={() => ref.current?.close()}
              aria-label={h.close}
            >
              <Icon name="close" />
            </button>
          </div>
          <Segments
            label={h.tabs}
            idPrefix="help-tab"
            value={tab}
            onChange={setTab}
            options={[
              { id: "phone", label: `1 · ${h.phone}`, icon: "smartphone" },
              { id: "camera", label: `2 · ${h.camera}`, icon: "camera" },
            ]}
          />

          {tab === "phone" ? (
            <div className="stack help-panel" role="tabpanel" aria-labelledby="help-tab-phone">
              <p className="muted">{h.phoneLede}</p>
              {!detected && (
                <Segments
                  label={h.phone}
                  idPrefix="help-os"
                  value={os}
                  onChange={setOs}
                  options={[
                    { id: "ios", label: h.ios },
                    { id: "android", label: h.android },
                  ]}
                />
              )}
              <Steps steps={os === "ios" ? h.iosSteps : h.androidSteps} />
              <button type="button" className="btn" onClick={() => setTab("camera")}>
                {h.phoneNext}
              </button>
            </div>
          ) : (
            <div className="stack help-panel" role="tabpanel" aria-labelledby="help-tab-camera">
              <p className="muted">{h.cameraLede}</p>
              <Steps steps={h.cameraSteps} />
              <Link href="/space/camera" className="btn btn-ghost">
                {h.manuals}
                <Icon name="external" />
              </Link>
            </div>
          )}
        </div>
      </dialog>
    </>
  );
}
