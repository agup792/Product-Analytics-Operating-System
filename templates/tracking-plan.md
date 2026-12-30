# Tracking Plan: [Feature Name]

**Product:** [Product folder name under `docs/`]
**Feature:** [Feature area]
**Date:** [Date]
**Related Doc:** [Link to a PRD or spec, or —]
**Platform:** [Analytics platform from `docs/<product>/event-schema.md`, for example PostHog]
**Status:** Draft

## Status History

| Status | Date | Trigger |
|---|---|---|
| Draft | [Date] | Plan created |

## Workflow

- [ ] Draft created
- [ ] Validated
- [ ] Implemented in product code
- [ ] Report-back absorbed
- [ ] Re-validated
- [ ] Marked reviewed
- [ ] Merged to catalog

> This plan is the handoff. Give this file to whoever writes the tracking code, a person or a coding agent. Everything needed to implement is in this file. Start at `## Implementation`.

---

<!--
## Scope

Use this section when the plan touches existing events (renames, removals, property
fixes) in addition to — or instead of — new events. Summarize the plan's full
scope so the reader can see the blast radius at a glance. Skip for simple
new-events-only plans.

1. **Adds N new events** — [brief description]
2. **Renames N events** — [naming rule being applied]
3. **Removes N events** — [reason: dead code, superseded, etc.]
4. **Fixes properties on N events** — [what kind of fixes]
5. **Extends [Event Name] to N new pages** — [which pages]

### Supersedes

This plan supersedes `tracking-plans/<product>/[old-plan].md` (status: [status],
[date], [reason it was never completed]). That plan should be archived after this
one is merged.
-->

---

## New Events Summary

Overview of all events introduced by this feature. All follow Object-Action, Proper Case.

| Event | Area | Type | Source | Trigger | Context | Key Properties | Group | Property Updates | Status |
|---|---|---|---|---|---|---|---|---|---|
| [Object Action] | [Catalog section] | View / Interaction / Started / Success / Rejected / Error | Frontend / Backend | [When this fires] | [Business context — persona, page, what happens when user takes this action] | `prop_1`, `prop_2` | [group type] / -- | `$set_once: prop`, `group(<group>): prop` / -- | Not Started / Dev / Live |

---

## Property Details

Detailed property definitions for new or modified events. Properties shared across multiple events are listed once.

Scope says where a property lives: `event`, `person ($set_once)`, `person ($set)`, or `group (<type>)`, joined with commas when it is more than one. List every person and group property named in a Property Updates cell here, even when no event carries it. A timestamp is a `string` in ISO 8601 form.

| Property | Type | Values | Description | Scope |
|---|---|---|---|---|
| `property_name` | string / enum / number / boolean / array / UUID | [Allowed values separated by ` / `, or — when it is not an enum] | [What this captures] | event |

---

## Event Specifications

Detailed per-event specs. Initially filled during event design. Updated in place when the report-back is absorbed, so the plan records what was actually built.

### [Event Name]

| Field | Value |
|---|---|
| **Event** | [Object Action] |
| **Area** | [Catalog section] |
| **Type** | View / Interaction / Started / Success / Rejected / Error |
| **Trigger** | [When this fires] |
| **Source** | Frontend / Backend |
| **Group** | [group type] / -- |

| Property | Type | Values | Description |
|---|---|---|---|
| `property_name` | type | [Possible values] | [What this captures] |

---

<!--
## Event Renames

Use this section when existing events need renaming to comply with naming rules
from `docs/shared/naming-and-event-types.md`. Organize by terminal type so
the naming rule applied to each rename is easy to check.

### Success Events — Must End "Succeeded"

| Current Name | New Name | Type | Constant |
|---|---|---|---|
| [Old Name] | [New Name] | Success | `OLD_CONSTANT` → `NEW_CONSTANT` |

### Rejected Events — Must End "Rejected"

| Current Name | New Name | Type | Rationale |
|---|---|---|---|
| [Old Name] | [New Name] | Rejected | [Why Rejected not Errored] |

### Error Events — Must End "Errored"

| Current Name | New Name | Type | Rationale |
|---|---|---|---|
| [Old Name] | [New Name] | Error | [Why Errored not Rejected] |
-->

---

<!--
## Removed Events

Events removed by this plan. Includes old names from renames (replaced by new
name) and events being deleted entirely (dead code, superseded, never wired).

| Event | Reason | Replaced By |
|---|---|---|
| [Old Event Name] | Renamed / Dead code / Superseded / Never wired | [New Event Name] / — |
-->

---

<!--
## Existing Event Updates

Use this section when the plan modifies existing catalog events without renaming
them. Covers: extending events to new pages, fixing triggers or properties,
adding new properties (like `mode`), moving `$set_once` attribution, etc.

Each sub-section is optional — include only what applies.

### Page Viewed Extensions

Pages that currently do not fire Page Viewed. This plan adds Page Viewed to each.

| Page | Route | `current_page_context` value | Notes |
|---|---|---|---|
| [Page name] | [/route] | [value] | [Conditions, e.g. "skipped for OAuth"] |

### Existing Event Property Extensions

Existing catalog events that gain new properties (e.g., `mode` for
onboarding/post-onboarding distinction) or get wired to additional pages.

| Event | Change | New Properties | Notes |
|---|---|---|---|
| [Event Name] | Wired on [Page] / Added `mode` / etc. | `prop_1`, `prop_2` | [Context] |

### Existing Event Fixes

Production fixes, trigger changes, or `$set_once` attribution moves on existing events.

| Event | Change | Detail |
|---|---|---|
| [Event Name] | Trigger fix / `$set_once` move / property value rename | [What changed and why] |

### Property Fixes on Existing Events

Property additions, removals, or renames on existing events.

#### Properties to Remove

| Event | Property | Reason |
|---|---|---|
| [Event Name] | `property` | [Why removing] |

#### Properties to Rename

| Event | Current Property | New Property | Reason |
|---|---|---|---|
| [Event Name] | `old_prop` | `new_prop` | [Why renaming] |

#### Properties to Add

| Event | Property | Type | Values | Reason |
|---|---|---|---|---|
| [Event Name] | `prop` | type | [values] | [Why adding] |
-->

---

## New Standard Objects

Use this section when new events introduce an object that is not yet registered
for this product. Every event name must start with a registered object. For a button event the button is the object:
`Create Project Button Clicked` needs the object `Create Project Button`.

| Object | Entity | Example Events |
|---|---|---|
| [Object Name] | [Entity represented] | [Object Action], [Object Action] |

---

<!--
## Removed Standard Objects

Use this section when the plan removes Standard Objects from
docs/<product>/event-schema.md. The validator checks that no catalog
events still reference a removed object before allowing the merge.

| Object | Reason |
|---|---|
| [Object Name] | [Why removing] |
-->

---

## Catalog Updates

New events from this plan to add to `docs/<product>/event-catalog.md`:

- [ ] [Event Name] → [Catalog section]
- [ ] New object added to Standard Objects table: [Yes / No]
- [ ] New group type: [Group type and its ID property, such as `workspace` with `workspace_id`, or None]

---

## Interaction / Started / Result Pattern

For critical user flows, track the UI interaction or process start separately from the processed result. Each row is one flow with its possible outcomes.

| Flow | Interaction / Started Event | Success Event | Rejected Event | Error Event |
|---|---|---|---|---|
| [User flow] | [Button Clicked or Flow Started] | [Object Action Succeeded] | [Object Action Rejected] | [Object Action Errored] / -- |

---

## Metrics → Events Mapping

Map events back to success metrics. Fill after events are designed. Every event in this plan should support at least one metric or decision.

| Success Metric | Event(s) | Insight Type | Breakdown / Filter |
|---|---|---|---|
| [What you're measuring] | [Event Name] | funnel / trend / retention / path | [Filters] |

---

## Funnels

Multi-step conversion flows to track. Fill in when the events are designed, and update after the report-back if any event name changed.

### [Funnel Name]

| Step | Event | Filter |
|---|---|---|
| 1 | [Event Name] | [Property filter or —] |
| 2 | [Event Name] | [Property filter or —] |
| 3 | [Event Name] | [Property filter or —] |

**Purpose:** [What this funnel measures]

---

## Implementation

For whoever writes the tracking code, a person or a coding agent. This section and the specifications above are everything needed. Nothing outside this file is required.

### Rules

1. Use every event name and property name exactly as written in this plan. Do not change case, tense, spacing, or word order, even when the analytics SDK or its documentation suggests another style.
2. Send every property listed for an event on every occurrence of that event. When a value is unavailable, send `null`. Do not omit the key, and do not send an empty string. The only exception is a property marked `(optional)` or scoped to certain pages.
3. Fire each event at the moment its Trigger describes, once per occurrence. Result events (`Succeeded`, `Rejected`, `Errored`) fire when the outcome is known, not when the user clicks.
4. Apply the Property Updates column as written. `$set_once: prop` sets a person property only if it has no value yet. `$set: prop` overwrites a person property. `group(<type>): prop` sets a property on that group.
5. Implement only what this plan specifies. If something cannot be built as written, or an event or property is missing from the plan, do not improvise. Record it in `## Report-Back`.
6. When the code is written, fill in `## Report-Back` and return this file.

### Platform notes

[Filled by `/create-tracking-plan` from `platforms/<platform>/implementation.md`: how events, person properties, groups, and identity map onto the analytics SDK.]

### Notes for this feature

[Anything non-obvious: where state lives, coordination between services, ordering between events, handling of existing data. Write "None" when the specifications are enough.]

### Acceptance scenarios

Each scenario is one user action and the exact events it must produce, in order. The implementation is done when every scenario passes.

| # | Scenario | Expected events, in order | Check |
|---|---|---|---|
| 1 | [What the user does] | [Event Name] → [Event Name] | [Property values to confirm] |

---

## Report-Back

Filled in by the implementer after the code is written, then brought back to the analytics repo and absorbed with `/absorb-implementation`. Report what was actually built, not what was planned. Until then, the placeholders below stay as they are.

**Implemented by:** [Name or agent]
**Date:** [Date]
**Code reference:** [Repo, branch, commit, or pull request]

| Event | Outcome | Where in code | Differences from the plan |
|---|---|---|---|
| [Event Name] | As planned / Changed / Not implemented | [File path and function] | [What differs and why, or —] |

**Added beyond the plan:** [Events or properties implemented that the plan does not list, or "None"]

**Acceptance scenarios:** [Which passed, which failed, and how each was checked]

**Open questions:** [Anything the plan left ambiguous, or "None"]

**Code fixes requested:** [Left for `/absorb-implementation`: differences that must be fixed in the code, each marked open or done]
