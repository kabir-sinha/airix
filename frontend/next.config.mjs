/** @type {import('next').NextConfig} */
const nextConfig = {
  // Pages renamed in version 1.2; old links keep working.
  async redirects() {
    return [
      { source: "/lead-time", destination: "/booking-window", permanent: true },
      { source: "/validation", destination: "/method", permanent: true },
    ];
  },
};

export default nextConfig;
