# Product Analytics OS Agent Guide

This repository is the source of truth for a product's analytics: what gets tracked, how events and properties are named, and the tracking plans that introduce changes. It holds no product code. Tracking is implemented in the product's own repository from a tracking plan written here.

## Repository Map

- `docs/shared/` - naming conventions and event types shared by every product.
- `docs/<product>/` - product-owned analytics docs: event catalog and event schema.
- `context/<product>/` - what the product does, its key user journeys, and the decisions that need data.
- `tracking-plans/<product>/` - active tracking plans; `archived/` holds merged plans.
- `templates/` - the tracking-plan template and the blank product docs.
- `platforms/<platform>/` - how a tracking plan maps onto one analytics platform. PostHog is the first.
- `scripts/` - validators and automation; read `scripts/AGENTS.md` before changing scripts.
- `tests/` - unit tests paired with the scripts.
- `config/` - PostHog project mapping for the live events check.
- `.github/workflows/` - the docs check and the live events check.
- `.claude/commands/` - slash commands.
- `logs/<product>/` - validator run history and Known Warnings; validator runs update files here.
- `plans/` and `.plans/` - local scratch planning docs; both are gitignored.

## Where Facts Live

| Fact | Authoritative file |
|---|---|
| Naming conventions, Event Types enum, result terminals | `docs/shared/naming-and-event-types.md` |
| Product events, Property Dictionary, removed events | `docs/<product>/event-catalog.md` |
| Standard Objects, person properties, required properties, property presence convention, validator config | `docs/<product>/event-schema.md` |
| What the product does and which decisions need data | `context/<product>/` |
| Funnels and metric-to-event mappings | The tracking plan that introduced them, archived after merge |
| Tracking-plan lifecycle states and gates | `AGENTS.md` |
| How a plan maps onto an analytics platform's SDK | `platforms/<platform>/implementation.md` |
| Live events check setup | `platforms/posthog/live-events-check.md` |
| Command steps and output handling | `.claude/commands/` |
| Validator rule numbering, product config keys, and test pairing | `scripts/AGENTS.md` |

If the same fact appears in two files, delete one copy and link to the authoritative file. Do not restate naming tables, event-type enums, result terminals, product catalogs, schema tables, or validator rule counts outside their owning files.

## Context-First Read Order

- Product analytics work: read `context/<product>/`, then `docs/shared/naming-and-event-types.md`, `docs/<product>/event-schema.md`, and `docs/<product>/event-catalog.md`.
- Tracking-plan creation: also read `templates/tracking-plan.md`, `tracking-plans/<product>/INDEX.md`, and `platforms/<platform>/implementation.md` for the product's platform.
- Tracking-plan merge: read the reviewed plan, the product source-of-truth docs, and the merge gates below before editing.
- Validator or automation work: read `scripts/AGENTS.md`, the touched script, its paired tests, and the workflow that calls the script.
- Slash-command changes: read this file for policy, then edit only command-specific steps in `.claude/commands/`.

## Workflow Policy

### Product

- Most repositories hold one product. When a command needs a product and the user named none, look at the folders under `docs/`, ignoring `shared`. If there is exactly one, use it and say which one. If there are several, ask. If there are none, tell the user to run `/setup-analytics-os`.
- Scripts never guess. Always pass `--product PRODUCT` to the validator.

### Lifecycle

- Lifecycle statuses are `Draft`, `Reviewed`, `Merged`, and `Reverted`.
- New tracking plans are saved under `tracking-plans/<product>/` and indexed in `tracking-plans/<product>/INDEX.md`.
- The user reviews their own plan. Set a plan to `Reviewed` only when the user says it is reviewed. Never mark it on your own initiative.
- Every tracking plan has a Workflow checklist from `templates/tracking-plan.md`. The steps are sequential. Before executing a step, check whether earlier steps are unchecked and ask: "Step [name] hasn't been completed yet. Should I do that first?"
- Record each status change in four places: the plan's `**Status:**` line, its Status History table, the matching Workflow checkbox, and the product index.

### The plan is the handoff

- There is no separate implementation document. The tracking plan itself goes to whoever writes the tracking code, a person or a coding agent.
- The implementer cannot see this repository. Keep every plan self-contained: exact event and property names, types, allowed values, triggers, property updates, platform notes, and acceptance scenarios all live in the plan.
- Implementation comes back as the plan's Report-Back section. Before absorbing it, the user must confirm the implementation is done or provide the filled-in report-back.
- Absorbing updates the plan to match what was actually built. It never edits the catalog.

### Merge gates

- Never merge tracking-plan events into `docs/<product>/event-catalog.md` on your own initiative. Merge only after an explicit user request.
- Before merging, the plan must be `Reviewed` in the product index and must pass tracking-plan validation. If the user asks to merge a `Draft` plan, ask once whether to mark it reviewed and continue.
- Before any merge edit, run the product validator against the tracking plan. If it exits with errors, report the output and stop without editing files.
- If a plan removes Standard Objects, run the removal-safety check before editing. If blockers or parse errors appear, report them and stop without editing files.
- Never auto-suppress validator warnings. Ask the user which warnings to add to Known Warnings, if any.
- If the plan's Report-Back lists code fixes that are still open, ask once whether to merge anyway.
- After a successful merge, move the plan to `tracking-plans/<product>/archived/`, update the index path and status, then run product catalog validation.
- Tracking plans are archived after merge, never deleted. Never place tracking plans in `docs/`.

### Event status

The Status column in a plan and in the catalog uses one vocabulary:

- `Not Started` - planned, no code yet.
- `Dev` - implemented, not yet firing in production.
- `Live` - firing in production.

The live events check expects every `Live` event to appear in recent production data and warns when a `Dev` event does.

Status is the one catalog field that changes without a tracking plan. Move it forward only when the user confirms it: `Not Started` to `Dev` when the event is implemented, `Dev` to `Live` when it is released. An event that reaches production under a different name than the catalog's stays `Dev` until the code is fixed.

## Authoring Rules

- Reuse existing events and properties before creating new ones.
- Track only events and properties that support a product decision, a metric the user has committed to, or a validator requirement. For a first plan, 6 to 10 events is the right size.
- Derive product areas, catalog sections, Standard Objects, and required properties from the product's own docs and context. Do not carry assumptions from one product to another.
- Read `docs/shared/naming-and-event-types.md` for naming conventions, Event Types, and result terminals; do not restate those rules in agent guidance.
- Check `docs/<product>/event-schema.md` before creating Standard Objects or assuming required properties.
- Check `docs/<product>/event-catalog.md` before creating events or properties.

## Merge Mechanics

During an explicit tracking-plan merge, the reviewed tracking plan wins for its own events and properties. Update product source-of-truth docs to match the plan.

- Do not edit `docs/shared/naming-and-event-types.md` unless the reviewed plan explicitly changes shared naming or Event Types.
- Standard Object additions append non-redundant `## New Standard Objects` rows to `docs/<product>/event-schema.md`; skip rows whose object already exists.
- Standard Object removals delete only rows proven safe by the removal-safety check.
- New Events Summary rows add genuinely new events to the correct product catalog section, creating the `### [Area] Events` table when the section does not exist yet. New sections go after existing ones, in the order of the plan's New Events Summary. An empty Group or Property Updates cell is `--`. Use matching Event Specifications for Trigger, Properties, Group, and Property Updates when the summary row is abbreviated. Status comes from the plan.
- On the first merge into an empty catalog, replace the "No events are defined yet" note with the first event table and remove `allow_empty_catalog: true` from the schema frontmatter, so an unreadable catalog is reported as an error from then on.
- If a planned new event already exists, do not duplicate it. Update it only when the reviewed plan explicitly treats it as an existing-event update.
- Property Details additions create Property Dictionary entries in the table for the property's type, filling the columns that table has. When the plan gives no scope, derive it from where the property appears.
- Used In lists the events whose Properties cell carries the property, separated by commas. A property that no event carries has `<setting event> (person property)` there when it is a person property, and `All events in <type> group (group property)` when it is a group property.
- Person properties named in a `Property Updates` cell (`$set_once`, `$set`) are added to the matching Person Properties table in `docs/<product>/event-schema.md` when missing. Set By is the event that sets the property.
- A new group type named in the plan's `## Catalog Updates` adds a `group_property_rules` entry to the schema frontmatter, unless one already exists. `scripts/AGENTS.md` documents the keys.
- If the plan adds or changes rows in `## Interaction / Started / Result Pattern`, update the matching table in `docs/<product>/event-schema.md`.
- Event renames update the existing catalog row and Property Dictionary references; do not leave duplicate old and new rows. Update Type from `New Type` or `Type` when present, and preserve existing Area, Source, Group, Status, Trigger, Properties, and Property Updates unless the reviewed plan explicitly changes them. Add the old name to the catalog's Removed Events table.
- If `Current Name` is missing but `New Name` already exists, treat the row as already migrated only after confirming the existing row matches the plan. Otherwise stop and report the mismatch.
- Removed Events rows with reason `Renamed` require `Replaced By` to exist after the rename step; then delete the old row if it is still present.
- Removed Events rows with reason `Dead code`, `Superseded`, `Never wired`, or equivalent are deleted if present. If already absent, report them as skipped instead of recreating them.
- Removed event names must be removed from Property Dictionary `Used In` and schema result-pattern rows unless the reviewed plan says to keep historical documentation.
- Existing Event Updates apply property additions and removals, trigger, source, group, area, and status changes, page-view extensions, and Property Updates changes to existing catalog rows. A changed property description updates its Property Dictionary row.
- Page-view extensions update the page-view event's row and the relevant `current_page_context` Property Dictionary values.
- Property additions or removals update both event rows and Property Dictionary `Used In` references.
- Existing Property Dictionary enum values are extended, not replaced, unless the reviewed plan explicitly removes values.
- Funnels and Metrics → Events mappings stay in the tracking plan. They are not copied into product docs; the archived plan is their record.
- Catalog issues that predate the plan and are unrelated to it are reported to the user, not fixed inside the merge.

## Validation Notes

- Use `python3 scripts/validate-analytics-docs.py --product PRODUCT` for product catalog validation.
- Use `python3 scripts/validate-analytics-docs.py --product PRODUCT TRACKING_PLAN` for tracking-plan validation.
- Use `python3 scripts/validate-analytics-docs.py --product PRODUCT --check-removal-safety TRACKING_PLAN` before removing Standard Objects.
- Validator runs write to `logs/<product>/conflicts-log.md`. That file also holds the product's Known Warnings, so it is tracked in git.
