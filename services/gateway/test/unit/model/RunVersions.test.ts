import { RunVersions } from '../../../src/domain/RunVersions';

describe('RunVersions', () => {
  it('accepts a run seen for the first time and every higher version', () => {
    const versions = new RunVersions();

    expect(versions.accept('r1', 1)).toBe(true);
    expect(versions.accept('r1', 2)).toBe(true);
    expect(versions.accept('r1', 5)).toBe(true);
  });

  it('refuses an equal or lower version', () => {
    const versions = new RunVersions();
    versions.accept('r1', 3);

    expect(versions.accept('r1', 3)).toBe(false);
    expect(versions.accept('r1', 2)).toBe(false);
  });

  it('forgets the oldest run when the capacity is exceeded', () => {
    const versions = new RunVersions(2);
    versions.accept('r1', 4);
    versions.accept('r2', 1);
    versions.accept('r3', 1);

    expect(versions.accept('r1', 1)).toBe(true);
    expect(versions.accept('r3', 1)).toBe(false);
  });

  it('rejects a capacity below one', () => {
    expect(() => new RunVersions(0)).toThrow(RangeError);
  });
});
