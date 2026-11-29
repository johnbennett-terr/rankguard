import { products } from "../../lib/data";
import { SITE_URL } from "../../lib/site";

export const metadata = {
  title: "Products",
  description: "Browse all Acme Widgets products.",
  alternates: {
    canonical: `${SITE_URL}/products`,
  },
};

export default function ProductsPage() {
  return (
    <main>
      <h1>Products</h1>
      <ul>
        {Object.values(products).map((product) => (
          <li key={product.slug}>
            <a href={`/products/${product.slug}`}>{product.name}</a>
          </li>
        ))}
      </ul>
    </main>
  );
}
