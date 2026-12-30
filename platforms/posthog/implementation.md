# PostHog: Implementing a Tracking Plan

`/create-tracking-plan` copies the block under "Platform notes" into every tracking plan for a product whose `analytics_platform` is `posthog`. The block travels with every plan, so keep it short, keep it true for every PostHog SDK, and keep its examples as placeholders rather than real event or property names.

To support another platform, add `platforms/<platform>/implementation.md` with the same heading and set `analytics_platform` in the product's schema.

## Platform notes

- **Events.** Send each event with the PostHog SDK's capture call, using the name exactly as this plan writes it: `posthog.capture('<Event Name>', { <property>: <value> })`. Do not convert names to snake_case.
- **Properties.** Send the plan's properties as event properties under the same `snake_case` names. Send `null` when a value is unavailable.
- **Person properties.** For `$set_once: prop` and `$set: prop` in Property Updates, add `$set_once` and `$set` objects to the same capture call's properties: `{ <property>: <value>, $set: { <prop>: <value> }, $set_once: { <prop>: <value> } }`.
- **Groups.** When an event has a Group, attach that group to the event. In the browser, call `posthog.group('<type>', '<id>')` before capturing. On the server, pass the group with the capture call. For `group(<type>): prop`, set the property with the SDK's group identify call. Never attach a group whose ID is missing.
- **Identity.** Call `posthog.identify('<stable user id>')` as soon as the user is known, at sign-up and at login, and `posthog.reset()` at logout. Server-side captures use the same stable user ID as the distinct ID, so browser and server events land on one person.
- **People without an account.** The browser SDK gives every visitor an anonymous ID. When a server-side event belongs to someone who is not signed in, send that ID from the browser to the server (`posthog.get_distinct_id()`) and use it as the distinct ID. Never invent an ID, and never record one person's action under another person's ID.
- **Source.** `Frontend` events are captured in the browser or app client. `Backend` events are captured on the server, after the action has actually succeeded or failed.
- **PostHog's own events.** Events whose names start with `$`, such as `$pageview` and `$autocapture`, are separate from this plan. They do not replace a planned event. If this plan lists its own page-view event, capture it explicitly.
- **Environments.** If the product has development and production environments, send them to separate PostHog projects so test events never reach production data.
- **Checking your work.** Trigger each acceptance scenario and find the events in PostHog's Activity view. Confirm the exact name, that every property key is present, and that person and group updates were applied.
- **SDK details.** Setup and call signatures differ by language. Follow the PostHog documentation for the SDK in use. Where it disagrees with this plan about names, this plan wins.
