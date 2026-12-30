---
analytics_platform: posthog
---

# [Product Name] Analytics Events Tracker

**Product:** [Product Name]
**Analytics Platform:** PostHog
**Last Updated:** [Date]

For naming conventions and event types, see [Shared Analytics Naming and Event Types](../shared/naming-and-event-types.md).
For product-specific schema, see [[Product Name] Analytics Events Schema](./event-schema.md).

---

## Event Catalog

Each product area gets its own `### [Area] Events` heading followed by one table with these nine columns, in this order: Event, Area, Type, Trigger, Source, Properties, Group, Property Updates, Status.

No events are defined yet. This product relies on `allow_empty_catalog: true` in its `event-schema.md` until the first merged tracking plan adds events.

## Removed Events

Events that used to be in the catalog. The live events check warns when one of these is still firing.

| Old Event | Replaced By | Why | Removed Date |
|-----------|-------------|-----|--------------|

## Property Dictionary

Add product-specific properties as events are introduced. Every property used by a catalog event has one row in the table for its type.

Scope says where a property lives: `event`, `person ($set_once)`, `person ($set)`, or `group (<type>)`, joined with commas when it is more than one.

Used In lists the events whose Properties cell carries the property. A property that no event carries has `<setting event> (person property)` there when it is a person property, and `All events in <type> group (group property)` when it is a group property.

### Enum Properties

| Property | Type | Scope | Allowed Values | Used In |
|----------|------|-------|----------------|---------|

### Array Properties

| Property | Type | Scope | Description | Used In |
|----------|------|-------|-------------|---------|

### Boolean Properties

| Property | Type | Scope | Used In |
|----------|------|-------|---------|

### Numeric Properties

| Property | Type | Scope | Description | Used In |
|----------|------|-------|-------------|---------|

### String Properties

| Property | Type | Scope | Description | Used In |
|----------|------|-------|-------------|---------|

### UUID Properties

| Property | Type | Scope | Description | Used In |
|----------|------|-------|-------------|---------|
