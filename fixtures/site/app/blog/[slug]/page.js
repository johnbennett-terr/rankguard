import { notFound } from "next/navigation";
import { posts } from "../../../lib/data";
import { SITE_URL } from "../../../lib/site";
import PostBody from "./PostBody";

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
      canonical: `${SITE_URL}/blog/${post.slug}`,
    },
  };
}

export default function BlogPostPage({ params }) {
  const post = posts[params.slug];
  if (!post) notFound();

  const articleLd = {
    "@context": "https://schema.org",
    "@type": "Article",
    headline: post.title,
    datePublished: post.datePublished,
    author: {
      "@type": "Person",
      name: post.author,
    },
  };

  return (
    <main>
      <h1>{post.title}</h1>
      {post.slug === "five-years-of-acme-widgets" ? (
        <PostBody body={post.body} />
      ) : (
        <p>{post.body}</p>
      )}
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(articleLd) }}
      />
    </main>
  );
}
