import { SITE_URL } from "../../../lib/site";

export const metadata = {
  title: "Getting Started",
  description: "A plain-language guide to setting up your first Acme Widget.",
  alternates: {
    canonical: `${SITE_URL}/docs/getting-started`,
  },
};

export default function GettingStartedPage() {
  return (
    <main>
      <h1>Getting Started with Acme Widgets</h1>
      <p>
        This guide walks through everything you need to do between opening the box and
        putting your new widget to work. It applies to all four models in our current
        lineup, Widget A, Widget B, Widget C, and Widget D, since the setup steps are the
        same regardless of size or duty rating. Where a step differs by model, we call it
        out explicitly.
      </p>
      <p>
        Start by unpacking the widget over a flat, clean surface rather than directly onto
        a workbench with existing tools or hardware scattered across it. Small fasteners
        ship loose inside the packaging foam, and they are easy to lose if they fall into
        clutter. Check the included parts list against what actually arrived before you
        discard any packaging, since a missing fastener is far easier to replace while the
        box is still on hand to reference.
      </p>
      <p>
        Next, inspect the housing for any shipping damage. A small scuff on the outer shell
        is cosmetic and not a concern, but a crack near a mounting point or a joint that
        does not move freely out of the box should be reported before you put the unit into
        service. Our shipping and returns policy, covered in detail on the blog, replaces
        confirmed shipping damage at no cost.
      </p>
      <p>
        Mounting requirements depend on the model. Widget A and Widget C are light enough to
        use handheld or clamped to a bench with the included bracket. Widget B and Widget D
        should always be bolted down before use; running either of them unmounted is outside
        the tested operating conditions and will void the warranty if it leads to a failure.
        Use the four mounting holes on the base plate and tighten in a crossing pattern
        rather than working around the edge in one direction, which can warp the base plate
        on uneven surfaces.
      </p>
      <p>
        Before the first use, apply a light coating of general-purpose lubricant to the main
        pivot point, even though the unit ships pre-lubricated from the factory. Shipping and
        storage time, even for a brand-new unit, is enough for the factory coating to
        thin out. This single step prevents the overwhelming majority of early-life wear
        complaints we see in support tickets.
      </p>
      <p>
        Run the widget through five to ten low-load cycles before putting it to work on an
        actual job. This breaks in the mechanism gradually rather than subjecting a cold,
        unused unit to full load immediately, and it gives you a chance to notice anything
        unusual, such as uneven motion or an unexpected sound, while the stakes are still
        low.
      </p>
      <p>
        From here, ongoing care is covered by the maintenance schedule posted on our blog:
        a weekly wipe-down, monthly lubrication, a six-month housing inspection, and a yearly
        tolerance check. Following that schedule from day one is the single biggest factor
        in how long your widget lasts, more so than which of the four models you chose to
        begin with.
      </p>
      <p>
        If anything in this guide does not match what you are seeing, or if a step feels
        unclear for your specific model, reach out through the contact details on our about
        page rather than guessing. We would much rather answer a basic setup question than
        have a customer work around a problem in a way that shortens the life of the widget.
      </p>
    </main>
  );
}
