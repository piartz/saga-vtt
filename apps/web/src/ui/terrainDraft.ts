// Terrain previews (MVP M4). The server validates placement and movement; these only advise.
import type { FigurePosition, SagaGame, SagaTerrainPiece, SagaTerrainType } from "../protocol.generated";

export type TerrainChoice = { typeId: string; size: "small" | "large"; diameter: number };

export function terrainType(game: SagaGame, typeId: string): SagaTerrainType | undefined {
  return game.terrain_catalog.find((t) => t.id === typeId);
}

export function isDifficult(game: SagaGame, piece: SagaTerrainPiece): boolean {
  return terrainType(game, piece.type_id)?.difficulty !== "open";
}

/** Why this type/size cannot be placed at all any more (catalog limits), or null. */
export function catalogProblem(game: SagaGame, typeId: string, size: "small" | "large"): string | null {
  const kind = terrainType(game, typeId);
  if (!kind) return "unknown terrain";
  if (!kind.sizes.includes(size)) return `${size} pieces are not available`;
  const same = game.terrain.filter((t) => t.type_id === typeId);
  if (same.length >= kind.max_count) return `all ${kind.max_count} placed`;
  if (size === "large" && same.some((t) => t.size === "large")) return "one large piece already";
  return null;
}

/** Why a piece of `radius` cannot stand at `centre`: off the table or within S of another piece. */
export function terrainPositionHint(
  game: SagaGame, centre: FigurePosition, radius: number, ignoreId: string | null = null,
): string | null {
  const b = game.board;
  if (centre.x_q - radius < 0 || centre.y_q - radius < 0 || centre.x_q + radius > b.width_q || centre.y_q + radius > b.height_q) {
    return "Terrain must lie wholly on the table.";
  }
  const s = 4 * b.q_per_inch;
  if (game.terrain.some((t) => t.id !== ignoreId &&
    (t.x_q - centre.x_q) ** 2 + (t.y_q - centre.y_q) ** 2 < (s + radius + t.radius_q) ** 2)) {
    return "Keep terrain at least S away from every other piece.";
  }
  return null;
}

export function segmentDistance2(p: FigurePosition, a: FigurePosition, b: FigurePosition): number {
  const dx = b.x_q - a.x_q;
  const dy = b.y_q - a.y_q;
  const length2 = dx * dx + dy * dy;
  const t = length2 === 0 ? 0 : Math.max(0, Math.min(1, ((p.x_q - a.x_q) * dx + (p.y_q - a.y_q) * dy) / length2));
  return (p.x_q - a.x_q - t * dx) ** 2 + (p.y_q - a.y_q - t * dy) ** 2;
}

/** Any figure's base is in uneven or dangerous terrain somewhere along its straight move. */
export function moveSlowed(game: SagaGame, starts: FigurePosition[], ends: FigurePosition[], radius: number): boolean {
  return game.terrain.some((t) => isDifficult(game, t) && starts.some((start, i) =>
    segmentDistance2(t, start, ends[i]) < (radius + t.radius_q) ** 2));
}

export const TERRAIN_COLORS: Record<string, string> = {
  fields: "#a3a635", hill: "#b08d57", marsh: "#2a9d8f", rocky_ground: "#8b8f98",
  ruins: "#9a5b2f", steep_hill: "#7c4a1e", woods: "#2f7d32",
};
