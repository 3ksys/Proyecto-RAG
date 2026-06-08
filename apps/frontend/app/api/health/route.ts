import { NextResponse } from "next/server";

/**
 * Health check endpoint for Kubernetes liveness/readiness probes.
 * Returns 200 OK with a JSON body.
 */
export async function GET() {
  return NextResponse.json({ status: "ok" }, { status: 200 });
}
