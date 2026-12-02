import { Avatar } from "@/components/ui/Avatar";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { PublicProfile } from "@/lib/api/types";
import { knownLinks, LINK_SPECS } from "@/lib/profile";

/** The photographer, as a guest meets them: photo, name, a few words and what they can do to get in touch.
 *  Links are typed by the photographer and validated per type by the API (http(s), tel:, mailto:, wa.me). */
export function PhotographerCard({ profile, heading }: { profile: PublicProfile; heading: React.ReactNode }) {
  const links = knownLinks(profile.links);
  const external = { target: "_blank", rel: "noopener noreferrer" } as const;
  return (
    <div className="pcard">
      <Avatar user={profile} large className="pcard-avatar" />
      <div className="pcard-id">
        <p className="pcard-kicker">{t.guest.photographer}</p>
        {heading}
      </div>
      {profile.bio && <p className="pcard-bio">{profile.bio}</p>}
      {links.length > 0 && (
        <ul className="pcard-links">
          {links.map((link) => {
            const spec = LINK_SPECS[link.kind];
            return (
              <li key={`${link.kind}:${link.value}`}>
                <a href={spec.href(link.value)} {...(spec.external ? external : {})}>
                  <Icon name={spec.icon} />
                  <span>
                    <strong>{t.links.kinds[link.kind]}</strong>
                    <small>{spec.label(link.value)}</small>
                  </span>
                </a>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
