---
analytics_platform: posthog
allow_empty_catalog: true
---

# [Product Name] Analytics Events Schema

**Product:** [Product Name]
**Analytics Platform:** PostHog
**Last Updated:** [Date]

For shared naming conventions and event types, see [Shared Analytics Naming and Event Types](../shared/naming-and-event-types.md).
For the event catalog and implementation status, see [[Product Name] Analytics Events Tracker](./event-catalog.md).

---

## Shared Naming Conventions and Event Types

Naming conventions, property-name casing, and the Event Types enum are shared across products in [Shared Analytics Naming and Event Types](../shared/naming-and-event-types.md). The validator reads the shared Event Types table.

## Standard Objects

Add product-specific Standard Objects before introducing events that use them.

| Object | Entity | Example Events |
|--------|--------|----------------|

## Property Presence and Null Convention

- Every declared key on an event is always present. Unavailable or inapplicable values are `null`. Never omit the key, send an empty string, invent an enum value, or use `false` or `0` to mean "absent".
- Key presence and value completeness are separate checks. A present `null` satisfies presence. It is an explicit unknown, so required fields still carry real values wherever they are available.
- A property that only applies in some cases is the exception. Mark it in the catalog's Properties cell with a qualifier, for example `` `project_id` (optional) `` or `` `step_name` (wizard pages only) ``. The live events check does not require qualified properties on every event.
- Never set a group with a null ID. Attach a group only when the real ID is known.
- An event that belongs to a group only some of the time still names the group in its Group cell and always carries the ID property, `null` when it does not apply.

## Person Properties

Set By is the event that sets the property.

### `$set_once` — Immutable, set once per user

| Property | Type | Values | Set By | Description |
|----------|------|--------|--------|-------------|

### `$set` — Updated on every login

| Property | Type | Set By | Description |
|----------|------|--------|-------------|

## Standard Event Properties

| Property | Type | Required For | When to Include |
|----------|------|--------------|-----------------|

## Interaction / Started / Result Pattern

| Flow | Interaction / Started Event | Success Event | Rejected Event | Error Event |
|------|-----------------------------|---------------|----------------|-------------|
