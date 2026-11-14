/** Integration tests: need the Kafka broker of the compose stack (make integration). */
export default {
  // 151002: ts-jest advises isolatedModules for module node16; type checking stays on, `tsc --noEmit` also covers tests.
  transform: { '^.+\\.ts$': ['ts-jest', { diagnostics: { ignoreCodes: [151002] } }] },
  testEnvironment: 'node',
  roots: ['<rootDir>/test/integration'],
  testMatch: ['**/*.test.ts'],
  testTimeout: 60000,
};
