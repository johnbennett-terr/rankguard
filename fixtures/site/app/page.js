import { SITE_URL } from "../lib/site";

export const metadata = {
  title: "Home",
  description: "Acme Widgets makes sturdy, reliable widgets for every job.",
  alternates: {
    canonical: `${SITE_URL}/`,
  },
};

export default function HomePage() {
  const organizationLd = {
    "@context": "https://schema.org",
    "@type": "Organization",
    name: "Acme Widgets",
    url: `${SITE_URL}/`,
  };

  return (
    <main>
      <h1>Acme Widgets</h1>
      <p>Sturdy, reliable widgets for every job.</p>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(organizationLd) }}
      />
    </main>
  );
}
