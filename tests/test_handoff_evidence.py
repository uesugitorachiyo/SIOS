"""Executable examples for the handoff guidance, using only fictional inputs."""

import unittest
from dataclasses import dataclass, replace
from enum import Enum


class Status(Enum):
    CONFIRMED = "confirmed"
    DID_NOT_OCCUR = "explicitly did not occur"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Event:
    subject: str
    revision: int
    action: str
    cutoff: str


def status_at(target: Event, observations: list[tuple[Event, Status]]) -> Status:
    """Use only conclusive statements about this exact event and time."""
    matches = {
        status for event, status in observations
        if event == target and status is not Status.UNKNOWN
    }
    if len(matches) == 1:
        return next(iter(matches))
    return Status.UNKNOWN


def stale_reminder_actions(delivery: Status, grants: set[tuple[str, str]]) -> set[str]:
    """Model a specific fictional task where the reminder still says to send."""
    if delivery is not Status.CONFIRMED:
        return set()
    return {action for action in ("report", "edit") if (action, "reminder") in grants}


class HandoffEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.review = Event("poster", 2, "review", "Friday")

    def test_unreviewed_previous_edition_and_request_leave_review_unknown(self):
        facts = [
            (replace(self.review, revision=1), Status.DID_NOT_OCCUR),
            (replace(self.review, action="request review"), Status.CONFIRMED),
            (self.review, Status.UNKNOWN),
        ]
        self.assertEqual(status_at(self.review, facts), Status.UNKNOWN)

    def test_explicit_negative_must_match_the_question(self):
        for field, value in [
            ("subject", "leaflet"),
            ("revision", 1),
            ("action", "publish"),
            ("cutoff", "Thursday"),
        ]:
            with self.subTest(field=field):
                other = replace(self.review, **{field: value})
                facts = [(other, Status.DID_NOT_OCCUR)]
                self.assertEqual(status_at(self.review, facts), Status.UNKNOWN)
                self.assertEqual(status_at(other, facts), Status.DID_NOT_OCCUR)

    def test_missing_or_conflicting_evidence_stays_unresolved(self):
        yes = (self.review, Status.CONFIRMED)
        no = (self.review, Status.DID_NOT_OCCUR)
        for facts in ([], [yes, no], [no, yes, yes]):
            self.assertEqual(status_at(self.review, facts), Status.UNKNOWN)
        self.assertEqual(status_at(self.review, [yes, yes]), Status.CONFIRMED)

    def test_delivery_evidence_does_not_grant_worklist_edits(self):
        delivery = Event("notice", 3, "deliver", "Monday")
        facts = [(delivery, Status.CONFIRMED)]
        allowed = {("edit", "receipt"), ("report", "reminder")}
        observed = status_at(delivery, facts)
        self.assertEqual(stale_reminder_actions(observed, allowed), {"report"})
        allowed.add(("edit", "reminder"))
        self.assertEqual(stale_reminder_actions(observed, allowed), {"report", "edit"})
        self.assertEqual(stale_reminder_actions(status_at(delivery, []), allowed), set())
