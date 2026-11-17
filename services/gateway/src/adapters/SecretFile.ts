import { readFileSync } from 'node:fs';

/** A secret that Compose mounts as a file; the variable `<NAME>_FILE` names it. */
export class SecretFiles {
  /** Reads the trimmed content; throws Error when the variable is unset, the file unreadable or empty. */
  read(path: string | undefined, variableName: string): string {
    if (path === undefined || path === '') {
      throw new Error(`${variableName} must name a secret file`);
    }
    const content = readFileSync(path, 'utf8').trim();
    if (content === '') {
      throw new Error(`${variableName} names an empty file`);
    }
    return content;
  }
}

export const secretFiles = new SecretFiles();
