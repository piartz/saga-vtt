import type { PointerEvent } from "react";
import type { SagaGame, SagaTerrainPiece } from "../protocol.generated";
import { TERRAIN_COLORS, terrainType } from "./terrainDraft";

// Terrain pieces drawn under the figures: fill by type, dashed edge for uneven, red edge for
// dangerous. Height and cover are listed in each piece's tooltip.
type Props = {
  game: SagaGame;
  textColor: string;
  showSpacing?: boolean;
  highlightId?: string | null;
  positions?: Record<string, { x_q: number; y_q: number }>;
  onPointerDown?: (event: PointerEvent, piece: SagaTerrainPiece) => void;
};

export function TerrainLayer({ game, textColor, showSpacing = false, highlightId = null, positions = {}, onPointerDown }: Props) {
  const s = 4 * game.board.q_per_inch;
  return <g>
    {game.terrain.map((piece) => {
      const kind = terrainType(game, piece.type_id);
      const at = positions[piece.id] ?? piece;
      const dangerous = kind?.difficulty === "dangerous";
      const uneven = kind?.difficulty === "uneven";
      return <g key={piece.id} onPointerDown={onPointerDown ? (e) => onPointerDown(e, piece) : undefined}
        style={{ cursor: onPointerDown ? "grab" : "default" }}>
        {showSpacing && <circle cx={at.x_q} cy={at.y_q} r={piece.radius_q + s} fill="none" stroke={textColor}
          strokeWidth={8} strokeDasharray="30 40" opacity={0.35} style={{ pointerEvents: "none" }} />}
        <circle cx={at.x_q} cy={at.y_q} r={piece.radius_q} fill={TERRAIN_COLORS[piece.type_id] ?? "#888"}
          fillOpacity={0.4} stroke={dangerous ? "#f43f5e" : highlightId === piece.id ? "#6ee7b7" : textColor}
          strokeWidth={highlightId === piece.id ? 26 : 14} strokeDasharray={dangerous || uneven ? "60 35" : undefined}
          strokeOpacity={0.8} />
        <text x={at.x_q} y={at.y_q + 50} textAnchor="middle" fill={textColor} fontSize={150} opacity={0.85}
          style={{ pointerEvents: "none", userSelect: "none" }}>{kind?.name ?? piece.type_id}</text>
        <title>{kind ? `${kind.name}: ${piece.size}, ${kind.height}, ${kind.difficulty}, ${kind.cover === "none" ? "no" : kind.cover} cover`
          : piece.type_id}</title>
      </g>;
    })}
  </g>;
}
