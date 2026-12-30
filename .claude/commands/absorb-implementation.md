Absorb an implementer's report-back into a tracking plan, so the plan records what was actually built before it is merged.

Gates and policy: see `AGENTS.md`.

Syntax:

```text
/absorb-implementation [--product PRODUCT] [tracking-plan]
```

Resolve the product as `AGENTS.md` describes: use the only product when there is one, ask when there are several.

This command edits the tracking plan only. It never edits the catalog or schema, and it never marks a plan reviewed.

---

## Step 1: Identify the Tracking Plan

- If the user named a plan, resolve it under `tracking-plans/<product>/`.
- Otherwise look in `tracking-plans/<product>/INDEX.md` for plans that are `Draft` or `Reviewed`. If there is exactly one, use it and say which. If there are several, ask which one.
- Read the plan before doing anything else.

## Step 2: Get the Report-Back

Accept any of these, in this order of preference:

1. The returned plan file with its `## Report-Back` section filled in, as a path or pasted text.
2. A report-back pasted on its own.
3. A local checkout of the product repository the user points you to. Read the tracking code there without changing anything, build the report-back table yourself, and show it to the user for confirmation.

If none is available, ask for one. Before continuing, the user must confirm the implementation is done. That confirmation covers the "Implemented in product code" step; do not ask about that checkbox separately.

## Step 3: Compare Plan and Implementation

Go event by event. Compare the name, every property name, types and enum values, the trigger, source, group, and property updates. Sort each difference into one of four lists:

- **Fix in code.** The implementation broke a rule in `docs/shared/naming-and-event-types.md`, or drifted from the plan with no stated reason. A renamed or re-cased event or property name always belongs here. The plan does not change.
- **Update the plan.** A planned event or property could not be built as written, and the implementer gave a reason.
- **Added beyond the plan.** Events or properties the plan does not list. Each needs the user's decision: keep it and add it to the plan, or remove it from the code.
- **Not implemented.** Planned events that were not built. Each stays in the plan as `Not Started` unless the user decides to drop it.

Show the lists, numbered. Ask about each addition, one at a time. For the other three lists, ask once whether the user agrees with how you sorted them. When a difference could go in more than one list, ask. Do not guess.

Last, ask whether the implemented events are released to production. You need the answer to set each Status.

## Step 4: Update the Plan

- Update New Events Summary, Property Details, and Event Specifications to match what was built and what the user decided to keep.
- Give every kept addition a row in Metrics → Events Mapping that names the metric or decision it supports, using the reason the implementer gave for it.
- Update the acceptance scenarios so they cover what was kept or changed.
- Update the Interaction / Started / Result Pattern, Metrics → Events Mapping, and Funnels wherever an event name changed.
- Set each event's Status. `Not Started`: not implemented. `Dev`: implemented but not released. `Live`: the user confirms it is in production under the plan's exact name. An event that is in production under a different name stays `Dev` until the code fix ships.
- Fill the plan's `## Report-Back` section from the report. Keep its opening paragraph and replace the placeholders.
- Under `**Code fixes requested:**` in that section, write the "Fix in code" list with each item marked `open`, or write "None". Add the line if the plan does not have it.
- Tick "Implemented in product code" and "Report-back absorbed" in the Workflow checklist.

If a code fix ships before the plan is merged, run this command again with the new report: mark the fix `done` and update the event's Status. If it ships after the merge, the plan is already archived and stays as it is: the event's Status moves forward in the catalog when the user confirms the fix, as `AGENTS.md` describes.

## Step 5: Re-validate

```bash
python3 scripts/validate-analytics-docs.py --product PRODUCT TRACKING_PLAN
```

Fix every error and run it again. Tick "Re-validated" when it passes. Show warnings to the user and never suppress them yourself.

## Step 6: Report

- What changed in the plan.
- The code fixes requested, for the implementer. They are now recorded in the plan, and `/merge-tracking-plan` asks about any that are still open.
- Events that were not implemented.
- Failed acceptance scenarios and open questions from the report-back.
- Next step: "Read the plan. When you tell me it is reviewed, I'll mark it, and `/merge-tracking-plan` will add the events to the catalog."
