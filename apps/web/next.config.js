/** @type {import('next').NextConfig} */
const nextConfig = {
  // API requests to /api/* are proxied to the FastAPI backend during development.
  // The NEXT_PUBLIC_API_URL env var overrides the default for production deploys.
  async rewrites() {
    const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
    return [
      {
        source: "/api/:path*",
        destination: `${apiBase}/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
