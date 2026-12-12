/// <reference types="vite/client" />
// Pulls in Vite's client types (import.meta.env) — needed because tsconfig sets an explicit `types`
// array, which otherwise excludes them. Without this, api.ts's import.meta.env.VITE_API_BASE won't type.
