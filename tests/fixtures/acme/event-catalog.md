---
analytics_platform: posthog
---

# Acme Analytics Events Tracker

Test fixture. A small, valid product used only by the test suite.

## Event Catalog

### Account Events

| Event | Area | Type | Trigger | Source | Properties | Group | Property Updates | Status |
|-------|------|------|---------|--------|------------|-------|------------------|--------|
| Account Create Started | Account | Started | User opens the sign-up form | Frontend | `signup_source`, `current_page_context` | -- | -- | Live |
| Account Create Succeeded | Account | Success | The account record is created | Backend | `signup_source`, `current_plan` | -- | `$set_once: signup_source`, `$set: current_plan` | Live |
| Account Create Rejected | Account | Rejected | Sign-up is refused | Backend | `signup_source`, `rejection_reason` | -- | -- | Live |
| Page Viewed | Account | View | Any page finishes loading | Frontend | `current_page_context` | -- | -- | Live |

### Project Events

| Event | Area | Type | Trigger | Source | Properties | Group | Property Updates | Status |
|-------|------|------|---------|--------|------------|-------|------------------|--------|
| Project Create Succeeded | Project | Success | A project is saved for the first time | Backend | `project_id` | `project` | -- | Live |

## Removed Events

| Old Event | Replaced By | Why | Removed Date |
|-----------|-------------|-----|--------------|

## Property Dictionary

### Enum Properties

| Property | Type | Scope | Allowed Values | Used In |
|----------|------|-------|----------------|---------|
| `signup_source` | enum | event, person ($set_once) | `organic`, `invite` | Account Create Started, Account Create Succeeded, Account Create Rejected |
| `current_plan` | enum | event, person ($set) | `free`, `pro` | Account Create Succeeded |

### String Properties

| Property | Type | Scope | Description | Used In |
|----------|------|-------|-------------|---------|
| `current_page_context` | string | event | Page the event fired on | Account Create Started, Page Viewed |
| `rejection_reason` | string | event | Why sign-up was refused | Account Create Rejected |

### UUID Properties

| Property | Type | Scope | Description | Used In |
|----------|------|-------|-------------|---------|
| `project_id` | UUID | event | Project identifier | Project Create Succeeded |
