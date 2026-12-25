// Local pointer previews only. The server validates the complete batch on Finish deployment.
import type { DeploymentZone, FigurePosition } from "../protocol.generated";

export type PreviewBase = FigurePosition & { radius_q: number };
export type Point = { x: number; y: number };
export type Bounds = { x0: number; y0: number; x1: number; y1: number };
export type ProfileSizes = { id: string; unit_figures: { min: number; max: number } };

export function formationAt(point: Point, size: number, radius: number): FigurePosition[] {
  const columns = Math.min(4, size);
  const rows = Math.ceil(size / columns);
  const spacing = radius * 2 + 20;
  return Array.from({ length: size }, (_, i) => ({
    x_q: Math.round(point.x + ((i % columns) - (columns - 1) / 2) * spacing),
    y_q: Math.round(point.y + (Math.floor(i / columns) - (rows - 1) / 2) * spacing),
  }));
}

export function dragFormation(
  original: FigurePosition[], from: Point, to: Point, figureIndex: number | null,
  radius: number, width: number, height: number,
): FigurePosition[] {
  const moving = figureIndex === null ? original : [original[figureIndex]];
  const dx = Math.max(radius - Math.min(...moving.map((f) => f.x_q)), Math.min(
    Math.round(to.x - from.x), width - radius - Math.max(...moving.map((f) => f.x_q)),
  ));
  const dy = Math.max(radius - Math.min(...moving.map((f) => f.y_q)), Math.min(
    Math.round(to.y - from.y), height - radius - Math.max(...moving.map((f) => f.y_q)),
  ));
  return original.map((f, index) => figureIndex === null || index === figureIndex
    ? { x_q: f.x_q + dx, y_q: f.y_q + dy } : { ...f });
}

export function inReach(a: FigurePosition, b: FigurePosition, reach: number): boolean {
  return (a.x_q - b.x_q) ** 2 + (a.y_q - b.y_q) ** 2 <= reach ** 2;
}

export function cohesionLinks(figures: FigurePosition[], reach: number): [number, number][] {
  const reached = new Set([0]);
  const links: [number, number][] = [];
  const queue = figures.length ? [0] : [];
  for (let cursor = 0; cursor < queue.length; cursor++) {
    const i = queue[cursor];
    figures.forEach((f, j) => {
      if (!reached.has(j) && inReach(figures[i], f, reach)) {
        reached.add(j); queue.push(j); links.push([i, j]);
      }
    });
  }
  return links;
}

/**
 * Index of a figure whose circle of `formationRadius` (S, or M when mounted), centred on it, wholly
 * contains every base of radius `baseRadius` (p.8; interpretation I03), or -1.
 */
export function referenceFigure(figures: FigurePosition[], formationRadius: number, baseRadius: number): number {
  const reach = formationRadius - baseRadius;
  // Prefer the most central qualifying figure, so the drawn circle sits over the unit.
  let best = -1;
  let bestSpread = Infinity;
  figures.forEach((a, i) => {
    const spread = Math.max(...figures.map((b) => (a.x_q - b.x_q) ** 2 + (a.y_q - b.y_q) ** 2));
    if (spread <= reach * reach && spread < bestSpread) { best = i; bestSpread = spread; }
  });
  return reach < 0 ? -1 : best;
}

/** The default rectangle for these figures, centred where they are now and kept inside `bounds`. */
export function resetFormation(figures: FigurePosition[], radius: number, bounds: Bounds): FigurePosition[] {
  const centre = {
    x: figures.reduce((sum, f) => sum + f.x_q, 0) / figures.length,
    y: figures.reduce((sum, f) => sum + f.y_q, 0) / figures.length,
  };
  const rectangle = formationAt(centre, figures.length, radius);
  const clamp = (values: number[], low: number, high: number) =>
    Math.max(low + radius - Math.min(...values), Math.min(0, high - radius - Math.max(...values)));
  const dx = clamp(rectangle.map((f) => f.x_q), bounds.x0, bounds.x1);
  const dy = clamp(rectangle.map((f) => f.y_q), bounds.y0, bounds.y1);
  return rectangle.map((f) => ({ x_q: f.x_q + dx, y_q: f.y_q + dy }));
}

/** How many legal units `figures` of one profile can form, or null if no split works. */
export function unitCountRange(profile: ProfileSizes, figures: number): [number, number] | null {
  if (figures === 0) return [0, 0];
  const low = Math.ceil(figures / profile.unit_figures.max);
  const high = Math.floor(figures / profile.unit_figures.min);
  return low <= high ? [low, high] : null;
}

/** The fewest and most legal units a pool can form (every count between works too), or null. */
export function poolUnitRange(profiles: ProfileSizes[], pool: Record<string, number>): [number, number] | null {
  let low = 0;
  let high = 0;
  for (const [profileId, count] of Object.entries(pool)) {
    const profile = profiles.find((p) => p.id === profileId);
    const span = profile ? unitCountRange(profile, count) : null;
    if (!span) return null;
    low += span[0];
    high += span[1];
  }
  return [low, high];
}

/**
 * Why placing a unit of `size` figures of `profileId` would make deployment impossible to finish,
 * or null. `unitsAfter` is how many more units the rest of the pool must form afterwards (the
 * first player's declared count), or null when any number will do (the opponent's whole warband).
 */
export function sizeProblem(
  profiles: ProfileSizes[], pool: Record<string, number>, profileId: string, size: number, unitsAfter: number | null,
): string | null {
  const after = { ...pool, [profileId]: (pool[profileId] ?? 0) - size };
  if (after[profileId] < 0) return "not enough figures";
  const span = poolUnitRange(profiles, after);
  if (!span) return "leftover figures could not form a unit";
  if (unitsAfter !== null && (unitsAfter < span[0] || unitsAfter > span[1])) {
    return unitsAfter < span[0] ? "leaves more figures than your declared units can hold"
      : "leaves too few figures for your declared units";
  }
  return null;
}

export function placementHint(
  figures: FigurePosition[], radius: number, mounted: boolean, zone: DeploymentZone,
  others: PreviewBase[], qPerInch: number,
): string | null {
  if (figures.some((f) => f.x_q - radius < zone.x_min_q || f.x_q + radius > zone.x_max_q ||
    f.y_q - radius < zone.y_min_q || f.y_q + radius > zone.y_max_q)) {
    return "Keep every base inside your shaded deployment zone.";
  }
  if (figures.some((f, i) => [...others, ...figures.slice(0, i).map((g) => ({ ...g, radius_q: radius }))]
    .some((g) => (f.x_q - g.x_q) ** 2 + (f.y_q - g.y_q) ** 2 < (radius + g.radius_q) ** 2))) {
    return "Separate the overlapping bases.";
  }
  if (cohesionLinks(figures, 2 * qPerInch + 2 * radius).length < figures.length - 1) {
    return "Bring the figures together into one connected group within VS.";
  }
  if (referenceFigure(figures, (mounted ? 6 : 4) * qPerInch, radius) < 0) {
    return `Fit every base inside a circle of radius ${mounted ? "M" : "S"} centred on one figure.`;
  }
  return null;
}
