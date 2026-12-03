import type { User } from "@/lib/api/types";
import { initials } from "@/lib/format";

/** A user's profile photo, or their initials when they have none. Decorative: the name is always next to it. */
export function Avatar({
  user,
  large,
  className = "",
}: {
  user: Pick<User, "name" | "avatar_url">;
  large?: boolean;
  className?: string;
}) {
  return (
    <span className={`avatar ${large ? "avatar-lg" : ""} ${className}`.trim()} aria-hidden="true">
      {user.avatar_url ? <img src={user.avatar_url} alt="" draggable={false} /> : initials(user.name)}
    </span>
  );
}
