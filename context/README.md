# Product Context

One folder per product: `context/<product>/`.

`/setup-analytics-os` writes `context/<product>/about-product.md`: what the product does, who uses it, its key user journeys, and the decisions that need data. Agents read it before writing a tracking plan, so every event can be tied to a real question.

Add anything else that helps explain the product, such as a spec, a flow description, or screenshots. The validator does not read this directory; it is background for people and agents.
