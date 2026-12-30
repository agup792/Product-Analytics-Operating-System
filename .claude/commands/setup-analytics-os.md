You are guiding someone through setting up product analytics from zero. Walk them through one step at a time. Ask one question, get the answer, confirm, then move on. Never dump all the questions at once.

This command has two jobs:

1. Create the product's analytics home in this repository: product context, an empty event schema and catalog, and a tracking-plan index.
2. Write the first tracking plan: a small set of events that covers how people arrive, activate, do the core thing, and come back.

Gates and policy: see `AGENTS.md`.

Start from the product, not from an analytics tool. Do not ask for PostHog credentials anywhere in this command. Nothing here needs an account. The live events check is set up later with `/check-live-events`, once events are firing.

Do the work before asking. Read the product's website and any sources the user offers, draft from them, and ask the user only to confirm or correct.

## Step 0: Welcome

Greet the user and explain what will happen:

> "I'll set up analytics for your product in four parts. First I'll learn what the product does, from its website if it has one. Then I'll create the empty analytics docs for it. Then I'll draft a first tracking plan of 6 to 10 events and check it against the naming rules. Last, I'll tell you how to hand that plan to whoever writes the code. You won't need an analytics account for any of this. Ready?"

Wait for confirmation before continuing.

## Step 1: Detect Existing State

List the folders under `docs/`, ignoring `shared`.

- **None:** fresh repository. Continue to Step 2.
- **One or more:** for each product, report the number of events in its catalog and the plans in `tracking-plans/<product>/INDEX.md` with their statuses. Then ask what the user wants: finish an unfinished setup, add another product, or stop. Never overwrite existing product docs. If a file you would create already exists, show the difference and ask before changing it.

## Step 2: Learn the Product

Ask one question:

> "What is the product called, and does it have a website I can read? If there's no website yet, paste a description or point me at a doc."

Then gather before asking anything else:

- Read the home page, then the pages that explain what the product does, what it costs, and how a new user gets started. Three to six pages is enough. Stop when you can describe the key journeys in Step 3.
- Read any file, link, or pasted text the user offers.
- If you cannot fetch web pages in this session, say so and ask the user to paste the product description instead.

## Step 3: Draft the Product Context

Draft the product context and show it to the user, inviting corrections to any part of it. It is saved in Step 5. Keep it to one page:

- **What it does** - two or three sentences.
- **Who uses it** - the kinds of users, and whether they belong to an account, team, or workspace. Say so when an action involves someone who has no account, such as a guest or an invitee.
- **Key journeys** - how a new user arrives and signs up; the activation moment, meaning the first time a user gets the product's value; the core action they repeat; what brings them back; how the product earns money, if known.
- **Decisions that need data** - three to five questions the team wants answered, such as where new users drop off before activating.

Mark anything you inferred rather than read as an assumption.

Then confirm the three things the first plan depends on, one question at a time:

1. "Is this the activation moment: [your draft]?"
2. "Is this the core action people repeat: [your draft]?"
3. "Are these the questions you want the data to answer: [your list]? Add or drop any."

Update the draft with the answers.

## Step 4: Name the Product Folder

- Turn the product name into a slug: lowercase it, replace every run of characters other than letters and numbers with one hyphen, and trim hyphens from the ends. "Acme Notes" becomes `acme-notes`. Never use `shared`. Tell the user the slug.
- The analytics platform is PostHog unless the user says otherwise. PostHog is the only platform with notes under `platforms/` today. If they use another platform, the core still works; tell them the plan's platform notes will be left for them to fill in.

## Step 5: Create the Product Docs

1. Save the confirmed context to `context/<slug>/about-product.md`.
2. Copy `templates/product/event-schema.md` to `docs/<slug>/event-schema.md` and `templates/product/event-catalog.md` to `docs/<slug>/event-catalog.md`.
3. Copy `templates/product/tracking-plans-index.md` to `tracking-plans/<slug>/INDEX.md` and create `tracking-plans/<slug>/archived/.gitkeep`.
4. In the copied files, replace `[Product Name]` with the product's name and `[Date]` with today's date. Both frontmatter blocks already say `analytics_platform: posthog`. Change that value only when the user named another platform; use its name in lowercase, one word.
5. Run the validator and confirm it reports all clear:

```bash
python3 scripts/validate-analytics-docs.py --product SLUG
```

If it fails, fix the copied files before continuing.

## Step 6: Draft the First Tracking Plan

Write the plan the way `.claude/commands/create-tracking-plan.md` describes: generate it from the template, fill its Implementation section, and meet its Required Checks. Two parts of that command do not apply here. Do not ask its feature-context questions, because Steps 2 and 3 already gathered the context. Do not give its closing message, because Steps 7 to 9 below cover validation, the walkthrough, and the hand-over. Fold what its Output section asks for into the Step 8 walkthrough.

Limits for a first plan:

- **6 to 10 events.** Cover four moments: arrival and sign-up, activation, the core action, and returning use. Stop there. More events come later, one feature at a time.
- **Every event answers a question** from "Decisions that need data". If an event answers none, drop it.
- **Returning use** is usually the core action happening again, measured as retention on that event. Add a separate event for it only when coming back means something other than repeating the core action.
- **Areas.** Each event's Area becomes a catalog section. Pick three to five areas from the product's key journeys, such as Account and the product's core object.
- **Include** New Events Summary, Property Details, Event Specifications, New Standard Objects, Catalog Updates, the Interaction / Started / Result Pattern, Metrics → Events Mapping, the funnel from sign-up to activation, and the full Implementation section with acceptance scenarios. The pattern covers sign-up, and the core action too when it can be refused or can fail. Add a second funnel only when one of the decisions needs it.
- **Leave out** every commented-out section of the template. A new product has no renames, removals, or existing events.
- **Ask before adding product-wide requirements.** If you think every event should carry a property, or that events should be grouped by account or workspace, propose it in one question and add it only if the user agrees.
- **If the user agrees to grouping:** name the group type with one lowercase noun, such as `workspace`. Put it in the Group column of every event that happens inside one, give each of those events the `<type>_id` property, and name the group type in the plan's Catalog Updates. Then add the rule to the frontmatter of `docs/<slug>/event-schema.md`, so the validator and the live events check enforce it:

  ```yaml
  group_property_rules:
    - group: workspace
      property: workspace_id
  ```

Save the plan as `tracking-plans/<slug>/YYYY-MM-DD-foundation.md` and add it to the index with status `Draft`.

## Step 7: Validate the Plan

```bash
python3 scripts/validate-analytics-docs.py --product SLUG tracking-plans/SLUG/YYYY-MM-DD-foundation.md
```

- Fix every error and run it again until it passes. Tick "Draft created" and "Validated" in the plan's Workflow checklist.
- Show any warnings to the user. Never suppress them yourself.

## Step 8: Walk Through the Plan

Show the user a short table of the events: name, when it fires, and the question it answers. Ask once:

> "Does this cover what you need to know about a new user's first weeks? Anything to add, drop, or rename?"

If the user asks for changes, apply them and validate again.

If one of the confirmed questions cannot be answered by this plan, say which, so the user can choose to add an event now or leave it for a later plan.

## Step 9: Hand Over

Tell the user what happens next, in this order:

1. **Implement.** Give `tracking-plans/<slug>/YYYY-MM-DD-foundation.md` to whoever writes the code, a person or a coding agent. The file is self-contained. They follow its Implementation section and fill in its Report-Back section.
2. **Absorb.** When the file comes back, run `/absorb-implementation` so the plan records what was actually built.
3. **Review and merge.** Read the plan, tell me it is reviewed, then run `/merge-tracking-plan` to add the events to the catalog.
4. **Check live data.** Once the events are released, run `/check-live-events` and say they are released, so their status becomes `Live`. That is when PostHog access gets set up, and it can also set up the daily run on GitHub.
5. **Next feature.** Run `/create-tracking-plan` for each new feature.

Also mention: once this repository is on GitHub with Actions enabled, the docs check runs by itself on every push to `main`, on every pull request, and once a day. It needs no secrets.

Do not mark the plan reviewed and do not merge it in this command.

## Rules

- One question at a time. Draft first, ask second.
- Never ask for, read, or print analytics credentials in this command.
- Never invent facts about the product. If a source does not say it, ask or mark it as an assumption.
- Follow `docs/shared/naming-and-event-types.md` exactly. Do not restate or adapt the naming rules.
