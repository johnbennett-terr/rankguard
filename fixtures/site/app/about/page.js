export const metadata = {
  title: "About",
  description: "Learn about Acme Widgets and our mission.",
  alternates: {
    canonical: "https://example.com/about",
    languages: {
      fr: "https://example.com/fr/about",
    },
  },
};

export default function AboutPage() {
  return (
    <main>
      <h1>About Acme</h1>
      <p>Acme Widgets has been building widgets since 1998.</p>
    </main>
  );
}
