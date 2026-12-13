import { wording } from "../workspaceLanguage";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  CircleDashed,
  Compass,
  FileCheck2,
  Home,
  IndianRupee,
  Layers,
  MapPin,
  RefreshCw,
  Scale,
  ShieldCheck,
  Target,
  Users,
  Wallet,
} from "lucide-react";

interface ReadinessVisualProps {
  useCaseId: string;
  language?: string;
  score: number;
  missingPillars: string[];
  output: Record<string, unknown>;
}

interface PillarDef {
  label: string;
  matchKey: string;
  field?: string;
  icon: typeof Target;
}

const DOMAIN_PILLARS: Record<string, PillarDef[]> = {
  freelancer: [
    { label: "Deliverables", matchKey: "Deliverables", icon: Layers },
    { label: "Timeline", matchKey: "Timeline", icon: Calendar },
    { label: "Budget", matchKey: "Budget", field: "budget", icon: Wallet },
    { label: "Acceptance", matchKey: "Acceptance", icon: FileCheck2 },
    { label: "Boundaries", matchKey: "Exclusions", field: "exclusions", icon: ShieldCheck },
  ],
  real_estate: [
    { label: "Property", matchKey: "Property", icon: Home },
    { label: "Location", matchKey: "Location", icon: MapPin },
    { label: "Pricing", matchKey: "Asking", icon: IndianRupee },
    { label: "Legal / RERA", matchKey: "RERA", icon: ShieldCheck },
    { label: "Possession", matchKey: "Possession", field: "availability", icon: Calendar },
  ],
  generic: [
    { label: "Goal", matchKey: "Goal", icon: Target },
    { label: "Details", matchKey: "Concrete", icon: Layers },
    { label: "Timeline", matchKey: "Timeline", icon: Calendar },
    { label: "Owners", matchKey: "Owners", icon: Users },
    { label: "Scale", matchKey: "Budget", icon: Scale },
  ],
};

function getQualitativeStatus(score: number): {
  label: string;
  tone: "success" | "warning" | "muted";
} {
  if (score >= 80) return { label: "Well covered", tone: "success" };
  if (score >= 55) return { label: "Almost ready", tone: "warning" };
  return { label: "Needs key details", tone: "warning" };
}

function displayValue(val: unknown, fallback = "Not specified"): { text: string; missing: boolean } {
  if (typeof val === "string" && val.trim()) {
    return { text: val.trim(), missing: false };
  }
  return { text: fallback, missing: true };
}

export function ReadinessRing({
  score,
  size = 44,
  strokeWidth = 3.5,
}: {
  score: number;
  size?: number;
  strokeWidth?: number;
}) {
  const clamped = Math.max(0, Math.min(100, score));
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;
  const status = getQualitativeStatus(clamped);
  const strokeColor =
    status.tone === "success" ? "var(--status-success)" : "var(--status-warning)";

  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      <progress
        value={clamped}
        max={100}
        aria-label="Brief coverage"
        aria-valuetext={status.label}
        className="visually-hidden"
      />
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        className="-rotate-90"
        aria-hidden="true"
      >
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="var(--border-subtle)"
          strokeWidth={strokeWidth}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={strokeColor}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          style={{ transition: "stroke-dashoffset 450ms var(--ease-tactile)" }}
        />
      </svg>
      <span
        aria-hidden="true"
        className="absolute inset-0 flex items-center justify-center"
      >
        {status.tone === "success" ? (
          <CheckCircle2 className="h-4 w-4 text-[var(--status-success)]" />
        ) : (
          <Compass className="h-4 w-4 text-[var(--status-warning)]" />
        )}
      </span>
    </div>
  );
}

export function ReadinessVisual({
  useCaseId,
  language,
  score,
  missingPillars,
  output,
}: ReadinessVisualProps) {
  const t = wording(language);
  const building = Boolean(output.construction);
  const constructionPillars: PillarDef[] = [
    { label: t("House", "ಮನೆ", "घर"), matchKey: "House", icon: Home },
    { label: t("Location", "ಸ್ಥಳ", "स्थान"), matchKey: "Location", icon: MapPin },
    { label: t("Built-up area", "ವಿಸ್ತೀರ್ಣ", "निर्मित क्षेत्र"), matchKey: "Built-up area", icon: Scale },
    { label: t("Budget", "ಬಜೆಟ್", "बजट"), matchKey: "Budget", icon: Wallet },
    { label: t("Materials", "ಸಾಮಗ್ರಿ", "सामग्री"), matchKey: "Materials", icon: Layers },
    { label: t("Labour", "ಕೂಲಿ", "मज़दूरी"), matchKey: "Labour", icon: Users },
    { label: t("Timeline", "ಅವಧಿ", "समय सीमा"), matchKey: "Timeline", icon: Calendar },
    { label: t("Approvals", "ಅನುಮತಿ", "अनुमतियाँ"), matchKey: "Approvals", icon: ShieldCheck },
    { label: t("Scope", "ಕೆಲಸದ ವ್ಯಾಪ್ತಿ", "काम का दायरा"), matchKey: "Scope", icon: Target },
    { label: t("Payment", "ಪಾವತಿ", "भुगतान"), matchKey: "Payment", icon: IndianRupee },
  ];
  const pillars = building ? constructionPillars : DOMAIN_PILLARS[useCaseId] || DOMAIN_PILLARS.generic;
  const status = getQualitativeStatus(score);
  const lowerMissing = missingPillars.map((m) => m.toLowerCase());

  // Composite labels such as "Budget & Payment Terms" overlap other pillars.
  const facts = (output._brief as { facts?: Record<string, { status: string }> } | undefined)?.facts;
  const pillarStates = pillars.map((p) => {
    const isMissing = facts && p.field
      ? facts[p.field]?.status !== "confirmed"
      : lowerMissing.some((m) => m.includes(p.matchKey.toLowerCase()));
    return { ...p, covered: !isMissing };
  });

  const priceMetrics = (output.price_metrics || {}) as Record<string, unknown>;
  const riskMetrics = (output.risk_metrics || {}) as Record<string, unknown>;
  const riskLevel = String(riskMetrics.scope_creep_risk || "medium").toLowerCase();

  return (
    <div className="space-y-4">
      {/* Pillar Coverage Visual Graph */}
      <div className="coverage-card">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div>
              <p className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                {t("Coverage Overview", "ವಿವರಗಳ ಸ್ಥಿತಿ", "विवरण की स्थिति")}
              </p>
              <p className="mt-0.5 text-[15px] font-semibold tracking-tight text-[var(--text-primary)]">
                {score >= 80 ? t(status.label,"ಮುಖ್ಯ ವಿವರಗಳು ಲಭ್ಯವಿವೆ","मुख्य विवरण मिल गए हैं") : score >= 55 ? t(status.label,"ಬಹುತೇಕ ಸಿದ್ಧ","लगभग तैयार") : t(status.label,"ಮುಖ್ಯ ವಿವರಗಳು ಬೇಕು","मुख्य विवरण चाहिए")}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3 font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[var(--status-success)]" />
              {t("Covered", "ಸೇರಿಸಲಾಗಿದೆ", "मिल गया")}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full border border-[var(--status-warning)]" />
              {t("Missing", "ಬಾಕಿ", "बाकी")}
            </span>
          </div>
        </div>

        {/* Visual Segmented Bar */}
        <div className="mt-3.5 grid grid-cols-5 gap-1.5" aria-hidden="true">
          {pillarStates.map((pillar) => (
            <div
              key={pillar.label}
              className={`h-2 rounded-full transition-colors ${
                pillar.covered
                  ? "bg-[var(--status-success)]"
                  : "bg-[var(--border-strong)] opacity-45"
              }`}
            />
          ))}
        </div>

        {/* Icon Pillar Cards */}
        <div className="mt-3.5 grid grid-cols-2 gap-2 sm:grid-cols-[repeat(auto-fit,minmax(122px,1fr))]">
          {pillarStates.map((pillar) => {
            const Icon = pillar.icon;
            return (
              <div
                key={pillar.label}
                data-covered={pillar.covered}
                className="pillar-chip"
              >
                <Icon
                  className={`h-3.5 w-3.5 shrink-0 ${
                    pillar.covered ? "text-[var(--status-success)]" : "text-[var(--status-warning)]"
                  }`}
                  aria-hidden="true"
                />
                <span className="truncate font-medium">{pillar.label}</span>
                {pillar.covered ? (
                  <CheckCircle2 className="ml-auto h-3.5 w-3.5 shrink-0 text-[var(--status-success)]" aria-hidden="true" />
                ) : (
                  <CircleDashed className="ml-auto h-3.5 w-3.5 shrink-0 text-[var(--status-warning)]" aria-hidden="true" />
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Domain Snapshot Cards (Icon-led, minimal numbers) */}
      {useCaseId === "freelancer" && (
        <div className="grid gap-2.5 sm:grid-cols-2">
          {[
            {
              label: "Timeline",
              val: displayValue(output.timeline),
              icon: Calendar,
            },
            {
              label: "Budget",
              val: displayValue(output.budget),
              icon: Wallet,
            },
            {
              label: "Revisions",
              val: displayValue(output.revision_terms, "Uncapped"),
              icon: RefreshCw,
            },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.label}
                className="snapshot-card"
              >
                <span className="snapshot-icon">
                  <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                </span>
                <div className="min-w-0">
                  <div className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                    {item.label}
                  </div>
                  <div
                    className={`mt-0.5 truncate text-[13px] font-semibold ${
                      item.val.missing ? "font-medium text-[var(--text-muted)]" : "text-[var(--text-primary)]"
                    }`}
                    title={item.val.text}
                  >
                    {item.val.text}
                  </div>
                </div>
              </div>
            );
          })}

          {/* Visual Scope-Creep Posture Card */}
          <div className="snapshot-card flex-col justify-between gap-2">
            <div className="flex w-full items-center justify-between gap-2">
              <span className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                Scope Risk
              </span>
              <AlertTriangle
                className={`h-3.5 w-3.5 ${
                  riskLevel === "high"
                    ? "text-[var(--status-danger)]"
                    : riskLevel === "medium"
                      ? "text-[var(--status-warning)]"
                      : "text-[var(--status-success)]"
                }`}
                aria-hidden="true"
              />
            </div>
            <div className="flex w-full items-center gap-2.5">
              <div className="grid flex-1 grid-cols-3 gap-1" aria-hidden="true">
                {[0, 1, 2].map((seg) => {
                  const activeCount = riskLevel === "high" ? 3 : riskLevel === "medium" ? 2 : 1;
                  const activeColor =
                    riskLevel === "high"
                      ? "bg-[var(--status-danger)]"
                      : riskLevel === "medium"
                        ? "bg-[var(--status-warning)]"
                        : "bg-[var(--status-success)]";
                  return (
                    <span
                      key={seg}
                      className={`h-1.5 rounded-full ${
                        seg < activeCount ? activeColor : "bg-[var(--border-subtle)]"
                      }`}
                    />
                  );
                })}
              </div>
              <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-primary)]">
                {riskLevel}
              </span>
            </div>
          </div>
        </div>
      )}

      {useCaseId === "real_estate" && !building && (
        <div className="grid gap-2.5 sm:grid-cols-2">
          {[
            {
              label: "Property",
              val: displayValue(output.configuration || output.property_type),
              icon: Home,
            },
            {
              label: "Location",
              val: displayValue(output.location),
              icon: MapPin,
            },
            {
              label: "Asking / Budget",
              val: displayValue(output.asking_or_budget),
              icon: IndianRupee,
            },
            {
              label: "Price / sq.ft",
              val: priceMetrics.price_per_sqft_inr
                ? {
                    text: `₹${Number(priceMetrics.price_per_sqft_inr).toLocaleString()}`,
                    missing: false,
                  }
                : { text: "Needs area & price", missing: true },
              icon: Scale,
            },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.label}
                className="snapshot-card"
              >
                <span className="snapshot-icon">
                  <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                </span>
                <div className="min-w-0">
                  <div className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                    {item.label}
                  </div>
                  <div
                    className={`mt-0.5 truncate text-[13px] font-semibold ${
                      item.val.missing ? "font-medium text-[var(--text-muted)]" : "text-[var(--text-primary)]"
                    }`}
                    title={item.val.text}
                  >
                    {item.val.text}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
