export type Role = "admin" | "photographer";

export type User = {
  id: string;
  login: string;
  email: string | null;
  name: string;
  role: Role;
  ftp_username: string | null;
  disabled: boolean;
  /** Signed URL of the profile photo (5 minutes), null = initials. */
  avatar_url: string | null;
  /** Public profile, shown to guests of the photographer's shared albums. */
  bio: string | null;
  /** Typed links (see lib/profile.ts): phone, e-mail, website, Instagram… */
  links: ProfileLink[];
  created_at: string | null;
  /** Only on the signed-in user (`/auth/me`): the deployment requires a second factor and this account has none. */
  mfa_setup_required?: boolean;
  /** Only on the signed-in user (`/auth/me`): the version of the API answering. */
  api_version?: string;
};

export type MfaMethod = "passkey" | "totp" | "email" | "recovery";

/** The answer to a correct password when the account has a second factor: nothing is signed in yet. */
export type LoginStep = {
  mfa_required: true;
  mfa_token: string;
  methods: MfaMethod[];
  passkey_options: import("@/lib/webauthn").RequestOptionsJson | null;
  email_hint: string | null;
};

export type Passkey = { id: string; name: string; created_at: string; last_used_at: string | null };

/** `/api/me/mfa`: which second factors the account has. */
export type MfaStatus = {
  enabled: boolean;
  required: boolean;
  setup_required: boolean;
  totp: boolean;
  passkeys: Passkey[];
  passkeys_available: boolean;
  email: { enabled: boolean; address: string | null; available: boolean };
  recovery_remaining: number;
};

export type FtpStatus = {
  exists: boolean;
  enabled?: boolean;
  last_login?: string | null;
  used_bytes?: number;
  used_files?: number;
};

export type PhotoFormat = "jpeg" | "raw";

/** `processing`: stored, derivatives being built. `failed`: stored, but no preview (e.g. unknown RAW). */
export type PhotoStatus = "processing" | "ready" | "failed";

export type Photo = {
  id: string;
  name: string;
  ftp_path: string;
  format: PhotoFormat;
  size_bytes: number;
  status: PhotoStatus;
  has_thumb: boolean;
  has_web: boolean;
  blurhash: string | null;
  /** Display size, orientation applied. */
  width: number | null;
  height: number | null;
  taken_at: string | null;
  camera: string | null;
  lens: string | null;
  /** Exposure settings from EXIF: mm, f-number, seconds. */
  focal_length: number | null;
  aperture: number | null;
  exposure_time: number | null;
  iso: number | null;
  album_id: string | null;
  received_at: string;
  /** Gallery order: capture time, else reception time. */
  sort_at: string;
  created_at: string;
};

export type PhotoStats = { count: number; bytes: number; last_at: string | null };

export type FtpProtocol = "ftp" | "ftps" | "ftps_implicit";

export type Space = {
  user: User;
  ftp: FtpStatus & {
    host: string;
    port: number;
    username: string | null;
    directory: string;
    mode: string;
    /** What the camera must choose, read from SFTPGo; null when SFTPGo cannot say. */
    protocol: FtpProtocol | null;
    allowed_formats: string[];
  };
  pending: { path: string; size_bytes: number; uploaded_at: string }[];
  photos: PhotoStats & { recent: Photo[] };
  import: ImportSettings;
  live_album: { id: string; name: string } | null;
  /** Latest imports, newest first (see ImportLog). */
  imports: ImportSummary[];
  /** Latest files received, newest first: the space's feed, under their import. */
  recent_files: ImportFile[];
};

/** What the worker did with an uploaded file. */
export type ImportOutcome = "stored" | "duplicate" | "rejected";

/** A run of uploads with no pause longer than `ImportLog.gap_minutes`. */
export type ImportSummary = {
  /** Its first file's event id: pass it to `/imports/<id>/files`. */
  id: string;
  started_at: string;
  ended_at: string;
  /** Its last file is recent: the camera may still be sending. */
  live: boolean;
  counts: {
    total: number;
    stored: number;
    duplicate: number;
    rejected: number;
    /** Stored JPEGs shrunk by the import preset. */
    fitted: number;
    /** Stored, then deleted by the photographer. */
    deleted: number;
    processing: number;
    failed: number;
  };
  received_bytes: number;
  stored_bytes: number;
  cameras: string[];
  /** Albums its photos are in now; `in_roll`: some are in the camera roll. */
  albums: { id: string; name: string }[];
  in_roll: boolean;
  /** Up to five of its photos, newest first. */
  previews: Photo[];
};

export type AuditEvent = {
  id: number;
  at: string;
  action: string;
  outcome: "success" | "failure" | "denied";
  actor_id: string | null;
  actor_login: string | null;
  target_id: string | null;
  target_login: string | null;
  ip: string | null;
  user_agent: string | null;
  detail: Record<string, unknown> | null;
};

export type AuditPage = { events: AuditEvent[]; actions: string[]; next_cursor: string | null };

export type ImportLog = { gap_minutes: number; imports: ImportSummary[]; next_before: string | null };

export type ImportFile = {
  id: string;
  received_at: string;
  name: string;
  ftp_path: string;
  /** As uploaded; `stored_bytes` is smaller when the import preset fitted the JPEG. */
  size_bytes: number;
  stored_bytes: number | null;
  outcome: ImportOutcome;
  /** Rejected files: `unsupported` (not JPEG or RAW), `mismatch` (content does not match the extension),
   * `excluded` (a format the worker is set not to import, `WORKER_IMPORT_EXTENSIONS`) or `incomplete`
   * (the transfer never finished). */
  reason: string | null;
  /** Name of the album the photo is in now; null = camera roll (or no photo). */
  album: string | null;
  /** The photo it became or duplicates; null when rejected or deleted since. */
  photo: Photo | null;
};

export type ImportFiles = { files: ImportFile[]; next_cursor: string | null };

/** An album, or the camera roll (`id: "roll"`, no name): photos outside any album. */
export type AlbumSummary = {
  id: string;
  name: string | null;
  live?: boolean;
  /** Public link `/a/<slug>`; null when the album is not shared (always absent on the roll). */
  share?: AlbumShare | null;
  created_at?: string | null;
  count: number;
  last_at: string | null;
  cover: Photo | null;
};

export type AlbumShare = { slug: string; protected: boolean };

/** An album as a .zip (api/src/erclair_api/library/archives.py): every JPEG, every RAW, or what guests may take. */
export type ArchiveKind = "jpeg" | "raw" | "guest";

export type Archive = {
  kind: ArchiveKind;
  /** `stale`: built before the album last changed, never served; `none`: never built, or deleted after its retention. */
  state: "none" | "preparing" | "ready" | "stale" | "failed";
  count: number;
  /** Sum of the originals it holds (the web size of a RAW is not counted). */
  estimated_bytes: number;
  size_bytes: number | null;
  built_at: string | null;
  progress: { done: number; total: number } | null;
};

export type AlbumList = { live_album_id: string | null; roll: AlbumSummary; albums: AlbumSummary[] };

export type AlbumPage = {
  album: AlbumSummary;
  live_album_id: string | null;
  photos: Photo[];
  /** Pass as `cursor` to get the next (older) page; null on the last page. */
  next_cursor: string | null;
};

export type ImportPresetId = "original" | "high" | "web";

export type ImportSettings = {
  preset: ImportPresetId | "custom";
  max_px: number | null;
  max_bytes: number | null;
  presets: { id: ImportPresetId; max_px: number | null; max_bytes: number | null }[];
};

/** What the admin sees of a photographer: counts and dates, no photo (see api profile.py). */
export type UserProfile = {
  user: User;
  last_login_at: string | null;
  ftp: FtpStatus | null;
  photos: PhotoStats;
  albums: {
    count: number;
    live: boolean;
    roll_count: number;
    shared: { id: string; name: string; slug: string; protected: boolean; count: number }[];
  };
  imports: Pick<ImportSummary, "id" | "started_at" | "ended_at" | "live" | "counts" | "received_bytes" | "cameras">[];
};

export type AdminUserRow = User & { ftp: FtpStatus | null; photos: PhotoStats };

export type AdminOverview = {
  users: AdminUserRow[];
  totals: { photographers: number; active: number; photos: number; bytes: number };
};

/** A photo as guests of a shared album see it: the shot details and the file, but no reception data. */
export type PublicPhoto = Pick<
  Photo,
  | "id"
  | "name"
  | "format"
  | "size_bytes"
  | "has_thumb"
  | "has_web"
  | "blurhash"
  | "width"
  | "height"
  | "taken_at"
  | "camera"
  | "lens"
  | "focal_length"
  | "aperture"
  | "exposure_time"
  | "iso"
  | "sort_at"
>;

/** A shared album. Locked (password, not entered yet): only the first five fields. */
/** What a guest sees of the photographer (never their e-mail); `null` when there is nothing to show. */
/** `value` is normalised by the API per kind: a handle without "@", an `https://` address, a phone number. */
export type ProfileLink = { kind: string; value: string };

export type PublicProfile = {
  name: string;
  avatar_url: string | null;
  bio: string | null;
  links: ProfileLink[];
};

export type PublicAlbum = {
  slug: string;
  name: string;
  photographer: string;
  protected: boolean;
  unlocked: boolean;
  profile?: PublicProfile | null;
  live?: boolean;
  count?: number;
  first_at?: string | null;
  last_at?: string | null;
  cover?: PublicPhoto | null;
};

export type PublicPage = { photos: PublicPhoto[]; next_cursor: string | null };

/** One configuration line of a service (see api/src/erclair_api/system.py). Secrets: `value` is
 *  always null, `set` tells whether they are defined. `default`: the variable is absent. */
export type ConfigEntry = {
  group: string;
  name: string;
  value: string | null;
  secret: boolean;
  set: boolean | null;
  default: boolean;
};

export type ServiceInfo = { version: string; started_at: string | null; config: ConfigEntry[] };

export type WorkerInfo = ServiceInfo & { id: string; last_seen_at: string; online: boolean };

export type SystemOverview = { api: ServiceInfo; workers: WorkerInfo[] };

/** An instance setting an admin can change (see api/src/erclair_api/settings.py). `source`: where the value
 *  comes from; `locked` (source `env`) means the deployment's environment variable decides. */
export type InstanceSettingKey =
  | "locale"
  | "camera_timezone"
  | "public_url"
  | "invitation_days"
  | "require_2fa"
  | "signup_enabled"
  | "signup_daily_emails"
  | "signup_max_accounts"
  | "mail_daily_limit"
  | "invitation_email_html"
  | "reset_email_html"
  | "analytics_script"
  | "mail_provider"
  | "mail_from"
  | "smtp_host"
  | "smtp_port"
  | "smtp_security"
  | "smtp_user"
  | "smtp_password"
  | "mail_api_url"
  | "mail_api_key"
  | "brand_name"
  | "brand_tagline"
  | "brand_logo_name"
  | "theme"
  | "theme_colors"
  | "footer_text"
  | "footer_links"
  | "footer_signature";

/** `secret` settings (SMTP password, API key) never carry their value: only `set`. */
export type InstanceSetting = {
  key: InstanceSettingKey;
  env: string;
  value: string | null;
  source: "env" | "admin" | "default";
  locked: boolean;
  default: string | null;
  choices: string[] | null;
  secret: boolean;
  set?: boolean;
};

/** What open sign-up makes of its settings (`GET /admin/settings`): whether it is open, and the use of each limit. */
export type SignupStatus = {
  /** Why nobody can sign up; null when they can. */
  blocker: "disabled" | "mail" | "full" | null;
  accounts: number;
  /** Over the last 24 hours: sign-ups, then every e-mail a visitor can trigger. */
  emails_today: number;
  all_emails_today: number;
  /** False: the API cannot tell visitors apart (`API_TRUSTED_PROXIES`), only the daily limits apply. */
  limits_visitors: boolean;
};

export type InvitationStatus = "pending" | "expired" | "accepted" | "revoked";

export type Invitation = {
  id: string;
  email: string;
  name: string | null;
  status: InvitationStatus;
  created_at: string;
  expires_at: string;
  last_sent_at: string | null;
  accepted_at: string | null;
};

/** What happened to the e-mail of a new or re-sent invitation. */
export type Delivery = { status: "sent" | "not_configured" } | { status: "failed"; error: string; message: string };

export type InvitationResult = { invitation: Invitation; link: string; email: Delivery };

/** Answer of `POST /admin/mail/template/preview`. */
export type MailPreview = { html: string; placeholders: string[]; default_template: string };

/** The invitation e-mail's banner: the admin's own picture (`custom`) or the built-in one. */
/** `path` is null when the e-mails carry no banner (an instance with its own identity and none uploaded). */
export type MailBanner = { custom: boolean; path: string | null };
