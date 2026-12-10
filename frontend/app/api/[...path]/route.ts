import { NextRequest } from "next/server";

export const dynamic = "force-dynamic";
export const maxDuration = 45;
type Context = { params: Promise<{ path: string[] }> };

async function proxy(request: NextRequest, context: Context) {
  const { path } = await context.params;
  if (path.some(part => part === "." || part === ".." || !/^[a-z0-9-]+$/i.test(part))) {
    return Response.json({ detail: "Unknown API route" }, { status: 404 });
  }
  const configured = process.env.API_URL ?? "http://127.0.0.1:8000";
  const origin = configured.includes("://") ? configured : `http://${configured}`;
  const url = new URL(`/api/${path.join("/")}`, origin);
  url.search = request.nextUrl.search;
  try {
    const upstream = await fetch(url, {
      method: request.method,
      headers: {
        "Content-Type": "application/json",
        "X-Admin-Token": request.headers.get("X-Admin-Token") ?? "",
      },
      body: request.method === "POST" ? await request.text() : undefined,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(35000),
    });
    const headers = new Headers({ "Cache-Control": "no-store" });
    for (const name of ["content-type", "content-disposition"]) {
      const value = upstream.headers.get(name);
      if (value) headers.set(name, value);
    }
    return new Response(upstream.body, { status: upstream.status, headers });
  } catch {
    return Response.json({ detail: "Roster API unavailable. Check that FastAPI is running." }, { status: 502 });
  }
}
export { proxy as GET, proxy as POST };
