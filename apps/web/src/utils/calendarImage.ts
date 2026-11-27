import type { MatchSummary } from "../api/client";

export interface CalendarMatchRow {
  id: string;
  homeName: string;
  awayName: string;
  homeAbbr: string;
  awayAbbr: string;
  homeCrestUrl: string | null;
  awayCrestUrl: string | null;
  played: boolean;
  scoreText: string;
  penText: string;
}

export interface CalendarRoundBlock {
  round: number;
  label: string;
  matches: CalendarMatchRow[];
}

export interface CalendarSection {
  title: string;
  rounds: CalendarRoundBlock[];
}

function groupTitle(raw: string): string {
  const clean = raw.trim();
  return /^grupo\b/i.test(clean) ? clean : `Grupo ${clean}`;
}

function toRow(m: MatchSummary): CalendarMatchRow {
  const played = m.status === "APPLIED" || m.status === "SIMULATED";
  const hasPens = played && m.pen_home != null && m.pen_away != null;
  return {
    id: m.id,
    homeName: m.home_name || m.home_abbr,
    awayName: m.away_name || m.away_abbr,
    homeAbbr: m.home_abbr,
    awayAbbr: m.away_abbr,
    homeCrestUrl: m.home_crest_url ?? null,
    awayCrestUrl: m.away_crest_url ?? null,
    played,
    scoreText: played ? `${m.home_score ?? 0} - ${m.away_score ?? 0}` : "vs",
    penText: hasPens ? `(${m.pen_home}-${m.pen_away} pen.)` : "",
  };
}

function roundLabel(roundMatches: MatchSummary[], round: number): string {
  const meta = roundMatches[0]?.stats_summary_json ?? {};
  const totalLegs = Number(meta.total_legs ?? 1);
  const leg = Number(meta.leg ?? 0);
  if (totalLegs >= 2 && (leg === 1 || leg === 2)) {
    return `Jornada ${round} · ${leg === 1 ? "Ida" : "Vuelta"}`;
  }
  return `Jornada ${round}`;
}

/**
 * Agrupa los partidos de las jornadas indicadas en secciones listas para pintar:
 * - Fase de grupos: una sección por grupo (Grupo A, Grupo B, ...) con sus jornadas.
 * - Resto: una sección por fase (p. ej. "Cuartos de Final") o "Calendario" en ligas.
 */
export function buildCalendarSections(
  matches: MatchSummary[],
  rounds: number[]
): CalendarSection[] {
  const roundSet = new Set(rounds);
  const scoped = matches.filter((m) => roundSet.has(m.round_number));

  const bySection = new Map<string, MatchSummary[]>();
  const sectionOrder: string[] = [];
  for (const m of scoped) {
    const meta = m.stats_summary_json ?? {};
    const rawGroup = typeof meta.group === "string" ? meta.group.trim() : "";
    const rawStage = typeof meta.stage === "string" ? meta.stage.trim() : "";
    const title = rawGroup
      ? groupTitle(rawGroup)
      : rawStage && rawStage !== "Liga Regular"
        ? rawStage
        : "Calendario";
    if (!bySection.has(title)) {
      bySection.set(title, []);
      sectionOrder.push(title);
    }
    bySection.get(title)!.push(m);
  }

  const groupTitles = sectionOrder
    .filter((t) => /^grupo\b/i.test(t))
    .sort((a, b) => a.localeCompare(b, "es", { numeric: true, sensitivity: "base" }));
  const otherTitles = sectionOrder.filter((t) => !/^grupo\b/i.test(t));
  const orderedTitles = [...groupTitles, ...otherTitles];

  return orderedTitles.map((title) => {
    const sectionMatches = bySection.get(title) ?? [];
    const sectionRounds = Array.from(new Set(sectionMatches.map((m) => m.round_number))).sort(
      (a, b) => a - b
    );
    return {
      title,
      rounds: sectionRounds.map((rnd) => {
        const roundMatches = sectionMatches.filter((m) => m.round_number === rnd);
        return {
          round: rnd,
          label: roundLabel(roundMatches, rnd),
          matches: roundMatches.map(toRow),
        };
      }),
    };
  });
}

export function slugifyForFile(text: string): string {
  return (
    text
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "") || "calendario"
  );
}

// ---------------------------------------------------------------------------
// Render a PNG with canvas (sin dependencias externas)
// ---------------------------------------------------------------------------

const WIDTH = 960;
const PAD = 32;
const HEADER_H = 104;
const FOOTER_H = 40;
const SECTION_TITLE_H = 42;
const SECTION_GAP = 22;
const ROUND_HEAD_H = 28;
const ROW_H = 36;
const ROUND_GAP = 8;
const CREST = 22;
const SCORE_HALF = 52;
const MAX_CANVAS_PX = 16000;

function loadCrest(url: string | null): Promise<HTMLImageElement | null> {
  if (!url) return Promise.resolve(null);
  return new Promise((resolve) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    const timer = setTimeout(() => {
      img.onload = null;
      img.onerror = null;
      resolve(null);
    }, 4000);
    img.onload = () => {
      clearTimeout(timer);
      resolve(img);
    };
    img.onerror = () => {
      clearTimeout(timer);
      resolve(null);
    };
    img.src = url;
  });
}

function fitText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string {
  if (ctx.measureText(text).width <= maxWidth) return text;
  let cut = text;
  while (cut.length > 1 && ctx.measureText(`${cut}…`).width > maxWidth) {
    cut = cut.slice(0, -1);
  }
  return `${cut.trimEnd()}…`;
}

function drawCrest(
  ctx: CanvasRenderingContext2D,
  img: HTMLImageElement | null,
  abbr: string,
  x: number,
  y: number
) {
  if (img && img.width > 0 && img.height > 0) {
    const ratio = Math.min(CREST / img.width, CREST / img.height);
    const w = img.width * ratio;
    const h = img.height * ratio;
    ctx.drawImage(img, x + (CREST - w) / 2, y + (CREST - h) / 2, w, h);
    return;
  }
  ctx.fillStyle = "#1c2b26";
  ctx.beginPath();
  ctx.arc(x + CREST / 2, y + CREST / 2, CREST / 2, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#9fb7ae";
  ctx.font = "bold 8px 'Segoe UI', Arial, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(abbr.slice(0, 3).toUpperCase(), x + CREST / 2, y + CREST / 2 + 0.5);
}

export function calendarImageHeight(sections: CalendarSection[]): number {
  let h = HEADER_H;
  for (const s of sections) {
    h += SECTION_TITLE_H;
    for (const r of s.rounds) {
      h += ROUND_HEAD_H + r.matches.length * ROW_H + ROUND_GAP;
    }
    h += SECTION_GAP;
  }
  return h + FOOTER_H;
}

export async function renderCalendarImage(
  sections: CalendarSection[],
  opts: { title: string; subtitle: string }
): Promise<Blob> {
  if (typeof document === "undefined") {
    throw new Error("El navegador no permite generar la imagen del calendario.");
  }

  const urls = new Set<string>();
  for (const s of sections) {
    for (const r of s.rounds) {
      for (const m of r.matches) {
        if (m.homeCrestUrl) urls.add(m.homeCrestUrl);
        if (m.awayCrestUrl) urls.add(m.awayCrestUrl);
      }
    }
  }
  const crestEntries = await Promise.all(
    Array.from(urls).map(async (u) => [u, await loadCrest(u)] as const)
  );
  const crests = new Map<string, HTMLImageElement | null>(crestEntries);

  const height = calendarImageHeight(sections);
  const scale = height * 2 <= MAX_CANVAS_PX ? 2 : 1;
  const canvas = document.createElement("canvas");
  canvas.width = WIDTH * scale;
  canvas.height = height * scale;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    throw new Error("Tu navegador no soporta canvas para generar la imagen.");
  }
  ctx.scale(scale, scale);

  // Fondo
  ctx.fillStyle = "#0a100e";
  ctx.fillRect(0, 0, WIDTH, height);
  const headGrad = ctx.createLinearGradient(0, 0, WIDTH, 0);
  headGrad.addColorStop(0, "#065f46");
  headGrad.addColorStop(1, "#0f766e");
  ctx.fillStyle = headGrad;
  ctx.fillRect(0, 0, WIDTH, HEADER_H - 12);

  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  ctx.fillStyle = "#ffffff";
  ctx.font = "bold 30px 'Segoe UI', Arial, sans-serif";
  ctx.fillText(fitText(ctx, opts.title, WIDTH - PAD * 2), PAD, 46);
  ctx.fillStyle = "#d1fae5";
  ctx.font = "600 17px 'Segoe UI', Arial, sans-serif";
  ctx.fillText(fitText(ctx, opts.subtitle, WIDTH - PAD * 2), PAD, 76);

  let y = HEADER_H;
  const cx = WIDTH / 2;
  const nameMax = cx - SCORE_HALF - 8 - CREST - 8 - PAD;

  for (const section of sections) {
    // Cabecera de grupo / fase
    ctx.fillStyle = "#10b981";
    ctx.fillRect(PAD, y + 6, 5, SECTION_TITLE_H - 14);
    ctx.fillStyle = "#34d399";
    ctx.font = "bold 22px 'Segoe UI', Arial, sans-serif";
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    ctx.fillText(section.title, PAD + 16, y + 28);
    y += SECTION_TITLE_H;

    for (const round of section.rounds) {
      ctx.fillStyle = "#13201b";
      ctx.fillRect(PAD, y, WIDTH - PAD * 2, ROUND_HEAD_H);
      ctx.fillStyle = "#9fb7ae";
      ctx.font = "bold 13px 'Segoe UI', Arial, sans-serif";
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillText(round.label.toUpperCase(), PAD + 12, y + ROUND_HEAD_H / 2 + 1);
      y += ROUND_HEAD_H;

      round.matches.forEach((m, idx) => {
        if (idx % 2 === 1) {
          ctx.fillStyle = "rgba(255,255,255,0.03)";
          ctx.fillRect(PAD, y, WIDTH - PAD * 2, ROW_H);
        }
        const midY = y + ROW_H / 2;
        const crestY = y + (ROW_H - CREST) / 2;

        // Marcador
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillStyle = m.played ? "#ffffff" : "#6b8a7f";
        ctx.font = m.played
          ? "bold 17px 'Segoe UI', Arial, sans-serif"
          : "15px 'Segoe UI', Arial, sans-serif";
        ctx.fillText(m.scoreText, cx, midY - (m.penText ? 5 : 0) + 1);
        if (m.penText) {
          ctx.fillStyle = "#fbbf24";
          ctx.font = "11px 'Segoe UI', Arial, sans-serif";
          ctx.fillText(m.penText, cx, midY + 10);
        }

        // Local
        const homeCrestX = cx - SCORE_HALF - 8 - CREST;
        drawCrest(
          ctx,
          m.homeCrestUrl ? (crests.get(m.homeCrestUrl) ?? null) : null,
          m.homeAbbr,
          homeCrestX,
          crestY
        );
        ctx.fillStyle = "#e6f2ed";
        ctx.font = "600 16px 'Segoe UI', Arial, sans-serif";
        ctx.textAlign = "right";
        ctx.textBaseline = "middle";
        ctx.fillText(fitText(ctx, m.homeName, nameMax), homeCrestX - 8, midY + 1);

        // Visitante
        const awayCrestX = cx + SCORE_HALF + 8;
        drawCrest(
          ctx,
          m.awayCrestUrl ? (crests.get(m.awayCrestUrl) ?? null) : null,
          m.awayAbbr,
          awayCrestX,
          crestY
        );
        ctx.fillStyle = "#e6f2ed";
        ctx.font = "600 16px 'Segoe UI', Arial, sans-serif";
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillText(fitText(ctx, m.awayName, nameMax), awayCrestX + CREST + 8, midY + 1);

        y += ROW_H;
      });
      y += ROUND_GAP;
    }
    y += SECTION_GAP;
  }

  ctx.fillStyle = "#4b6b5f";
  ctx.font = "12px 'Segoe UI', Arial, sans-serif";
  ctx.textAlign = "right";
  ctx.textBaseline = "alphabetic";
  ctx.fillText("ESMS Modern", WIDTH - PAD, height - 14);

  return new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("No se pudo generar la imagen (el navegador bloqueó el canvas)."));
    }, "image/png");
  });
}

export async function downloadCalendarImage(
  sections: CalendarSection[],
  opts: { title: string; subtitle: string; fileBase: string }
): Promise<void> {
  const blob = await renderCalendarImage(sections, opts);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `calendario_${slugifyForFile(opts.fileBase)}.png`;
  a.click();
  URL.revokeObjectURL(url);
}
