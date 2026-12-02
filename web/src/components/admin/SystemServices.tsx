"use client";

import { useEffect, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { ConfigEntry, ServiceInfo } from "@/lib/api/types";
import { byGroup } from "@/lib/config";

/** One service on the system page. `info` is null for a worker that never reported itself. */
export type ServicePanel = {
  key: string; // web, api, worker-<host>, worker-none
  title: string;
  hint: string;
  info: ServiceInfo | null;
  online: boolean;
  status?: string;
};

/** Services as tabs (status and version at a glance), then the selected one's configuration. */
export function SystemServices({ panels }: { panels: ServicePanel[] }) {
  const [selected, setSelected] = useState(panels[0].key);
  // A link such as /admin/system#worker-abc opens that service.
  useEffect(() => {
    const key = window.location.hash.slice(1);
    if (panels.some((p) => p.key === key)) setSelected(key);
  }, [panels]);
  const panel = panels.find((p) => p.key === selected) ?? panels[0];

  function select(key: string) {
    setSelected(key);
    history.replaceState(null, "", `#${key}`);
  }

  return (
    <>
      <div className="service-tiles" role="tablist" aria-label={t.system.overview}>
        {panels.map((p) => (
          <button
            key={p.key}
            type="button"
            role="tab"
            id={`tab-${p.key}`}
            aria-selected={p.key === panel.key}
            aria-controls={`service-${p.key}`}
            data-online={p.online}
            className="service-tile"
            onClick={() => select(p.key)}
          >
            <span className={`status-dot ${p.online ? "up" : "down"}`} aria-hidden="true" />
            <span className="service-tile-body">
              <strong>{p.title}</strong>
              <span className="muted small">{p.online ? t.system.online : t.system.offline}</span>
            </span>
            {p.info && <span className="pill pill-fmt mono service-version">{p.info.version}</span>}
          </button>
        ))}
      </div>

      <section
        className="card service"
        role="tabpanel"
        id={`service-${panel.key}`}
        aria-labelledby={`tab-${panel.key}`}
      >
        <div className="service-head">
          <h2 className="service-title">{panel.title}</h2>
          <p className="muted small">{panel.hint}</p>
          {panel.status && <p className="muted small">{panel.status}</p>}
        </div>
        {panel.info ? (
          byGroup(panel.info.config).map(([group, entries]) => (
            <div key={group} className="config-group">
              <h3>{t.system.groups[group] ?? group}</h3>
              <dl className="config">
                {entries.map((e) => (
                  <div key={e.name} data-name={e.name}>
                    <dt className="mono">{e.name}</dt>
                    <dd>
                      <ConfigValue entry={e} />
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          ))
        ) : (
          <p className="alert alert-warn">
            <Icon name="alert" />
            {t.system.noWorker}
          </p>
        )}
      </section>
    </>
  );
}

function ConfigValue({ entry: e }: { entry: ConfigEntry }) {
  const byDefault = e.default && (
    <span className="pill pill-off config-default" title={t.system.byDefaultHint}>
      {t.system.byDefault}
    </span>
  );
  if (e.secret) {
    return (
      <>
        <span className={`config-secret ${e.set ? "" : "unset"}`}>
          <Icon name="lock" />
          {e.set ? t.system.secretSet : t.system.secretUnset}
        </span>
        {byDefault}
      </>
    );
  }
  return (
    <>
      <span className={`mono config-value ${e.value ? "" : "muted"}`}>
        {e.value === "" ? t.system.empty : (e.value ?? t.system.missing)}
      </span>
      {byDefault}
    </>
  );
}
