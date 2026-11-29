import { notFound } from "next/navigation";
import { posts } from "../../../lib/data";

export function generateStaticParams() {
  return Object.keys(posts).map((slug) => ({ slug }));
}

export function generateMetadata({ params }) {
  const post = posts[params.slug];
  if (!post) return {};
  return {
    title: post.title,
    description: post.excerpt,
    alternates: {
      canonical: `https://example.com/blog/${post.slug}`,
    },
  };
}

export default function BlogPostPage({ params }) {
  const post = posts[params.slug];
  if (!post) notFound();

  const articleLd = {
    "@context": "https://schema.org",
    "@type": "BlogPosting",
    headline: post.title,
    datePublished: post.datePublished,
  };

  return (
    <main>
      <h1>{post.title}</h1>
      <p>{post.body}</p>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(articleLd) }}
      />
    </main>
  );
}
