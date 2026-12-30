import { defineConfig } from "@playwright/test";

const port = 3100;
const browsers = ["chromium", "firefox", "webkit"] as const;

/** Needs a build and a running model service, named by DISSENTGATE_API_URL and DISSENTGATE_API_TOKEN. */
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  workers: 3,
  forbidOnly: Boolean(process.env.CI),
  // The checks on GitHub also cover Firefox and Safari's engine.
  projects: (process.env.CI ? browsers : browsers.slice(0, 1)).map((browserName) => ({
    name: browserName,
    use: { browserName },
  })),
  reporter: "list",
  use: { baseURL: `http://localhost:${port}` },
  webServer: { command: `npm run start -- -p ${port}`, port, reuseExistingServer: false },
});
