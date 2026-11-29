export const metadata = {
  title: "À propos",
  description: "Découvrez Acme Widgets et notre mission.",
  alternates: {
    canonical: "https://example.com/fr/about",
    languages: {
      en: "https://example.com/about",
    },
  },
};

export default function AboutPageFr() {
  return (
    <main>
      <h1>À propos d'Acme</h1>
      <p>Acme Widgets fabrique des widgets depuis 1998.</p>
    </main>
  );
}
