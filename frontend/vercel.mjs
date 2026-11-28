const configuredBackendOrigin = process.env.STEER_BACKEND_ORIGIN?.trim();

if (!configuredBackendOrigin) {
  throw new Error(
    "Set STEER_BACKEND_ORIGIN in the Vercel environment to the HTTPS origin of the deployed Flask API.",
  );
}

let backendOrigin;
try {
  const parsedOrigin = new URL(configuredBackendOrigin);
  if (
    parsedOrigin.protocol !== "https:" ||
    parsedOrigin.username ||
    parsedOrigin.password ||
    parsedOrigin.pathname !== "/" ||
    parsedOrigin.search ||
    parsedOrigin.hash
  ) {
    throw new Error();
  }
  backendOrigin = parsedOrigin.origin;
} catch {
  throw new Error(
    "STEER_BACKEND_ORIGIN must be an HTTPS origin only, for example https://<BACKEND_HOST>.",
  );
}

export const config = {
  rewrites: [
    {
      source: "/api/:path*",
      destination: `${backendOrigin}/api/:path*`,
    },
    {
      source: "/:path((?!api/|api$|assets/|assets$|steer\\.svg$).*)",
      destination: "/index.html",
    },
  ],
};
