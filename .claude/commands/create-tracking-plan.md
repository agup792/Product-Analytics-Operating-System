Write a tracking plan for a feature. The plan says what to track and why, and it is also the handoff: the same file goes to whoever writes the tracking code. Do not write SDK implementation code unless the user explicitly asks.

Gates and policy: see `AGENTS.md`.

Syntax:

```text
/create-tracking-plan [--product PRODUCT] [feature]
```

Resolve the product as `AGENTS.md` describes: use the only product when there is one, ask when there are several.

---

## Process

1. Follow the product analytics and tracking-plan read order in `AGENTS.md`.
2. Ask the user for missing feature context: PRD or spec, success metrics, key user flows, and persona or segment. Ask one question at a time, and only for what the sources do not answer.
3. Generate the plan from `templates/tracking-plan.md`, using the authoritative naming and source-of-truth docs linked from `AGENTS.md`. Uncomment a commented-out section only when the plan needs it, and delete the ones it does not use. Give an Event Specification to every event the implementer must touch, new or changed: they cannot see the catalog. Leave the `## Report-Back` section exactly as the template has it; the implementer fills it in.
4. Fill the Implementation section so the plan stands on its own outside this repository:
   - **Platform notes:** copy the notes block from `platforms/<platform>/implementation.md` word for word, where the platform is `analytics_platform` in `docs/<product>/event-schema.md`. Do not adapt its examples to the product. If no file exists for that platform, say so in the plan and leave the block for the implementer.
   - **Notes for this feature:** anything the specifications do not make obvious, or "None". When an action involves someone without an account, or matters to two people, say whose event it is and which ID it is sent under.
   - **Acceptance scenarios:** one row per key user action, listing the exact events it must produce in order. Cover every new event at least once, and cover each rejected or errored outcome the plan defines.
5. Complete the required checks below.
6. Save the draft as `tracking-plans/<product>/YYYY-MM-DD-<feature-slug>.md`.
7. Add a row to `tracking-plans/<product>/INDEX.md`: the feature name; the related doc link, or `—` when there is none; status `Draft`; the plan as a link relative to the index, such as `[2026-01-15-sharing.md](./2026-01-15-sharing.md)`; and today's date.
8. Validate the plan and fix every error:

```bash
python3 scripts/validate-analytics-docs.py --product PRODUCT TRACKING_PLAN
```

9. Tick "Draft created" and "Validated" in the plan's Workflow checklist.
10. Tell the user: "This file is the handoff. Give it to whoever implements the tracking. When it comes back with the Report-Back section filled in, run `/absorb-implementation`."

## Required Checks

- [ ] Event names follow Object-Action and Proper Case per `docs/shared/naming-and-event-types.md`.
- [ ] Properties use `snake_case` per `docs/shared/naming-and-event-types.md`.
- [ ] New events do not duplicate `docs/<product>/event-catalog.md`; reuse or update existing events and properties when that answers the product question.
- [ ] Critical flows separate interaction or start events from processed results.
- [ ] Event `Type` values and result-event terminals follow `docs/shared/naming-and-event-types.md`.
- [ ] Product-specific required properties from `docs/<product>/event-schema.md` frontmatter are satisfied.
- [ ] `Property Updates` is filled for person or group mutations, or explicitly marked `--`.
- [ ] A group type the product does not use yet is named in `## Catalog Updates` with its ID property, and every event in that group carries the ID property.
- [ ] New objects are declared in `## New Standard Objects`, including the button of every button event.
- [ ] New properties are defined in `## Property Details` with their scope, so they are ready for the product Property Dictionary. This includes person and group properties named in `Property Updates`.
- [ ] Every event maps to a metric or decision in `## Metrics → Events Mapping`.
- [ ] The `## Implementation` section and the specifications can be followed by someone who has only this file.
- [ ] No template placeholder is left outside `## Report-Back`. Read the finished file and look for bracketed text such as `[Event Name]` in headings and table cells.

## Output

- Summarize new or reused events, properties, funnels, and any open questions.
- Call out any assumptions about product context or success metrics, and any allowed values you proposed rather than read from a source.
- Say so when a metric depends on a catalog event whose Status is `Not Started` or `Dev`.
- Do not merge catalog changes from this command, and do not mark the plan reviewed.
