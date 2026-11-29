import { SITE_URL } from "../../../lib/site";

export const metadata = {
  title: "À propos",
  description: "Découvrez Acme Widgets et notre mission.",
  alternates: {
    canonical: `${SITE_URL}/fr/about`,
    languages: {
      en: `${SITE_URL}/about`,
      fr: `${SITE_URL}/fr/about`,
      "x-default": `${SITE_URL}/about`,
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
