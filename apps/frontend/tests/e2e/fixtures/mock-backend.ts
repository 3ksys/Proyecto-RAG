// mock-backend.ts — Playwright route interceptors for the backend API.
//
// Used by E2E tests to avoid running the real backend.
// Intercepts POST /query and POST /projects/{id}/sources with fixed responses
// matching the frozen backend contract (QueryResponse, CreateSourceResponse).
//
// Spec: MOCK BACKEND — intercept the API calls with page.route
// Frozen contract: query.py (QueryResponse), sources.py (CreateSourceResponse)

import { Page } from "@playwright/test";

export interface QueryMockOptions {
  answer?: string;
  sources?: Array<{ source_url: string; chunk_index: number }>;
  confidence?: number | null;
  status?: string;
}

export interface SourceMockOptions {
  source_id?: string;
  job_id?: string;
  status?: string;
}

// mockQueryEndpoint — intercepts POST requests to the /query endpoint.
//
// Default response matches the analyst-flow scenario from the spec:
//   answer: "Un acorde es la combinacion de tres o mas notas"
//   sources: [{ source_url: "s3://mobeats-kb/teoria-musical.pdf", chunk_index: 2 }]
//   confidence: 0.82
export async function mockQueryEndpoint(
  page: Page,
  options: QueryMockOptions = {}
): Promise<void> {
  const {
    answer = "Un acorde es la combinacion de tres o mas notas",
    sources = [{ source_url: "s3://mobeats-kb/teoria-musical.pdf", chunk_index: 2 }],
    confidence = 0.82,
    status = "ok",
  } = options;

  await page.route("**/query", async (route, request) => {
    if (request.method() === "POST") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ answer, sources, confidence, status }),
      });
    } else {
      await route.continue();
    }
  });
}

// mockSourcesEndpoint — intercepts POST requests to the sources endpoint.
// Route pattern: **/projects/*/sources
export async function mockSourcesEndpoint(
  page: Page,
  options: SourceMockOptions = {}
): Promise<void> {
  const {
    source_id = "src-mock-001",
    job_id = "job-mock-001",
    status = "queued",
  } = options;

  await page.route("**/projects/*/sources", async (route, request) => {
    if (request.method() === "POST") {
      await route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify({ source_id, job_id, status }),
      });
    } else {
      await route.continue();
    }
  });
}
