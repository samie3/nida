# Human-transfer behavior (current)

**A human transfer is not bridged on a live call.** The voice-worker has no code that invokes the internal transfer endpoint or originates a second leg, and the current SIM Box/EC25 deployment has one modem line. Do not describe the current system as having completed a live transfer.

The internal `POST /internal/calls/{call_id}/transfer` endpoint is only a target-selection and bookkeeping operation:

- If there is no team member who both accepts transfers and has a phone number, it returns `{"ok": false, "reason": "no_one_available"}` without choosing a target.
- If a member is eligible, it selects the requested eligible member (or the earliest-created eligible member), normalizes their phone number, stores `call.transferred_to`, adds a `call_transfer` contact event when the call has a contact, and returns `{"ok": true, "name": ..., "number": ...}`.
- The endpoint does **not** dial that number, hold the customer, bridge/merge call legs, confirm that the human answered, or perform a modem capability check. Its success response means only that a target was selected and recorded.
- The caller could separately report the call as completed with `end_reason="transferred"`; that event is not evidence of a connected human leg. The existing API test exercises these API records, not a live bridge.

With a configured human but no second modem, the endpoint still returns the selected number and persists the transfer metadata; it does not gracefully fall back to a connected transfer. A live transfer requires a future telephony implementation and a real bridged-call test on suitable hardware. No bridge code was added as part of this documentation update.
