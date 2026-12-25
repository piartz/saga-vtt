import { useEffect, useRef, useState } from "react";
import type { CSSProperties, PointerEvent } from "react";
import type { CommandType, FigurePosition, SagaGame, SagaUnit } from "../protocol.generated";
import {
  cohesionLinks, dragFormation, formationAt, placementHint, referenceFigure, resetFormation, sizeProblem,
} from "./deploymentDraft";
import type { Point } from "./deploymentDraft";
import { SagaTerrainSetup } from "./SagaTerrainSetup";
import { TerrainLayer } from "./TerrainLayer";

type Theme = { surface: string; border: string; text: string; muted: string; inputBg: string; accent: string };
type Loadout = { id: string; name: string; profile_id: string; equipment_ids: string[] };
type Profile = { id: string; unit_figures: { min: number; max: number } };
type PackOptions = { loadouts: Loadout[]; profiles: Profile[] };
type Props = {
  game: SagaGame;
  seatId: string | null;
  canAct: boolean;
  apiBaseUrl: string;
  theme: Theme;
  lastError: string | null;
  stateVersion: number;
  command: (type: CommandType, payload: unknown, expectedStateVersion?: number) => void;
};
type Drag = {
  pointerId: number;
  stateVersion: number;
  unitId: string | null;
  figureIndex: number | null;
  origin: Point;
  original: FigurePosition[];
  positions: FigurePosition[];
};

const STAGE_NAMES = {
  first_player: "Who deploys first?",
  terrain: "Terrain setup",
  declaration: "Choose your final unit count",
  first_batch: "Opening deployment",
  opponent: "Second player's deployment",
  remainder: "Final deployment",
  complete: "Deployment complete",
};
const NAMES: Record<string, string> = { warlord: "Warlord", hearthguards: "Hearthguards", warriors: "Warriors", levies: "Levies" };
const MARKS: Record<string, string> = { warlord: "W", hearthguards: "H", warriors: "W", levies: "L" };

export function SagaDeployment({ game, seatId, canAct, apiBaseUrl, theme, command, lastError, stateVersion }: Props) {
  const [pack, setPack] = useState<PackOptions | null>(null);
  const [packError, setPackError] = useState(false);
  const [declared, setDeclared] = useState<number | null>(null);
  const [loadoutId, setLoadoutId] = useState("warlord-foot");
  const [requestedSize, setRequestedSize] = useState(4);
  const [placing, setPlacing] = useState(false);
  const [hover, setHover] = useState<Point | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tool, setTool] = useState<"unit" | "figure">("unit");
  const [showCohesion, setShowCohesion] = useState(true);
  const [zoom, setZoom] = useState(1);
  const boardRef = useRef<SVGSVGElement>(null);
  const d = game.deployment;
  const b = game.board;
  const pool = game.pools.find((p) => p.seat_id === seatId);
  const ownUnits = game.units.filter((u) => u.seat_id === seatId);
  const batchIds = new Set(d.editable_unit_ids);
  const ownBatch = ownUnits.filter((u) => batchIds.has(u.id));
  const selected = game.units.find((u) => u.id === selectedId);
  const myStep = seatId === d.active_seat_id && ["first_batch", "opponent", "remainder"].includes(d.stage);
  const active = canAct && myStep;
  const remaining = pool?.figures.reduce((sum, f) => sum + f.count, 0) ?? 0;
  const availableFor = (profileId: string) => pool?.figures.find((f) => f.profile_id === profileId)?.count ?? 0;
  const allowed = pack?.loadouts.filter((l) => availableFor(l.profile_id) >=
    (pack.profiles.find((p) => p.id === l.profile_id)?.unit_figures.min ?? Infinity)) ?? [];
  // What each placement leaves behind: the first player must keep exactly their declared count
  // reachable; the opponent must keep every remaining figure in some legal unit.
  const poolCounts: Record<string, number> = Object.fromEntries(pool?.figures.map((f) => [f.profile_id, f.count]) ?? []);
  const batchQuota = d.stage === "first_batch" && d.declared_units !== null ? Math.ceil(d.declared_units / 2) : null;
  const unitsAfterPlacing = d.declared_units !== null && seatId === d.first_seat_id
    ? d.declared_units - ownUnits.length - 1 : null;
  const mustPlaceWarlord = batchQuota !== null && ownBatch.length === batchQuota - 1 &&
    !ownBatch.some((u) => u.profile_id === "warlord");
  const sizesFor = (profileId: string) => {
    const sizes = pack?.profiles.find((p) => p.id === profileId)?.unit_figures ?? { min: 1, max: 1 };
    return Array.from({ length: Math.max(0, Math.min(sizes.max, availableFor(profileId)) - sizes.min + 1) }, (_, i) => sizes.min + i);
  };
  const placementProblem = (profileId: string, n: number): string | null => {
    if (!pack) return null;
    if (batchQuota !== null && ownBatch.length >= batchQuota) return "this step already has its units";
    if (mustPlaceWarlord && profileId !== "warlord") return "the last unit of this step must be your Warlord";
    return sizeProblem(pack.profiles, poolCounts, profileId, n, unitsAfterPlacing);
  };
  const usable = (profileId: string) => sizesFor(profileId).some((n) => !placementProblem(profileId, n));
  const loadout = allowed.find((l) => l.id === loadoutId) ?? allowed.find((l) => usable(l.profile_id)) ?? allowed[0];
  const profile = pack?.profiles.find((p) => p.id === loadout?.profile_id);
  const minSize = profile?.unit_figures.min ?? 1;
  const maxSize = Math.min(profile?.unit_figures.max ?? 1, loadout ? availableFor(loadout.profile_id) : 0);
  const clamped = Math.max(minSize, Math.min(requestedSize, maxSize));
  const feasible = loadout ? sizesFor(loadout.profile_id).filter((n) => !placementProblem(loadout.profile_id, n)) : [];
  // Keep the player's size when it still works; otherwise suggest the closest one that does.
  const size = feasible.includes(clamped) || feasible.length === 0 ? clamped
    : feasible.reduce((best, n) => Math.abs(n - clamped) < Math.abs(best - clamped) ? n : best);
  const sizeBlocked = loadout ? placementProblem(loadout.profile_id, size) : null;
  const newRadius = loadout?.equipment_ids.includes("horse") ? b.mounted_radius_q : b.foot_radius_q;
  const zone = d.zones.find((z) => z.seat_id === seatId);
  const batchTarget = d.declared_units === null || d.stage === "opponent" ? null : d.stage === "first_batch"
    ? Math.ceil(d.declared_units / 2) : d.declared_units - (ownUnits.length - ownBatch.length);
  const plan = d.stage === "opponent" ? "Deploy every figure, in units of 4 to 12 (your Warlord alone)."
    : d.declared_units === null ? "" : d.stage === "first_batch"
      ? `You declared ${d.declared_units} units. Place ${batchTarget} now, including your Warlord; after your opponent, your other figures must form exactly ${d.declared_units - (batchTarget ?? 0)} more.`
      : `You declared ${d.declared_units} units. Place your last ${batchTarget} using every remaining figure.`;
  const row: CSSProperties = { display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" };
  const button = (chosen = false): CSSProperties => ({
    border: `1px solid ${chosen ? theme.accent : theme.border}`, borderRadius: 6,
    padding: "7px 12px", background: chosen ? theme.accent : theme.inputBg,
    color: chosen ? "#101827" : theme.text, cursor: "pointer",
  });
  const inputStyle: CSSProperties = { background: theme.inputBg, color: theme.text,
    border: `1px solid ${theme.border}`, padding: 6, borderRadius: 5, maxWidth: "100%" };

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${apiBaseUrl}/rules/packs/${game.pack_id}/${game.pack_version}`, { signal: controller.signal })
      .then((r) => { if (!r.ok) throw new Error("pack"); return r.json(); })
      .then((data: PackOptions) => setPack(data))
      .catch(() => { if (!controller.signal.aborted) setPackError(true); });
    return () => controller.abort();
  }, [apiBaseUrl, game.pack_id, game.pack_version]);

  useEffect(() => {
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") { setPlacing(false); setDrag(null); setHover(null); }
    }
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, []);

  const minDeclared = pack ? (pool?.figures.reduce((sum, f) => sum + Math.ceil(f.count /
    pack.profiles.find((p) => p.id === f.profile_id)!.unit_figures.max), 0) ?? 1) : 1;
  const maxDeclared = pack ? (pool?.figures.reduce((sum, f) => sum + Math.floor(f.count /
    pack.profiles.find((p) => p.id === f.profile_id)!.unit_figures.min), 0) ?? 25) : 25;

  function point(event: PointerEvent): Point | null {
    const matrix = boardRef.current?.getScreenCTM();
    if (!matrix) return null;
    const p = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
    return { x: Math.round(p.x), y: Math.round(p.y) };
  }

  function startDrag(event: PointerEvent, unitId: string, figureIndex: number) {
    if (placing || !active || !batchIds.has(unitId) || event.button !== 0) return;
    const p = point(event);
    const unit = game.units.find((u) => u.id === unitId);
    if (!p || !unit) return;
    event.stopPropagation();
    boardRef.current?.setPointerCapture(event.pointerId);
    const positions = unit.figures.map((f) => ({ x_q: f.x_q, y_q: f.y_q }));
    setSelectedId(unitId);
    setDrag({ pointerId: event.pointerId, stateVersion, unitId, figureIndex: tool === "figure" ? figureIndex : null,
      origin: p, original: positions, positions });
  }

  function resetUnit(unit: SagaUnit) {
    if (!zone) return;
    const bounds = { x0: zone.x_min_q, y0: zone.y_min_q, x1: zone.x_max_q, y1: zone.y_max_q };
    command("REPOSITION_DEPLOYMENT_UNIT", {
      unit_id: unit.id, figures: resetFormation(unit.figures, unit.figures[0].radius_q, bounds),
    });
  }

  function newFormation(p: Point) {
    return dragFormation(formationAt(p, size, newRadius), { x: 0, y: 0 }, { x: 0, y: 0 },
      null, newRadius, b.width_q, b.height_q);
  }

  function positionsAt(session: Drag, p: Point) {
    const unit = game.units.find((u) => u.id === session.unitId);
    const radius = unit?.figures[0].radius_q ?? newRadius;
    return session.unitId === null ? newFormation(p) : dragFormation(session.original,
      session.origin, p, session.figureIndex, radius, b.width_q, b.height_q);
  }

  function pointerDown(event: PointerEvent<SVGSVGElement>) {
    if (!active || !placing || !loadout || event.button !== 0) return;
    const p = point(event);
    if (!p) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    const positions = newFormation(p);
    setDrag({ pointerId: event.pointerId, stateVersion, unitId: null, figureIndex: null, origin: p, original: positions, positions });
  }

  function pointerMove(event: PointerEvent<SVGSVGElement>) {
    const p = point(event);
    if (!p || !active) return;
    if (placing) setHover(p);
    if (!drag || drag.pointerId !== event.pointerId) return;
    setDrag({ ...drag, positions: positionsAt(drag, p) });
  }

  function pointerUp(event: PointerEvent<SVGSVGElement>) {
    if (!drag || drag.pointerId !== event.pointerId) return;
    const p = point(event);
    const finalPositions = p ? positionsAt(drag, p) : drag.positions;
    if (active) {
      if (drag.unitId === null && loadout) {
        command("DEPLOY_UNIT", { loadout_id: loadout.id, figures: finalPositions }, drag.stateVersion);
        setPlacing(false); setHover(null);
      } else if (drag.unitId && finalPositions.some((f, i) =>
        f.x_q !== drag.original[i].x_q || f.y_q !== drag.original[i].y_q)) {
        command("REPOSITION_DEPLOYMENT_UNIT", { unit_id: drag.unitId, figures: finalPositions }, drag.stateVersion);
      }
    }
    setDrag(null);
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
  }

  const ghostUnit = drag?.unitId ? game.units.find((u) => u.id === drag.unitId) : null;
  const ghost = active ? drag?.positions ?? (placing && hover && loadout ? newFormation(hover) : null) : null;
  const ghostRadius = ghostUnit?.figures[0].radius_q ?? newRadius;
  const ghostMounted = ghostUnit ? ghostUnit.figures[0].radius_q === b.mounted_radius_q : !!loadout?.equipment_ids.includes("horse");
  const hint = ghost && zone ? placementHint(ghost, ghostRadius, ghostMounted, zone,
    game.units.filter((u) => u.id !== ghostUnit?.id).flatMap((u) => u.figures), b.q_per_inch) : null;
  const inspected = ghost ?? selected?.figures ?? [];
  const inspectedRadius = ghost ? ghostRadius : selected?.figures[0].radius_q ?? b.foot_radius_q;
  const inspectedMounted = ghost ? ghostMounted : inspectedRadius === b.mounted_radius_q;
  const links = cohesionLinks(inspected, 2 * b.q_per_inch + 2 * inspectedRadius);
  const formationRadius = (inspectedMounted ? 6 : 4) * b.q_per_inch;
  const reference = referenceFigure(inspected, formationRadius, inspectedRadius);
  const selectedHint = selected && zone && selected.seat_id === seatId ? placementHint(
    selected.figures, selected.figures[0].radius_q, selected.figures[0].radius_q === b.mounted_radius_q,
    zone, game.units.filter((u) => u.id !== selected.id).flatMap((u) => u.figures), b.q_per_inch,
  ) : null;
  const previewColor = hint ? "#fb7185" : "#6ee7b7";

  return (
    <section style={{ border: `1px solid ${theme.border}`, borderRadius: 10, padding: 14, background: theme.surface, display: "grid", gap: 12 }}>
      <div style={{ ...row, justifyContent: "space-between" }}>
        <div><h2 style={{ margin: 0 }}>{STAGE_NAMES[d.stage]}</h2>
          <small style={{ color: theme.muted }}>Clash of Warlords · 48 × 36 inches · Method A</small></div>
        {d.active_seat_id && <strong style={{ color: d.active_seat_id === seatId ? "#6ee7b7" : theme.muted }}>
          {d.active_seat_id === seatId ? "Your deployment" : `Waiting for ${d.active_seat_id}`}
        </strong>}
      </div>
      {d.stage === "first_player" && <div style={row}>
        <span>Each seat rolls a d6; ties use a coin toss (heads: seat-1, tails: seat-2).</span>
        <button style={button(true)} disabled={!canAct || !seatId} onClick={() => command("ROLL_FIRST_PLAYER", {})}>Roll first player</button>
      </div>}
      {d.first_player_rolls.length === 2 && <small style={{ color: theme.muted }}>
        First-player rolls: {d.first_player_rolls.join(" / ")}. {d.first_seat_id} deploys first.
        {d.first_player_coin !== null && <> Tie-break: {d.first_player_coin === 1 ? "heads" : "tails"}.</>}
      </small>}
      {d.stage === "declaration" && seatId === d.active_seat_id && <div style={{ display: "grid", gap: 8 }}>
        <span style={{ color: theme.muted }}>
          Clash of Warlords: you deploy half your units (rounded up, including your Warlord), your opponent
          deploys everything, then you deploy the rest. Choose how many units your whole warband will form.
          Unit sizes and equipment stay open, but the total is fixed: with {minDeclared} units every unit is as
          large as possible; more units leave you more freedom to split.
        </span>
        <div style={row}>
          <label>Final number of units, including Warlord {" "}<select aria-label="Final unit count" style={inputStyle}
            disabled={!pack || !canAct} value={declared ?? ""} onChange={(e) => setDeclared(Number(e.target.value))}>
            <option value="" disabled>Choose…</option>
            {Array.from({ length: Math.max(0, maxDeclared - minDeclared + 1) }, (_, i) => minDeclared + i)
              .map((n) => <option key={n} value={n}>{n} units</option>)}
          </select></label>
          <button style={button(true)} disabled={!pack || !canAct || declared === null}
            onClick={() => declared !== null && command("DECLARE_UNIT_COUNT", { units: declared })}>Confirm unit count</button>
        </div>
      </div>}
      {!myStep && lastError && <div role="alert" style={{ color: "#fda4af" }}>{lastError}</div>}
      {d.stage === "terrain" && <SagaTerrainSetup game={game} seatId={seatId} canAct={canAct} theme={theme}
        command={(type, payload) => command(type, payload)} />}
      {myStep && <>
        <div style={{ ...row, justifyContent: "space-between", padding: 10, borderRadius: 8, background: theme.inputBg }}>
          <div><strong>{ownBatch.length}{batchTarget === null ? " units placed" : ` / ${batchTarget} units placed`}</strong>
            <div style={{ color: theme.muted, fontSize: 13 }}>{plan} {remaining} figures left in your pool.</div></div>
          <button style={button(true)} disabled={!active || placing || drag !== null} onClick={() => command("FINISH_DEPLOYMENT", {})}>Finish deployment</button>
        </div>
        {lastError && <div role="alert" style={{ color: "#fda4af", padding: 10, border: "1px solid #fb7185", borderRadius: 6 }}>{lastError}</div>}
        <fieldset disabled={!active} style={{ border: 0, padding: 0, margin: 0 }}>
          <legend style={{ fontWeight: 600, marginBottom: 8 }}>Place a unit</legend>
          {packError ? <p>Could not load loadouts. Reload the page to retry.</p> : !pack ? <p>Loading warband…</p> : loadout ? <div style={row}>
            <label>Unit {" "}<select aria-label="Unit loadout" style={inputStyle} value={loadout.id} disabled={placing || drag !== null}
              onChange={(e) => setLoadoutId(e.target.value)}>
              {allowed.map((l) => <option key={l.id} value={l.id} disabled={!usable(l.profile_id)}>
                {l.name} ({availableFor(l.profile_id)} available){usable(l.profile_id) ? "" : " – no size fits your plan"}</option>)}
            </select></label>
            <label>Figures {" "}<select aria-label="Unit size" style={inputStyle} value={size} disabled={placing || drag !== null}
              onChange={(e) => setRequestedSize(Number(e.target.value))}>
              {Array.from({ length: maxSize - minSize + 1 }, (_, i) => minSize + i).map((n) => {
                const problem = placementProblem(loadout.profile_id, n);
                return <option key={n} value={n} disabled={problem !== null}>{n}{problem ? ` – ${problem}` : ""}</option>;
              })}
            </select></label>
            <button style={button(placing)} disabled={!placing && sizeBlocked !== null}
              onClick={() => { setPlacing(!placing); setHover(null); setSelectedId(null); }}>
              {placing ? "Cancel placement (Esc)" : "Place unit"}
            </button>
            {sizeBlocked && <small style={{ color: "#fda4af" }}>This unit {sizeBlocked}. Return or resize a unit to change your plan.</small>}
          </div> : <p style={{ margin: 0 }}>All figures are on the table. Rearrange them, then finish deployment.</p>}
        </fieldset>
        <div style={row}>
          <button style={button(tool === "unit")} aria-pressed={tool === "unit"} disabled={!active} onClick={() => setTool("unit")}>Move units</button>
          <button style={button(tool === "figure")} aria-pressed={tool === "figure"} disabled={!active} onClick={() => setTool("figure")}>Arrange figures</button>
          <label><input type="checkbox" checked={showCohesion} onChange={(e) => setShowCohesion(e.target.checked)} /> Show cohesion</label>
          {selected && batchIds.has(selected.id) && selected.seat_id === seatId &&
            <button style={button()} disabled={!active || drag !== null} onClick={() => resetUnit(selected)}>Reset formation</button>}
        </div>
      </>}
      {d.stage !== "terrain" && <>
      <div role="status" style={{ color: hint || selectedHint ? "#fda4af" : theme.muted, minHeight: 20 }}>
        {hint ?? selectedHint ?? (placing ? "Move the shadow unit onto your shaded zone, then click or drag and release to place it."
          : active ? tool === "figure" ? "Drag any figure to arrange your units. Finish deployment checks the full batch."
            : "Drag a unit to move it. Choose Arrange figures to change its formation."
          : d.stage === "complete" ? "Both warbands are deployed."
          : "You can inspect the battlefield while your opponent deploys.")}
      </div>
      <div style={row}>
        <span style={{ color: theme.muted, fontSize: 12 }}>Grid: S (4 inches) · blue: seat-1 · orange: seat-2</span>
        <button style={button()} aria-label="Zoom out" disabled={zoom === 1} onClick={() => setZoom(Math.max(1, zoom - 0.5))}>−</button>
        <span>{Math.round(zoom * 100)}%</span>
        <button style={button()} aria-label="Zoom in" disabled={zoom === 3} onClick={() => setZoom(Math.min(3, zoom + 0.5))}>+</button>
        <button style={button()} disabled={zoom === 1} onClick={() => setZoom(1)}>Fit battlefield</button>
      </div>
      <div style={{ overflow: "auto", maxHeight: "75vh", border: `1px solid ${theme.border}`, borderRadius: 8 }}>
        <svg ref={boardRef} role="img" aria-label="SAGA deployment board" viewBox={`0 0 ${b.width_q} ${b.height_q}`}
          onPointerDown={pointerDown} onPointerMove={pointerMove} onPointerUp={pointerUp}
          onPointerCancel={() => { setDrag(null); setHover(null); }} onPointerLeave={() => { if (!drag) setHover(null); }}
          style={{ display: "block", width: `min(${zoom * 100}%, ${zoom * 100}vh)`, margin: "0 auto", background: theme.inputBg, touchAction: "none", cursor: placing ? "crosshair" : "default" }}>
          <title>Drag units or individual figures within your shaded deployment zone. Finish deployment validates and locks this step.</title>
          <rect width={b.width_q} height={b.height_q} fill={theme.inputBg} />
          {d.zones.map((z, i) => <g key={z.seat_id} style={{ pointerEvents: "none" }}>
            <rect x={z.x_min_q} y={z.y_min_q} width={z.x_max_q - z.x_min_q} height={z.y_max_q - z.y_min_q}
              fill={i === 0 ? "#60a5fa" : "#fb923c"} opacity={z.seat_id === seatId ? 0.2 : 0.1} />
            <text x={180} y={z.y_min_q + 240} fill={theme.muted} fontSize={170}>{z.seat_id === seatId ? "Your deployment zone" : `${z.seat_id} deployment zone`}</text>
          </g>)}
          {Array.from({ length: 13 }, (_, i) => <line key={`x${i}`} x1={i * 4 * b.q_per_inch} x2={i * 4 * b.q_per_inch} y2={b.height_q} stroke={theme.border} strokeWidth={8} style={{ pointerEvents: "none" }} />)}
          {Array.from({ length: 10 }, (_, i) => <line key={`y${i}`} y1={i * 4 * b.q_per_inch} y2={i * 4 * b.q_per_inch} x2={b.width_q} stroke={theme.border} strokeWidth={8} style={{ pointerEvents: "none" }} />)}
          <g style={{ pointerEvents: "none" }}><TerrainLayer game={game} textColor={theme.text} /></g>
          {showCohesion && (active || selected) && <g style={{ pointerEvents: "none" }}>
            {links.map(([i, j]) => <line key={`${i}:${j}`} x1={inspected[i].x_q} y1={inspected[i].y_q} x2={inspected[j].x_q} y2={inspected[j].y_q} stroke="#6ee7b7" strokeWidth={18} opacity={0.55} />)}
            {reference >= 0 && inspected.length > 1 && <circle cx={inspected[reference].x_q} cy={inspected[reference].y_q}
              r={formationRadius} fill="none" stroke="#6ee7b7" strokeWidth={10} strokeDasharray="40 35" opacity={0.4} />}
          </g>}
          {game.units.map((unit) => {
            const color = unit.seat_id === "seat-1" ? "#60a5fa" : "#fb923c";
            const editable = active && batchIds.has(unit.id);
            return <g key={unit.id} opacity={drag?.unitId === unit.id ? 0.2 : 1}>
              {unit.figures.map((f, index) => <g key={f.id} onPointerDown={(e) => startDrag(e, unit.id, index)}
                onClick={() => { if (!placing) setSelectedId(unit.id); }} style={{ cursor: editable ? "grab" : "pointer" }}>
                <circle cx={f.x_q} cy={f.y_q} r={f.radius_q + (selectedId === unit.id ? 28 : 0)} fill={color}
                  fillOpacity={editable ? 0.85 : 0.6} stroke={selectedId === unit.id ? "#d1fae5" : theme.text} strokeWidth={selectedId === unit.id ? 22 : 10} />
                <text x={f.x_q} y={f.y_q + 48} textAnchor="middle" fill="#101827" fontSize={140} fontWeight={700} style={{ pointerEvents: "none", userSelect: "none" }}>{MARKS[unit.profile_id] ?? "•"}</text>
                <title>{NAMES[unit.profile_id]} · Unit {unit.id.split("/").at(-1)} · {editable ? "editable" : "locked"}</title>
              </g>)}
            </g>;
          })}
          {ghost && <g opacity={0.65} style={{ pointerEvents: "none", filter: "drop-shadow(0 40px 30px #0008)" }}>
            {ghost.map((f, i) => <g key={i}>
              <circle cx={f.x_q} cy={f.y_q} r={ghostRadius} fill={previewColor} stroke={theme.text} strokeWidth={16} strokeDasharray="35 20" />
              <text x={f.x_q} y={f.y_q + 48} textAnchor="middle" fill="#101827" fontSize={140}>{i + 1}</text>
            </g>)}
          </g>}
        </svg>
      </div>
      </>}
      {game.units.length > 0 && <div style={{ display: "grid", gap: 6 }}>
        <strong>Units on the battlefield</strong>
        {game.units.map((unit) => <div key={unit.id} style={{ ...row, justifyContent: "space-between", borderRadius: 6,
          padding: "6px 8px", border: `1px solid ${selectedId === unit.id ? theme.accent : theme.border}` }}>
          <button style={{ ...button(), border: 0, textAlign: "left", padding: 2 }} onClick={() => setSelectedId(unit.id)}>
            {unit.seat_id === seatId ? "You" : unit.seat_id} · Unit {unit.id.split("/").at(-1)} · {pack?.loadouts.find((l) => l.id === unit.loadout_id)?.name ?? unit.loadout_id} · {unit.figures.length} {unit.figures.length === 1 ? "figure" : "figures"}
          </button>
          {myStep && batchIds.has(unit.id)
            ? <div style={row}>
              <button style={button()} disabled={!active} onClick={() => resetUnit(unit)}>Reset formation</button>
              <button style={button()} disabled={!active} onClick={() => { setPlacing(false); command("RETURN_DEPLOYMENT_UNIT", { unit_id: unit.id }); }}>Return to pool</button>
            </div>
            : <small style={{ color: theme.muted }}>Locked</small>}
        </div>)}
      </div>}
    </section>
  );
}
