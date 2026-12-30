---
analytics_platform: posthog
group_property_rules:
  - group: project
    property: project_id
---

# Acme Analytics Events Schema

Test fixture. A small, valid product used only by the test suite.

## Standard Objects

| Object | Entity | Example Events |
|--------|--------|----------------|
| Account | A user account | Account Create Started, Account Create Succeeded |
| Page | Any page in the app | Page Viewed |
| Project | A project owned by an account | Project Create Succeeded |

## Person Properties

### `$set_once` — Immutable, set once per user

| Property | Type | Values | Set By | Description |
|----------|------|--------|--------|-------------|
| `signup_source` | enum | `organic`, `invite` | Account Create Succeeded | How the user first arrived |

### `$set` — Updated on every login

| Property | Type | Set By | Description |
|----------|------|--------|-------------|
| `current_plan` | enum | Account Create Succeeded | Plan the account is on |

## Standard Event Properties

| Property | Type | Required For | When to Include |
|----------|------|--------------|-----------------|
| `current_page_context` | string | Page Viewed | All frontend events |

## Interaction / Started / Result Pattern

| Flow | Interaction / Started Event | Success Event | Rejected Event | Error Event |
|------|-----------------------------|---------------|----------------|-------------|
| Sign-up | Account Create Started | Account Create Succeeded | Account Create Rejected | -- |
