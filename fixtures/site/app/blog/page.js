import { posts } from "../../lib/data";

export const metadata = {
  title: "Blog",
  description: "News and updates from Acme Widgets.",
  alternates: {
    canonical: "https://example.com/blog",
  },
};

export default function BlogPage() {
  return (
    <main>
      <h1>Blog</h1>
      <ul>
        {Object.values(posts).map((post) => (
          <li key={post.slug}>
            <a href={`/blog/${post.slug}`}>{post.title}</a>
          </li>
        ))}
      </ul>
    </main>
  );
}
