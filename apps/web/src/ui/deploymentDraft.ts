// Local pointer previews only. The server validates the complete batch on Finish deployment.
import type { DeploymentZone, FigurePosition } from "../protocol.generated";

export type PreviewBase = FigurePosition & { radius_q: number };
export type Point = { x: number; y: number };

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

export function referenceFigure(figures: FigurePosition[], reach: number): number {
  return figures.findIndex((a) => figures.every((b) => inReach(a, b, reach)));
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
  if (referenceFigure(figures, (mounted ? 6 : 4) * qPerInch + 2 * radius) < 0) {
    return `Keep a reference figure within ${mounted ? "M" : "S"} of every other base.`;
  }
  return null;
}
