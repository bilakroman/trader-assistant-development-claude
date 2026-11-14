/** Unit tests: no broker, no network. */
export default {
  // 151002: ts-jest advises isolatedModules for module node16; type checking stays on, `tsc --noEmit` also covers tests.
  transform: { '^.+\\.ts$': ['ts-jest', { diagnostics: { ignoreCodes: [151002] } }] },
  testEnvironment: 'node',
  roots: ['<rootDir>/test/unit', '<rootDir>/src'],
  testMatch: ['**/*.test.ts'],
};
