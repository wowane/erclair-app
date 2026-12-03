"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { BrandSymbol } from "@/components/brand/BrandMark";
import { FtpStatusPill } from "@/components/space/FtpCard";
import { Avatar } from "@/components/ui/Avatar";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { AdminUserRow, Space } from "@/lib/api/types";
import { bytes, num, plural } from "@/lib/format";

type Filter = "all" | "active" | "disabled";

function asSpaceFtp(u: AdminUserRow): Space["ftp"] {
  return {
    ...(u.ftp ?? { exists: false }),
    host: "",
    port: 0,
    username: u.ftp_username,
    directory: "/",
    mode: "",
    protocol: null,
    allowed_formats: [],
  };
}

export function UserList({ users }: { users: AdminUserRow[] }) {
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<Filter>("all");

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return users.filter((u) => {
      if (filter === "active" && u.disabled) return false;
      if (filter === "disabled" && !u.disabled) return false;
      if (!needle) return true;
      return [u.name, u.login, u.email ?? "", u.ftp_username ?? ""].some((s) => s.toLowerCase().includes(needle));
    });
  }, [users, q, filter]);

  if (users.length === 0)
    return (
      <div className="card empty">
        <BrandSymbol size={64} />
        <h3>{t.admin.emptyTitle}</h3>
        <p>{t.admin.emptyText}</p>
        <Link href="/admin/new" className="btn">
          <Icon name="plus" />
          {t.admin.add}
        </Link>
      </div>
    );

  return (
    <section className="stack" aria-label={t.admin.title}>
      <div className="toolbar">
        <div className="input-prefix">
          <Icon name="search" />
          <input
            className="input"
            type="search"
            placeholder={t.admin.search}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            aria-label={t.admin.searchLabel}
          />
        </div>
        <div className="seg" role="group" aria-label={t.admin.filter}>
          {(["all", "active", "disabled"] as const).map((k) => (
            <button key={k} type="button" aria-pressed={filter === k} onClick={() => setFilter(k)}>
              {t.admin.filters[k]}
            </button>
          ))}
        </div>
      </div>

      <div className="ulist">
        <div className="ulist-head" aria-hidden="true">
          <span className="sp" />
          <span>{t.admin.cols.photographer}</span>
          <span>{t.admin.cols.ftp}</span>
          <span>{t.admin.cols.photos}</span>
          <span>{t.admin.cols.camera}</span>
          <span style={{ width: 18 }} />
        </div>
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {shown.map((u) => (
            <li key={u.id}>
              <Link href={`/admin/users/${u.id}`} className="urow">
                <Avatar user={u} className={u.disabled ? "muted-av" : ""} />
                <span style={{ minWidth: 0 }}>
                  <span className="name" style={{ display: "block" }}>
                    {u.name}
                  </span>
                  <span className="sub" style={{ display: "block" }}>
                    {u.login}
                  </span>
                  <span className="meta-m">
                    <FtpStatusPill ftp={asSpaceFtp(u)} disabled={u.disabled} />
                    <span className="small muted">{plural(u.photos.count, t.plural.photo)}</span>
                  </span>
                </span>
                <span className="cols">
                  <span className="mono" style={{ overflow: "hidden", textOverflow: "ellipsis" }}>
                    {u.ftp_username}
                  </span>
                  <span>
                    <strong>{num(u.photos.count)}</strong>
                    <span className="small muted" style={{ display: "block" }}>
                      {bytes(u.photos.bytes)}
                    </span>
                  </span>
                  <span>
                    <FtpStatusPill ftp={asSpaceFtp(u)} disabled={u.disabled} />
                  </span>
                </span>
                <Icon name="chevronRight" className="chev" />
              </Link>
            </li>
          ))}
        </ul>
        {shown.length === 0 && (
          <p className="muted" style={{ padding: 20, textAlign: "center" }}>
            {t.admin.noResults}
          </p>
        )}
      </div>
    </section>
  );
}
