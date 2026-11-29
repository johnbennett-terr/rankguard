export const products = {
  "widget-a": {
    slug: "widget-a",
    name: "Widget A",
    description: "A sturdy, all-purpose widget for everyday tasks.",
    price: "19.99",
  },
  "widget-b": {
    slug: "widget-b",
    name: "Widget B",
    description: "The premium widget, built for heavy-duty use.",
    price: "39.99",
  },
  "widget-c": {
    slug: "widget-c",
    name: "Widget C",
    description: "A compact widget designed for tight spaces and light jobs.",
    price: "14.99",
  },
  "widget-d": {
    slug: "widget-d",
    name: "Widget D",
    description: "An industrial widget rated for continuous, high-cycle use.",
    price: "59.99",
  },
};

const helloWorldBody = [
  "Welcome to the Acme Widgets blog. This is the first post on a site we plan to keep updating every few weeks with news about our products, how-to guides, and stories from the shop floor. Acme Widgets started three years ago with a single question: why are the widgets on the market either cheap and flimsy or expensive and overbuilt for the job? We thought there was room for something in between, and that idea eventually became the four widgets you can browse in our catalog today.",
  "Before we get into product news, we wanted to use this first post to explain what you can expect from this blog. We will cover practical maintenance tips for keeping a widget running well past its warranty, comparisons between our models so you can pick the right one for a given task, and the occasional behind-the-scenes look at how a batch of widgets actually gets made. We are not interested in filler content, so every post will try to leave you with something you can use.",
  "Our first lesson, learned the hard way during our earliest prototyping runs, is that a widget's lifespan depends far more on how it is stored than on how often it is used. Widgets left in damp conditions corrode at the joints long before the moving parts wear out from regular work. If you take one thing away from this post, let it be that: keep your widget dry between uses, and it will outlast its rated cycle count by a wide margin.",
  "We also want to use this space to be transparent about where we are as a company. We are small, we ship from a single warehouse, and we sometimes run out of popular sizes during busy seasons. When that happens we will post updates here rather than let you find out at checkout. Acme Widgets is built on the idea that a widget maker should talk to its customers the way a good hardware store clerk would: plainly, honestly, and without the sales pitch.",
  "Thanks for reading the first post on the Acme Widgets blog. If there is a topic you would like us to cover, from torque specifications to bulk ordering for a workshop, let us know through the contact details on our about page. We will be back soon with a guide to choosing between our four current models, since that is the question our support team hears most often from new customers.",
].join(" ");

const choosingWidgetBody = [
  "New customers almost always ask us the same question: which widget should I buy? It is a fair question, because on the surface our four models look similar, and the differences that matter are not always obvious from a product photo. This post walks through the practical differences between Widget A, Widget B, Widget C, and Widget D so you can match a model to the job instead of guessing.",
  "Widget A was our first product and remains the one we sell the most of. It suits ordinary jobs around the house or a small workshop: comfortable to hold for extended use, capable enough for routine tasks, and inexpensive enough that buying a backup is not a hard decision. When you are not certain which model fits and the task at hand is not especially heavy, Widget A is usually where to begin.",
  "Widget B is the upgrade path for anyone whose work has gotten heavier over time. Its housing is reinforced and the internal mechanism carries roughly three times the duty cycle rating of Widget A, and the added weight keeps it steadier under load. Owners of small workshops, along with contractors doing regular jobs, typically move to Widget B once their original Widget A begins to show wear from frequent use.",
  "Widget C takes the opposite approach. It trades some raw capability for size, and it is the model we recommend for tight spaces, tool bags, or jobs where a bigger widget simply will not fit. It is not meant to replace Widget A or B for demanding work, but for light jobs in awkward places, nothing else in our lineup comes close.",
  "Widget D sits at the top of the range and is rated for continuous, high-cycle industrial use. It costs more than the other three combined, and that is by design: it is meant for shops running widgets in shifts, not for occasional use around the house. If your current widget is failing because you are running it far beyond what it was built for, Widget D is probably overdue.",
  "If you are still unsure after reading this, our general advice holds up well in practice: buy Widget A unless you already know you need more power, more durability, or less size. The other three models exist to solve specific problems, and most people do not actually have those problems until their usage grows into them.",
].join(" ");

const maintenanceScheduleBody = [
  "A widget that is maintained on a schedule will reliably outlast one that is only serviced when something goes wrong. This post lays out the maintenance routine we recommend for all four of our current models, based on feedback from customers who have put thousands of cycles on their widgets without a failure.",
  "Every week, or after roughly twenty uses, wipe down the housing and check for any buildup around the moving joints. Dust and debris are the most common cause of early wear, and a dry cloth takes care of most of it. Do not use compressed air directly into the joint, since it tends to push debris further in rather than out.",
  "Every month, apply a light coating of general-purpose lubricant to the main pivot point. Widget A and Widget C need only a drop or two. Widget B and Widget D, with their reinforced mechanisms, need slightly more, but resist the urge to overdo it. Excess lubricant attracts more dust than it prevents friction, which defeats the purpose.",
  "Every six months, inspect the housing for hairline cracks, especially near the mounting points if the widget is bolted to a bench or cart. This is more common with Widget D under continuous industrial use, and catching a crack early is the difference between a quick repair and a full replacement.",
  "Once a year, if you still have the original packaging, it is worth checking your widget against the factory tolerance specifications listed in the manual. Widgets that have drifted outside tolerance still work, but they will wear faster from that point on, and a small adjustment now saves a bigger repair later.",
  "We built this schedule from warranty claim data, not guesswork. The widgets that come back to us for repair almost always skipped at least one of these steps for several months in a row, and the failure is rarely sudden. It shows up first as slightly rougher motion at the pivot, then as a faint grinding sound, and only much later as an outright jam. Anyone who has caught a widget at the rough-motion stage and corrected it with a cleaning and a drop of lubricant has, in every case we have tracked, avoided the jam entirely.",
  "None of this is complicated, and none of it takes more than a few minutes. The customers who get the longest life out of their widgets are not the ones who bought the most expensive model. They are the ones who did these five things on a schedule instead of waiting for a problem to show up first.",
].join(" ");

// Site-wide promotional boilerplate that the CMS injects into some posts
// (twice each). Fixture baseline for the judge-content-boilerplate-trim branch.
const promoBanner =
  "Limited-time offer from Acme Widgets: take ten percent off your first order when you create an account today. Browse the full catalog of Widget A, Widget B, Widget C, and Widget D on our products page and find the right fit for your workshop. This offer cannot be combined with other promotions and may end at any time without notice. Acme Widgets is a registered trademark of Acme Widgets Inc.";
const newsletterBlock =
  "Subscribe to the Acme Widgets newsletter to get new posts, product announcements, and members-only discounts delivered to your inbox every month. We never share your email address with third parties, and you can unsubscribe with one click from any message. Follow Acme Widgets on social media for daily tips, and share this post with a friend who owns a widget. All content copyright Acme Widgets Inc. All rights reserved.";

const shippingReturnsBody = [
  promoBanner,
  "We get more questions about shipping and returns than almost any other topic, so we are putting the full policy in one place here instead of scattering it across checkout pages. This post covers how long shipping takes, what happens if a widget arrives damaged, and how our return window works.",
  "Standard shipping on any order ships from our single warehouse within two business days and typically arrives within a week, depending on distance. We do not currently offer expedited shipping, mostly because our order volume does not yet justify a second carrier contract, but we are watching demand closely and may add it if enough customers ask.",
  "If a widget arrives visibly damaged, take a photo before you even open the rest of the packaging and email our support address. We replace confirmed shipping damage at no cost and do not require the damaged unit to be returned first, since that just adds delay on top of an already frustrating experience.",
  "Returns for any reason, not just damage, are accepted within thirty days of delivery as long as the widget is in resellable condition. We refund the full purchase price but not the original shipping cost, and the customer covers return shipping unless the return is due to our error, such as sending the wrong model.",
  "Exchanges work the same way as returns, except we ship the replacement as soon as we receive tracking confirmation on the returned unit rather than waiting for it to physically arrive. This has occasionally cost us a unit that never showed up, but in practice it has made exchanges painless enough that customers keep choosing us for repeat purchases.",
  "International orders currently take longer than we would like, since we route everything through a single customs broker to keep paperwork consistent. We are upfront about this at checkout rather than quoting a domestic-speed estimate and letting customers find out otherwise, because a late widget is a minor annoyance but a surprise delay after a confident promise is a trust problem, and trust is harder to rebuild than a shipping estimate is to fix.",
  "If your situation does not fit neatly into any of the above, email us directly. Every policy on this page has an exception we have made for a reasonable request, and we would rather bend the policy once than lose a customer over a rule that was not written with their situation in mind.",
  newsletterBlock,
  promoBanner,
  newsletterBlock,
].join(" ");

const customerSpotlightBody = [
  "Every so often we like to hand this blog over to a customer story instead of our own product talk, and this post covers one of our favorites: a small cabinetry shop that has been running three Widget D units in rotation for the better part of two years.",
  "The shop, which asked to stay unnamed in this post, builds custom kitchen cabinetry for a handful of contractors in their region. Before switching to Acme Widgets, they were replacing a cheaper competitor's equivalent tool roughly every four months under their production schedule, which was eating into margins on every job.",
  "Since switching to Widget D, they have not needed a single full replacement, only the routine maintenance we described in an earlier post on this blog. Their shop foreman credits most of that to simply following a weekly cleaning routine, something they admit they never bothered with on the cheaper tool because it did not feel worth the time.",
  "What stood out to us in their feedback was not just the durability, but how they adjusted their workflow once they trusted the equipment more. With the previous tool failing unpredictably, they kept a spare on hand at all times and planned jobs around possible downtime. With Widget D, they have stopped keeping a backup unit altogether and reinvested that budget into materials instead.",
  "We asked the shop foreman what he would tell a shop in a similar position considering the switch, and his answer was blunt: do the math on downtime, not just on the sticker price of the tool. The cheaper tool looked like the better deal on paper for almost a year, right up until the first unplanned replacement wiped out the savings in a single afternoon of lost production. He now budgets for the higher upfront cost of Widget D the same way he budgets for any other piece of shop equipment meant to last, rather than treating it as a consumable to be replaced on a schedule.",
  "Stories like this are exactly why we started Acme Widgets in the first place. We do not expect every customer to need three units running daily in a production shop, but we built Widget D specifically for the kind of continuous use this shop puts it through, and it is genuinely satisfying to hear it holding up the way we designed it to.",
  "If you have a story about how an Acme Widgets product fits into your work, we would like to hear it. Some of the best feedback we get for improving future models comes from customers using our tools in ways we did not originally plan for.",
].join(" ");

const fiveYearsBody = [
  "This month marks five years since Acme Widgets shipped its first order, and we wanted to mark the occasion with a short look back at how the company and the product line actually got here, warts and all.",
  "We started with a single model, what is now called Widget A, built in a rented corner of a friend's machine shop. The first batch was fifty units, sold almost entirely to people we knew personally, and we were genuinely unsure whether anyone outside that circle would want one. The honest answer, for the first year, was not very many people did.",
  "What changed things was not a marketing breakthrough but a maintenance guide, not unlike the one we published on this blog a few months ago. A customer posted it to a hobbyist forum, and the orders that followed were the first sign that word of mouth could carry the business if the product itself held up to scrutiny.",
  "Widget B came two years in, built because customers kept asking for something tougher without wanting to go all the way to industrial-grade equipment. Widget C and Widget D followed roughly a year apart, each solving a specific gap that customers pointed out rather than a gap we had predicted ourselves. Every model in our current lineup exists because someone asked for it first.",
  "Five years in, we are still a small operation shipping from one warehouse, and we are comfortable with that for now. Growing the catalog to four solid models that we stand behind has mattered more to us than growing the company itself, and the support emails we get suggest that approach has earned more trust than a bigger catalog would have.",
  "Thank you to everyone who has ordered a widget, written in with a maintenance question, or shared one of these posts somewhere we would not have found it ourselves. We are already working on what we think will be an interesting fifth product, and we will have more to say about it on this blog once it is ready.",
].join(" ");

export const posts = {
  "hello-world": {
    slug: "hello-world",
    title: "Hello, World",
    excerpt: "Our very first blog post.",
    body: helloWorldBody,
    datePublished: "2026-01-05",
    author: "Acme Widgets Team",
  },
  "choosing-the-right-widget": {
    slug: "choosing-the-right-widget",
    title: "Choosing the Right Widget",
    excerpt: "A practical guide to picking between Widget A, B, C, and D.",
    body: choosingWidgetBody,
    datePublished: "2026-02-12",
    author: "Acme Widgets Team",
  },
  "widget-maintenance-schedule": {
    slug: "widget-maintenance-schedule",
    title: "A Simple Widget Maintenance Schedule",
    excerpt: "Weekly, monthly, and yearly upkeep that actually extends widget life.",
    body: maintenanceScheduleBody,
    datePublished: "2026-03-20",
    author: "Acme Widgets Team",
  },
  "shipping-and-returns-explained": {
    slug: "shipping-and-returns-explained",
    title: "Shipping and Returns, Explained",
    excerpt: "How shipping, damage claims, and our thirty-day return window work.",
    body: shippingReturnsBody,
    datePublished: "2026-04-18",
    author: "Acme Widgets Team",
  },
  "customer-spotlight-cabinetry-shop": {
    slug: "customer-spotlight-cabinetry-shop",
    title: "Customer Spotlight: A Cabinetry Shop Running Widget D",
    excerpt: "Two years, three units, zero replacements.",
    body: customerSpotlightBody,
    datePublished: "2026-05-30",
    author: "Acme Widgets Team",
  },
  "five-years-of-acme-widgets": {
    slug: "five-years-of-acme-widgets",
    title: "Five Years of Acme Widgets",
    excerpt: "A short look back at how the company and the catalog got here.",
    body: fiveYearsBody,
    datePublished: "2026-07-01",
    author: "Acme Widgets Team",
  },
};
