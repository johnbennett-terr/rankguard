import { products } from "../lib/data";
import { posts } from "../lib/data";

export default function sitemap() {
  const staticPaths = ["", "/products", "/blog", "/about", "/fr/about"];
  const productPaths = Object.keys(products).map((slug) => `/products/${slug}`);
  const postPaths = Object.keys(posts).map((slug) => `/blog/${slug}`);

  return [...staticPaths, ...productPaths, ...postPaths].map((path) => ({
    url: `https://example.com${path}`,
  }));
}
