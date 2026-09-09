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
    // 180000 no alcanza para un build FRIO, que es el unico caso que importa en CI.
    //
    // Medido el 2026-09-09, con `.next` borrado y la maquina SIN otra carga:
    // `npm run build` con NEXT_PUBLIC_E2E_TEST=true tarda 229s. El `command` de abajo
    // incluye ese build, asi que 180s lo corta siempre en un clon limpio. Con cache
    // caliente si entra --- por eso las corridas locales venian pasando y nadie lo noto.
    //
    // ADVERTENCIA SOBRE LAS PRIMERAS MEDICIONES DE ESE DIA: se tomaron con otro proceso
    // pesado en la maquina y dieron 700s y 356s. Al repetirlas sin carga dieron 229s ---
    // un factor de 3. Si alguien necesita re-dimensionar esto, que mida con la maquina
    // libre; una medicion bajo carga ajena no sirve para elegir un timeout.
    //
    // El sintoma de que este numero quedo corto engana: exit 1, CERO tests fallidos, y un
    // archivo de salida de 58 bytes que dice "Timed out waiting from config.webServer".
    // Leer solo el exit code lleva a concluir que fallo la suite cuando no corrio un solo
    // test.
    timeout: 900000,
    env: {
      NEXT_PUBLIC_E2E_TEST: "true",
    },
  },
});
