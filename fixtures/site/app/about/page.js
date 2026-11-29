import { SITE_URL } from "../../lib/site";

export const metadata = {
  title: "About",
  description: "Learn about Acme Widgets and our mission.",
  alternates: {
    canonical: `${SITE_URL}/about`,
    languages: {
      en: `${SITE_URL}/about`,
      fr: `${SITE_URL}/fr/about`,
      "x-default": `${SITE_URL}/about`,
    },
  },
};

export default function AboutPage() {
  return (
    <main>
      <div className="heading">About Acme</div>
      <p>Acme Widgets has been building widgets since 1998.</p>
    </main>
  );
}
