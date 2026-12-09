import {
  Bot,
  Building2,
  CalendarDays,
  ChartNoAxesColumn,
  House,
  Inbox,
  KeyRound,
  Megaphone,
  PhoneCall,
  Settings,
  Smartphone,
  Upload,
  Users,
  AudioLines,
  type LucideIcon,
} from "lucide-react";

export type NavItem = { key: string; href: string; icon: LucideIcon; phase?: string };
export type NavGroup = { key: string; items: NavItem[] };

/** One list drives the sidebar, the mobile drawer and the "coming soon" pages. */
export const NAV: NavGroup[] = [
  {
    key: "overview",
    items: [{ key: "home", href: "/", icon: House }],
  },
  {
    key: "customers",
    items: [
      { key: "leads", href: "/leads", icon: Users },
      { key: "import", href: "/import", icon: Upload },
      { key: "campaigns", href: "/campaigns", icon: Megaphone, phase: "2" },
      { key: "calls", href: "/calls", icon: PhoneCall, phase: "2" },
      { key: "inbox", href: "/inbox", icon: Inbox, phase: "3" },
      { key: "calendar", href: "/calendar", icon: CalendarDays, phase: "3" },
    ],
  },
  {
    key: "ai",
    items: [
      { key: "agentStudio", href: "/agent-studio", icon: Bot, phase: "1.5" },
      { key: "voiceStudio", href: "/voice-studio", icon: AudioLines, phase: "1.5" },
      { key: "reports", href: "/reports", icon: ChartNoAxesColumn, phase: "3" },
    ],
  },
  {
    key: "setup",
    items: [
      { key: "workspace", href: "/workspace", icon: Building2 },
      { key: "phones", href: "/phones", icon: Smartphone, phase: "2" },
      { key: "integrations", href: "/integrations", icon: KeyRound },
      { key: "settings", href: "/settings", icon: Settings },
    ],
  },
];

export const SOON = Object.fromEntries(
  NAV.flatMap((g) => g.items)
    .filter((i) => i.phase)
    .map((i) => [i.href.slice(1), i]),
) as Record<string, NavItem>;
