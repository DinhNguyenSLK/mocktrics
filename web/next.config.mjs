const api = process.env.API_ORIGIN || "http://127.0.0.1:8001";
export default {
  poweredByHeader: false,
  experimental: { proxyTimeout: 360000 },
  output: "standalone",
  async redirects() {
    return ["/recruitment", "/assessment", "/admin/recruiters"].map(
      (source) => ({
        source,
        destination: "/practice",
        permanent: false,
      }),
    );
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: api + "/api/:path*" }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "same-origin" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
        ],
      },
    ];
  },
};
