import React, { useEffect, useMemo, useRef, useState } from "react";
import type { CommandEnvelope, CommandType, EventEnvelope } from "../protocol.generated";
import { deriveSagaView, payloadOf } from "./sagaView";
import { SagaBattle } from "./SagaBattle";
import { SagaDeployment } from "./SagaDeployment";

// The enforced SAGA game panel: seats, resume, recruitment, deployment, and turns. State is derived
// from the event log: the latest TABLE_SNAPSHOT, then the domain events that follow it.

type Theme = {
  bg: string;
  surface: string;
  surfaceAlt: string;
  border: string;
  text: string;
  muted: string;
  inputBg: string;
  accent: string;
};

type StoredSeat = { seat_id: string; resume_credential: string };

type Props = {
  gameId: string;
  events: EventEnvelope[];
  send: (cmd: CommandEnvelope) => void;
  theme: Theme;
  apiBaseUrl: string;
  connected: boolean;
};

const PROFILE_NAMES: Record<string, string> = {
  warlord: "Warlord",
  hearthguards: "Hearthguards",
  warriors: "Warriors",
  levies: "Levies",
};
const BUNDLE_PROFILES = ["hearthguards", "warriors", "levies"] as const;
const FIGURES_PER_POINT: Record<string, number> = { hearthguards: 4, warriors: 8, levies: 12 };

function seatStorageKey(gameId: string): string {
  return `saga-vtt:seat:${gameId}`;
}

function loadStoredSeat(gameId: string): StoredSeat | null {
  try {
    const raw = window.localStorage.getItem(seatStorageKey(gameId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as StoredSeat;
    return typeof parsed.resume_credential === "string" ? parsed : null;
  } catch {
    return null;
  }
}

function storeSeat(gameId: string, seat: StoredSeat): void {
  try {
    window.localStorage.setItem(seatStorageKey(gameId), JSON.stringify(seat));
  } catch {
    // Without storage the seat can still be played; it just cannot be resumed after a reload.
  }
}

export function SagaTable({ gameId, events, send, theme, apiBaseUrl, connected }: Props) {
  const view = useMemo(() => deriveSagaView(events), [events]);
  const resumedForSnapshot = useRef<number | null>(null);
  const [bundles, setBundles] = useState<Record<string, number>>({
    hearthguards: 2,
    warriors: 2,
    levies: 2,
  });
  const [exchange, setExchange] = useState<{ give: string; take: string } | null>(null);
  const [pending, setPending] = useState<{ id: string; afterSeq: number } | null>(null);
  const busy = pending !== null && !events.some((e) =>
    e.seq > pending.afterSeq && (e.type === "TABLE_SNAPSHOT" ||
      ((e.type === "COMMAND_RECEIPT" || e.type === "ERROR") && payloadOf(e).client_msg_id === pending.id))
  );

  // Remember a newly issued credential so this browser can resume the seat later.
  useEffect(() => {
    const issued = [...events].reverse().find((e) => e.type === "SEAT_CREDENTIAL");
    if (issued) storeSeat(gameId, payloadOf(issued) as StoredSeat);
  }, [events, gameId]);

  // After (re)connecting as a spectator, resume a seat this browser already holds.
  useEffect(() => {
    if (!connected || !view || view.selfSeatId !== null) return;
    if (resumedForSnapshot.current === view.snapshotSeq) return;
    const stored = loadStoredSeat(gameId);
    if (!stored) return;
    resumedForSnapshot.current = view.snapshotSeq;
    send({
      kind: "COMMAND",
      type: "RESUME_SEAT",
      client_msg_id: crypto.randomUUID(),
      payload: { resume_credential: stored.resume_credential },
    });
  }, [view, gameId, send, connected]);

  if (!view) {
    return <p style={{ color: theme.muted }}>Waiting for the table…</p>;
  }

  const game = view.game;
  const selfPool = game?.pools.find((p) => p.seat_id === view.selfSeatId);
  const pendingRecruitmentSeats = view.seats.filter(
    (seat) => !game?.pools.some((pool) => pool.seat_id === seat.seat_id)
  );
  const spent = BUNDLE_PROFILES.reduce((sum, id) => sum + (bundles[id] ?? 0), 0);
  const canAct = connected && view.status === "active" && !busy;

  function command(type: CommandType, payload: unknown, expectedStateVersion?: number) {
    if (!view || !canAct) return;
    const id = crypto.randomUUID();
    setPending({ id, afterSeq: events.at(-1)?.seq ?? 0 });
    send({ kind: "COMMAND", type, client_msg_id: id,
      expected_state_version: expectedStateVersion ?? view.stateVersion, payload });
  }

  function claim(seatId: string) {
    send({ kind: "COMMAND", type: "CLAIM_SEAT", client_msg_id: crypto.randomUUID(), payload: { seat_id: seatId } });
  }

  function submitRecruitment() {
    command("SUBMIT_RECRUITMENT", {
      bundles: BUNDLE_PROFILES.filter((id) => (bundles[id] ?? 0) > 0).map((id) => ({
        profile_id: id,
        points: bundles[id],
      })),
      exchange,
    });
  }

  const box: React.CSSProperties = {
    border: `1px solid ${theme.border}`,
    borderRadius: 8,
    padding: 12,
    background: theme.surface,
    display: "grid",
    gap: 10,
  };
  const button: React.CSSProperties = {
    padding: "6px 10px",
    borderRadius: 6,
    border: `1px solid ${theme.border}`,
    background: theme.surfaceAlt,
    color: theme.text,
    cursor: "pointer",
  };
  const input: React.CSSProperties = {
    width: 56,
    background: theme.inputBg,
    color: theme.text,
    border: `1px solid ${theme.border}`,
    borderRadius: 4,
    padding: 4,
  };

  return (
    <div style={{ display: "grid", gap: 12 }}>
      <section style={box}>
        <h2 style={{ margin: 0 }}>SAGA game</h2>
        <div style={{ color: theme.muted }}>
          Table: <strong style={{ color: theme.text }}>{view.status}</strong>
          {game && (
            <>
              {" "}
              · Phase: <strong style={{ color: theme.text }}>{game.phase}</strong> · {game.points} points ·
              pack {game.pack_id} v{game.pack_version}
            </>
          )}
        </div>
        <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
          {view.seats.map((seat) => (
            <div key={seat.seat_id} style={{ ...box, padding: 8, minWidth: 160 }}>
              <strong>
                {seat.seat_id}
                {seat.seat_id === view.selfSeatId ? " (you)" : ""}
              </strong>
              <span style={{ color: theme.muted }}>
                {seat.claimed ? (seat.connected ? "connected" : "away") : "free"}
              </span>
              {game?.phase === "recruitment" && (
                <span>
                  {game.pools.some((pool) => pool.seat_id === seat.seat_id)
                    ? "Recruitment submitted"
                    : "Recruitment pending"}
                </span>
              )}
              {!seat.claimed && view.selfSeatId === null && (
                <button style={button} disabled={!connected} onClick={() => claim(seat.seat_id)}>
                  Take this seat
                </button>
              )}
            </div>
          ))}
        </div>
        {game?.phase === "recruitment" && (
          <div role="status" style={{ color: theme.muted }}>
            {selfPool
              ? pendingRecruitmentSeats.length > 0
                ? `Your recruitment is submitted. Waiting for ${pendingRecruitmentSeats.map((s) => s.seat_id).join(" and ")} to submit.`
                : "Both recruitments received. Preparing deployment…"
              : "Deployment starts automatically after both players submit recruitment."}
          </div>
        )}
        {view.lastError && game?.phase === "recruitment" && <div role="alert" style={{ color: "#ffb3b3" }}>{view.lastError}</div>}
        <button style={button} disabled={!connected} onClick={() => send({
          kind: "COMMAND", type: "RESYNC", client_msg_id: crypto.randomUUID(), payload: {},
        })}>Refresh table</button>
      </section>

      {game && game.phase === "recruitment" && view.selfSeatId && !selfPool && (
        <section style={box}>
          <h3 style={{ margin: 0 }}>Recruit your warband</h3>
          <span style={{ color: theme.muted }}>
            Spend exactly {game.points} points; your Warlord is free. Points spent: {spent}
          </span>
          {BUNDLE_PROFILES.map((id) => (
            <label key={id} style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <input
                type="number"
                min={0}
                max={game.points}
                value={bundles[id] ?? 0}
                style={input}
                onChange={(e) => setBundles({ ...bundles, [id]: Math.max(0, Number(e.target.value) || 0) })}
              />
              {PROFILE_NAMES[id]} ({FIGURES_PER_POINT[id]} per point)
            </label>
          ))}
          <label style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            Exchange half a bundle:
            <select
              value={exchange ? `${exchange.give}>${exchange.take}` : ""}
              onChange={(e) => {
                const [give, take] = e.target.value.split(">");
                setExchange(e.target.value ? { give, take } : null);
              }}
              style={{ ...input, width: "auto" }}
            >
              <option value="">none</option>
              {BUNDLE_PROFILES.flatMap((give) =>
                BUNDLE_PROFILES.filter((take) => take !== give).map((take) => (
                  <option key={`${give}>${take}`} value={`${give}>${take}`}>
                    {FIGURES_PER_POINT[give] / 2} {PROFILE_NAMES[give]} → {FIGURES_PER_POINT[take] / 2}{" "}
                    {PROFILE_NAMES[take]}
                  </option>
                ))
              )}
            </select>
          </label>
          <button style={button} onClick={submitRecruitment} disabled={!canAct || spent !== game.points}>
            Submit recruitment
          </button>
        </section>
      )}

      {game && game.pools.length > 0 && (game.phase === "recruitment" || game.phase === "deployment") && (
        <section style={box}>
          <h3 style={{ margin: 0 }}>Undeployed figures</h3>
          {game.pools.map((pool) => (
            <div key={pool.seat_id}>
              <strong>{pool.seat_id}</strong>:{" "}
              {pool.figures.map((f) => `${f.count} ${PROFILE_NAMES[f.profile_id] ?? f.profile_id}`).join(", ") || "all figures deployed"}
            </div>
          ))}
        </section>
      )}
      {game && (game.phase === "pregame" || game.phase === "battle" || game.phase === "ended") && <SagaBattle
        game={game} seatId={view.selfSeatId} canAct={canAct} apiBaseUrl={apiBaseUrl}
        theme={theme} command={command} lastError={view.lastError}
      />}
      {game && game.phase === "deployment" && <SagaDeployment
        key={`${gameId}:${view.selfSeatId}:${game.deployment.stage}`}
        game={game} seatId={view.selfSeatId} canAct={canAct} apiBaseUrl={apiBaseUrl}
        theme={theme} command={command} lastError={view.lastError} stateVersion={view.stateVersion}
      />}
    </div>
  );
}
