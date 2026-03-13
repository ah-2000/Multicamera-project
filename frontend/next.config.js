/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  output: 'standalone', // Required for Docker deployment
  images: {
    domains: ['localhost', 'backend'],
    unoptimized: true, // For Docker compatibility
  },
  // Allow backend API calls
  async rewrites() {
    return [
      {
        source: '/api/:path*',
        destination: `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8005'}/:path*`,
      },
    ];
  },
}

module.exports = nextConfig
