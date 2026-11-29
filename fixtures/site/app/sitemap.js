import { products, posts } from "../lib/data";
import { SITE_URL } from "../lib/site";

export default function sitemap() {
  const staticPaths = [
    "",
    "/products",
    "/blog",
    "/about",
    "/fr/about",
    "/docs/getting-started",
  ];
  const productPaths = Object.keys(products).map((slug) => `/products/${slug}`);
  const postPaths = Object.keys(posts).map((slug) => `/blog/${slug}`);

  return [...staticPaths, ...productPaths, ...postPaths].map((path) => ({
    url: `${SITE_URL}${path}`,
  }));
}
