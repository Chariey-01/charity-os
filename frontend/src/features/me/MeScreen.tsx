import { useApp } from "../../app/context";
import { Icon, ScreenHead } from "../../components/ui";
import { useResource } from "../../lib/useResource";

const LINKS = [
  { href: "#/journey", icon: "journey", title: "My Journey", body: "Your permanent record: achievements, learning, decisions, by year." },
  { href: "#/insights", icon: "insights", title: "Insights", body: "Where your time went, what moved forward, what keeps slipping." },
  { href: "#/wellbeing", icon: "heart", title: "Health and habits", body: "Habits, routines, sleep, exercise, food and reading. Never scored." },
  { href: "#/community", icon: "people", title: "Community", body: "Optional. Group challenges, shared progress, kudos and comments." },
  { href: "#/partners", icon: "lock", title: "Accountability partners", body: "Choose exactly what one trusted person may see." },
  { href: "#/reminders", icon: "bell", title: "Reminders and calendar", body: "Phone notifications, reminders, Google Calendar sync." },
  { href: "#/profile", icon: "profile", title: "Settings", body: "Timezone, categories, preferences, daily reflection, history." },
  { href: "#/account", icon: "edit", title: "Account and privacy", body: "Password, privacy notice, sign out." },
  { href: "#/feedback", icon: "sparkle", title: "Beta feedback", body: "Report a bug or suggest an improvement." },
];

export function MeScreen() {
  const app = useApp();
  const unread = useResource<{ unread: number }>("/notifications/unread");
  return (
    <section className="screen" aria-labelledby="me-title">
      <ScreenHead
        eyebrow="Me"
        title={app.user.display_name || "You"}
        lead="Your history, your patterns and the people you choose to share them with."
        action={
          <a className="button small secondary" href="#/notifications" aria-label={`Notifications${typeof unread.data?.unread === "number" && unread.data.unread ? `, ${unread.data.unread} unread` : ""}`}>
            <Icon name="inbox" size={18} /> {typeof unread.data?.unread === "number" && unread.data.unread ? <span className="count">{unread.data.unread}</span> : "Inbox"}
          </a>
        }
      />
      <ul className="menu-cards">
        {[...LINKS, ...(app.user.is_beta_admin ? [{ href: "#/beta", icon: "flag", title: "Beta admin", body: "Invite friends, reset links, read feedback." }] : [])].map((link) => (
          <li key={link.href}>
            <a href={link.href}>
              <span className="menu-icon" aria-hidden="true">
                <Icon name={link.icon} />
              </span>
              <span>
                <b>{link.title}</b>
                <small>{link.body}</small>
              </span>
              <Icon name="chevronRight" />
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}
