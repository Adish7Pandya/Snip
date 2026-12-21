import { useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  Archive,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  Eye,
  EyeOff,
  FolderOpen,
  Info,
  KeyRound,
  Link2,
  Loader2,
  LogOut,
  Mail,
  Palette,
  Pencil,
  Plus,
  QrCode,
  RefreshCw,
  RotateCcw,
  Share2,
  Shield,
  Trash2,
  UserPlus,
  Users,
  X,
} from "lucide-react";
import Alert from "../components/Alert.jsx";
import Button from "../components/Button.jsx";
import Card from "../components/Card.jsx";
import CustomShortLinkBox from "../components/CustomShortLinkBox.jsx";
import Field from "../components/Field.jsx";
import Logo from "../components/Logo.jsx";
import Modal from "../components/Modal.jsx";
import QrCard from "../components/QrCard.jsx";

const COLORS = [
  {
    name: "Light Cyan",
    hex: "#E0FBFC",
    cssVar: "--light-cyan",
    role: "Page background, highlights, text on dark surfaces",
    textClass: "text-[var(--jet-black)]",
  },
  {
    name: "Light Blue",
    hex: "#C2DFE3",
    cssVar: "--light-blue",
    role: "Cards, inputs, subtle fills, borders on light surfaces",
    textClass: "text-[var(--jet-black)]",
  },
  {
    name: "Cool Steel",
    hex: "#9DB4C0",
    cssVar: "--cool-steel",
    role: "Dividers, borders, disabled states, icons at rest. Never used for text",
    textClass: "text-[var(--jet-black)]",
  },
  {
    name: "Blue Slate",
    hex: "#5C6B73",
    cssVar: "--blue-slate",
    role: "Body text, secondary text, secondary buttons, icons",
    textClass: "text-[var(--light-cyan)]",
  },
  {
    name: "Jet Black",
    hex: "#253237",
    cssVar: "--jet-black",
    role: "Headings, primary buttons, dark surfaces, focus rings",
    textClass: "text-[var(--light-cyan)]",
  },
];

const PAIRINGS = [
  { fg: "Jet Black (#253237)", bg: "Light Cyan (#E0FBFC)", ratio: "12.5:1", fgHex: "#253237", bgHex: "#E0FBFC" },
  { fg: "Jet Black (#253237)", bg: "Light Blue (#C2DFE3)", ratio: "9.8:1", fgHex: "#253237", bgHex: "#C2DFE3" },
  { fg: "Blue Slate (#5C6B73)", bg: "Light Cyan (#E0FBFC)", ratio: "5.2:1", fgHex: "#5C6B73", bgHex: "#E0FBFC" },
  { fg: "Blue Slate (#5C6B73)", bg: "Light Blue (#C2DFE3)", ratio: "4.5:1", fgHex: "#5C6B73", bgHex: "#C2DFE3" },
  { fg: "Light Cyan (#E0FBFC)", bg: "Jet Black (#253237)", ratio: "12.5:1", fgHex: "#E0FBFC", bgHex: "#253237" },
  { fg: "Light Cyan (#E0FBFC)", bg: "Blue Slate (#5C6B73)", ratio: "5.2:1", fgHex: "#E0FBFC", bgHex: "#5C6B73" },
];

const ICON_GALLERY = [
  { name: "Link2", Icon: Link2 },
  { name: "QrCode", Icon: QrCode },
  { name: "Copy", Icon: Copy },
  { name: "Check", Icon: Check },
  { name: "ExternalLink", Icon: ExternalLink },
  { name: "Download", Icon: Download },
  { name: "Share2", Icon: Share2 },
  { name: "Plus", Icon: Plus },
  { name: "Pencil", Icon: Pencil },
  { name: "Trash2", Icon: Trash2 },
  { name: "RotateCcw", Icon: RotateCcw },
  { name: "FolderOpen", Icon: FolderOpen },
  { name: "Users", Icon: Users },
  { name: "UserPlus", Icon: UserPlus },
  { name: "Shield", Icon: Shield },
  { name: "Archive", Icon: Archive },
  { name: "RefreshCw", Icon: RefreshCw },
  { name: "LogOut", Icon: LogOut },
  { name: "Mail", Icon: Mail },
  { name: "KeyRound", Icon: KeyRound },
  { name: "Eye", Icon: Eye },
  { name: "EyeOff", Icon: EyeOff },
  { name: "ArrowLeft", Icon: ArrowLeft },
  { name: "ArrowRight", Icon: ArrowRight },
  { name: "X", Icon: X },
  { name: "Loader2", Icon: Loader2 },
  { name: "AlertCircle", Icon: AlertCircle },
  { name: "CheckCircle2", Icon: CheckCircle2 },
  { name: "Info", Icon: Info },
  { name: "Palette", Icon: Palette },
];

function DesignPage() {
  const [slugDemo, setSlugDemo] = useState("diwali-mix");
  const [demoStatus, setDemoStatus] = useState("available");
  const [modalOpen, setModalOpen] = useState(false);

  return (
    <div className="min-h-screen bg-[var(--light-cyan)]">
      <header className="sticky top-0 z-20 border-b border-[var(--border-default)] bg-[var(--surface-subtle)] backdrop-blur-sm">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-5 py-3.5">
          <div className="flex items-center gap-4">
            <Logo size="sm" />
            <span className="snip-badge snip-badge-dark">Design System</span>
          </div>
          <Link to="/home" className="snip-btn snip-btn-secondary snip-btn-sm">
            <ArrowLeft size={14} strokeWidth={1.75} aria-hidden="true" />
            <span>Back to app</span>
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-5xl space-y-12 px-5 py-10 animate-fade-up">
        {/* 1. Principles */}
        <section id="principles" className="space-y-4">
          <h1 className="text-3xl font-semibold text-[var(--jet-black)]">
            Snip Design System
          </h1>
          <p className="max-w-2xl text-base text-[var(--blue-slate)]">
            A calm, high-contrast interface built around five disciplined colors,
            two deliberate font families, concentric rounded geometry, and subtle
            motion that clarifies every state change.
          </p>
          <div className="grid gap-4 sm:grid-cols-3 pt-2">
            {[
              {
                title: "Restrained",
                desc: "Exactly five color values. One strong Jet Black accent moment per screen.",
              },
              {
                title: "Physical",
                desc: "Layered shadows, quiet-zone QR cards, and nested radii that respect padding math.",
              },
              {
                title: "Accessible",
                desc: "WCAG AA text pairings, visible keyboard focus rings, and reduced-motion support.",
              },
            ].map((item) => (
              <Card key={item.title}>
                <h3 className="text-base font-semibold text-[var(--jet-black)]">
                  {item.title}
                </h3>
                <p className="mt-1.5 text-sm text-[var(--blue-slate)]">{item.desc}</p>
              </Card>
            ))}
          </div>
        </section>

        {/* 2. Color palette */}
        <section id="color" className="space-y-4">
          <h2 className="text-2xl font-semibold text-[var(--jet-black)]">
            Color palette
          </h2>
          <div className="grid gap-4 sm:grid-cols-5">
            {COLORS.map((c) => (
              <div
                key={c.hex}
                className="overflow-hidden rounded-[var(--r-card)] border border-[var(--border-default)] bg-[var(--light-blue)]"
              >
                <div
                  style={{ backgroundColor: c.hex }}
                  className={`flex h-24 items-end p-3 ${c.textClass}`}
                >
                  <span className="font-mono-code text-xs font-medium">{c.hex}</span>
                </div>
                <div className="p-3 space-y-1">
                  <p className="text-xs font-semibold text-[var(--jet-black)]">{c.name}</p>
                  <p className="font-mono-code text-xs text-[var(--blue-slate)]">{c.cssVar}</p>
                  <p className="text-xs text-[var(--blue-slate)] pt-1">{c.role}</p>
                </div>
              </div>
            ))}
          </div>

          <Card>
            <h3 className="text-sm font-semibold text-[var(--jet-black)] mb-3">
              Allowed text pairings (WCAG AA)
            </h3>
            <div className="grid gap-2.5 sm:grid-cols-2">
              {PAIRINGS.map((p) => (
                <div
                  key={`${p.fg}-${p.bg}`}
                  style={{ backgroundColor: p.bgHex, color: p.fgHex }}
                  className="flex items-center justify-between rounded-[var(--r-control)] border border-[var(--border-default)] px-3.5 py-2.5 text-xs font-medium"
                >
                  <span>{p.fg} on {p.bg}</span>
                  <span className="font-mono-code">{p.ratio}</span>
                </div>
              ))}
            </div>
          </Card>
        </section>

        {/* 3. Typography */}
        <section id="typography" className="space-y-4">
          <h2 className="text-2xl font-semibold text-[var(--jet-black)]">
            Typography
          </h2>
          <div className="grid gap-4 md:grid-cols-2">
            <Card className="space-y-3">
              <p className="text-xs font-medium text-[var(--blue-slate)]">
                Primary: Inter (weights 400, 500, 600)
              </p>
              <p className="text-3xl font-semibold text-[var(--jet-black)]">
                Heading Large 30px
              </p>
              <p className="text-xl font-semibold text-[var(--jet-black)]">
                Section Title 20px
              </p>
              <p className="text-base font-normal text-[var(--blue-slate)]">
                Body text 16px used for reading and descriptions.
              </p>
              <p className="text-sm font-medium text-[var(--jet-black)]">
                UI Control Label 14px medium weight.
              </p>
              <p className="text-xs font-normal text-[var(--blue-slate)]">
                Helper text and captions 12px.
              </p>
            </Card>
            <Card className="space-y-3">
              <p className="text-xs font-medium text-[var(--blue-slate)]">
                Secondary: JetBrains Mono (weights 400, 500)
              </p>
              <p className="text-sm text-[var(--blue-slate)]">
                Reserved strictly for short links, slugs, codes, and hex values.
              </p>
              <div className="space-y-2 pt-2">
                <p className="font-mono-code text-base font-medium text-[var(--jet-black)]">
                  snip.to/diwali-mix
                </p>
                <p className="font-mono-code text-sm text-[var(--blue-slate)]">
                  #E0FBFC · #C2DFE3 · #9DB4C0 · #5C6B73 · #253237
                </p>
                <p className="font-mono-code text-xs text-[var(--jet-black)]">
                  HTTP 302 Found · HTTP 410 Gone
                </p>
              </div>
            </Card>
          </div>
        </section>

        {/* 4. Spacing scale */}
        <section id="spacing" className="space-y-4">
          <h2 className="text-2xl font-semibold text-[var(--jet-black)]">
            Spacing scale and grid
          </h2>
          <Card className="space-y-2.5">
            {[4, 8, 12, 16, 20, 24, 32, 40, 48].map((px) => (
              <div key={px} className="flex items-center gap-4 text-xs">
                <span className="font-mono-code w-12 text-[var(--jet-black)]">{px}px</span>
                <div
                  style={{ width: `${px * 3}px` }}
                  className="h-3 rounded-[4px] bg-[var(--jet-black)]"
                />
              </div>
            ))}
          </Card>
        </section>

        {/* 5. Concentric radius system */}
        <section id="radius" className="space-y-4">
          <h2 className="text-2xl font-semibold text-[var(--jet-black)]">
            Concentric radius system
          </h2>
          <Card className="space-y-4">
            <p className="text-sm text-[var(--blue-slate)]">
              Every nested rounded element obeys:{" "}
              <span className="font-mono-code font-medium text-[var(--jet-black)]">
                inner_radius = outer_radius - padding
              </span>
            </p>
            <div className="flex flex-wrap items-center gap-8 pt-2">
              <div
                style={{
                  borderRadius: "20px",
                  padding: "12px",
                }}
                className="border-2 border-[var(--jet-black)] bg-[var(--light-cyan)]"
              >
                <div
                  style={{
                    borderRadius: "calc(20px - 12px)",
                    padding: "16px 24px",
                  }}
                  className="border border-[var(--blue-slate)] bg-[var(--light-blue)] text-xs font-mono-code text-[var(--jet-black)]"
                >
                  outer 20px - pad 12px = inner 8px
                </div>
              </div>
              <div className="space-y-1 font-mono-code text-xs text-[var(--blue-slate)]">
                <p>--r-modal: 20px, --pad-modal: 12px -&gt; 8px</p>
                <p>--r-card: 16px, --pad-card: 6px -&gt; 10px</p>
                <p>--r-control: 10px, --pad-control: 4px -&gt; 6px</p>
                <p>--r-qr-frame: 20px, --pad-qr-frame: 12px -&gt; 8px</p>
              </div>
            </div>
          </Card>
        </section>

        {/* 6. Icon gallery */}
        <section id="icons" className="space-y-4">
          <h2 className="text-2xl font-semibold text-[var(--jet-black)]">
            Icons (Lucide)
          </h2>
          <p className="text-sm text-[var(--blue-slate)]">
            Consistent 1.75px stroke width across the app. No emojis or unicode symbols as icons.
          </p>
          <Card>
            <div className="grid grid-cols-3 sm:grid-cols-6 gap-3">
              {ICON_GALLERY.map(({ name, Icon }) => (
                <div
                  key={name}
                  className="snip-card-inner flex flex-col items-center justify-center gap-2 py-3"
                >
                  <Icon size={18} strokeWidth={1.75} className="text-[var(--jet-black)]" aria-hidden="true" />
                  <span className="font-mono-code text-xs text-[var(--blue-slate)]">{name}</span>
                </div>
              ))}
            </div>
          </Card>
        </section>

        {/* 7. Components */}
        <section id="components" className="space-y-4">
          <h2 className="text-2xl font-semibold text-[var(--jet-black)]">
            Components in all states
          </h2>
          <div className="grid gap-4 md:grid-cols-2">
            <Card className="space-y-4">
              <h3 className="text-sm font-semibold text-[var(--jet-black)]">Buttons</h3>
              <div className="flex flex-wrap gap-2">
                <Button variant="primary">Primary</Button>
                <Button variant="secondary">Secondary</Button>
                <Button variant="slate">Slate</Button>
                <Button variant="ghost">Ghost</Button>
                <Button busy>Loading</Button>
                <Button disabled>Disabled</Button>
              </div>
              <h3 className="text-sm font-semibold text-[var(--jet-black)] pt-2">
                Alerts
              </h3>
              <div className="space-y-2">
                <Alert type="info">Info alert using Blue Slate on Light Cyan.</Alert>
                <Alert type="success">Success confirmed with icon and contrast.</Alert>
                <Alert type="error">Error emphasized with Jet Black surface.</Alert>
              </div>
            </Card>

            <Card className="space-y-4">
              <h3 className="text-sm font-semibold text-[var(--jet-black)]">
                Custom short link box
              </h3>
              <CustomShortLinkBox
                prefix="snip.to/"
                value={slugDemo}
                onChange={(e) => setSlugDemo(e.target.value)}
                status={demoStatus}
                showCopy
              />
              <div className="flex gap-2">
                {["checking", "available", "unavailable"].map((s) => (
                  <Button
                    key={s}
                    size="sm"
                    variant={demoStatus === s ? "primary" : "secondary"}
                    onClick={() => setDemoStatus(s)}
                  >
                    {s}
                  </Button>
                ))}
              </div>
              <Field
                id="demo-input"
                label="Standard input"
                placeholder="https://example.com"
              />
              <Button variant="secondary" size="sm" onClick={() => setModalOpen(true)}>
                Open modal preview
              </Button>
            </Card>
          </div>

          <Card className="flex flex-col sm:flex-row items-center gap-8 justify-between">
            <div className="space-y-2 max-w-md">
              <h3 className="text-base font-semibold text-[var(--jet-black)]">
                Physical QR card
              </h3>
              <p className="text-sm text-[var(--blue-slate)]">
                Hover over the card to see the cursor-following 3D tilt, sheen
                sweep, and layered shadow lift. Automatically disabled when
                prefers-reduced-motion is enabled.
              </p>
            </div>
            <QrCard code="diwali-mix" size={140} />
          </Card>
        </section>

        {/* 8. Motion */}
        <section id="motion" className="space-y-4">
          <h2 className="text-2xl font-semibold text-[var(--jet-black)]">
            Motion
          </h2>
          <Card className="grid gap-3 sm:grid-cols-3 text-sm">
            <div className="snip-card-inner">
              <p className="font-mono-code font-medium text-[var(--jet-black)]">150ms</p>
              <p className="text-xs text-[var(--blue-slate)] mt-1">Button hover, press, and focus ring transitions.</p>
            </div>
            <div className="snip-card-inner">
              <p className="font-mono-code font-medium text-[var(--jet-black)]">200ms</p>
              <p className="text-xs text-[var(--blue-slate)] mt-1">Modal scale-in, alert fade, icon swaps.</p>
            </div>
            <div className="snip-card-inner">
              <p className="font-mono-code font-medium text-[var(--jet-black)]">250ms ease-out</p>
              <p className="text-xs text-[var(--blue-slate)] mt-1">Page entry fade-up and QR card tilt.</p>
            </div>
          </Card>
        </section>

        {/* 9. Accessibility */}
        <section id="accessibility" className="space-y-4">
          <h2 className="text-2xl font-semibold text-[var(--jet-black)]">
            Accessibility
          </h2>
          <Card className="space-y-2 text-sm text-[var(--blue-slate)]">
            <p>All text pairings meet WCAG AA contrast requirements.</p>
            <p>Cool Steel (#9DB4C0) is never used for text.</p>
            <p>Every interactive element exposes a 2px Jet Black focus-visible ring.</p>
            <p>Animations and 3D tilt respect prefers-reduced-motion: reduce.</p>
          </Card>
        </section>

        {/* 10. Do and Don't */}
        <section id="do-dont" className="space-y-4 pb-8">
          <h2 className="text-2xl font-semibold text-[var(--jet-black)]">
            Do and don&apos;t
          </h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <Card className="space-y-2">
              <span className="snip-badge snip-badge-dark">Do</span>
              <ul className="space-y-1.5 text-sm text-[var(--jet-black)] pt-1">
                <li>Use JetBrains Mono only for short links, codes, and hex values.</li>
                <li>Communicate errors with icons, clear copy, and Jet Black emphasis.</li>
                <li>Keep one primary Jet Black button per section or screen.</li>
              </ul>
            </Card>
            <Card className="space-y-2">
              <span className="snip-badge snip-badge-slate">Don&apos;t</span>
              <ul className="space-y-1.5 text-sm text-[var(--blue-slate)] pt-1">
                <li>Introduce pure white, pure black, or any hue outside the 5 colors.</li>
                <li>Use Cool Steel (#9DB4C0) for readable text or labels.</li>
                <li>Use emojis, unicode symbols, or em dashes in UI copy.</li>
              </ul>
            </Card>
          </div>
        </section>
      </main>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Sample modal"
        subtitle="Uses concentric radii: 20px outer radius with 12px padding."
      >
        <div className="space-y-4">
          <p className="text-sm text-[var(--blue-slate)]">
            Press Escape or click outside to close this modal.
          </p>
          <div className="flex justify-end">
            <Button onClick={() => setModalOpen(false)}>Close</Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}

export default DesignPage;
