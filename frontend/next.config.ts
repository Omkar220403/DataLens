import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: process.env.DATALENS_STATIC === "1" ? "export" : undefined,
  cacheComponents: process.env.DATALENS_STATIC !== "1",
  partialPrefetching: process.env.DATALENS_STATIC !== "1",
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
