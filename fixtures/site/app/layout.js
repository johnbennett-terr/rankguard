export const metadata = {
  title: {
    default: "Acme Widgets",
    template: "%s | Acme Widgets",
  },
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>
        {children}
        <footer>
          <nav aria-label="Footer">
            <a href="/">Home</a>
            <a href="/products">Products</a>
            <a href="/blog">Blog</a>
            <a href="/about">About</a>
          </nav>
        </footer>
      </body>
    </html>
  );
}
