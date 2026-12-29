import { defineConfig } from "@playwright/test";

const port = 3100;

/** Needs a build and a running model service, named by DISSENTGATE_API_URL and DISSENTGATE_API_TOKEN. */
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  workers: 3,
  reporter: "list",
  use: { baseURL: `http://localhost:${port}` },
  webServer: { command: `npm run start -- -p ${port}`, port, reuseExistingServer: false },
});
