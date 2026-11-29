/** @type {import('next').NextConfig} */
const nextConfig = {
  async redirects() {
    return [
      {
        source: "/old-products",
        destination: "/products",
        permanent: true,
      },
    ];
  },
};

module.exports = nextConfig;
