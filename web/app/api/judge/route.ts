import { askService, MAX_BODY, refuse } from "@/lib/service";

export const maxDuration = 60;

export async function POST(request: Request) {
  // Other websites may not use visitors' browsers to ask our model.
  const from = request.headers.get("sec-fetch-site");
  if (from !== null && from !== "same-origin") return refuse(403, "This address only answers our own pages.");
  if (Number(request.headers.get("content-length") ?? MAX_BODY + 1) > MAX_BODY)
    return refuse(413, "That request is too large.");
  // The service checks every field strictly, so the rules live in one place.
  return askService("/v1/judge", await request.text());
}
