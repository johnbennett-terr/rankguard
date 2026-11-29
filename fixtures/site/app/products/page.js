import { products } from "../../lib/data";

export const metadata = {
  title: "Products",
  description: "Browse all Acme Widgets products.",
  alternates: {
    canonical: "https://example.com/products",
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
