import { askService } from "@/lib/service";

export const dynamic = "force-dynamic";
export const maxDuration = 60;

export async function GET() {
  const answer = await askService("/v1/stories");
  // The examples only change with a new version of the site.
  if (answer.ok) answer.headers.set("cache-control", "public, max-age=300, s-maxage=3600");
  return answer;
}
