import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 1,
  workers: 1,
  reporter: "html",
  timeout: 120000,
  expect: {
    timeout: 15000,
  },
  use: {
    baseURL: "http://localhost:3000",
    trace: "on-first-retry",
    actionTimeout: 30000,
    navigationTimeout: 45000,
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: {
    command: "npm run build && npm run start",
    url: "http://localhost:3000",
    reuseExistingServer: false,
    // 180000 no alcanzaba y nunca tuvo margen. `command` incluye `npm run build`, y
    // medido el 2026-09-09 en esta maquina: build FRIO 700s, build con cache tibia y
    // NEXT_PUBLIC_E2E_TEST=true 356s. Las dos corridas que pasaron ese dia lo hicieron
    // raspando --- 378s y 401s TOTALES, de los cuales ~200 eran los 12 tests fallando a
    // 15s cada uno; el build entraba en ~180 por poco. Cuando los tests se arreglaron y
    // dejaron de tardar, el build quedo solo contra el limite y timeouteo cuatro veces
    // seguidas.
    //
    // El sintoma engana: exit 1, CERO tests fallidos, y un archivo de salida de 58 bytes
    // que dice "Timed out waiting 180000ms from config.webServer". Leer solo el exit code
    // lleva a concluir que fallo la suite cuando en realidad no corrio un solo test.
    timeout: 900000,
    env: {
      NEXT_PUBLIC_E2E_TEST: "true",
    },
  },
});
