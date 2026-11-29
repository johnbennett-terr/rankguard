export const metadata = {
  title: "Home",
  description: "Acme Widgets makes sturdy, reliable widgets for every job.",
  alternates: {
    canonical: "https://example.com/",
  },
};

export default function HomePage() {
  const organizationLd = {
    "@context": "https://schema.org",
    "@type": "Organization",
    name: "Acme Widgets",
    url: "https://example.com/",
  };

  return (
    <main>
      <h1>Acme Widgets</h1>
      <p>Sturdy, reliable widgets for every job.</p>
      <nav aria-label="Primary">
        <a href="/products">Shop products</a>
        <a href="/blog">Read the blog</a>
        <a href="/about">About us</a>
      </nav>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(organizationLd) }}
      />
    </main>
  );
}
