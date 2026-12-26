// Casualty prevention previews (P11.2), mirroring services/api/app/rules/saga/prevention.py.
import type { CasualtyPrevention } from "../protocol.generated";

/** Figures the unit itself still loses after Resilience exchanges and Bodyguards. */
export function ownLosses(count: number, size: number, x: number, exchanges: number, guards: number): number {
  const remaining = count - Math.min(count, exchanges * x);
  return Math.min(size, Math.max(0, remaining - guards));
}

/** Most Hearthguards Bodyguards can still take once Resilience has cancelled what it can. */
export function guardRoom(count: number, prevention: CasualtyPrevention, exchanges: number): number {
  return Math.min(prevention.bodyguard_ids.length, count - Math.min(count, exchanges * prevention.resilience_x));
}
