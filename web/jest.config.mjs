// Jest with Next.js's built-in configuration (next/jest): the Next.js compiler transforms the
// code, and CSS and next/font imports are mocked. No Vite and no Babel config.
import nextJest from "next/jest.js";

const createJestConfig = nextJest({ dir: "./" });

/** @type {import('jest').Config} */
const config = {
  testEnvironment: "jsdom",
  setupFilesAfterEnv: ["<rootDir>/jest.setup.ts"],
  moduleNameMapper: { "^@/(.*)$": "<rootDir>/src/$1" },
  testMatch: ["<rootDir>/src/**/*.test.{ts,tsx}"],
};

export default createJestConfig(config);
