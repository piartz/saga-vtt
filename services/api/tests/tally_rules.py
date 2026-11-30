"""A minimal rules runtime for engine and enforced-room tests. It knows nothing about SAGA."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.engine import Command, Decision, DomainEvent, Plan, Rejection


@dataclass(frozen=True)
class TallyState:
    total: int = 0
    contributors: tuple[str | None, ...] = ()


@dataclass
class TallyRules:
    """``ADD`` adds a positive amount; ``ADD_EACH`` adds several in one transaction;
    ``ADD_TAGGED`` adds one with a tuple in its payload.

    ``NOOP`` is accepted with no events; ``BREAK`` plans an event its own reducer refuses.
    Every command seen by ``decide`` and every event seen by ``reduce`` is recorded.
    """

    commands: list[Command] = field(default_factory=list)
    reduced: list[DomainEvent] = field(default_factory=list)

    def decide(self, state: TallyState, command: Command) -> Decision:
        self.commands.append(command)
        actor = command.actor_player_id
        if command.type == "ADD":
            amount = command.payload.get("amount")
            if not _is_positive_int(amount):
                return Rejection("invalid_amount", "ADD needs a positive integer amount.")
            return Plan((DomainEvent("ADDED", {"amount": amount}, actor),))
        if command.type == "ADD_EACH":
            amounts = command.payload.get("amounts")
            if not isinstance(amounts, list) or not all(map(_is_positive_int, amounts)):
                return Rejection("invalid_amount", "ADD_EACH needs positive integer amounts.")
            return Plan(tuple(DomainEvent("ADDED", {"amount": a}, actor) for a in amounts))
        if command.type == "ADD_TAGGED":
            # The tuple becomes a JSON list once stored; reducers must only ever see the list.
            tags = tuple(command.payload.get("tags", ()))
            return Plan((DomainEvent("ADDED", {"amount": 1, "tags": tags}, actor),))
        if command.type == "NOOP":
            return Plan()
        if command.type == "BREAK":
            return Plan((DomainEvent("ADDED", {"amount": 1}, actor), DomainEvent("BROKEN")))
        return Rejection("unknown_command", f"Unknown command {command.type}")

    def reduce(self, state: TallyState, event: DomainEvent) -> TallyState:
        self.reduced.append(event)
        if event.type == "ADDED":
            return TallyState(
                total=state.total + event.payload["amount"],
                contributors=(*state.contributors, event.actor_player_id),
            )
        raise ValueError(f"Tally cannot apply {event.type}.")


def _is_positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0
