import { useRef, useState } from "react";
import type { CSSProperties, PointerEvent } from "react";
import type { CommandType, SagaGame, SagaTerrainPiece } from "../protocol.generated";
import type { Point } from "./deploymentDraft";
import { TerrainLayer } from "./TerrainLayer";
import { catalogProblem, terrainPositionHint, terrainType, TERRAIN_COLORS } from "./terrainDraft";

// Clash terrain setup (p.48, MVP M4): players alternate placing pieces from the first player. Once
// three pieces are down, a player may move one up to M instead; the opponent may then place one
// final piece or decline. Pieces are circles in this MVP.

type Theme = { surface: string; border: string; text: string; muted: string; inputBg: string; accent: string };
type Props = {
  game: SagaGame;
  seatId: string | null;
  canAct: boolean;
  theme: Theme;
  command: (type: CommandType, payload: unknown) => void;
};
type Drag = { pointerId: number; piece: SagaTerrainPiece; origin: Point; at: Point };

export function SagaTerrainSetup({ game, seatId, canAct, theme, command }: Props) {
  const d = game.deployment;
  const b = game.board;
  const inch = b.q_per_inch;
  const myTurn = seatId !== null && d.active_seat_id === seatId;
  const active = canAct && myTurn;
  const [typeId, setTypeId] = useState(game.terrain_catalog[0]?.id ?? "");
  const [size, setSize] = useState<"small" | "large">("small");
  const [inches, setInches] = useState(6);
  const [mode, setMode] = useState<"idle" | "place" | "move">("idle");
  const [hover, setHover] = useState<Point | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const boardRef = useRef<SVGSVGElement>(null);
  const kind = terrainType(game, typeId);
  const chosenSize = kind && !kind.sizes.includes(size) ? kind.sizes[0] : size;
  const range = game.terrain_diameters.find((r) => r.size === chosenSize);
  const minInches = Math.ceil((range?.min_q ?? inch) / inch);
  const maxInches = Math.floor((range?.max_q ?? inch) / inch);
  const diameterInches = Math.max(minInches, Math.min(inches, maxInches));
  const radius = (diameterInches * inch) / 2;
  const blocked = catalogProblem(game, typeId, chosenSize);
  const ghost = mode === "place" && hover ? { x_q: hover.x, y_q: hover.y } : null;
  const ghostHint = ghost ? terrainPositionHint(game, ghost, radius) : null;
  const moveReach = 6 * inch;
  const dragHint = drag ? (Math.hypot(drag.at.x - drag.origin.x, drag.at.y - drag.origin.y) > moveReach
    ? "A piece can move at most M." : terrainPositionHint(game, { x_q: drag.at.x, y_q: drag.at.y }, drag.piece.radius_q, drag.piece.id))
    : null;
  const canMove = game.terrain.length >= 3 && !d.terrain_final_offer;
  const row: CSSProperties = { display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" };
  const inputStyle: CSSProperties = { background: theme.inputBg, color: theme.text, border: `1px solid ${theme.border}`, padding: 6, borderRadius: 5 };
  const button = (chosen = false): CSSProperties => ({
    border: `1px solid ${chosen ? theme.accent : theme.border}`, borderRadius: 6, padding: "7px 12px",
    background: chosen ? theme.accent : theme.inputBg, color: chosen ? "#101827" : theme.text, cursor: "pointer",
  });

  function point(event: PointerEvent): Point | null {
    const matrix = boardRef.current?.getScreenCTM();
    if (!matrix) return null;
    const p = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
    return { x: Math.round(p.x), y: Math.round(p.y) };
  }

  function pointerUp(event: PointerEvent<SVGSVGElement>) {
    const p = point(event);
    if (drag && drag.pointerId === event.pointerId) {
      const at = p ?? drag.at;
      if (active && (at.x !== drag.origin.x || at.y !== drag.origin.y)) {
        command("MOVE_TERRAIN", { piece_id: drag.piece.id, x_q: at.x, y_q: at.y });
        setMode("idle");
      }
      setDrag(null);
      return;
    }
    if (active && mode === "place" && p && !blocked) {
      command("PLACE_TERRAIN", { type_id: typeId, size: chosenSize, diameter_q: diameterInches * inch, x_q: p.x, y_q: p.y });
      setMode("idle");
      setHover(null);
    }
  }

  function startMove(event: PointerEvent, piece: SagaTerrainPiece) {
    if (!active || mode !== "move" || event.button !== 0) return;
    const p = point(event);
    if (!p) return;
    event.stopPropagation();
    boardRef.current?.setPointerCapture(event.pointerId);
    setDrag({ pointerId: event.pointerId, piece, origin: { x: piece.x_q, y: piece.y_q }, at: { x: piece.x_q, y: piece.y_q } });
  }

  const status = !myTurn ? `Waiting for ${d.active_seat_id} to set up terrain.`
    : d.terrain_final_offer ? "Your opponent moved a piece: place one final piece, or decline."
      : mode === "move" ? "Drag a piece up to M; it must stay at least S from every other piece."
        : mode === "place" ? ghostHint ?? "Click the table to place the piece."
          : game.terrain.length >= 3 ? "Place a piece, or move one instead (that ends the alternation)."
            : `Place a piece (${3 - game.terrain.length} more before anyone may move one instead).`;

  return <div style={{ display: "grid", gap: 10 }}>
    <span style={{ color: theme.muted }}>
      Clash of Warlords terrain: the first player places a piece anywhere, then players alternate, each piece at
      least S from the others. Once three pieces are down, a player may move one up to M instead; the opponent may
      then place one last piece. Every piece here is a circle.
    </span>
    {myTurn && <div style={row}>
      <label>Terrain {" "}<select aria-label="Terrain type" style={inputStyle} value={typeId} disabled={!active}
        onChange={(e) => setTypeId(e.target.value)}>
        {game.terrain_catalog.map((t) => {
          const placed = game.terrain.filter((p) => p.type_id === t.id).length;
          return <option key={t.id} value={t.id} disabled={placed >= t.max_count}>
            {t.name} ({placed}/{t.max_count}) · {t.height}, {t.difficulty}, {t.cover === "none" ? "no" : t.cover} cover</option>;
        })}
      </select></label>
      <label>Size {" "}<select aria-label="Terrain size" style={inputStyle} value={chosenSize} disabled={!active}
        onChange={(e) => setSize(e.target.value as "small" | "large")}>
        {(kind?.sizes ?? []).map((sz) => <option key={sz} value={sz} disabled={catalogProblem(game, typeId, sz) !== null}>{sz}</option>)}
      </select></label>
      <label>Across {" "}<select aria-label="Terrain diameter" style={inputStyle} value={diameterInches} disabled={!active}
        onChange={(e) => setInches(Number(e.target.value))}>
        {Array.from({ length: maxInches - minInches + 1 }, (_, i) => minInches + i).map((n) => <option key={n} value={n}>{n} inches</option>)}
      </select></label>
      <button style={button(mode === "place")} disabled={!active || blocked !== null}
        onClick={() => setMode(mode === "place" ? "idle" : "place")}>{mode === "place" ? "Cancel" : "Place terrain"}</button>
      {canMove && <button style={button(mode === "move")} disabled={!active} onClick={() => setMode(mode === "move" ? "idle" : "move")}>
        {mode === "move" ? "Cancel move" : "Move a piece instead"}</button>}
      {d.terrain_final_offer && <button style={button()} disabled={!active} onClick={() => command("DECLINE_TERRAIN", {})}>No final piece</button>}
      {blocked && <small style={{ color: "#fda4af" }}>{kind?.name}: {blocked}.</small>}
    </div>}
    <div role="status" style={{ color: ghostHint || dragHint ? "#fda4af" : theme.muted }}>{dragHint ?? status}</div>
    <div style={{ overflow: "auto", maxHeight: "75vh", border: `1px solid ${theme.border}`, borderRadius: 8 }}>
      <svg ref={boardRef} role="img" aria-label="SAGA terrain board" viewBox={`0 0 ${b.width_q} ${b.height_q}`}
        onPointerMove={(e) => {
          const p = point(e);
          if (!p) return;
          if (mode === "place") setHover(p);
          if (drag && drag.pointerId === e.pointerId) setDrag({ ...drag, at: p });
        }}
        onPointerUp={pointerUp} onPointerLeave={() => setHover(null)} onPointerCancel={() => setDrag(null)}
        style={{ display: "block", width: "100%", background: theme.inputBg, touchAction: "none", cursor: mode === "place" ? "crosshair" : "default" }}>
        <rect width={b.width_q} height={b.height_q} fill={theme.inputBg} />
        {d.zones.map((z, i) => <rect key={z.seat_id} x={z.x_min_q} y={z.y_min_q} width={z.x_max_q - z.x_min_q}
          height={z.y_max_q - z.y_min_q} fill={i === 0 ? "#60a5fa" : "#fb923c"} opacity={0.08} />)}
        {Array.from({ length: 13 }, (_, i) => <line key={`x${i}`} x1={i * 4 * inch} x2={i * 4 * inch} y2={b.height_q} stroke={theme.border} strokeWidth={8} />)}
        {Array.from({ length: 10 }, (_, i) => <line key={`y${i}`} y1={i * 4 * inch} y2={i * 4 * inch} x2={b.width_q} stroke={theme.border} strokeWidth={8} />)}
        <TerrainLayer game={game} textColor={theme.text} showSpacing={mode !== "idle"} highlightId={drag?.piece.id ?? null}
          positions={drag ? { [drag.piece.id]: { x_q: drag.at.x, y_q: drag.at.y } } : {}}
          onPointerDown={mode === "move" ? startMove : undefined} />
        {drag && <circle cx={drag.origin.x} cy={drag.origin.y} r={moveReach} fill="none" stroke="#6ee7b7" strokeWidth={10}
          strokeDasharray="40 35" opacity={0.5} style={{ pointerEvents: "none" }} />}
        {ghost && <circle cx={ghost.x_q} cy={ghost.y_q} r={radius} fill={TERRAIN_COLORS[typeId] ?? "#888"} fillOpacity={0.35}
          stroke={ghostHint ? "#fb7185" : "#6ee7b7"} strokeWidth={18} strokeDasharray="40 30" style={{ pointerEvents: "none" }} />}
      </svg>
    </div>
  </div>;
}
