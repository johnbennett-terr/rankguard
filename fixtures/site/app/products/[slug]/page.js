import { notFound } from "next/navigation";
import { products } from "../../../lib/data";

export function generateStaticParams() {
  return Object.keys(products).map((slug) => ({ slug }));
}

export function generateMetadata({ params }) {
  const product = products[params.slug];
  if (!product) return {};
  return {
    title: product.name,
    description: product.description,
    alternates: {
      canonical: `https://example.com/products/${product.slug}`,
    },
  };
}

export default function ProductPage({ params }) {
  const product = products[params.slug];
  if (!product) notFound();

  const productLd = {
    "@context": "https://schema.org",
    "@type": "Product",
    name: product.name,
    description: product.description,
    offers: {
      "@type": "Offer",
      price: product.price,
      priceCurrency: "USD",
    },
  };

  return (
    <main>
      <h1>{product.name}</h1>
      <p>{product.description}</p>
      <p>${product.price}</p>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(productLd) }}
      />
    </main>
  );
}
