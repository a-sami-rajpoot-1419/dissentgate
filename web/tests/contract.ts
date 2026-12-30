import type * as site from "../lib/demo.ts";

/**
 * Checked by the type check, never run. Every field the website uses must exist in the model
 * service's own description, so a renamed field stops the build instead of breaking the demo.
 */
type Schemas = typeof import("../data/openapi.json")["components"]["schemas"];
type Uses<Shape, Name extends keyof Schemas> = [keyof Shape] extends [keyof Schemas[Name]["properties"]] ? true : never;

export const contract: [
  Uses<site.Stories, "StoriesResponse">,
  Uses<site.Story, "Story">,
  Uses<site.Step, "Step">,
  Uses<site.Changes, "ChangeRequest">,
  Uses<{ story: string; step: number; changes: site.Changes }, "JudgeRequest">,
  Uses<site.Judgement, "JudgeResponse">,
  Uses<site.Verdict, "Judgement">,
  Uses<site.Clues, "Clues">,
  Uses<site.Truth, "Truth">,
] = [true, true, true, true, true, true, true, true, true];
