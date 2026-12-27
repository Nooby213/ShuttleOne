"""Checks that the slots of a division lead from match to match without a loop."""

from collections.abc import Iterable, Sequence
from graphlib import CycleError, TopologicalSorter
from uuid import UUID

from app.modules.matches.models import Entry, Match, SlotKind, Stage, StageType


class InvalidBracket(ValueError):
    pass


def check_bracket(
    stages: Iterable[Stage], entries: Iterable[Entry], matches: Sequence[Match]
) -> list[Match]:
    """Returns the matches in an order where every match comes after the ones that feed it."""
    stage_by_id = {stage.id: stage for stage in stages}
    entry_ids = {entry.id for entry in entries}
    by_id = {match.id: match for match in matches}
    groups = {(match.stage_id, match.group_key) for match in matches}
    needs: dict[UUID, set[UUID]] = {match.id: set() for match in matches}
    outcomes: set[tuple[UUID, str]] = set()

    for match in matches:
        if match.stage_id not in stage_by_id:
            raise InvalidBracket("a match belongs to a stage of another division")
        if sorted(slot.side for slot in match.slots) != ["A", "B"]:
            raise InvalidBracket("a match needs one slot for each side")
        named = [slot.entry_id for slot in match.slots if slot.entry_id]
        if len(set(named)) != len(named):
            raise InvalidBracket("an entry cannot play against itself")
        if not entry_ids.issuperset(named):
            raise InvalidBracket("a slot names an entry of another division")
        order = stage_by_id[match.stage_id].sort_order
        for slot in match.slots:
            if slot.slot_kind == SlotKind.FEEDER:
                feeder = by_id.get(slot.feeder_match_id) if slot.feeder_match_id else None
                if feeder is None:
                    raise InvalidBracket("a slot is fed by a match of another division")
                if stage_by_id[feeder.stage_id].sort_order > order:
                    raise InvalidBracket("a slot is fed by a later stage")
                key = (feeder.id, slot.feeder_outcome or "")
                if key in outcomes:
                    raise InvalidBracket("one result feeds two slots")
                outcomes.add(key)
                needs[match.id].add(feeder.id)
            elif slot.slot_kind == SlotKind.GROUP_RANK:
                stage = stage_by_id.get(slot.feeder_stage_id) if slot.feeder_stage_id else None
                if stage is None or stage.type != StageType.GROUP or stage.sort_order >= order:
                    raise InvalidBracket("a group rank must come from an earlier group stage")
                if (stage.id, slot.feeder_group_key) not in groups:
                    raise InvalidBracket("a slot names a group that does not exist")
    try:
        return [by_id[match_id] for match_id in TopologicalSorter(needs).static_order()]
    except CycleError as exc:
        raise InvalidBracket("the matches feed each other in a circle") from exc
